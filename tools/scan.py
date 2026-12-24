"""One-window device preview. No screenshot, title or label is stored on disk."""
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import unicodedata

RULES = [
    ("AIR_CONDITION", r"空调|风管机|中央空调"),
    ("AIR_FRESHER", r"新风(?:机|系统)?"),
    ("DEHUMIDIFIER", "除湿机"),
    ("ENVIRONMENT_SENSOR", "温湿度计|温湿度传感器|环境传感器|环境监测仪"),
    ("CURTAIN", "窗帘|纱帘|布帘|卷帘|遮光帘|百叶帘|窗纱"),
    ("LIGHT", "灯带|灯组|筒灯|射灯|吊灯|主灯|灯光|壁灯|台灯|灯"),
    ("OTHER", "浴霸|排气扇|换气扇|插座|地暖|开关|热水器|晾衣机|传感器"),
]
ROOM = re.compile(r"^(?:[一二三四五0-9]楼)?(?:客厅|餐厅|主卧室?|次卧室?|小卧室|卧室|儿童房|客房|书房|厨房|玄关|门厅|阳台|生活阳台|走廊|过道|卫生间|主卫|客卫|次卫|衣帽间|储藏室|茶室|影音室|地下室|车库)[一二三四0-9]?")
SUFFIX = r"(?:[一二三四五六七八九0-9A-Za-z]{1,3}|[（(][左右一二三四0-9]+[)）])?$"


def candidates(lines):
    seen = set()
    rows = []
    for line in lines[:500]:
        if not isinstance(line, str) or len(line) > 100:
            continue
        name = unicodedata.normalize("NFKC", "".join(line.split()))
        name = re.sub(r"(在线|离线|已开启|已关闭|开启|关闭|未连接|开|关)$", "", name) if not name.endswith("开关") else name
        if not re.fullmatch(r"[\u3400-\u9fffA-Za-z0-9()·_-]{2,24}", name) or name in seen:
            continue
        if name in ("开关", "灯光", "灯组", "全部设备", "设备开关") or re.match("添加|管理|关闭|打开|设置|搜索|没有|请|全部|控制", name):
            continue
        for kind, pattern in RULES:
            if re.search("(?:" + pattern + ")" + SUFFIX, name):
                match = ROOM.match(name)
                rows.append(dict(friendlyName=name, roomName=match[0] if match else "待核对",
                                 applianceTypes=[kind]))
                seen.add(name)
                break
    return rows


def helper(test=False):
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parents[1]))
    path = base / ("ihg-window.exe" if sys.platform == "win32" else "ihg-window")
    if not path.is_file():
        raise ValueError("缺少窗口识别组件，请使用完整免安装版。")
    try:
        env = os.environ.copy()
        env.pop("_MEIPASS2", None)
        result = subprocess.run([str(path)] + (["--self-test"] if test else []),
                                capture_output=True, timeout=15, env=env,
                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except (OSError, subprocess.TimeoutExpired):
        raise ValueError("识别组件未能启动或超时。") from None
    if result.returncode:
        raise ValueError({2: "窗口识别需要 macOS 14 或更新版本。",
                          3: "未获屏幕录制权限，无法识别。授权后请重新打开工具。",
                          4: "请打开电脑版微信「全屋智控」独立窗口并保持可见。",
                          5: "请只保留一个「全屋智控」窗口再试。",
                          7: "请在 Windows 语言设置中安装简体中文 OCR 组件。"
                          }.get(result.returncode, "无法识别窗口，请确认窗口可见且未被保护。"))
    if test:
        return result.stdout.strip() == b"OK"
    try:
        lines = json.loads(result.stdout)
        if isinstance(lines, list):
            return candidates(lines)
    except (ValueError, RecursionError):
        pass
    raise ValueError("窗口识别结果无效。")
