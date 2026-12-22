"""拾日 · 个人事务与记账管理系统

从文件末尾的启动入口读起。App 管理窗口和登录状态，Page 管理两种业务页面，
Database 负责数据持久化，ui.py 提供可复用的界面样式。
"""

import sqlite3
import sys
import tkinter as tk
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox

from database import Database
from page import Page
from ui import BG, DEEP, INK, JADE, LINE, MINT, MUTED, WHITE
from ui import Field, button, font, icon, label, landscape, setup_theme


class App:
    """一个应用只创建一个 Tk 根窗口，切换账号时替换窗口内的组件。"""

    def __init__(self, root, folder):
        self.root = root
        self.folder = folder
        self.db = None
        self.timer = None
        setup_theme(root)
        root.title("拾日  ·  个人事务与记账管理系统")
        # 用户直接点窗口的关闭按钮时，也要释放数据库连接。
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.login_screen()

    def resize(self, login):
        """按屏幕可用空间调整初始尺寸，给标题栏和任务栏留出位置。"""
        screen_w = self.root.winfo_screenwidth()
        screen_h = self.root.winfo_screenheight()
        if self.root.state() == "zoomed":
            self.root.state("normal")
        self.root.resizable(True, True)
        if login:
            height = max(480, min(560, screen_h - 95))
            width = min(920, screen_w - 28, int(height * 1.7))
            self.root.minsize(width, height)
        else:
            width = max(940, min(1160, screen_w - 48))
            height = max(552, min(748, screen_h - 98))
            self.root.minsize(940, 552)
        x, y = max(0, (screen_w - width) // 2), max(0, (screen_h - height) // 2 - 20)
        self.root.geometry(f"{width}x{height}+{x}+{y}")
        self.root.resizable(not login, not login)
        return width, height

    def login_screen(self):
        """左侧为品牌插画，右侧共用一套账号输入框，注册成功即进入主页。"""
        width, height = self.resize(login=True)
        self.name = tk.StringVar()
        self.password = tk.StringVar()

        cover_width = int(width * 0.48)
        cover = tk.Canvas(self.root, width=cover_width, height=height, highlightthickness=0)
        cover.pack(side="left")
        cover.picture = landscape(cover_width, height)
        cover.create_image(0, 0, anchor="nw", image=cover.picture)
        cover.create_image(40, 58, anchor="w", image=icon("logo", size=42))
        cover.create_text(95, 57, anchor="w", text="拾日", fill=DEEP, font=font(30, True))
        cover.create_text(41, 109, anchor="w", text="个人事务与记账管理系统",
                          fill=DEEP, font=font(18))

        panel = tk.Frame(self.root, bg=WHITE)
        panel.pack(side="left", fill="both", expand=True)
        form = tk.Frame(panel, bg=WHITE)
        form.place(relx=0.5, rely=0.5, anchor="center", relwidth=0.74)
        label(form, "欢迎回来", 28, bold=True).pack(anchor="w")
        label(form, "登录本地账号，查看日程和收支。", color=MUTED).pack(anchor="w", pady=(7, 14))

        for title, variable, symbol in [("用户名", self.name, "user"), ("密码", self.password, "lock")]:
            label(form, title, bold=True).pack(anchor="w", pady=(17, 7))
            field = Field(form, variable, "请输入" + title, symbol, password=symbol == "lock", height=46)
            field.pack(fill="x")
            field.entry.bind("<Return>", lambda event: self.login())
            if symbol == "user":
                field.entry.focus_set()
        button(form, "登  录", self.login, "Primary", padding=(0, 12)).pack(fill="x", pady=(29, 15))
        signup = tk.Frame(form, bg=WHITE)
        signup.pack()
        label(signup, "还没有账号？", color=MUTED).pack(side="left")
        button(signup, "注册并登录", lambda: self.login(True), "Soft",
               padding=(10, 5)).pack(side="left", padx=(5, 0))

    def login(self, register=False):
        """先验证账号，成功后再销毁登录表单，输入有误时方便用户修改。"""
        name = self.name.get().strip()
        try:
            self.db = Database.login(self.folder, name, self.password.get(), register)
        except (ValueError, OSError, sqlite3.Error) as error:
            messagebox.showwarning("账号", str(error), parent=self.root)
            return
        self.password.set("")
        for widget in self.root.winfo_children():
            widget.destroy()
        self.resize(login=False)
        self.workspace(name)
        self.timer = self.root.after(500, self.remind)

    def workspace(self, name):
        """两个页面只创建一次，切换时保留各自的筛选条件和未保存的输入。"""
        bar = tk.Frame(self.root, bg=WHITE, height=64)
        bar.pack(fill="x")
        bar.pack_propagate(False)
        tk.Frame(self.root, bg=LINE, height=1).pack(fill="x")
        label(bar, "", image=icon("logo", size=35)).pack(side="left", padx=(27, 9))
        label(bar, "拾日", 23, DEEP, True).pack(side="left", padx=(0, 34))

        body = tk.Frame(self.root, bg=BG)
        body.pack(fill="both", expand=True, padx=24, pady=(16, 18))
        self.pages, self.nav = {}, {}
        self.current_table = None
        for table, title, symbol in [("tasks", "待办与日程", "tasks"), ("bills", "收支记账", "wallet")]:
            self.pages[table] = Page(body, self.db, table)
            self.pages[table].place(relwidth=1, relheight=1)
            tab = tk.Frame(bar, bg=WHITE)
            tab.pack(side="left", fill="y", padx=6)
            line = tk.Frame(tab, height=3)
            line.pack(side="bottom", fill="x", padx=9)
            # 将本轮循环的 table 绑定为默认参数，避免两个按钮都指向最后一页。
            nav = button(tab, title, lambda key=table: self.switch(key), symbol=symbol,
                         padding=(14, 9))
            nav.pack(expand=True)
            self.nav[table] = (nav, line, symbol)

        button(bar, "退出登录", self.logout, symbol="exit").pack(side="right", padx=(4, 16))
        short_name = name if len(name) <= 10 else name[:9] + "…"
        label(bar, "  " + short_name, 14, INK, True, image=icon("user", JADE, 32, MINT),
              compound="left").pack(side="right")
        tk.Frame(bar, bg=LINE, width=1, height=22).pack(side="right", padx=17)
        button(bar, "备份数据", self.backup, symbol="backup").pack(side="right")
        self.switch("tasks")

    def switch(self, table):
        if self.current_table == table:
            return
        # 隐藏页仍保留在窗口中，切换时无需重新映射整棵控件树。
        if self.current_table is not None:
            previous = self.pages[self.current_table]
            focus = self.root.focus_get()
            if focus and str(focus).startswith(str(previous) + "."):
                self.nav[table][0].focus_set()
        self.current_table = table
        for key, page in self.pages.items():
            active = key == table
            nav, line, symbol = self.nav[key]
            line.config(bg=JADE if active else WHITE)
            nav.config(style="Soft.TButton" if active else "Plain.TButton",
                       image=icon(symbol, JADE if active else MUTED))
            page.active = active
            if active:
                page.place_configure(width="", height="", relwidth=1, relheight=1)
                page.tkraise()
            elif page.winfo_ismapped():
                page.freeze_size()
            else:
                page.after_idle(page.freeze_size)

    def remind(self):
        """用 Tk 的事件队列轮询，避免 sleep 阻塞界面或跨线程操作 SQLite。"""
        self.timer = self.root.after(10_000, self.remind)
        tasks = self.db.due(datetime.now())
        if tasks:
            self.root.bell()
            messagebox.showinfo("事务提醒", "\n".join(tasks), parent=self.root)

    def backup(self):
        folder = filedialog.askdirectory(title="选择备份目录", parent=self.root)
        if folder:
            try:
                self.db.backup(folder)
                messagebox.showinfo("备份", "当前账号的数据已备份。", parent=self.root)
            except (ValueError, OSError, sqlite3.Error) as error:
                messagebox.showerror("备份失败", str(error), parent=self.root)

    def end_session(self):
        """先取消轮询再关连接，防止旧账号的回调在退出后访问已关闭的数据库。"""
        if self.timer is not None:
            self.root.after_cancel(self.timer)
            self.timer = None
        if self.db is not None:
            self.db.conn.close()
            self.db = None

    def logout(self):
        self.end_session()
        for widget in self.root.winfo_children():
            widget.destroy()
        self.pages.clear()
        self.nav.clear()
        self.login_screen()

    def close(self):
        self.end_session()
        self.root.destroy()


if __name__ == "__main__":
    # 源码运行时使用项目目录，PyInstaller 打包后使用 EXE 所在目录。
    # 两种启动方式都不依赖用户打开终端时所在的工作目录。
    program = sys.executable if getattr(sys, "frozen", False) else __file__
    root = tk.Tk()
    App(root, Path(program).resolve().parent / "data")
    root.mainloop()
