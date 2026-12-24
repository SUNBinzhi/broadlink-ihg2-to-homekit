"""Short-lived, loopback-only diagnostic event receiver."""
from pathlib import Path
import json
import os
import queue
import re
import secrets
import socket
import threading
import time

if __package__:
    from . import ihg_events as events
else:
    import ihg_events as events


class Listener:
    def __init__(self, path=None):
        self.path = Path(path) if path else events.descriptor()
        self.path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.messages = queue.Queue(16)
        self.until = time.monotonic() + 90
        self.token = secrets.token_hex(32)
        self.server = socket.socket()
        self.closed = False
        try:
            self.server.bind(("127.0.0.1", 0))
            self.server.settimeout(.3)
            self.server.listen(4)
            self.config = dict(port=self.server.getsockname()[1], token=self.token, until=time.time()+90)
            if self.path.exists():
                try:
                    with self.path.open("rb") as f:
                        previous = json.loads(f.read(512))
                    if 0 < previous["until"]-time.time() <= 91:
                        raise FileExistsError
                except (ValueError, TypeError, KeyError, RecursionError):
                    pass
                self.path.unlink()
            with open(self.path, "x", opener=lambda p, flags: os.open(p, flags, 0o600)) as f:
                json.dump(self.config, f)
            threading.Thread(target=self.receive, daemon=True).start()
        except Exception:
            self.server.close()
            raise

    def receive(self):
        while not self.closed and time.monotonic() < self.until:
            try:
                conn, _ = self.server.accept()
                with conn:
                    conn.settimeout(.5)
                    with conn.makefile("rb") as stream:
                        raw = stream.read(events.LIMIT+1)
                if self.closed or len(raw) > events.LIMIT:
                    continue
                msg = json.loads(raw)
                if not isinstance(msg, dict) or not secrets.compare_digest(msg.get("token", ""), self.token):
                    continue
                kind = msg["kind"]
                if kind == "ready" or kind == "invalid":
                    self.messages.put_nowait((kind, None, [], None))
                elif kind in ("inventory", "activity") and re.fullmatch(events.HOST, msg["host"]):
                    rows = events.select_rows(msg["rows"]) if kind == "inventory" else []
                    session = msg.get("session") if kind == "activity" else None
                    if not isinstance(session, dict):
                        session = None
                    self.messages.put_nowait((kind, msg["host"], rows, session))
                elif kind == "capture" and re.fullmatch(events.HOST, msg["host"]):
                    rows, session = msg.get("rows"), msg.get("session")
                    if (isinstance(rows, list) and 0 < len(rows) <= 4000
                            and isinstance(session, dict)):
                        self.messages.put_nowait((kind, msg["host"], rows, session))
            except (OSError, TypeError, KeyError, ValueError, RecursionError, queue.Full):
                continue
        self.close()

    def close(self):
        self.closed = True
        self.server.close()
        try:
            with self.path.open("rb") as f:
                record = json.loads(f.read(512))
            if record.get("token") == self.token:
                self.path.unlink(missing_ok=True)
        except (OSError, ValueError, AttributeError):
            pass
