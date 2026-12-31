import os
import sys
import json
import ssl
import re
import ctypes
import urllib.request
import subprocess
import webbrowser
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QColor, QPen, QPixmap, QImage, QIcon
from PySide6.QtNetwork import QLocalServer, QLocalSocket
from PySide6.QtWidgets import (
    QApplication, QWidget, QVBoxLayout, QHBoxLayout, QLabel,
    QPushButton, QFrame, QMessageBox
)

APP_NAME = "DeepSeek"
APPDATA = Path(os.getenv("APPDATA", "")) / APP_NAME
SETTINGS_DIR = APPDATA / "Settings"
SETTINGS_PATH = SETTINGS_DIR / "Settings.json"

SERVER_NAME = "DeepSeekSettingsSingleInstance"
GITHUB_SVG = '''<svg width="32" height="32" viewBox="0 0 32 32" fill="none" xmlns="http://www.w3.org/2000/svg">
<path fill-rule="evenodd" clip-rule="evenodd" d="M16 0C7.16 0 0 7.16 0 16C0 23.08 4.58 29.06 10.94 31.18C11.74 31.32 12.04 30.84 12.04 30.42C12.04 30.04 12.02 28.78 12.02 27.44C8 28.18 6.96 26.46 6.64 25.56C6.46 25.1 5.68 23.68 5 23.3C4.44 23 3.64 22.26 4.98 22.24C6.24 22.22 7.14 23.4 7.44 23.88C8.88 26.3 11.18 25.62 12.1 25.2C12.24 24.16 12.66 23.46 13.12 23.06C9.56 22.66 5.84 21.28 5.84 15.16C5.84 13.42 6.46 11.98 7.48 10.86C7.32 10.46 6.76 8.82 7.64 6.62C7.64 6.62 8.98 6.2 12.04 8.26C13.32 7.9 14.68 7.72 16.04 7.72C17.4 7.72 18.76 7.9 20.04 8.26C23.1 6.18 24.44 6.62 24.44 6.62C25.32 8.82 24.76 10.46 24.6 10.86C25.62 11.98 26.24 13.4 26.24 15.16C26.24 21.3 22.5 22.66 18.94 23.06C19.52 23.56 20.02 24.52 20.02 26.02C20.02 28.16 20 29.88 20 30.42C20 30.84 20.3 31.34 21.1 31.18C27.42 29.06 32 23.06 32 16C32 7.16 24.84 0 16 0V0Z" fill="#24292E"/>
</svg>'''


def resource_path(rel):
    if getattr(sys, "frozen", False):
        base = Path(sys.executable).parent
    else:
        base = Path(__file__).parent
    return base / rel


def app_icon():
    icon_file = resource_path("icon/icon.ico")
    if icon_file.exists():
        return QIcon(str(icon_file))
    return QIcon()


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
        QMessageBox.critical(None, "保存失败", str(e))


def open_with_browser(url):
    browser = resource_path("Browser.exe")
    if browser.exists():
        try:
            subprocess.Popen([str(browser), url], cwd=str(browser.parent))
            return
        except Exception:
            pass
    webbrowser.open(url)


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
            cur = (x, y); start = cur; cmd = 'L'
        elif cmd == 'm':
            x, y = num(), num(); x += cur[0]; y += cur[1]
            if current_poly:
                polygons.append(current_poly)
            current_poly = [(x, y)]
            cur = (x, y); start = cur; cmd = 'l'
        elif cmd == 'L':
            x, y = num(), num(); cur = (x, y); current_poly.append(cur)
        elif cmd == 'l':
            x, y = num(), num(); cur = (cur[0] + x, cur[1] + y); current_poly.append(cur)
        elif cmd == 'C':
            x1, y1, x2, y2, x, y = num(), num(), num(), num(), num(), num()
            current_poly.extend(_sample_cubic(cur, (x1, y1), (x2, y2), (x, y), steps=12)); cur = (x, y)
        elif cmd == 'c':
            x1, y1, x2, y2, x, y = num(), num(), num(), num(), num(), num()
            p1 = (cur[0] + x1, cur[1] + y1); p2 = (cur[0] + x2, cur[1] + y2); p3 = (cur[0] + x, cur[1] + y)
            current_poly.extend(_sample_cubic(cur, p1, p2, p3, steps=12)); cur = p3
        elif cmd == 'V':
            y = num(); cur = (cur[0], y); current_poly.append(cur)
        elif cmd == 'v':
            y = num(); cur = (cur[0], cur[1] + y); current_poly.append(cur)
        elif cmd == 'H':
            x = num(); cur = (x, cur[1]); current_poly.append(cur)
        elif cmd == 'h':
            x = num(); cur = (cur[0] + x, cur[1]); current_poly.append(cur)
        elif cmd == 'S':
            x2, y2, x, y = num(), num(), num(), num()
            current_poly.extend(_sample_cubic(cur, (cur[0], cur[1]), (x2, y2), (x, y), steps=12)); cur = (x, y)
        elif cmd == 's':
            x2, y2, x, y = num(), num(), num(), num()
            p2 = (cur[0] + x2, cur[1] + y2); p3 = (cur[0] + x, cur[1] + y)
            current_poly.extend(_sample_cubic(cur, (cur[0], cur[1]), p2, p3, steps=12)); cur = p3
        else:
            while i < len(tokens) and not re.match(r'[A-Za-z]', tokens[i]):
                i += 1

    if current_poly:
        polygons.append(current_poly)
    return polygons


def render_svg_to_pixmap(svg_str, size=20):
    from PIL import Image, ImageDraw

    m = re.search(r'd="([^"]+)"', svg_str)
    if not m:
        return QPixmap()

    polygons = parse_svg_path_to_polygons(m.group(1))
    scale = 4
    S = size * scale
    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    def sx(x): return x / 32.0 * S
    def sy(y): return y / 32.0 * S

    for poly in polygons:
        if len(poly) >= 3:
            draw.polygon([(sx(x), sy(y)) for x, y in poly], fill=(36, 41, 46, 255))

    img = img.resize((size, size), Image.LANCZOS)
    data = img.tobytes("raw", "RGBA")
    qimage = QImage(data, img.width, img.height, QImage.Format_RGBA8888)
    return QPixmap.fromImage(qimage.copy())


class ToggleSwitch(QWidget):
    def __init__(self, checked=False, on_change=None, parent=None):
        super().__init__(parent)
        self.setFixedSize(50, 28)
        self.checked = bool(checked)
        self.on_change = on_change
        self.setCursor(Qt.PointingHandCursor)

    def mousePressEvent(self, e):
        self.checked = not self.checked
        self.update()
        if self.on_change:
            self.on_change(self.checked)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        bg = QColor("#5B9BFF") if self.checked else QColor("#E5E6EB")
        p.setPen(Qt.NoPen)
        p.setBrush(bg)
        p.drawRoundedRect(0, 0, 50, 28, 14, 14)

        p.setBrush(QColor("#FFFFFF"))
        p.setPen(QPen(QColor("#D0D3D8"), 1))
        x = 24 if self.checked else 2
        p.drawEllipse(x, 2, 24, 24)


class ClickableRow(QFrame):
    def __init__(self, text, on_click, parent=None):
        super().__init__(parent)
        self.on_click = on_click
        self.setCursor(Qt.PointingHandCursor)

        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 12, 0, 12)
        lay.setSpacing(0)

        self.lbl = QLabel(text)
        self.lbl.setStyleSheet("font: 11px 'Microsoft YaHei UI'; color: #1f2329;")
        self.arrow = QLabel(">")
        self.arrow.setStyleSheet("font: 13px 'Microsoft YaHei UI'; color: #8f959e;")

        lay.addWidget(self.lbl)
        lay.addStretch()
        lay.addWidget(self.arrow)

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton and self.on_click:
            self.on_click()


class SettingsWindow(QWidget):
    W, H, R = 560, 460, 24

    def __init__(self):
        super().__init__()
        self.setWindowFlags(Qt.FramelessWindowHint | Qt.Window)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setFixedSize(self.W, self.H)
        self.setWindowIcon(app_icon())

        self._drag_pos = None
        self.theme = load_theme()

        self.shell = QFrame(self)
        self.shell.setGeometry(0, 0, self.W, self.H)
        self.shell.setObjectName("shell")
        self.shell.setStyleSheet("""
            QFrame#shell {
                background: #FFFFFF;
                border: 2px solid #D0D5DD;
                border-radius: 24px;
            }
        """)

        layout = QVBoxLayout(self.shell)
        layout.setContentsMargins(28, 18, 28, 16)
        layout.setSpacing(0)

        title_bar = QHBoxLayout()
        title_bar.setContentsMargins(0, 0, 0, 0)

        title = QLabel("系统设置")
        title.setStyleSheet("font: 600 16px 'Microsoft YaHei UI'; color: #1f2329;")
        title_bar.addWidget(title)
        title_bar.addStretch()

        close_btn = QPushButton("×")
        close_btn.setFixedSize(36, 36)
        close_btn.setCursor(Qt.PointingHandCursor)
        close_btn.setStyleSheet("""
            QPushButton {
                border: none;
                background: transparent;
                font: 18px 'Microsoft YaHei UI';
                color: #1f2329;
                border-radius: 8px;
            }
            QPushButton:hover { background: #F0F1F3; }
        """)
        close_btn.clicked.connect(self.close)
        title_bar.addWidget(close_btn)
        layout.addLayout(title_bar)

        layout.addSpacing(10)

        card = QFrame()
        card.setObjectName("card")
        card.setStyleSheet("""
            QFrame#card {
                background: #FFFFFF;
                border: 1px solid #E5E6EB;
                border-radius: 14px;
            }
        """)
        card_layout = QVBoxLayout(card)
        card_layout.setContentsMargins(18, 8, 18, 8)
        card_layout.setSpacing(0)

        row1 = QHBoxLayout()
        row1.setContentsMargins(0, 10, 0, 10)
        row1.setSpacing(0)
        lbl1 = QLabel("切换 macOS 主题")
        lbl1.setStyleSheet("font: 11px 'Microsoft YaHei UI'; color: #1f2329;")
        row1.addWidget(lbl1)
        row1.addStretch()
        self.switch = ToggleSwitch(
            checked=(self.theme == "macos"),
            on_change=self.on_theme_toggle
        )
        row1.addWidget(self.switch)
        card_layout.addLayout(row1)

        card_layout.addWidget(self._divider())
        card_layout.addWidget(ClickableRow("检查更新", self.on_check_update))
        card_layout.addWidget(self._divider())
        card_layout.addWidget(ClickableRow("下载 DeepSeek Harness", self.on_download_harness))

        layout.addWidget(card)
        layout.addStretch()

        footer = QHBoxLayout()
        footer.setContentsMargins(0, 0, 0, 0)
        footer.setSpacing(8)
        footer.addStretch()

        gh_pix = render_svg_to_pixmap(GITHUB_SVG, 20)
        gh_btn = QLabel()
        gh_btn.setPixmap(gh_pix)
        gh_btn.setFixedSize(20, 20)
        gh_btn.setCursor(Qt.PointingHandCursor)
        gh_btn.mousePressEvent = lambda e: open_with_browser("https://github.com/Gle-Res")
        footer.addWidget(gh_btn, 0, Qt.AlignVCenter)

        copyright_lbl = QLabel("© 2026 Gle-Res")
        copyright_lbl.setStyleSheet("font: 10px 'Microsoft YaHei UI'; color: #8f959e;")
        footer.addWidget(copyright_lbl, 0, Qt.AlignVCenter)

        footer.addStretch()
        layout.addLayout(footer)

        self._center()

    def showEvent(self, event):
        super().showEvent(event)
        try:
            hwnd = int(self.winId())
            GWL_EXSTYLE = -20
            WS_EX_TOOLWINDOW = 0x00000080
            WS_EX_APPWINDOW = 0x00040000
            user32 = ctypes.windll.user32
            style = user32.GetWindowLongW(hwnd, GWL_EXSTYLE)
            style = (style & ~WS_EX_APPWINDOW) | WS_EX_TOOLWINDOW
            user32.SetWindowLongW(hwnd, GWL_EXSTYLE, style)
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOZORDER = 0x0004
            SWP_FRAMECHANGED = 0x0020
            user32.SetWindowPos(hwnd, 0, 0, 0, 0, 0, SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_FRAMECHANGED)
        except Exception:
            pass

    def _divider(self):
        line = QFrame()
        line.setFixedHeight(1)
        line.setStyleSheet("background: #F0F1F3; border: none;")
        return line

    def _center(self):
        screen = QApplication.primaryScreen().availableGeometry()
        self.move(
            screen.center().x() - self.width() // 2,
            screen.center().y() - self.height() // 2,
        )

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self._drag_pos = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag_pos and e.buttons() & Qt.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag_pos)

    def mouseReleaseEvent(self, e):
        self._drag_pos = None

    def _msg(self, icon, title, text, buttons=QMessageBox.Ok):
        box = QMessageBox(None)
        box.setWindowIcon(app_icon())
        box.setWindowFlags(Qt.Dialog | Qt.WindowTitleHint | Qt.WindowCloseButtonHint)
        box.setIcon(icon)
        box.setWindowTitle(title)
        box.setText(text)
        box.setStandardButtons(buttons)
        res = box.exec()
        if self.isVisible():
            self.raise_()
            self.activateWindow()
        return res

    def on_theme_toggle(self, value):
        self.theme = "macos" if value else "windows"
        save_theme(self.theme)
        self._msg(QMessageBox.Information, "提示", "主题已切换，刷新 DeepSeek 页面即可生效。")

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
                ans = self._msg(
                    QMessageBox.Question,
                    "发现新版本",
                    f"发现新版本 {remote}\n当前版本：{cur}\n\n{data.get('intro', '')}\n\n是否前往 GitHub 下载？",
                    QMessageBox.Yes | QMessageBox.No,
                )
                if ans == QMessageBox.Yes:
                    open_with_browser(f"https://github.com/Gle-Res/DeepSeek/releases/tag/{remote}")
            else:
                self._msg(QMessageBox.Information, "检查更新", f"当前已是最新版本（{cur}）")
        except Exception as e:
            self._msg(QMessageBox.Critical, "检查更新失败", str(e))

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
    app = QApplication(sys.argv)
    app.setWindowIcon(app_icon())

    # 单实例：先尝试连接已有服务
    socket = QLocalSocket()
    socket.connectToServer(SERVER_NAME)
    if socket.waitForConnected(300):
        # 通知已有实例把窗口提到前台
        socket.write(b"show")
        socket.flush()
        socket.waitForBytesWritten(300)
        socket.disconnectFromServer()
        sys.exit(0)

    # 没有已有实例，启动服务
    server = QLocalServer()
    QLocalServer.removeServer(SERVER_NAME)
    server.listen(SERVER_NAME)

    w = SettingsWindow()

    def on_new_connection():
        client = server.nextPendingConnection()
        if client:
            client.readAll()
            client.disconnectFromServer()
        w.show()
        w.raise_()
        w.activateWindow()

    server.newConnection.connect(on_new_connection)

    w.show()
    sys.exit(app.exec())
