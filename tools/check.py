"""IHG2 read-only preflight. Python 3.10+, no third-party runtime packages."""
from __future__ import annotations

import argparse
import json
import random
import re
import ssl
import sys
import time
from collections import Counter
from http.client import HTTPSConnection
from pathlib import Path

PATH = "/appfront/v1/houseproxy/v1/dueros"
HEADERS = "loginsession userid familyid licenseid activationcode companyid".split()
TYPES = set("LIGHT AIR_CONDITION CURTAIN CURT_SIMP AIR_FRESHER ENVIRONMENT_SENSOR DEHUMIDIFIER".split())
ROOT = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
DEMO = ROOT / "examples/devices.json.example"


class Issue(Exception):
    """Only constant, shareable messages belong here."""


def load(path):
    try:
        with Path(path).open("rb") as file:
            raw = file.read(16_777_217)
        if len(raw) > 16_777_216:
            raise Issue("文件超过 16 MiB，请选择导出的 JSON。")
        return json.loads(raw.decode("utf-8"))
    except (OSError, ValueError, RecursionError):
        raise Issue("无法读取文件。请确认路径和 UTF-8 JSON 格式（无 BOM）。") from None


def text(value):
    return isinstance(value, str) and value.strip() and value.isprintable()


def inventory(rows):
    if not isinstance(rows, list) or not rows:
        raise Issue("清单应为非空数组，请只导出 discoveredAppliances。")
    seen = set()
    clean = []
    for i, row in enumerate(rows, 1):
        if isinstance(row, dict) and (
                not text(row.get("friendlyName"))
                or (isinstance(row.get("applianceTypes"), list)
                    and not any(text(k) for k in row["applianceTypes"]))):
            # The cloud also returns unnamed scene-panel keys (applianceTypes ['']);
            # they carry no usable name or type and cannot be controlled.
            continue
        if not isinstance(row, dict) or not all(text(row.get(k)) for k in
                                               ("applianceId", "roomName", "friendlyName")):
            raise Issue(f"第 {i} 项缺少有效的设备 ID、房间或名称。")
        if row["applianceId"] in seen:
            raise Issue(f"第 {i} 项 ID 重复，请核对导出范围。")
        seen.add(row["applianceId"])
        details = row.get("additionalApplianceDetails")
        kinds = row.get("applianceTypes")
        if not isinstance(details, dict) or not details:
            raise Issue(f"第 {i} 项缺少 additionalApplianceDetails。")
        if not isinstance(kinds, list) or not kinds or not all(map(text, kinds)):
            raise Issue(f"第 {i} 项 applianceTypes 应为非空字符串数组。")
        clean.append(row)
    if not clean:
        raise Issue("清单中没有可用的设备记录。")
    return clean


def session(data):
    if not isinstance(data, dict) or not isinstance(data.get("headers"), dict):
        raise Issue("会话缺少 headers 对象。")
    url = data.get("url")
    match = isinstance(url, str) and re.fullmatch(
        r"https://(app-service-chn-[a-z0-9-]+\.ibroadlink\.com)" + PATH, url)
    if not match or "xxxxxxxx" in url:
        raise Issue("仅接受文档中的博联中国区 HTTPS 地址，不接受示例地址或其他域。")
    headers = {k.lower(): v for k, v in data["headers"].items() if isinstance(k, str)}
    for key in HEADERS + ["cookie"]:
        value = data.get(key) if key == "cookie" else headers.get(key)
        if not text(value) or not value.isascii() or "<" in value or ">" in value:
            raise Issue("会话字段缺失、含占位符或格式错误：" + key)
    return match[1], {k: headers[k] for k in HEADERS}, data["cookie"]


def tls_context():
    context = ssl.create_default_context()
    if getattr(sys, "frozen", False):
        import certifi
        context.load_verify_locations(certifi.where())
    return context


def query(raw, row):
    host, headers, cookie = session(raw)
    inventory([row])
    if "<REDACTED>" in json.dumps(row):
        raise Issue("示例或脱敏设备不能联网测试。")
    device = {key: row[key] for key in ("additionalApplianceDetails", "applianceId")}
    body = {"header": {"name": "ReportStateRequest", "namespace": "DuerOS.ConnectedHome.Query",
                       "messageId": f"wxmini_{random.randrange(10**9, 10**10)}", "payloadVersion": "1"},
            "payload": {"cookie": cookie, "appliance": device, "applianceId": device["applianceId"]}}
    return request(host, headers, body)


def discover(raw):
    host, headers, cookie = session(raw)
    body = {"header": {"name": "DiscoverAppliancesRequest",
                       "namespace": "DuerOS.ConnectedHome.Discovery",
                       "messageId": f"wxmini_{random.randrange(10**9, 10**10)}", "payloadVersion": "1"},
            "payload": {"cookie": cookie}}
    return request(host, headers, body, discovery=True)


def request(host, headers, body, discovery=False):
    conn = HTTPSConnection(host, timeout=12, context=tls_context())
    try:
        conn.request("POST", PATH, json.dumps(body).encode(), {**headers, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status in (401, 403):
            raise Issue("授权被拒，请核对账号权限及会话有效期。")
        if response.status != 200:
            raise Issue(f"云端返回 HTTP {response.status}，未跟随重定向。")
        limit = 16_777_216 if discovery else 1_048_576
        content = response.read(limit + 1)
        if len(content) > limit:
            raise Issue("云端响应过大，未载入。")
        data = json.loads(content)
        if discovery:
            if data["header"]["name"] not in ("DiscoverAppliancesResponse", "DiscoverAppliancesConfirmation"):
                raise Issue("云端未确认设备发现，请核对授权与协议。")
            rows = data["payload"]["discoveredAppliances"]
            if not rows:
                raise Issue("云端未返回设备，原清单保持不变。")
            return inventory(rows)
        if data["header"]["name"] != "ReportStateConfirmation":
            raise Issue("未得到状态确认，请核对协议和会话。")
        attrs = data["payload"]["attributes"]
        if not isinstance(attrs, list) or not any(isinstance(x, dict) and text(x.get("name"))
                                                 and x.get("value") is not None for x in attrs):
            raise Issue("云端没有返回可用属性，请换一台实体设备。")
        return "状态查询成功。尚未验证实体动作或 Apple 家庭。"
    except Issue:
        raise
    except ssl.SSLError:
        raise Issue("TLS 校验失败，请检查系统时间和证书环境。") from None
    except OSError:
        raise Issue("网络连接失败或超时，请检查 DNS 和网络。") from None
    except Exception:
        raise Issue("响应格式不符，无法确认状态。") from None
    finally:
        conn.close()


def _post(host, headers, body):
    """POST one DuerOS body and return the decoded JSON (errors -> Issue)."""
    conn = HTTPSConnection(host, timeout=12, context=tls_context())
    try:
        conn.request("POST", PATH, json.dumps(body).encode(), {**headers, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status in (401, 403):
            raise Issue("授权被拒，请核对账号权限及会话有效期。")
        if response.status != 200:
            raise Issue(f"云端返回 HTTP {response.status}，未跟随重定向。")
        content = response.read(1_048_577)
        if len(content) > 1_048_576:
            raise Issue("云端响应过大，未载入。")
        return json.loads(content)
    except Issue:
        raise
    except ssl.SSLError:
        raise Issue("TLS 校验失败，请检查系统时间和证书环境。") from None
    except OSError:
        raise Issue("网络连接失败或超时，请检查 DNS 和网络。") from None
    except Exception:
        raise Issue("响应格式不符，无法确认状态。") from None
    finally:
        conn.close()


def state_attributes(raw, row):
    """Read one device state and return its attributes as a name -> value dict."""
    host, headers, cookie = session(raw)
    inventory([row])
    if "<REDACTED>" in json.dumps(row):
        raise Issue("示例或脱敏设备不能联网测试。")
    device = {key: row[key] for key in ("additionalApplianceDetails", "applianceId")}
    body = {"header": {"name": "ReportStateRequest", "namespace": "DuerOS.ConnectedHome.Query",
                       "messageId": f"wxmini_{random.randrange(10**9, 10**10)}", "payloadVersion": "1"},
            "payload": {"cookie": cookie, "appliance": device, "applianceId": device["applianceId"]}}
    data = _post(host, headers, body)
    if data.get("header", {}).get("name") != "ReportStateConfirmation":
        raise Issue("未得到状态确认，请核对协议和会话。")
    attrs = data.get("payload", {}).get("attributes")
    if not isinstance(attrs, list) or not attrs:
        raise Issue("云端没有返回可用属性，请换一台实体设备。")
    return {str(item.get("name")): item.get("value") for item in attrs if isinstance(item, dict)}


def switch_test(raw, row):
    """Read the on/off state, send the opposite command and confirm by re-reading."""
    if not {"turnOn", "turnOff"} <= set(row.get("actions") or []):
        raise Issue("这台设备没有标准的开关动作，不能做开关测试。")
    attrs = state_attributes(raw, row)
    state = str(attrs.get("turnOnState", "")).upper()
    if state not in ("ON", "OFF"):
        raise Issue("读不到开关状态，无法做开关测试。")
    host, headers, cookie = session(raw)
    device = {key: row[key] for key in ("additionalApplianceDetails", "applianceId")}
    name = "TurnOffRequest" if state == "ON" else "TurnOnRequest"
    body = {"header": {"name": name, "namespace": "DuerOS.ConnectedHome.Control",
                       "messageId": f"wxmini_{random.randrange(10**9, 10**10)}", "payloadVersion": "1"},
            "payload": {"cookie": cookie, "appliance": device, "applianceId": device["applianceId"]}}
    data = _post(host, headers, body)
    reply = str(data.get("header", {}).get("name", ""))
    if not reply.endswith("Confirmation"):
        raise Issue("云端没有确认这条开关指令。")
    target = "OFF" if state == "ON" else "ON"
    now = state
    for _ in range(4):
        time.sleep(1.2)
        now = str(state_attributes(raw, row).get("turnOnState", "")).upper()
        if now == target:
            return f"开关测试成功：{state} → {now}。请以现场设备为准。"
    raise Issue(f"指令已发送，但回读仍是 {now or '未知'}。请确认设备实际状态。")


def counts(rows):
    kinds = Counter(next((x for x in d["applianceTypes"] if x in TYPES), "OTHER") for d in rows)
    return {"rooms": len({d["roomName"] for d in rows}), "entries": len(rows), "types": dict(kinds)}


def gui(self_test=False):
    from desk import Desk
    Desk(sys.modules[__name__]).run(self_test)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--offline", type=Path, metavar="DEVICES")
    parser.add_argument("--demo", action="store_true")
    parser.add_argument("--self-test", action="store_true")
    args, unknown = parser.parse_known_args()
    if any(not arg.startswith("-psn_") for arg in unknown):
        parser.error("unknown argument")
    if args.offline or args.demo:
        try:
            print(json.dumps(counts(inventory(load(args.offline or DEMO)))))
        except Issue as exc:
            sys.exit(str(exc))
    else:
        gui(args.self_test)
