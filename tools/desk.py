"""Desktop presentation. All artwork is drawn locally without remote assets."""
import sys
from pathlib import Path
import time
import scan
import tkinter as tk
from tkinter import filedialog, font, messagebox
from concurrent.futures import ThreadPoolExecutor

INK, MUTED, BLUE = "#192641", "#64748B", "#4055CD"
PAPER, HAIR, NIGHT = "#FFFFFF", "#E9ECF3", "#182448"
FACE = "PingFang SC" if sys.platform == "darwin" else "Microsoft YaHei UI"
KIND = {
    "LIGHT": ("灯光", "#FFF1D6", "#BA7412"),
    "AIR_CONDITION": ("空调", "#E4F2FF", "#3477B7"),
    "CURTAIN": ("窗帘", "#F0EBFF", "#795FC5"),
    "AIR_FRESHER": ("新风", "#DFF6EE", "#19836E"),
    "ENVIRONMENT_SENSOR": ("环境传感器", "#FCE8E3", "#C75D44"),
    "DEHUMIDIFIER": ("除湿机", "#E4F2FF", "#3477B7"),
    "OTHER": ("其他", "#EDF0F6", "#67738B"),
}
KIND["CURT_SIMP"] = KIND["CURTAIN"]


def scene(c):
    # A cross-section of a lit home at dusk.
    def poly(color, *p):
        c.create_polygon(*p, fill=color, outline="")

    def rect(color, *p):
        c.create_rectangle(*p, fill=color, outline="")

    def line(color, *p, width=1):
        c.create_line(*p, fill=color, width=width, capstyle="round")

    def circle(color, x, y, r):
        c.create_oval(x-r, y-r, x+r, y+r, fill=color, outline="")

    for y in range(260):
        u = y / 260
        rgb = [int(a + (b-a)*u**1.5) for a, b in zip((31, 45, 94), (133, 143, 224))]
        rect("#%02x%02x%02x" % tuple(rgb), 0, y, 300, y+1)
    circle("#FFF2C8", 235, 64, 15)
    for x, y in [(20, 97), (57, 65), (192, 47), (196, 76), (280, 104),
                 (118, 94), (263, 27), (95, 114), (27, 140), (155, 66)]:
        circle("#C9DCFF", x, y, 1)
    for x, y in [(87, 83), (268, 75), (151, 61)]:
        poly("#E2E7FF", x, y-4, x+1, y-1, x+4, y, x+1, y+1, x, y+4, x-1, y+1, x-4, y, x-1, y-1)
    poly("#6776BD", 0, 144, 50, 114, 138, 182, 241, 122, 300, 147, 300, 260, 0, 260)
    poly("#445994", 0, 176, 78, 139, 162, 187, 300, 124, 300, 260, 0, 260)
    poly("#273969", 0, 166, 98, 202, 208, 166, 300, 183, 300, 260, 0, 260)
    for x, y, h in [(19, 124, 87), (39, 146, 59), (278, 115, 99), (258, 147, 55)]:
        poly("#202F60", x, y, x+11, y+h-10, x, y+h, x-11, y+h-10)
    rect(NIGHT, 0, 208, 300, 265)
    poly("#364981", 49, 158, 133, 99, 212, 153, 212, 209, 49, 209)
    poly("#23315C", 133, 99, 172, 104, 245, 155, 245, 206, 212, 209, 212, 153)
    poly("#A7B7FF", 35, 159, 132, 89, 178, 95, 262, 155, 215, 158, 132, 100, 41, 166)
    poly("#5269AD", 132, 89, 178, 95, 262, 155, 215, 158)
    poly("#142044", 41, 166, 132, 100, 215, 158, 212, 165, 132, 109, 49, 170)
    poly("#FFE3A7", 69, 166, 131, 121, 192, 164, 192, 207, 69, 207)
    poly("#FFBC79", 69, 166, 131, 121, 131, 161, 69, 191)
    rect("#F8B16A", 137, 164, 192, 207)
    rect("#FFC77E", 146, 167, 189, 207)
    rect("#394775", 64, 159, 196, 164)
    rect("#394775", 128, 118, 134, 208)
    rect("#394775", 99, 164, 103, 208)
    line("#714D47", 162, 164, 162, 177)
    poly("#A45E45", 154, 180, 158, 174, 166, 174, 170, 180)
    circle("#FFF6BF", 162, 182, 2)
    rect("#654355", 143, 195, 181, 201)
    rect("#654355", 146, 201, 149, 208)
    rect("#654355", 175, 201, 178, 208)
    rect("#905359", 78, 192, 96, 204)
    rect("#774759", 74, 195, 97, 207)
    line("#5E514D", 115, 207, 115, 186, width=2)
    for x, y in [(111, 188), (118, 184), (111, 194), (119, 191)]:
        circle("#666155", x, y, 4)
    rect("#654355", 110, 198, 120, 207)
    rect("#6176B4", 222, 168, 233, 200)
    rect("#354776", 222, 182, 233, 185)
    poly("#334473", 74, 207, 189, 207, 258, 249, 189, 249)
    for y, x in [(212, 87), (218, 104), (227, 129), (239, 161)]:
        line("#6376A7", x, y, x+int(113-(y-207)*0.93), y, width=2)
    for x, y, r in [(15, 212, 23), (43, 214, 15), (61, 216, 10), (287, 212, 34), (252, 209, 18)]:
        circle(NIGHT, x, y, r)


class Desk:
    def __init__(self, api):
        self.api = api
        self.root = tk.Tk()
        self.root.title("IHG2  ·  全屋智控连接检查")
        self.root.geometry("980x660")
        self.root.minsize(890, 600)
        self.root.configure(bg=PAPER)
        self.pool = ThreadPoolExecutor(1)
        self.fonts = {}
        self.left = tk.Canvas(self.root, width=300, bg=NIGHT, highlightthickness=0)
        self.left.pack(side="left", fill="y")
        self.right = tk.Canvas(self.root, bg=PAPER, highlightthickness=0)
        self.right.pack(fill="both", expand=True)
        self.busy = False
        self.scanning = self.preview = self.cloud = False
        self.buttons = []
        self.focus = -1
        self.notice = ""
        self.resize_job = None
        for canvas in (self.left, self.right):
            canvas.bind("<Motion>", self.pointer)
            canvas.bind("<Button-1>", lambda e: self.pointer(e, True))
        self.root.bind("<Configure>", self.resize)
        self.root.bind("<MouseWheel>", lambda e: self.move(-1 if e.delta > 0 else 1))
        self.root.bind("<Up>", lambda e: self.navigate(-1))
        self.root.bind("<Down>", lambda e: self.navigate(1))
        self.root.bind("<Tab>", self.tab)
        self.root.bind("<Return>", self.activate)
        self.root.bind("<space>", self.activate)
        self.root.bind("<Escape>", lambda _: self.stop_scan())
        self.choose("demo")

    def resize(self, event):
        if event.widget == self.root:
            if self.resize_job:
                self.root.after_cancel(self.resize_job)
            self.resize_job = self.root.after_idle(self.paint)

    def label(self, c, x, y, value, size=14, color=INK, bold=False, anchor="w", limit=None):
        key = (size, bold)
        if key not in self.fonts:
            self.fonts[key] = font.Font(family=FACE, size=-size, weight="bold" if bold else "normal")
        face = self.fonts[key]
        if limit and face.measure(value) > limit:
            value = value[:100]
            while value and face.measure(value + "…") > limit:
                value = value[:-1]
            value += "…"
        c.create_text(x, y, text=value, font=face, anchor=anchor, fill=color)

    @staticmethod
    def box(c, x, y, w, h, color, r=9):
        b, d = x+w, y+h
        c.create_polygon(x+r,y, b-r,y, b,y, b,y+r, b,d-r, b,d, b-r,d,
                         x+r,d, x,d, x,d-r, x,y+r, x,y, fill=color, smooth=True, splinesteps=20)

    def hit(self, c, x, y, w, h, action):
        index = len(self.buttons)
        self.buttons.append((c, x, y, w, h, action))
        if index == self.focus:
            c.create_rectangle(x, y, x+w, y+h, outline="#75ACFF", width=2)

    def pointer(self, e, click=False):
        for i, (c, x, y, w, h, action) in enumerate(self.buttons):
            if e.widget == c and x <= e.x < x+w and y <= e.y < y+h and (not self.busy or (self.scanning and action == self.stop_scan)):
                if click:
                    self.focus = -1
                    action()
                else:
                    c.configure(cursor="hand2")
                return
        e.widget.configure(cursor="")

    def tab(self, e):
        self.focus = (self.focus + (-1 if e.state & 1 else 1)) % len(self.buttons)
        self.paint()
        return "break"

    def activate(self, _):
        if 0 <= self.focus < len(self.buttons) and not self.busy:
            action = self.buttons[self.focus][-1]
            self.focus = -1
            action()

    def choose(self, kind):
        path = self.api.DEMO if kind == "demo" else filedialog.askopenfilename(
            title="选择 " + kind + ".json", filetypes=[("JSON", "*.json"), ("All", "*")])
        if not path:
            return
        try:
            data = self.api.load(path)
            if kind == "session":
                self.api.session(data)
                self.cloud = False
                self.credentials = data
                self.results = {}
            else:
                rows = self.api.inventory(data)
                if kind == "demo":
                    rows = [dict(friendlyName=name, roomName=room, applianceTypes=[kind_name])
                            for name, room, kind_name in [
                                ("客厅主灯", "客厅", "LIGHT"),
                                ("落地窗帘", "客厅", "CURTAIN"),
                                ("卧室空调", "卧室", "AIR_CONDITION"),
                                ("床头阅读灯", "卧室", "LIGHT"),
                                ("新风系统", "书房", "AIR_FRESHER"),
                                ("温湿度计", "书房", "ENVIRONMENT_SENSOR"),
                            ]]
                self.preview = self.cloud = False
                self.rows = rows
                self.demo = kind == "demo"
                self.credentials = {}
                self.results = {}
                self.filter(None)
            self.notice = ""
        except self.api.Issue as exc:
            self.notice = str(exc)
            messagebox.showerror("文件未载入，原清单保持不变", self.notice)
        self.paint()

    def filter(self, room):
        self.room = room
        self.visible = [i for i, d in enumerate(self.rows) if not room or d["roomName"] == room]
        self.offset = 0
        self.selected = self.visible[0]
        self.paint()

    def pick_room(self):
        menu = tk.Menu(self.root, tearoff=False)
        menu.add_command(label="全部房间", command=lambda: self.filter(None))
        menu.add_separator()
        for room in dict.fromkeys(row["roomName"] for row in self.rows):
            menu.add_command(label=room[:60], command=lambda r=room: self.filter(r))
        menu.tk_popup(self.right.winfo_rootx()+self.right.winfo_width()-167,
                      self.right.winfo_rooty()+84)

    def select(self, i):
        self.selected = i
        self.notice = ""
        self.paint()

    def move(self, steps):
        if self.busy:
            return
        self.offset = max(0, min(len(self.visible)-self.page, self.offset+steps))
        self.paint()

    def navigate(self, step):
        if self.busy:
            return
        pos = max(0, min(len(self.visible)-1, self.visible.index(self.selected)+step))
        self.offset = max(pos-self.page+1, min(pos, self.offset))
        self.select(self.visible[pos])

    def copy(self):
        data = dict(source="window" if self.preview else "cloud" if self.cloud else "demo" if self.demo else "local", **self.api.counts(self.rows),
                    result=self.results.get(self.selected, self.notice or "未测试"))
        self.root.clipboard_clear()
        self.root.clipboard_append(self.api.json.dumps(data, ensure_ascii=False))
        messagebox.showinfo("已复制匿名报告", "仅包含数量、类型统计和检查结果。\n不含设备名称、房间名、地址或密钥。")

    def start(self):
        i = self.selected
        if self.demo or not self.credentials or self.busy:
            return
        d = self.rows[i]
        if not messagebox.askokcancel("读取一次状态", f"{d['roomName']} / {d['friendlyName']}\n\n向博联云发送会话和这台设备的资料，仅读取状态。"):
            return
        self.busy = True
        self.notice = ""
        self.paint()
        task = self.pool.submit(self.api.query, self.credentials, d)

        def finish():
            if not task.done():
                self.root.after(120, finish)
                return
            try:
                self.results[i] = task.result()
            except self.api.Issue as exc:
                self.results[i] = str(exc)
            except Exception:
                self.results[i] = "无法完成查询。"
            self.busy = False
            self.offset = min(self.offset, self.visible.index(i))
            self.offset = max(self.offset, self.visible.index(i)-self.page+1)
            self.select(i)
            if not self.results[i].startswith("状态查询成功"):
                messagebox.showwarning("查询未通过", self.results[i])
        finish()

    def stop_scan(self):
        if self.scanning:
            self.until = 0
            self.paint()

    def scan_window(self):
        if self.busy or not messagebox.askokcancel("识别全屋智控窗口",
                "请打开电脑版微信「全屋智控」独立窗口，进入全部设备。\n\n"
                "接下来 45 秒只对该窗口进行本地文字识别。可滚动列表，无需操作设备。"
                "图像不保存、不上传。按 Esc 停止。\n\n"
                "同名条目会合并。只显示候选名称，无法获取设备 ID 或控制权限。"
                "识别成功将替换当前视图。"):
            return
        self.until = time.monotonic() + 45
        self.scanning = self.busy = True
        found = {}
        self.paint()

        def end(error=None):
            self.scanning = self.busy = False
            self.paint()
            if error or not found:
                messagebox.showinfo("窗口识别已结束", error or "未识别出设备名称，请打开设备列表再试。")

        def poll(task=None):
            if time.monotonic() >= self.until:
                end()
                return
            if task is None:
                task = self.pool.submit(scan.helper)
            if not task.done():
                self.root.after(180, poll, task)
                return
            try:
                batch = task.result()
            except ValueError as exc:
                end(str(exc))
                return
            except Exception:
                end("识别组件运行失败。")
                return
            for row in batch:
                found[row["friendlyName"]] = row
            if found:
                self.rows = list(found.values())
                self.credentials, self.results = {}, {}
                self.demo = self.cloud = False
                self.preview = True
                self.filter(None)
            self.paint()
            self.root.after(1400, poll)
        poll()

    def cloud_list(self):
        if self.busy:
            return
        raw = self.credentials
        location = Path.home() / "IHG2" / "session.json"
        if not raw:
            if location.is_file():
                if not messagebox.askyesno("使用已有授权", "读取个人目录 IHG2/session.json 用于本次发现？"):
                    return
            else:
                if not messagebox.askokcancel("需要已有的博联授权",
                        "本机个人目录 IHG2 下未找到 session.json。\n"
                        "有授权文件可继续选择，无需设备清单。若只有微信，请取消并使用窗口识别。"):
                    return
                location = filedialog.askopenfilename(title="选择自己的 session.json", filetypes=[("JSON", "*.json")])
                if not location:
                    return
            try:
                raw = self.api.load(location)
                self.api.session(raw)
            except self.api.Issue as exc:
                messagebox.showerror("授权不可用", str(exc))
                return
        host = self.api.session(raw)[0]
        if not messagebox.askokcancel("只读发现", "向 " + host + " 发送已有会话，查询该家庭的设备？"
                "\n成功后替换当前视图，不发送控制指令。"):
            return
        self.busy = True
        self.paint()
        task = self.pool.submit(self.api.discover, raw)

        def finish():
            if not task.done():
                self.root.after(120, finish)
                return
            self.busy = False
            try:
                rows = task.result()
            except Exception as exc:
                self.paint()
                messagebox.showwarning("发现失败，已保留原清单",
                                       str(exc) if isinstance(exc, self.api.Issue) else "无法获取清单。")
                return
            self.rows, self.credentials, self.results = rows, raw, {}
            self.demo = self.preview = False
            self.cloud = True
            self.filter(None)
        finish()

    def export_list(self):
        if not self.cloud or self.busy:
            return
        if not messagebox.askokcancel("另存设备清单", "包含私有设备标识与密钥。请只存到自己的私密目录，不要分享。"):
            return
        target = filedialog.asksaveasfilename(initialfile="devices.json", defaultextension=".json")
        if target:
            try:
                import os
                with open(target, "x", encoding="utf-8",
                          opener=lambda path, flags: os.open(path, flags, 0o600)) as f:
                    self.api.json.dump(self.rows, f, ensure_ascii=False, indent=2)
            except OSError:
                messagebox.showwarning("未能另存", "请选择可写目录和新的文件名，不覆盖已有文件。")

    def sidebar(self, h):
        c = self.left
        scene(c)
        self.label(c, 26, 33, "IHG2", 22, PAPER, True)
        self.label(c, 91, 34, "博联全屋智控", 13, "#DAE2FF")
        self.label(c, 26, 281, "发现设备", 24, PAPER, True)
        self.label(c, 26, 316, "预览小程序，或用已有授权查询。", 13, "#BCC9ED")
        for j, (title, hint, action) in enumerate([
            ("识别微信窗口", "本地识别可见名称", self.scan_window),
            ("云端发现", "用已有会话获取设备 ID", self.cloud_list)]):
            y = 342 + j*69
            self.box(c, 22, y, 256, 59, "#263761", 12)
            self.label(c, 39, y+19, title, 15, PAPER, True)
            self.label(c, 39, y+41, hint, 12, "#B6C4E9")
            c.create_line(251,y+25,256,y+30,251,y+35,fill="#A9BDE8",width=1.5)
            self.hit(c, 22, y, 256, 59, action)
        self.label(c, 30, 492, "本地清单", 13, PAPER)
        self.hit(c, 22, 476, 95, 32, lambda: self.choose("devices"))
        if not self.demo and not self.preview:
            self.label(c, 159, 492, "更换会话" if self.credentials else "载入会话", 13, PAPER)
            self.hit(c, 150, 476, 106, 32, lambda: self.choose("session"))
        c.create_line(26,h-82,274,h-82,fill="#34446B")
        c.create_arc(29,h-61,39,h-46,start=0,extent=180,outline="#A4B6EA",style="arc",width=1.6)
        c.create_rectangle(27,h-54,41,h-44,outline="#A4B6EA",width=1.5)
        self.label(c, 51, h-52, "仅在确认查询时访问博联云", 13, "#D6DEFA")
        self.label(c, 51, h-30, "不会发送开关或调温指令", 12, "#A4B6DA")

    def icon(self, c, x, y, kind):
        _, bg, fg = KIND.get(kind, KIND["OTHER"])
        self.box(c, x-18, y-18, 36, 36, bg, 11)

        def line(*points):
            c.create_line(*[v+(x if i%2==0 else y) for i,v in enumerate(points)],
                          fill=fg, width=1.7, capstyle="round", joinstyle="round")

        if kind == "LIGHT":
            c.create_oval(x-6,y-9,x+6,y+3,outline=fg,width=1.7)
            line(-3,3,-3,5,3,5,3,3)
            line(-2,8,2,8)
        elif kind == "AIR_CONDITION":
            c.create_rectangle(x-9,y-7,x+9,y+2,outline=fg,width=1.7)
            line(-6,-1,6,-1)
            for i in (-5,0,5):
                line(i,5,i-1,8)
        elif kind in ("CURTAIN", "CURT_SIMP"):
            line(-10,-8,10,-8)
            for sign in (1,-1):
                line(sign*8,-7,sign*8,8,sign*3,8,sign*6,1,sign*2,-7)
        elif kind == "AIR_FRESHER":
            for dx, dy in [(3,-5),(7,0),(1,5)]:
                line(-8,dy,dx,dy,dx+2,dy-2,dx+1,dy-4)
        else:
            c.create_oval(x-8,y-8,x+8,y+8,outline=fg,width=1.7)
            line(0,0,4,-4)
            line(-3,5,3,5)

    def paint(self):
        c = self.right
        w, h = c.winfo_width(), c.winfo_height()
        if w < 200:
            return
        self.buttons.clear()
        for canvas in (self.left, c):
            canvas.delete("all")
        self.sidebar(h)
        self.label(c, 32, 46, "设备清单", 25, INK, True)
        self.box(c, 148, 34, 72, 24, "#EDF0FF")
        self.label(c, 184, 46, "窗口预览" if self.preview else "云端清单" if self.cloud else "示例模式" if self.demo else "本地清单", 12, BLUE, True, "center")
        self.label(c, 33, 81, f"识别中 · 剩余 {max(0, int(self.until-time.monotonic()))} 秒，请滚动设备列表" if self.scanning else
                   f"{len(self.rows)} 个候选名称 · 房间为推测，缺少设备 ID" if self.preview else
                   f"{len(self.rows)} 条记录，分布在 {len(self.rooms())} 个房间", 14, MUTED)
        self.box(c, w-164, 32, 132, 37, "#F3F5FA", 10)
        self.label(c, w-149, 50, self.room or "全部房间", 14, INK, limit=86)
        c.create_line(w-59,48,w-54,53,w-49,48,fill=MUTED,width=1.6)
        self.hit(c, w-164, 32, 132, 37, self.pick_room)
        for x, text in [(44, "设备名称"), (int(w*.49), "房间"), (w-150, "查询结果")]:
            self.label(c, x, 126, text, 13, MUTED)
        c.create_line(34,146,w-34,146,fill=HAIR)
        self.page = max(1, (h-273)//59)
        self.offset = min(self.offset, max(0, len(self.visible)-self.page))
        end = min(len(self.visible), self.offset+self.page)
        if self.selected not in self.visible[self.offset:end] and not self.busy:
            self.selected = self.visible[self.offset]
        for j, i in enumerate(self.visible[self.offset:end]):
            d = self.rows[i]
            kind = next((k for k in d["applianceTypes"] if k in KIND), "OTHER")
            y = 181 + j*59
            active = i == self.selected
            if active:
                self.box(c, 28, y-28, w-56, 56, "#EEF2FF", 11)
            elif j and self.visible[self.offset+j-1] != self.selected:
                c.create_line(44,y-30,w-46,y-30,fill=HAIR)
            self.icon(c, 62, y, kind)
            self.label(c, 94, y-9, d["friendlyName"], 15, INK, True, limit=int(w*.49)-113)
            self.label(c, 94, y+12, KIND.get(kind, KIND["OTHER"])[0], 12, MUTED)
            self.label(c, int(w*.49), y, d["roomName"], 14, INK, limit=int(w*.51)-169)
            result = self.results.get(i)
            txt, color = ("未测试", MUTED) if not result else (
                ("可读取", "#08795F") if result.startswith("状态查询成功") else ("未通过", "#BB4A3C"))
            if self.preview:
                txt, color = "待核对", MUTED
            if active and self.busy and not self.scanning:
                txt, color = "查询中", BLUE
            self.label(c, w-150, y, txt, 13, color)
            c.create_oval(w-65,y-8,w-49,y+8,fill=BLUE if active else PAPER,
                          outline=BLUE if active else "#CAD2E0", width=1.3)
            if active:
                c.create_line(w-61,y,w-58,y+3,w-53,y-3,fill=PAPER,width=1.8)
            self.hit(c, 28, y-28, w-56, 56, lambda j=i: self.select(j))
        if len(self.visible) > self.page:
            y = h-105
            self.label(c, 34, y, f"{self.offset+1}–{end} / {len(self.visible)}", 13, MUTED)
            for x, step, title in [(w-163,-1,"上一页"), (w-92,1,"下一页")]:
                enabled = self.offset > 0 if step < 0 else end < len(self.visible)
                self.label(c, x, y, title, 13, BLUE if enabled else MUTED)
                if enabled:
                    self.hit(c, x-5, y-12, 60, 24, lambda k=step: self.move(k*self.page))
        c.create_line(32,h-83,w-32,h-83,fill=HAIR)
        self.label(c, 33, h-43, "复制匿名报告", 14, BLUE, True)
        self.hit(c, 26, h-63, 112, 40, self.copy)
        if not self.demo:
            self.label(c, 153, h-43, "返回示例", 13, MUTED)
            self.hit(c, 146, h-63, 70, 40, lambda: self.choose("demo"))
        if self.cloud:
            self.label(c, 239, h-43, "另存清单", 13, BLUE)
            self.hit(c, 230, h-63, 82, 40, self.export_list)
        if self.scanning:
            action, title = self.stop_scan, "停止识别"
        elif self.demo:
            action, title = self.scan_window, "识别微信窗口"
        elif self.preview:
            action, title = self.cloud_list, "云端发现"
        elif not self.credentials:
            action, title = lambda: self.choose("session"), "载入登录会话"
        else:
            action, title = self.start, "查询中…" if self.busy else "读取状态"
        self.box(c, w-191, h-65, 159, 44, BLUE if not self.busy or self.scanning else MUTED, 12)
        self.label(c, w-111, h-43, title, 15, PAPER, True, "center")
        self.hit(c, w-191, h-65, 159, 44, action)

    def rooms(self):
        return set(d["roomName"] for d in self.rows)

    def run(self, self_test):
        if self_test:
            self.root.update()
            valid = (len(self.rows) == 6 and self.demo and not self.credentials
                     and self.root.winfo_ismapped() and len(self.buttons) >= 9
                     and self.api.tls_context().cert_store_stats()["x509_ca"] > 0)
            self.navigate(1)
            valid &= self.selected == 1
            self.filter(self.rows[0]["roomName"])
            valid &= len(self.visible) == 2
            if getattr(sys, "frozen", False):
                valid &= scan.helper(test=True)
            self.root.destroy()
            raise SystemExit(0 if valid else 1)
        self.root.mainloop()
