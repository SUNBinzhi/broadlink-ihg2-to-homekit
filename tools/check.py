"""IHG2 read-only preflight. Python 3.10+, no third-party runtime packages."""
from __future__ import annotations

import argparse
import json
import random
import re
import ssl
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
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
    for i, row in enumerate(rows, 1):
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
    return rows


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
    conn = HTTPSConnection(host, timeout=12, context=tls_context())
    try:
        conn.request("POST", PATH, json.dumps(body).encode(), {**headers, "Content-Type": "application/json"})
        response = conn.getresponse()
        if response.status in (401, 403):
            raise Issue("授权被拒，请核对账号权限及会话有效期。")
        if response.status != 200:
            raise Issue(f"云端返回 HTTP {response.status}，未跟随重定向。")
        data = json.loads(response.read(1_048_576))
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


def counts(rows):
    kinds = Counter(next((x for x in d["applianceTypes"] if x in TYPES), "OTHER") for d in rows)
    return {"rooms": len({d["roomName"] for d in rows}), "entries": len(rows), "types": dict(kinds)}


def gui(self_test=False):
    import tkinter as tk
    from tkinter import filedialog, messagebox, ttk

    root = tk.Tk()
    root.title("IHG2   /   全屋智控连接检查")
    root.geometry("790x550")
    root.minsize(650, 480)
    frame = ttk.Frame(root, padding=22)
    frame.pack(fill="both", expand=True)
    ttk.Label(frame, text="博联 IHG2   ·   连接检查", font=("", 19, "bold")).pack(anchor="w")
    ttk.Label(frame, text="离线查看设备清单。选中一行可查询云端状态，不会开关设备。").pack(anchor="w", pady=7)
    bar = ttk.Frame(frame)
    bar.pack(fill="x", pady=6)
    summary = tk.StringVar()
    ttk.Label(frame, textvariable=summary).pack(anchor="w", pady=5)
    table = ttk.Treeview(frame, columns=("room", "name", "type"), show="headings", selectmode="browse")
    for key, label in zip(table["columns"], ["房间", "名称（仅本机显示）", "类型"]):
        table.heading(key, text=label)
        table.column(key, width=180, minwidth=80)
    status = tk.StringVar()
    bottom = ttk.Frame(frame)
    bottom.pack(side="bottom", fill="x", pady=(12, 0))
    ttk.Label(bottom, textvariable=status, wraplength=580).pack(side="left", fill="x", expand=True)
    scroll = ttk.Scrollbar(frame, command=table.yview)
    scroll.pack(side="right", fill="y")
    table.configure(yscrollcommand=scroll.set)
    table.pack(fill="both", expand=True)
    pool = ThreadPoolExecutor(1)
    rows, credentials = [], {}
    demo = True

    def refresh():
        run["state"] = "normal" if rows and credentials and not demo else "disabled"
        summary.set(("示例   " if demo else "本地   ") + f"{counts(rows)['rooms']} 个房间  ·  {len(rows)} 条记录"
                    + ("   /   会话格式通过" if credentials else "   /   未载入会话"))

    def choose(kind):
        nonlocal demo
        path = DEMO if kind == "demo" else filedialog.askopenfilename(title="选择 " + kind + ".json")
        if not path:
            return
        credentials.clear()
        status.set("未联网")
        try:
            if kind == "session":
                data = load(path)
                session(data)
                credentials.update(data)
            else:
                demo = kind == "demo"
                rows.clear()
                table.delete(*table.get_children())
                rows.extend(inventory(load(path)))
                for i, d in enumerate(rows):
                    table.insert("", "end", iid=str(i), values=(d["roomName"], d["friendlyName"],
                                                               ", ".join(d["applianceTypes"])))
        except Issue as exc:
            status.set(str(exc))
        refresh()

    def start():
        if not table.selection():
            status.set("请先在表格中选中一台设备。")
            return
        row = rows[int(table.selection()[0])]
        if not messagebox.askokcancel("只读查询", "向博联云发送会话及所选设备资料，读取一次状态？"):
            return
        status.set("正在查询…")
        for button in bar.winfo_children():
            button["state"] = "disabled"
        table["selectmode"] = "none"
        task = pool.submit(query, credentials, row)

        def finish():
            if not task.done():
                root.after(120, finish)
                return
            try:
                status.set(task.result())
            except Issue as exc:
                status.set(str(exc))
            except Exception:
                status.set("无法完成查询。")
            for button in bar.winfo_children():
                button["state"] = "normal"
            table["selectmode"] = "browse"
            refresh()
        finish()

    def copy():
        root.clipboard_clear()
        root.clipboard_append(json.dumps(dict(source="demo" if demo else "local", **counts(rows),
                                              result=status.get()), ensure_ascii=False))
        messagebox.showinfo("已复制", "报告包含统计和最近结果，不含名称、地址或密钥。")

    for name, kind in [("示例", "demo"), ("1  选择 devices.json", "devices"), ("2  选择 session.json", "session")]:
        ttk.Button(bar, text=name, command=lambda k=kind: choose(k)).pack(side="left", padx=2)
    run = ttk.Button(bar, text="3  读取状态", command=start)
    run.pack(side="left", padx=2)
    ttk.Button(bottom, text="复制匿名报告", command=copy).pack(side="right")
    choose("demo")
    if self_test:
        root.update()
        ok = (len(table.get_children()) == 2 and run.instate(["disabled"])
              and root.winfo_ismapped() and tls_context().cert_store_stats()["x509_ca"] > 0)
        root.destroy()
        raise SystemExit(0 if ok else 1)
    root.mainloop()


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
