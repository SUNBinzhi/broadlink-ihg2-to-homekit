"""Bound cloud traffic across rooms and keep writes separate from reconciliation."""

from __future__ import annotations

import asyncio
import logging
from collections import defaultdict
from datetime import timedelta
from time import monotonic

from homeassistant.components import persistent_notification
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import CloudThinkAuthError, CloudThinkError

_LOGGER = logging.getLogger(__name__)
ALERT = "cloudthink_broadlink_auth"
POLL_SECONDS = 45


class CloudBudget:
    """One per HA instance. Polling can never occupy all three slots."""

    def __init__(self):
        self.total = asyncio.Semaphore(3)
        self.polls = asyncio.Semaphore(2)
        self.auth_warning = False

    async def run(self, hass, fn, *args):
        async with self.total:
            try:
                result = await hass.async_add_executor_job(fn, *args)
            except CloudThinkAuthError:
                if not self.auth_warning:
                    self.auth_warning = True
                    persistent_notification.async_create(
                        hass,
                        "博联云拒绝访问（401/403）。请检查会话有效性及账号权限。",
                        title="CloudThink BroadLink",
                        notification_id=ALERT,
                    )
                raise
            if self.auth_warning:
                self.auth_warning = False
                persistent_notification.async_dismiss(hass, ALERT)
            return result


class CloudThinkCoordinator(DataUpdateCoordinator[dict[str, dict]]):
    def __init__(self, hass, api, devices, room, budget, entry):
        super().__init__(
            hass,
            _LOGGER,
            name=f"CloudThink {room}",
            update_interval=timedelta(seconds=POLL_SECONDS),
        )
        self.api = api
        self.devices = devices
        self.room = room
        self.budget = budget
        self.entry = entry
        self.command_lock = asyncio.Lock()
        self.failed_ids = set()
        self.failures = defaultdict(int)
        self.retry_after = {}
        self.revision = defaultdict(int)
        self.pending = {}

    async def _async_update_data(self):
        async def read(device):
            key = device["applianceId"]
            if self.retry_after.get(key, 0) > monotonic() or key in self.pending:
                return None
            async with self.budget.polls:
                if key in self.pending:
                    return None
                revision = self.revision[key]
                try:
                    state = await self.budget.run(self.hass, self.api.state, device)
                except (
                    CloudThinkError,
                    OSError,
                    ValueError,
                    KeyError,
                    TypeError,
                ) as exc:
                    _LOGGER.debug("Poll failed: %s", type(exc).__name__)
                    state = None
                return key, revision, state

        results = await asyncio.gather(*(read(d) for d in self.devices))
        # Merge into the latest data, never an old snapshot taken before I/O.
        updated = dict(self.data or {})
        for result in results:
            if result is None:
                continue
            key, revision, state = result
            if revision != self.revision[key]:
                continue
            if state is None:
                self.failures[key] += 1
                if self.failures[key] >= 2 or key not in updated:
                    self.failed_ids.add(key)
                if self.failures[key] >= 2:
                    self.retry_after[key] = monotonic() + POLL_SECONDS * 2 ** min(
                        self.failures[key] - 1, 3
                    )
            else:
                updated[key] = state
                self._healthy(key)
        if not updated or self.failed_ids.issuperset(updated):
            raise UpdateFailed("No available CloudThink state in this room")
        return updated

    def _healthy(self, key):
        self.failed_ids.discard(key)
        self.failures.pop(key, None)
        self.retry_after.pop(key, None)

    async def _confirm(self, device, revision):
        key = device["applianceId"]
        try:
            for delay in (0, 2):
                if delay:
                    await asyncio.sleep(delay)
                if revision != self.revision[key]:
                    return
                try:
                    state = await self.budget.run(self.hass, self.api.state, device)
                except CloudThinkAuthError:
                    break
                except (CloudThinkError, OSError, ValueError, KeyError, TypeError):
                    continue
                if revision == self.revision[key]:
                    self._healthy(key)
                    self.revision[key] += 1
                    self.async_set_updated_data({**(self.data or {}), key: state})
                return
            if revision == self.revision[key]:
                _LOGGER.warning(
                    "Command acknowledged, state unconfirmed; waiting for next poll"
                )
        finally:
            if self.pending.get(key) is asyncio.current_task():
                self.pending.pop(key, None)

    async def command(self, device, name, extra=None):
        key = device["applianceId"]
        async with self.command_lock:
            try:
                await self.budget.run(self.hass, self.api.call, name, device, extra)
            except (CloudThinkError, OSError, ValueError, KeyError, TypeError) as exc:
                reason = (
                    str(exc) if isinstance(exc, CloudThinkError) else type(exc).__name__
                )
                raise HomeAssistantError(f"CloudThink: {reason}") from None
            self.revision[key] += 1
            self.retry_after.pop(key, None)
            task = self.entry.async_create_background_task(
                self.hass,
                self._confirm(device, self.revision[key]),
                "CloudThink readback",
                eager_start=False,
            )
            self.pending[key] = task
        # Slow readback continues in the entry lifecycle. Never resend a write.
        await asyncio.wait({task}, timeout=1.5)
