"""Offline regression tests using real Home Assistant classes, synthetic devices."""

import asyncio
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import pytest
from homeassistant.components.light import ColorMode
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError

from custom_components.cloudthink_broadlink import selected_devices
from custom_components.cloudthink_broadlink.api import (
    CloudThinkAuthError,
    CloudThinkError,
)
from custom_components.cloudthink_broadlink.coordinator import (
    CloudBudget,
    CloudThinkCoordinator,
)
from custom_components.cloudthink_broadlink.humidifier import CloudThinkDehumidifier
from custom_components.cloudthink_broadlink.light import CloudThinkLight

DEVICE = {
    "applianceId": "demo",
    "applianceTypes": ["LIGHT"],
    "roomName": "A",
    "friendlyName": "Lamp",
}


@pytest.mark.parametrize(
    "actions,mode",
    [
        ([], ColorMode.ONOFF),
        (["turnOn", "turnOff"], ColorMode.ONOFF),
        (["setBrightnessPercentage"], ColorMode.BRIGHTNESS),
        (["setBrightnessPercentage", "setColorTemperature"], ColorMode.COLOR_TEMP),
    ],
)
def test_light(actions, mode):
    c = SimpleNamespace(data={"demo": {"turnOnState": "OFF"}}, command=AsyncMock())
    light = CloudThinkLight(c, {**DEVICE, "actions": actions})
    assert light.supported_color_modes == {mode}

    async def check():
        with patch("asyncio.sleep", new_callable=AsyncMock) as sleep:
            await light.async_turn_on(brightness=128, color_temp_kelvin=4600)
            calls = [call.args[1] for call in c.command.await_args_list]
            assert calls[0] == "TurnOnRequest"
            assert ("SetBrightnessPercentageRequest" in calls) == (
                mode != ColorMode.ONOFF
            )
            assert ("SetColorTemperatureRequest" in calls) == (
                mode == ColorMode.COLOR_TEMP
            )
            assert sleep.await_count == int(mode != ColorMode.ONOFF)
            sleep.reset_mock()
            await light.async_turn_on()
            sleep.assert_not_awaited()

    asyncio.run(check())


def test_selection():
    group = {**DEVICE, "friendlyName": "A的灯", "applianceId": "group"}
    assert selected_devices([DEVICE, group], "A", extra_lights=["Lamp", "Lamp"]) == [
        group,
        DEVICE,
    ]


def test_no_humidity_write():
    c = SimpleNamespace(command=AsyncMock())
    with pytest.raises(ServiceValidationError):
        asyncio.run(CloudThinkDehumidifier(c, DEVICE).async_set_humidity(45))
    c.command.assert_not_awaited()


def coordinator():
    async def execute(fn, *args):
        return await fn(*args)

    hass = SimpleNamespace(async_add_executor_job=execute)
    entry = SimpleNamespace(
        async_create_background_task=lambda h, c, n, **kw: asyncio.create_task(c)
    )
    api = SimpleNamespace(
        call=AsyncMock(return_value={}),
        state=AsyncMock(return_value={"turnOnState": "ON"}),
    )
    with patch(
        "homeassistant.helpers.update_coordinator.DataUpdateCoordinator.__init__",
        return_value=None,
    ):
        c = CloudThinkCoordinator(hass, api, [DEVICE], "A", CloudBudget(), entry)
    c.hass = hass
    c.data = {"demo": {"turnOnState": "OFF"}}
    c.async_set_updated_data = lambda result: setattr(c, "data", result)
    return c


def test_retry_read_only():
    async def run():
        c = coordinator()
        c.api.state.side_effect = [TimeoutError(), {"turnOnState": "ON"}]
        with patch("asyncio.sleep", new_callable=AsyncMock):
            await c.command(DEVICE, "TurnOnRequest")
        assert c.api.call.await_count == 1 and c.api.state.await_count == 2
        assert c.data["demo"]["turnOnState"] == "ON" and not c.pending

    asyncio.run(run())


def test_failed_command():
    async def run():
        c = coordinator()
        c.api.call.side_effect = CloudThinkError("unsupported")
        with pytest.raises(HomeAssistantError):
            await c.command(DEVICE, "TurnOnRequest")
        c.api.state.assert_not_awaited()
        assert c.api.call.await_count == 1

    asyncio.run(run())


def test_backoff_and_recovery():
    async def run():
        c = coordinator()
        c.api.state.side_effect = TimeoutError()
        assert await c._async_update_data() == c.data
        assert not c.failed_ids
        from homeassistant.helpers.update_coordinator import UpdateFailed

        for _ in range(2):
            with pytest.raises(UpdateFailed):
                await c._async_update_data()
        assert c.api.state.await_count == 2
        c.retry_after.clear()
        c.api.state.side_effect = None
        await c._async_update_data()
        assert not c.failed_ids

    asyncio.run(run())


def test_stale_read():
    async def run():
        c = coordinator()
        gate = asyncio.Event()
        started = asyncio.Event()

        async def read(d):
            if not started.is_set():
                started.set()
                await gate.wait()
                return {"turnOnState": "OFF"}
            return {"turnOnState": "ON"}

        c.api.state.side_effect = read
        poll = asyncio.create_task(c._async_update_data())
        await started.wait()
        await c.command(DEVICE, "TurnOnRequest")
        gate.set()
        assert (await poll)["demo"]["turnOnState"] == "ON"

    asyncio.run(run())


def test_shared_limit():
    async def run():
        b = CloudBudget()
        n = peak = 0

        async def execute(fn, *args):
            nonlocal n, peak
            n += 1
            peak = max(peak, n)
            await asyncio.sleep(0.001)
            n -= 1
            return {"ok": True}

        rooms = [coordinator() for _ in range(8)]
        for c in rooms:
            c.budget = b
            c.hass.async_add_executor_job = execute
        await asyncio.gather(*(c._async_update_data() for c in rooms))
        assert peak == 2
        await asyncio.gather(*(c.command(DEVICE, "TurnOnRequest") for c in rooms))
        assert peak == 3

    asyncio.run(run())


def test_auth_warning():
    async def run():
        c = coordinator()
        c.api.state.side_effect = [CloudThinkAuthError(), CloudThinkAuthError(), {}]
        with (
            patch(
                "homeassistant.components.persistent_notification.async_create",
                new=Mock(),
            ) as notify,
            patch(
                "homeassistant.components.persistent_notification.async_dismiss",
                new=Mock(),
            ) as dismiss,
        ):
            for _ in range(2):
                with pytest.raises(CloudThinkAuthError):
                    await c.budget.run(c.hass, c.api.state, DEVICE)
            notify.assert_called_once()
            await c.budget.run(c.hass, c.api.state, DEVICE)
            dismiss.assert_called_once()

    asyncio.run(run())


def test_slow_readback_continues_without_duplicate_write():
    async def run():
        c = coordinator()
        release = asyncio.Event()

        async def delayed_state(device):
            await release.wait()
            return {"turnOnState": "ON"}

        c.api.state.side_effect = delayed_state
        await asyncio.wait_for(c.command(DEVICE, "TurnOnRequest"), 3)
        assert c.data["demo"]["turnOnState"] == "OFF"
        task = c.pending["demo"]
        release.set()
        await task
        assert c.data["demo"]["turnOnState"] == "ON"
        assert c.api.call.await_count == 1

    asyncio.run(run())


@pytest.mark.parametrize("attrs", [None, [], [None], [{}]])
def test_malformed_state_rejected(attrs):
    from pathlib import Path

    from custom_components.cloudthink_broadlink.api import CloudThinkAPI

    api = CloudThinkAPI(Path("unused"))
    with (
        patch.object(
            api,
            "call",
            return_value={
                "header": {"name": "ReportStateConfirmation"},
                "payload": {"attributes": attrs},
            },
        ),
        pytest.raises(CloudThinkError),
    ):
        api.state(DEVICE)
