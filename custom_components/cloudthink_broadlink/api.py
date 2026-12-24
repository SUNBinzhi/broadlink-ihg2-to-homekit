"""Calls the houseproxy endpoint with the user's own exported mini-app session."""

from __future__ import annotations

import json
import logging
import random
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

_LOGGER = logging.getLogger(__name__)


class CloudThinkError(Exception):
    """A cloud command or state read failed."""


class CloudThinkAuthError(CloudThinkError):
    """Explicit HTTP authentication or permission failure."""


class CloudThinkAPI:
    def __init__(self, session_path: Path) -> None:
        self.session_path = session_path

    def call(
        self,
        name: str,
        device: dict,
        extra: dict | None = None,
        namespace: str = "DuerOS.ConnectedHome.Control",
    ) -> dict:
        # Reload the session for every call, so a renewed session can be copied
        # into place without restarting Home Assistant.
        session = json.loads(self.session_path.read_text(encoding="utf-8"))
        payload = {
            "cookie": session["cookie"],
            "appliance": {
                "additionalApplianceDetails": device["additionalApplianceDetails"],
                "applianceId": device["applianceId"],
            },
            "applianceId": device["applianceId"],
        }
        if extra:
            payload.update(extra)
        body = {
            "header": {
                "messageId": f"wxmini_{random.randrange(10**9, 10**10)}",
                "name": name,
                "namespace": namespace,
                "payloadVersion": "1",
            },
            "payload": payload,
        }
        request = Request(
            session["url"],
            data=json.dumps(body).encode("utf-8"),
            headers=session["headers"],
            method="POST",
        )
        try:
            # urllib verifies TLS certificates by default.
            with urlopen(request, timeout=15) as response:
                result = json.load(response)
        except HTTPError as exc:
            error = CloudThinkAuthError if exc.code in (401, 403) else CloudThinkError
            raise error(f"{name}: HTTP {exc.code}") from None
        except (URLError, OSError, ValueError) as exc:
            reason = getattr(exc, "reason", exc)
            raise CloudThinkError(f"{name}: {type(reason).__name__}") from None
        if not isinstance(result, dict) or not isinstance(result.get("header"), dict):
            raise CloudThinkError("Invalid cloud response")
        response_name = result.get("header", {}).get("name", "")
        if not isinstance(response_name, str) or not response_name:
            raise CloudThinkError("Missing response name")
        if response_name.endswith(("Error", "Exception")):
            category = (
                "unsupported"
                if response_name == "UnsupportedOperationError"
                else "cloud error"
            )
            raise CloudThinkError(f"{name}: {category}")
        return result

    def state(self, device: dict) -> dict:
        result = self.call(
            "ReportStateRequest", device, namespace="DuerOS.ConnectedHome.Query"
        )
        if result.get("header", {}).get("name") != "ReportStateConfirmation":
            raise CloudThinkError("Unexpected state response")
        payload = result.get("payload")
        attrs = payload.get("attributes") if isinstance(payload, dict) else None
        if not isinstance(attrs, list):
            raise CloudThinkError("Missing attributes")
        state = {
            attr["name"]: attr.get("value")
            for attr in attrs
            if isinstance(attr, dict) and isinstance(attr.get("name"), str)
        }
        if not state:
            raise CloudThinkError("Empty state")
        return state
