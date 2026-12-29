# Settings.py
import os
import sys
import json
import ssl
import re
import tkinter as tk
import urllib.request
import subprocess
import webbrowser
from pathlib import Path
import customtkinter as ctk
from tkinter import messagebox
from PIL import Image, ImageDraw

APP_NAME = "DeepSeek"
APPDATA = Path(os.getenv("APPDATA", "")) / APP_NAME
SETTINGS_DIR = APPDATA / "Settings"
SETTINGS_PATH = SETTINGS_DIR / "Settings.json"

# 你提供的 GitHub SVG 源码
GITHUB_SVG = '''<svg width="32" height="32" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
<path fill-rule="evenodd" clip-rule="evenodd" d="M16 0C7.16 0 0 7.16 0 16C0 23.08 4.58 29.06 10.94 31.18C11.74 31.32 12.04 30.84 12.04 30.42C12.04 30.04 12.02 28.78 12.02 27.44C8 28.18 6.96 26.46 6.64 25.56C6.46 25.1 5.68 23.68 5 23.3C4.44 23 3.64 22.26 4.98 22.24C6.24 22.22 7.14 23.4 7.44 23.88C8.88 26.3 11.18 25.62 12.1 25.2C12.24 24.16 12.66 23.46 13.12 23.06C9.56 22.66 5.84 21.28 5.84 15.16C5.84 13.42 6.46 11.98 7.48 10.86C7.32 10.46 6.76 8.82 7.64 6.62C7.64 6.62 8.98 6.2 12.04 8.26C13.32 7.9 14.68 7.72 16.04 7.72C17.4 7.72 18.76 7.9 20.04 8.26C23.1 6.18 24.44 6.62 24.44 6.62C25.32 8.82 24.76 10.46 24.6 10.86C25.62 11.98 26.24 13.4 26.24 15.16C26.24 21.3 22.5 22.66 18.94 23.06C19.52 23.56 20.02 24.52 20.02 26.02C20.02 28.16 20 29.88 20 30.42C20 30.84 20.3 31.34 21.1 31.18C27.42 29.06 32 23.06 32 16C32 7.16 24.84 0 16 0V0Z" fill="#24292E"/>
</svg>'''


def resource_path(rel):
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
    else:
        base = Path(__file__).parent
    return base / rel


def load_theme():
    try:
        if SETTINGS_PATH.exists():
            data = json.loads(SETTINGS_PATH.read_text(encoding="utf-8"))
            return data.get("theme", "windows")
    except Exception:
        pass
    return "windows"


def save_theme(theme):
    SETTINGS_DIR.mkdir(parents=True, exist_ok=True)
    try:
        SETTINGS_PATH.write_text(json.dumps({"theme": theme}), encoding="utf-8")
    except Exception as e:
        messagebox.showerror("保存失败", str(e))


def open_with_browser(url):
    browser = resource_path("Browser.exe")
    if browser.exists():
        try:
            subprocess.Popen([str(browser), url], cwd=str(browser.parent))
            return
        except Exception:
            pass
    webbrowser.open(url)


# ---------- 纯 Python SVG path 解析与绘制（无 base64，无 cairosvg） ----------

def _tokenize_path(d):
    return re.findall(r'[MmLlHhVvCcSsQqTtAaZz]|[-+]?(?:\d*\.\d+|\d+)(?:[eE][-+]?\d+)?', d)


def _sample_cubic(p0, p1, p2, p3, steps=16):
    pts = []
    for i in range(1, steps + 1):
        t = i / steps
        mt = 1 - t
        x = (mt**3)*p0[0] + 3*(mt**2)*t*p1[0] + 3*mt*(t**2)*p2[0] + (t**3)*p3[0]
        y = (mt**3)*p0[1] + 3*(mt**2)*t*p1[1] + 3*mt*(t**2)*p2[1] + (t**3)*p3[1]
        pts.append((x, y))
    return pts


def parse_svg_path_to_polygons(d):
    tokens = _tokenize_path(d)
    i = 0
    polygons = []
    current_poly = []
    cur = (0.0, 0.0)
    start = (0.0, 0.0)
    cmd = None

    def num():
        nonlocal i
        v = float(tokens[i])
        i += 1
        return v

    while i < len(tokens):
        if re.match(r'[A-Za-z]', tokens[i]):
            cmd = tokens[i]
            i += 1
            if cmd in ('Z', 'z'):
                if cur != start:
                    current_poly.append(start)
                if current_poly:
                    polygons.append(current_poly)
                    current_poly = []
                cur = start
                continue

        if cmd == 'M':
            x, y = num(), num()
            if current_poly:
                polygons.append(current_poly)
            current_poly = [(x, y)]
            cur = (x, y)
            start = cur
            cmd = 'L'
        elif cmd == 'm':
            x, y = num(), num()
            x += cur[0]; y += cur[1]
            if current_poly:
                polygons.append(current_poly)
            current_poly = [(x, y)]
            cur = (x, y)
            start = cur
            cmd = 'l'
        elif cmd == 'L':
            x, y = num(), num()
            cur = (x, y)
            current_poly.append(cur)
        elif cmd == 'l':
            x, y = num(), num()
            cur = (cur[0] + x, cur[1] + y)
            current_poly.append(cur)
        elif cmd == 'C':
            x1, y1, x2, y2, x, y = num(), num(), num(), num(), num(), num()
            pts = _sample_cubic(cur, (x1, y1), (x2, y2), (x, y), steps=12)
            current_poly.extend(pts)
            cur = (x, y)
        elif cmd == 'c':
            x1, y1, x2, y2, x, y = num(), num(), num(), num(), num(), num()
            p1 = (cur[0] + x1, cur[1] + y1)
            p2 = (cur[0] + x2, cur[1] + y2)
            p3 = (cur[0] + x, cur[1] + y)
            pts = _sample_cubic(cur, p1, p2, p3, steps=12)
            current_poly.extend(pts)
            cur = p3
        elif cmd == 'V':
            y = num()
            cur = (cur[0], y)
            current_poly.append(cur)
        elif cmd == 'v':
            y = num()
            cur = (cur[0], cur[1] + y)
            current_poly.append(cur)
        elif cmd == 'H':
            x = num()
            cur = (x, cur[1])
            current_poly.append(cur)
        elif cmd == 'h':
            x = num()
            cur = (cur[0] + x, cur[1])
            current_poly.append(cur)
        elif cmd == 'S':
            x2, y2, x, y = num(), num(), num(), num()
            p0 = cur
            p1 = (cur[0], cur[1])
            pts = _sample_cubic(p0, p1, (x2, y2), (x, y), steps=12)
            current_poly.extend(pts)
            cur = (x, y)
        elif cmd == 's':
            x2, y2, x, y = num(), num(), num(), num()
            p0 = cur
            p1 = (cur[0], cur[1])
            p2 = (cur[0] + x2, cur[1] + y2)
            p3 = (cur[0] + x, cur[1] + y)
            pts = _sample_cubic(p0, p1, p2, p3, steps=12)
            current_poly.extend(pts)
            cur = p3
        else:
            while i < len(tokens) and not re.match(r'[A-Za-z]', tokens[i]):
                i += 1

    if current_poly:
        polygons.append(current_poly)
    return polygons


def render_svg_to_image(svg_str, size=20):
    m = re.search(r'd="([^"]+)"', svg_str)
    if not m:
        return Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = m.group(1)

    polygons = parse_svg_path_to_polygons(d)

    scale = 4
    S = size * scale
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def sx(x):
        return x / 32.0 * S

    def sy(y):
        return y / 32.0 * S

    for poly in polygons:
        if len(poly) >= 3:
            pts = [(sx(x), sy(y)) for x, y in poly]
            draw.polygon(pts, fill=(36, 41, 46, 255))

    return img.resize((size, size), Image.LANCZOS)


# ---------- 开关 ----------

class ToggleSwitch(tk.Canvas):
    def __init__(self, master, value=False, command=None, bg="#ffffff"):
        super().__init__(
            master,
            width=50,
            height=28,
            highlightthickness=0,
            bd=0,
            bg=bg,
            cursor="hand2"
        )
        self.value = bool(value)
        self.command = command
        self._draw_switch()
        self.bind("<Button-1>", self._toggle)

    def _draw_switch(self):
        self.delete("all")
        w, h = 50, 28
        r = h / 2
        bg = "#5B9BFF" if self.value else "#E5E6EB"
        self.create_oval(0, 0, h, h, fill=bg, outline=bg)
        self.create_oval(w - h, 0, w, h, fill=bg, outline=bg)
        self.create_rectangle(r, 0, w - r, h, fill=bg, outline=bg)
        pad = 2
        x0 = w - h + pad if self.value else pad
        self.create_oval(
            x0, pad, x0 + h - 2 * pad, h - pad,
            fill="#FFFFFF", outline="#D0D3D8"
        )

    def _toggle(self, _event=None):
        self.value = not self.value
        self._draw_switch()
        if self.command:
            self.command(self.value)


class SettingsApp(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("light")
        self.title("DeepSeek 设置")
        self.geometry("460x420")
        self.resizable(False, False)
        self.configure(fg_color="#ffffff")

        # 设置左上角图标：同目录 icon/icon.ico
        icon_file = resource_path("icon/icon.ico")
        if icon_file.exists():
            try:
                self.iconbitmap(str(icon_file))
            except Exception:
                try:
                    self.iconbitmap(default=str(icon_file))
                except Exception:
                    pass

        self.theme = load_theme()
        self._build_ui()

    def _build_ui(self):
        title = ctk.CTkLabel(
            self, text="设置", font=("Microsoft YaHei UI", 18, "bold"), text_color="#1f2329"
        )
        title.pack(anchor="w", padx=24, pady=(20, 8))

        card = ctk.CTkFrame(
            self, fg_color="#ffffff", border_width=1, border_color="#e5e6eb", corner_radius=8
        )
        card.pack(fill="x", padx=24, pady=(4, 0))

        # 第一行：切换 macOS 主题
        row1 = ctk.CTkFrame(card, fg_color="#ffffff")
        row1.pack(fill="x", padx=16, pady=14)
        ctk.CTkLabel(
            row1, text="切换 macOS 主题", font=("Microsoft YaHei UI", 11), text_color="#1f2329"
        ).pack(side="left")
        self.switch = ToggleSwitch(
            row1, value=(self.theme == "macos"), command=self.on_theme_toggle, bg="#ffffff"
        )
        self.switch.pack(side="right")

        ctk.CTkFrame(card, height=1, fg_color="#f0f1f3").pack(fill="x", padx=16)

        # 第二行：检查更新
        row2 = ctk.CTkFrame(card, fg_color="#ffffff", cursor="hand2")
        row2.pack(fill="x", padx=16, pady=12)

        lbl2 = ctk.CTkLabel(
            row2, text="检查更新",
            font=("Microsoft YaHei UI", 11), text_color="#1f2329", cursor="hand2"
        )
        lbl2.pack(side="left")

        arrow2 = ctk.CTkLabel(
            row2, text=">", font=("Microsoft YaHei UI", 13),
            text_color="#8f959e", cursor="hand2"
        )
        arrow2.pack(side="right")

        for w in (row2, lbl2, arrow2):
            w.bind("<Button-1>", lambda e: self.on_check_update())

        ctk.CTkFrame(card, height=1, fg_color="#f0f1f3").pack(fill="x", padx=16)

        # 第三行：下载 DeepSeek Harness
        row3 = ctk.CTkFrame(card, fg_color="#ffffff", cursor="hand2")
        row3.pack(fill="x", padx=16, pady=12)

        lbl3 = ctk.CTkLabel(
            row3, text="下载 DeepSeek Harness",
            font=("Microsoft YaHei UI", 11), text_color="#1f2329", cursor="hand2"
        )
        lbl3.pack(side="left")

        arrow3 = ctk.CTkLabel(
            row3, text=">", font=("Microsoft YaHei UI", 13),
            text_color="#8f959e", cursor="hand2"
        )
        arrow3.pack(side="right")

        for w in (row3, lbl3, arrow3):
            w.bind("<Button-1>", lambda e: self.on_download_harness())

        # 底部：GitHub 图标 + 版权
        footer = ctk.CTkFrame(self, fg_color="transparent")
        footer.pack(side="bottom", fill="x", padx=24, pady=16)

        gh_img = render_svg_to_image(GITHUB_SVG, 20)
        self.gh_photo = ctk.CTkImage(light_image=gh_img, size=(20, 20))
        gh_label = ctk.CTkLabel(footer, image=self.gh_photo, text="", cursor="hand2")
        gh_label.pack(side="left")
        gh_label.bind("<Button-1>", lambda e: open_with_browser("https://github.com/Gle-Res"))

        ctk.CTkLabel(
            footer, text="© 2026 Gle-Res", font=("Microsoft YaHei UI", 10), text_color="#8f959e"
        ).pack(side="left", padx=(8, 0))

    def on_theme_toggle(self, value):
        self.theme = "macos" if value else "windows"
        save_theme(self.theme)
        messagebox.showinfo("提示", "主题已切换，刷新 DeepSeek 页面即可生效。")

    def on_check_update(self):
        try:
            ctx = ssl._create_unverified_context()
            req = urllib.request.Request(
                "https://raw.githubusercontent.com/Gle-Res/DeepSeek/main/version.json",
                headers={"User-Agent": "DeepSeek-Settings"},
            )
            with urllib.request.urlopen(req, context=ctx, timeout=15) as resp:
                raw = resp.read().decode("utf-8")
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                cleaned = raw.replace(",\n}", "\n}").replace(",\r\n}", "\r\n}")
                data = json.loads(cleaned)

            local = {}
            try:
                if (APPDATA / "version.json").exists():
                    local = json.loads((APPDATA / "version.json").read_text(encoding="utf-8"))
            except Exception:
                pass

            cur = local.get("version", "v2.2.0")
            remote = data.get("version", "")

            if self._is_newer(remote, cur):
                ans = messagebox.askyesno(
                    "发现新版本",
                    f"发现新版本 {remote}\n当前版本：{cur}\n\n{data.get('intro', '')}\n\n是否前往 GitHub 下载？",
                )
                if ans:
                    open_with_browser(f"https://github.com/Gle-Res/DeepSeek/releases/tag/{remote}")
            else:
                messagebox.showinfo("检查更新", f"当前已是最新版本（{cur}）")
        except Exception as e:
            messagebox.showerror("检查更新失败", str(e))

    def _is_newer(self, a, b):
        pa = str(a).replace("v", "").split(".")
        pb = str(b).replace("v", "").split(".")
        for i in range(max(len(pa), len(pb))):
            va = int(pa[i]) if i < len(pa) and pa[i].isdigit() else 0
            vb = int(pb[i]) if i < len(pb) and pb[i].isdigit() else 0
            if va != vb:
                return va > vb
        return False

    def on_download_harness(self):
        open_with_browser("https://deepseek.com/harness")


if __name__ == "__main__":
    SettingsApp().mainloop()
