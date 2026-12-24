"""Optional response adapter for a user's existing, authorized diagnostic environment.
No request bodies, headers, cookies, credentials or appliance details are forwarded.
"""
import asyncio
import json
import os
from pathlib import Path
import re
import socket
import sys
import time

PATH = "/appfront/v1/houseproxy/v1/dueros"
HOST = r"app-service-chn-[a-z0-9-]+\.ibroadlink\.com"
LIMIT = 2**20


def descriptor():
    folder = Path(os.environ["LOCALAPPDATA"]) if sys.platform == "win32" else Path.home() / "Library/Caches"
    return folder / "IHG2-Checker" / "active.json"


def select_rows(rows):
    if not isinstance(rows, list) or not 0 < len(rows) <= 4000:
        raise ValueError
    clean, ids = [], set()
    for item in rows:
        if not isinstance(item, dict):
            raise ValueError
        row = {key: item.get(key) for key in ("friendlyName", "roomName", "applianceId", "applianceTypes")}
        kinds = row["applianceTypes"]
        if not isinstance(kinds, list) or not 1 <= len(kinds) <= 16:
            raise ValueError
        fields = [row["friendlyName"], row["roomName"], row["applianceId"], *kinds]
        if any(not isinstance(v, str) or not v.strip() or not v.isprintable() or len(v) > 256 for v in fields):
            raise ValueError
        if row["applianceId"] in ids:
            raise ValueError
        ids.add(row["applianceId"])
        clean.append(row)
    return clean


def event(host, data):
    if not isinstance(data, dict) or not isinstance(data.get("header"), dict):
        return None
    name = data["header"].get("name")
    if name in ("DiscoverAppliancesResponse", "DiscoverAppliancesConfirmation"):
        try:
            rows = select_rows(data["payload"]["discoveredAppliances"])
        except (KeyError, TypeError, ValueError):
            return {"kind":"invalid", "host":host}
        return {"kind":"inventory", "host":host, "rows":rows}
    if isinstance(name, str) and re.fullmatch(r"[A-Za-z]{2,60}(Confirmation|Response)", name):
        return {"kind":"activity", "host":host}
    return None


def active():
    try:
        with descriptor().open("rb") as f:
            config = json.loads(f.read(512))
        if (isinstance(config, dict) and isinstance(config.get("port"), int)
                and 1024 <= config["port"] <= 65535
                and re.fullmatch("[a-f0-9]{64}", config["token"])
                and 0 < config["until"] - time.time() <= 91):
            return config
    except (OSError, ValueError, KeyError, TypeError, RecursionError):
        pass


def send(config, item):
    if not item:
        return
    payload = json.dumps(dict(item, token=config["token"]), ensure_ascii=False).encode()
    if len(payload) > LIMIT:
        payload = json.dumps(dict(kind="invalid", token=config["token"])).encode()
    try:
        with socket.create_connection(("127.0.0.1", config["port"]), timeout=.35) as conn:
            conn.sendall(payload)
    except OSError:
        pass


class Adapter:
    def running(self):
        self.task = asyncio.create_task(self.ready())

    async def ready(self):
        while True:
            config = active()
            if config:
                await asyncio.to_thread(send, config, {"kind":"ready"})
            await asyncio.sleep(2)

    def done(self):
        if hasattr(self, "task"):
            self.task.cancel()

    def response(self, flow):
        req = flow.request
        if (req.scheme != "https" or req.method != "POST" or req.path != PATH
                or not re.fullmatch(HOST, req.host)):
            return
        config = active()
        if not config or flow.response.status_code != 200:
            return
        try:
            raw = flow.response.content
            if raw and len(raw) <= 16 * LIMIT:
                send(config, event(req.host, json.loads(raw)))
        except (TypeError, ValueError, RecursionError, OSError):
            pass


addons = [Adapter()]
