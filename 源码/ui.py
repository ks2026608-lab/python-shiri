"""可复用的界面组件。这里只负责外观和交互，不读写数据库。"""

from pathlib import Path
import tkinter as tk
from tkinter import font as tkfont, ttk

from PIL import Image, ImageDraw, ImageOps, ImageTk


# 颜色集中定义，表格、表单、统计图沿用同一套语义。
BG = "#f1f5f4"
WHITE = "#ffffff"
INK = "#182f30"
MUTED = "#637779"
LINE = "#e2eae8"
JADE = "#087868"
DEEP = "#075c50"
MINT = "#e5f5ef"
ORANGE = "#bc6a22"
CORAL = "#c45742"
BLUE = "#3e719c"


def font(size=14, bold=False):
    """Tk 的负字号表示像素，便于和图标、输入框高度一起控制。"""
    return (FAMILY, -size, "bold" if bold else "normal")


def label(parent, text, size=14, color=INK, bold=False, bg=WHITE, **options):
    return tk.Label(parent, text=text, font=font(size, bold), fg=color, bg=bg,
                    bd=0, padx=0, pady=0, **options)


# 坐标基于 24 × 24 画布。用少量线条描述图标，避免不同电脑的符号字体缺字。
_LINES = {
    "plus": [[12, 5, 12, 19], [5, 12, 19, 12]],
    "check": [[5, 12, 10, 17, 19, 7]],
    "tasks": [[3, 6, 5, 8, 9, 4], [12, 6, 21, 6], [3, 16, 5, 18, 9, 14], [12, 16, 21, 16]],
    "calendar": [[7, 2, 7, 7], [17, 2, 17, 7], [3, 10, 21, 10], [7, 15, 10, 15]],
    "clock": [[12, 6, 12, 12, 16, 14]],
    "income": [[18, 6, 6, 18], [6, 7, 6, 18, 17, 18]],
    "cost": [[6, 18, 18, 6], [7, 6, 18, 6, 18, 17]],
    "import": [[12, 2, 12, 15], [6, 9, 12, 15, 18, 9], [3, 14, 3, 20, 21, 20, 21, 14]],
    "export": [[12, 15, 12, 2], [6, 8, 12, 2, 18, 8], [3, 14, 3, 20, 21, 20, 21, 14]],
    "backup": [[3, 6, 3, 18], [21, 6, 21, 18]],
    "exit": [[10, 4, 4, 4, 4, 20, 10, 20], [10, 12, 21, 12], [16, 7, 21, 12, 16, 17]],
    "edit": [[4, 16, 16, 4, 20, 8, 8, 20, 3, 21, 4, 16], [13, 7, 17, 11]],
    "chart": [[4, 4, 4, 20, 21, 20], [9, 11, 9, 16], [14, 5, 14, 16], [19, 8, 19, 16]],
    "wallet": [[3, 9, 3, 6, 17, 3, 17, 7], [20, 12, 15, 12, 15, 16, 20, 16]],
    "lock": [[7, 10, 7, 8], [17, 10, 17, 8], [12, 14, 12, 17]],
}


def icon(name, color=JADE, size=18, disk=None):
    """先大尺寸绘制再缩小，消除斜线锯齿。同一种图标给多条记录共用。"""
    key = (name, color, size, disk)
    if key in _images:
        return _images[key]
    image = Image.new("RGBA", (96, 96))
    draw = ImageDraw.Draw(image)
    if name == "logo":
        # 桌面、窗口标题栏和页面共用同一图案，源图由 assets/make_icon.py 生成。
        with Image.open(Path(__file__).parent / "assets" / "shiri.png") as logo:
            image = logo.convert("RGBA")
    elif name == "calendar":
        draw.rounded_rectangle((12, 19, 84, 84), 11, outline=color, width=7)
    elif name == "wallet":
        draw.rounded_rectangle((9, 26, 86, 85), 11, outline=color, width=7)
    elif name in ("clock", "empty", "done"):
        draw.ellipse((7, 7, 89, 89), outline=color, width=7, fill=color if name == "done" else None)
        if name == "done":
            name, color = "check", WHITE
    elif name == "backup":
        draw.ellipse((9, 9, 87, 38), outline=color, width=7)
        for y in (32, 56):
            draw.arc((9, y, 87, y + 30), 0, 180, fill=color, width=7)
    elif name == "user":
        draw.ellipse((27, 8, 69, 50), outline=color, width=7)
        draw.arc((10, 57, 86, 114), 180, 360, fill=color, width=7)
    elif name == "lock":
        draw.arc((25, 6, 71, 56), 180, 360, fill=color, width=7)
        draw.rounded_rectangle((14, 37, 82, 85), 10, outline=color, width=7)
    for points in _LINES.get(name, []):
        draw.line([v * 4 for v in points], color, 7, joint="curve")
    if disk:
        # 图标外留出一圈浅色底，便于快速识别收支类型和概览指标。
        badge = Image.new("RGBA", (168, 168))
        ImageDraw.Draw(badge).ellipse((0, 0, 167, 167), fill=disk)
        badge.alpha_composite(image, (36, 36))
        image = badge
    _images[key] = ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS))
    return _images[key]


def landscape(width, height, banner=False):
    """同一幅插画用于登录页和横幅。横幅左侧渐变留给动态文字。"""
    if not banner:
        return ImageTk.PhotoImage(ImageOps.fit(_lake, (width, height)))
    image = ImageOps.fit(_lake, (width, height), centering=(0.5, 0.45))
    fade = Image.linear_gradient("L").rotate(90).resize((width, height))
    fade = fade.point(lambda x: max(0, min(255, (x - 58) * 1.9)))
    image = Image.composite(image, Image.new("RGB", image.size, "#dff2eb"), fade)
    mask = Image.new("L", (width * 2, height * 2))
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, width * 2, height * 2), radius=30, fill=255)
    image.putalpha(mask.resize(image.size, Image.Resampling.LANCZOS))
    return ImageTk.PhotoImage(image)


def _tile(fill, border, radius, outside):
    """让 ttk 平铺大块纯色中心，同时保留原尺寸的圆角和边框。"""
    # Tk 会平铺边框内的像素。留足中心区域，避免大卡片按 2×2 像素反复绘制。
    side = 2 * (radius + 1) + (256 if outside == BG else 48)
    image = Image.new("RGB", (side * 4, side * 4), outside)
    ImageDraw.Draw(image).rounded_rectangle(
        (0, 0, side * 4 - 1, side * 4 - 1), radius * 4, fill, border, width=4)
    photo = ImageTk.PhotoImage(image.resize((side, side), Image.Resampling.LANCZOS))
    # ttk 内部只保存图片名称，Python 端也要持有引用，否则图片会被回收。
    _images[str(photo)] = photo
    return photo


def setup_theme(root):
    """创建整个应用共用的样式。必须在 Tk 主窗口创建后调用。"""
    global FAMILY, _images, _lake
    families = set(tkfont.families(root))
    FAMILY = next((f for f in ("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC",
                                "Noto Sans CJK SC") if f in families), "Arial")
    _images = {}
    # 打包后 __file__ 指向解包目录，素材随程序读取，用户数据则保存在 EXE 旁。
    with Image.open(Path(__file__).with_name("assets") / "lake.png") as source:
        _lake = source.convert("RGB")
    style = ttk.Style(root)
    style.theme_use("clam")
    style.configure(".", font=font(), background=WHITE, foreground=INK)
    root.configure(bg=BG)

    # 自定义的只是边框和背景，焦点、Tab 导航、按钮空格触发等仍由 ttk 处理。
    def surface(name, fill, border, states=(), radius=8, outside=WHITE):
        kind = name.split(".")[-1]
        tile = name + ".surface"
        variants = [(state, _tile(bg, edge, radius, outside)) for state, bg, edge in states]
        # 底图变大不能改变控件的最小尺寸，仍用原来的宽高申请布局。
        minimum = 2 * radius + 4
        style.element_create(tile, "image", _tile(fill, border, radius, outside),
                             *variants, border=radius + 1, padding=0, sticky="nsew",
                             width=minimum, height=minimum)
        layout = {"sticky": "nsew"}
        if kind != "TFrame":
            control = kind[1:]
            layout["children"] = [(control + ".padding", {"sticky": "nsew", "children": [
                (control + ".label", {"sticky": "nsew"})
            ]})]
        style.layout(name, [(tile, layout)])

    surface("Card.TFrame", WHITE, LINE, radius=15, outside=BG)
    surface("Field.TFrame", WHITE, "#ccd9d7", [("focus", WHITE, JADE)])
    for name, bg, edge, fg, hover in [
        ("Primary", JADE, JADE, WHITE, DEEP),
        ("Soft", MINT, MINT, JADE, "#d4eee4"),
        ("Plain", WHITE, WHITE, MUTED, "#f0f5f4"),
        ("Outline", WHITE, LINE, INK, "#f3f8f7"),
        ("Danger", "#fff3f0", "#fff3f0", CORAL, "#ffe6e0"),
    ]:
        key = name + ".TButton"
        surface(key, bg, edge, [("active", hover, hover), ("focus", bg, "#54ad9c")])
        style.configure(key, foreground=fg, font=font(14, name == "Primary"),
                        anchor="center", padding=(11, 7), width=0)
    surface("Choice.TRadiobutton", "#f3f6f6", "#f3f6f6",
            [("selected focus", MINT, JADE), ("selected", MINT, "#9bd4c4"),
             ("focus", WHITE, JADE), ("active", "#eaf0ee", LINE)])
    style.configure("Choice.TRadiobutton", font=font(), foreground=MUTED,
                    anchor="center", padding=(5, 7), width=0)
    style.map("Choice.TRadiobutton", foreground=[("selected", JADE)])

    style.layout("Treeview", [("Treeview.treearea", {"sticky": "nsew"})])
    style.configure("Treeview", background=WHITE, fieldbackground=WHITE, rowheight=46,
                    foreground=INK, borderwidth=0, font=font(), indent=0)
    style.map("Treeview", background=[("selected", "#d9f1e9")],
              foreground=[("selected", DEEP)])
    style.configure("Treeview.Heading", background="#f2f6f5", foreground=MUTED,
                    font=font(13, True), borderwidth=0, relief="flat", padding=(0, 8))
    style.map("Treeview.Heading", background=[("active", "#f2f6f5")])
    # 默认树形列表会为展开箭头预留空间，这里的列表只有一级，直接显示图标即可。
    style.layout("Treeview.Item", [("Treeitem.padding", {"sticky": "nsew", "children": [
        ("Treeitem.image", {"side": "left", "sticky": ""}),
        ("Treeitem.text", {"sticky": "nsew"}),
    ]})])
    style.configure("Treeview.Item", padding=(9, 0))
    style.configure("Vertical.TScrollbar", arrowsize=12, background="#cedbd8",
                    troughcolor="#f6f9f8", borderwidth=0, gripcount=0)
    root.iconphoto(True, icon("logo", size=64))


def scrollable_tree(parent, **options):
    """表格和滚动条共用一个容器。记录不足一屏时隐藏滚动条。"""
    body = tk.Frame(parent, bg=WHITE)
    body.pack(fill="both", expand=True)
    body.columnconfigure(0, weight=1)
    body.rowconfigure(0, weight=1)
    tree = ttk.Treeview(body, selectmode="browse", **options)
    tree.grid(row=0, column=0, sticky="nsew")
    scroll = ttk.Scrollbar(body, orient="vertical", command=tree.yview)

    visible = False

    def sync_scroll(start, end):
        nonlocal visible
        scroll.set(start, end)
        needed = float(start) > 0 or float(end) < 1
        if needed == visible:
            return
        visible = needed
        if needed:
            scroll.grid(row=0, column=1, sticky="ns")
        else:
            scroll.grid_remove()

    tree.configure(yscrollcommand=sync_scroll)
    return tree


def button(parent, text, command, style="Plain", symbol=None, **options):
    """图标配文字，保留按钮本身的键盘操作。"""
    if symbol:
        color = {"Primary": WHITE, "Soft": JADE, "Outline": INK}.get(style, MUTED)
        options.update(image=icon(symbol, color), compound="left")
        text = "  " + text
    control = ttk.Button(parent, text=text, command=command, style=style + ".TButton", **options)
    control.bind("<Return>", lambda event: control.invoke())
    return control


class Field(ttk.Frame):
    """带焦点边框、可选图标和提示文字的单行输入框。"""

    def __init__(self, parent, variable, hint="", symbol=None, password=False, height=38):
        super().__init__(parent, style="Field.TFrame", height=height, width=70)
        self.pack_propagate(False)
        if symbol:
            label(self, "", image=icon(symbol, MUTED)).pack(side="left", padx=(9, 0))
        self.entry = tk.Entry(self, textvariable=variable, show="*" if password else "",
                              relief="flat", bd=0, highlightthickness=0, width=1, fg=INK,
                              insertbackground=JADE, bg=WHITE, font=font(14), selectbackground=JADE)
        if password:
            self.reveal = button(self, "显示", self.toggle_password, padding=(8, 4))
            self.reveal.pack(side="right", padx=(0, 6))
        self.entry.pack(side="left", fill="x", expand=True, padx=(7 if symbol else 11, 8))
        # 提示文字覆盖在 Entry 上，不写入 StringVar，保存和筛选时不会混入数据。
        prompt = label(self.entry, hint, color="#839391", cursor="xterm")
        prompt.bind("<Button-1>", lambda event: self.entry.focus_set())
        self.bind("<Button-1>", lambda event: self.entry.focus_set())

        def sync_hint(*_):
            focused = self.focus_get() == self.entry
            if focused != self.instate(["focus"]):
                self.state(["focus" if focused else "!focus"])
            if hint and not variable.get() and not focused:
                prompt.place(x=0, rely=0.5, anchor="w")
            else:
                prompt.place_forget()

        self.entry.bind("<FocusIn>", sync_hint)
        self.entry.bind("<FocusOut>", sync_hint)
        trace = variable.trace_add("write", sync_hint)
        self.bind("<Destroy>", lambda event: variable.trace_remove("write", trace))
        sync_hint()

    def toggle_password(self):
        hidden = bool(self.entry.cget("show"))
        self.entry.config(show="" if hidden else "*")
        self.reveal.config(text="隐藏" if hidden else "显示")
