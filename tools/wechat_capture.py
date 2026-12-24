"""One-click capture of the WeChat mini-program inventory.

The desktop checker starts mitmproxy with ``ihg_events.py`` loaded, points the
system HTTP(S) proxy at the local listener for the duration of the capture and
restores the previous settings afterwards.  Only loopback traffic is used to
hand the captured inventory and session to the checker.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

ADDON_NAME = "ihg_events.py"
RECOVERY_NAME = "proxy-recovery.json"


class Issue(Exception):
    """A short, user-facing message.  Never contains credentials."""


def cache_dir() -> Path:
    if sys.platform == "win32":
        base = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
    elif sys.platform == "darwin":
        base = str(Path.home() / "Library" / "Caches")
    else:
        base = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(base) / "IHG2-Checker"


def find_mitmdump() -> str | None:
    """Locate a mitmdump the user already has (we never install it)."""
    env = os.environ.get("IHG2_MITMDUMP")
    if env and Path(env).expanduser().is_file():
        return str(Path(env).expanduser())
    found = shutil.which("mitmdump")
    if found:
        return found
    name = "mitmdump.exe" if sys.platform == "win32" else "mitmdump"
    home = Path.home()
    candidates = [
        home / ".local" / "bin" / name,
        Path("/opt/homebrew/bin") / name,
        Path("/usr/local/bin") / name,
        home / "miniconda3" / "bin" / name,
        home / "anaconda3" / "bin" / name,
        home / "opt" / "anaconda3" / "bin" / name,
        home / "Library" / "Python" / "3.12" / "bin" / name,
    ]
    if sys.platform == "win32":
        for base in (os.environ.get("LOCALAPPDATA"), os.environ.get("APPDATA")):
            if base:
                candidates.append(Path(base) / "Programs" / "mitmproxy" / name)
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    exe_dir = Path(sys.executable).resolve().parent
    for candidate in (exe_dir / name, exe_dir / "Scripts" / name):
        if candidate.is_file():
            return str(candidate)
    return None


def addon_path() -> Path | None:
    """The adapter file next to the source checkout or the unzipped bundle."""
    here = Path(__file__).resolve()
    candidates = [here.with_name(ADDON_NAME)]
    if getattr(sys, "frozen", False):
        exe = Path(sys.executable).resolve()
        candidates.append(exe.with_name(ADDON_NAME))
        candidates.append(exe.parent / "tools" / ADDON_NAME)
        candidates.append(exe.parent / ADDON_NAME)
        for parent in list(exe.parents)[:5]:
            candidates.append(parent / ADDON_NAME)
            candidates.append(parent / "tools" / ADDON_NAME)
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    return materialize_addon()


def materialize_addon() -> Path | None:
    """Write the bundled adapter into the cache folder as a fallback.

    macOS runs a quarantined (browser-downloaded) app from a temporary
    AppTranslocation path, so the ihg_events.py next to IHG2.app is not
    visible from sys.executable.  Writing a copy to a stable cache path
    lets the one-click capture keep working.
    """
    try:
        try:
            from . import ihg_events_source as _source
        except ImportError:
            import ihg_events_source as _source
        folder = cache_dir()
        folder.mkdir(mode=0o700, parents=True, exist_ok=True)
        target = folder / ADDON_NAME
        target.write_text(_source.SOURCE, encoding="utf-8")
        return target
    except Exception:
        return None


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


# --------------------------------------------------------------------------
# system proxy snapshot / apply / restore
# --------------------------------------------------------------------------

def _run(args, timeout=20):
    return subprocess.run(args, capture_output=True, text=True, timeout=timeout)


def _mac_services() -> list[str]:
    result = _run(["networksetup", "-listallnetworkservices"], 30)
    lines = (result.stdout or "").splitlines()
    return [line.strip() for line in lines[1:] if line.strip() and not line.startswith("*")]


def _mac_targets() -> list[str]:
    """The network service behind the default route, else every enabled one."""
    try:
        route = _run(["route", "-n", "get", "default"], 10).stdout or ""
        device = ""
        for line in route.splitlines():
            if line.strip().startswith("interface:"):
                device = line.split(":", 1)[1].strip()
        order = _run(["networksetup", "-listnetworkserviceorder"], 20).stdout or ""
        lines = order.splitlines()
        for i, line in enumerate(lines):
            match = re.match(r"\(\d+\) (.+)$", line.strip())
            if match and i + 1 < len(lines):
                found = re.search(r"Device: ([^)]+)", lines[i + 1])
                if found and device and found.group(1).strip() == device:
                    name = match.group(1).strip()
                    if not name.startswith("*"):
                        return [name]
    except OSError:
        pass
    return _mac_services()


def _parse_mac_proxy(text: str) -> dict:
    fields = {}
    for line in (text or "").splitlines():
        if ": " in line:
            key, value = line.split(": ", 1)
            fields[key.strip()] = value.strip()
    try:
        port = int(fields.get("Port", "0") or 0)
    except ValueError:
        port = 0
    return {"enabled": fields.get("Enabled", "No").lower() == "yes",
            "server": fields.get("Server", ""), "port": port}


def _mac_snapshot() -> dict:
    snapshot = {}
    for service in _mac_targets():
        snapshot[service] = {
            "web": _parse_mac_proxy(_run(["networksetup", "-getwebproxy", service]).stdout),
            "secure": _parse_mac_proxy(_run(["networksetup", "-getsecurewebproxy", service]).stdout),
        }
    return snapshot


def _mac_apply(port: int) -> None:
    for service in _mac_targets():
        for flag in ("-setwebproxy", "-setsecurewebproxy"):
            _run(["networksetup", flag, service, "127.0.0.1", str(port)])


def _mac_restore(snapshot: dict) -> None:
    for service, item in snapshot.items():
        for key, setter, state in (
            ("web", "-setwebproxy", "-setwebproxystate"),
            ("secure", "-setsecurewebproxy", "-setsecurewebproxystate"),
        ):
            saved = item.get(key) or {}
            if saved.get("enabled") and saved.get("server"):
                _run(["networksetup", setter, service, saved["server"], str(saved.get("port") or 0)])
            else:
                _run(["networksetup", state, service, "off"])


_WIN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Internet Settings"


def _win_snapshot() -> dict:
    import winreg
    out = {}
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _WIN_KEY) as key:
        for name in ("ProxyEnable", "ProxyServer"):
            try:
                out[name] = winreg.QueryValueEx(key, name)[0]
            except FileNotFoundError:
                out[name] = None
    return out


def _win_notify() -> None:
    try:
        import ctypes
        wininet = ctypes.windll.wininet
        wininet.InternetSetOptionW(0, 39, 0, 0)  # INTERNET_OPTION_SETTINGS_CHANGED
        wininet.InternetSetOptionW(0, 37, 0, 0)  # INTERNET_OPTION_REFRESH
    except Exception:
        pass


def _win_set(values: dict) -> None:
    import winreg
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, _WIN_KEY, 0, winreg.KEY_SET_VALUE) as key:
        for name, value in values.items():
            if value is None:
                try:
                    winreg.DeleteValue(key, name)
                except FileNotFoundError:
                    pass
            else:
                kind = winreg.REG_DWORD if name == "ProxyEnable" else winreg.REG_SZ
                winreg.SetValueEx(key, name, 0, kind, value)
    _win_notify()


def _win_apply(port: int) -> None:
    _win_set({"ProxyEnable": 1, "ProxyServer": f"127.0.0.1:{port}"})


def _win_restore(snapshot: dict) -> None:
    _win_set({"ProxyEnable": snapshot.get("ProxyEnable"),
              "ProxyServer": snapshot.get("ProxyServer")})


def proxy_snapshot() -> dict:
    if sys.platform == "darwin":
        return _mac_snapshot()
    if sys.platform == "win32":
        return _win_snapshot()
    raise Issue("自动设置系统代理仅支持 macOS 和 Windows。")


def proxy_apply(port: int) -> None:
    if sys.platform == "darwin":
        _mac_apply(port)
    elif sys.platform == "win32":
        _win_apply(port)
    else:
        raise Issue("自动设置系统代理仅支持 macOS 和 Windows。")


def proxy_restore(snapshot: dict) -> None:
    if not snapshot:
        return
    if sys.platform == "darwin":
        _mac_restore(snapshot)
    elif sys.platform == "win32":
        _win_restore(snapshot)


# --------------------------------------------------------------------------
# mitmproxy CA
# --------------------------------------------------------------------------

def ca_file() -> Path:
    return Path.home() / ".mitmproxy" / "mitmproxy-ca-cert.pem"


def _trust_flag() -> Path:
    return cache_dir() / "ca-trusted.json"


def ca_trusted() -> bool:
    """Best effort: is the mitmproxy CA already trusted on this machine?"""
    if not ca_file().is_file():
        return False
    try:
        if sys.platform == "darwin":
            result = _run(["security", "verify-cert", "-c", str(ca_file()), "-p", "ssl"], 30)
            if result.returncode == 0:
                return True
        elif sys.platform == "win32":
            result = subprocess.run(["certutil", "-user", "-verifystore", "Root", "mitmproxy"],
                                    capture_output=True, timeout=30)
            if result.returncode == 0:
                return True
    except (OSError, subprocess.SubprocessError):
        return False
    return _trust_flag().is_file()


def install_ca() -> None:
    """Ask the operating system to trust the mitmproxy root certificate."""
    if not ca_file().is_file():
        raise Issue("尚未生成 mitmproxy 证书，请先重试。")
    try:
        if sys.platform == "darwin":
            # User-domain trust needs no admin rights.  Adding to the System
            # keychain from a downloaded app is denied by macOS (CSSMERR_DL_OS_ACCESS_DENIED).
            login = Path.home() / "Library" / "Keychains" / "login.keychain-db"
            result = subprocess.run(["security", "add-trusted-cert", "-r", "trustRoot",
                                     "-k", str(login), str(ca_file())])
        elif sys.platform == "win32":
            cert = Path.home() / ".mitmproxy" / "mitmproxy-ca-cert.cer"
            result = subprocess.run(["certutil", "-user", "-addstore", "Root",
                                     str(cert if cert.is_file() else ca_file())])
        else:
            raise Issue("自动信任证书仅支持 macOS 和 Windows。")
    except OSError:
        raise Issue("无法调用系统命令来信任证书。") from None
    if result.returncode != 0:
        raise Issue("证书未被信任（系统授权被取消？）。")
    try:
        _trust_flag().parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        _trust_flag().write_text("trusted", "utf-8")
    except OSError:
        pass


def remove_ca() -> None:
    """Remove the trust entry again (used to restore the machine's state)."""
    try:
        if sys.platform == "darwin":
            subprocess.run(["security", "remove-trusted-cert", str(ca_file())])
        elif sys.platform == "win32":
            subprocess.run(["certutil", "-user", "-delstore", "Root", "mitmproxy"])
        _trust_flag().unlink(missing_ok=True)
    except OSError:
        pass


# --------------------------------------------------------------------------
# capture session
# --------------------------------------------------------------------------

def _recovery_path() -> Path:
    return cache_dir() / RECOVERY_NAME


def _write_recovery(snapshot, pid) -> None:
    folder = cache_dir()
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = json.dumps({"platform": sys.platform, "snapshot": snapshot, "pid": pid,
                          "at": time.time()}, ensure_ascii=False)
    path = _recovery_path()
    with open(path, "w", encoding="utf-8") as f:
        f.write(payload)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def _clear_recovery() -> None:
    try:
        _recovery_path().unlink()
    except OSError:
        pass


def recover() -> bool:
    """Undo a proxy change left behind when a previous capture was interrupted."""
    path = _recovery_path()
    if not path.is_file():
        return False
    try:
        data = json.loads(path.read_text("utf-8"))
        if data.get("platform") == sys.platform:
            proxy_restore(data.get("snapshot") or {})
        pid = data.get("pid")
        if isinstance(pid, int) and pid > 0 and sys.platform != "win32":
            try:
                os.kill(pid, 15)
            except OSError:
                pass
    except Exception:
        pass
    finally:
        _clear_recovery()
    return True


class Capture:
    """Owns the mitmproxy process and the temporary system proxy for one run."""

    def __init__(self, binary: str, addon: Path) -> None:
        self.binary = binary
        self.addon = Path(addon)
        self.port = 0
        self.process = None
        self.snapshot = None
        self.applied = False

    def start_process(self) -> None:
        self.port = free_port()
        flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) if sys.platform == "win32" else 0
        try:
            self.process = subprocess.Popen(
                [self.binary, "--quiet", "--listen-host", "127.0.0.1",
                 "--listen-port", str(self.port), "-s", str(self.addon)],
                stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL, creationflags=flags)
        except OSError:
            raise Issue("无法启动 mitmproxy，请确认已经正确安装。") from None
        deadline = time.time() + 15
        while time.time() < deadline:
            if self.process.poll() is not None:
                raise Issue("mitmproxy 启动后立即退出，请检查安装是否完整。")
            try:
                with socket.create_connection(("127.0.0.1", self.port), timeout=0.5):
                    return
            except OSError:
                time.sleep(0.2)
        self.stop()
        raise Issue("mitmproxy 没有在预期时间内就绪。")

    def apply_proxy(self) -> None:
        self.snapshot = proxy_snapshot()
        _write_recovery(self.snapshot, self.process.pid if self.process else None)
        try:
            proxy_apply(self.port)
        except Exception:
            self.applied = False
            _clear_recovery()
            raise Issue("无法修改系统代理设置。")
        self.applied = True

    def stop(self) -> None:
        if self.applied:
            try:
                proxy_restore(self.snapshot)
            except Exception:
                pass
            self.applied = False
        _clear_recovery()
        if self.process and self.process.poll() is None:
            try:
                self.process.terminate()
                self.process.wait(timeout=3)
            except Exception:
                try:
                    self.process.kill()
                except Exception:
                    pass
        self.process = None
