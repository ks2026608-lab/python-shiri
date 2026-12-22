"""待办页和记账页。两个页面共享列表、表单、筛选和 CSV 操作。"""

import sqlite3
import tkinter as tk
from datetime import date
from tkinter import filedialog, messagebox, ttk

from database import check_date
from report import show_report
from ui import BG, BLUE, CORAL, DEEP, INK, JADE, LINE, MINT, MUTED, ORANGE, WHITE
from ui import Field, button, font, icon, label, landscape, scrollable_tree


# 这也是旧版 CSV 的列顺序。界面显示顺序可以调整，但读写文件时要保持一致。
TASK_HEADERS = ["日期", "类型", "事项", "状态", "提醒 HH:MM"]
BILL_HEADERS = ["日期", "类型", "分类", "金额（元）", "备注"]


class Overview(tk.Frame):
    """概览只使用列表已经查出的记录，保证统计范围和当前筛选条件一致。"""

    def __init__(self, parent, tasks):
        super().__init__(parent, bg=BG, height=120)
        self.tasks = tasks
        self.pack_propagate(False)
        self.banner = tk.Canvas(self, width=310, highlightthickness=0, bg=BG)
        self.banner.pack(side="left", fill="y", padx=(0, 16))
        self.banner.bind("<Configure>", self.draw_banner)
        self.banner_size = None
        self.caption = ""
        stats = ttk.Frame(self, style="Card.TFrame", padding=(12, 10))
        stats.pack(side="left", fill="both", expand=True)

        if tasks:
            metrics = [("未完成", "clock", ORANGE, "#fff1de"), ("已完成", "done", JADE, MINT),
                       ("完成率", "chart", BLUE, "#eaf2fb")]
        else:
            metrics = [("收入（元）", "income", JADE, MINT), ("支出（元）", "cost", CORAL, "#ffede7"),
                       ("结余（元）", "wallet", BLUE, "#eaf2fb")]
        self.values = []
        for i, (text, symbol, color, bg) in enumerate(metrics):
            # 三列等宽，短分隔线仅用来区分相邻指标。
            stats.columnconfigure(i * 2, weight=1, uniform="metric")
            if i:
                tk.Frame(stats, width=1, height=45, bg=LINE).grid(row=0, column=i * 2 - 1)
            group = tk.Frame(stats, bg=WHITE)
            group.grid(row=0, column=i * 2)
            label(group, "", image=icon(symbol, color, 42, bg)).grid(row=0, column=0,
                                                                      rowspan=2, padx=(0, 12))
            label(group, text, 13, MUTED).grid(row=0, column=1, sticky="w")
            value = label(group, "", 24, INK, True)
            value.grid(row=1, column=1, sticky="w")
            self.values.append(value)
        stats.rowconfigure(0, weight=1)

    def draw_banner(self, event):
        """画布尺寸变化时再裁剪插画，普通的数据刷新只需要更新文字。"""
        size = (event.width, event.height)
        if size == self.banner_size:
            return
        self.banner_size = size
        canvas = self.banner
        canvas.picture = landscape(event.width, event.height, banner=True)
        canvas.delete("all")
        canvas.create_image(0, 0, image=canvas.picture, anchor="nw")
        canvas.create_text(23, event.height / 2 - 14, anchor="w", fill=DEEP,
                           text="日程概览" if self.tasks else "收支概览", font=font(23, True))
        canvas.create_text(24, event.height / 2 + 18, anchor="w", fill=DEEP,
                           text=self.caption, font=font(13), tags="scope")

    def update_rows(self, rows, period):
        if self.tasks:
            done = sum(row[4] == "已完成" for row in rows)
            rate = done / len(rows) if rows else 0
            values = (str(len(rows) - done), str(done), f"{rate:.0%}")
            scope = period or "全部日期"
            self.caption = f"{scope}   ·   {len(rows)} 项"
        else:
            # 收支都是正数，方向由类型决定，先汇总到分再做减法。
            income = sum(round(row[4] * 100) for row in rows if row[2] == "收入")
            cost = sum(round(row[4] * 100) for row in rows if row[2] == "支出")
            values = [f"{v / 100:,.2f}" for v in (income, cost, income - cost)]
            scope = period or "全部月份"
            self.caption = f"{scope}   ·   {len(rows)} 笔"
        self.banner.itemconfigure("scope", text=self.caption)
        for widget, value in zip(self.values, values):
            widget.config(text=value, font=font(24 if len(value) <= 8 else 17, True))


class Page(tk.Frame):
    """一个 Page 只操作一张表。数据库主键同时作为 Treeview 的行标识。"""

    def __init__(self, parent, db, table):
        super().__init__(parent, bg=BG)
        self.db = db
        self.table = table
        self.tasks = table == "tasks"
        self.headers = TASK_HEADERS if self.tasks else BILL_HEADERS
        self.noun = "事务" if self.tasks else "账目"
        # period 是已生效的筛选条件，filter 是用户正在输入的内容。
        self.period = "" if self.tasks else date.today().strftime("%Y-%m")
        self.filter = tk.StringVar(value=self.period)
        self.inputs = [tk.StringVar() for _ in self.headers]
        self.edit_id = None

        self.columnconfigure(0, weight=1)
        self.rowconfigure(1, weight=1)
        self.overview = Overview(self, self.tasks)
        self.overview.grid(row=0, column=0, columnspan=2, sticky="ew", pady=(0, 16))
        self.build_list()
        self.build_editor()
        # 两个页面叠放时，Tab 键只遍历当前页能看见的输入框和按钮。
        self.active = False
        focus_check = self.register(self.can_focus)
        children = list(self.winfo_children())
        while children:
            widget = children.pop()
            children.extend(widget.winfo_children())
            if isinstance(widget, (tk.Entry, ttk.Button, ttk.Radiobutton, ttk.Treeview, ttk.Scrollbar)):
                widget.configure(takefocus=focus_check)
        self.layout_size = None
        self.bind("<Configure>", self.adapt)
        self.refresh()

    def can_focus(self, path):
        widget = self.nametowidget(path)
        if not self.active or not widget.winfo_viewable():
            return False
        if isinstance(widget, tk.Entry):
            return str(widget.cget("state")) != "disabled"
        return not widget.instate(["disabled"])

    def freeze_size(self):
        """后台页固定在当前大小，拖动窗口只需调整前台页。"""
        if not self.active and self.winfo_width() > 1:
            self.place_configure(relwidth=0, relheight=0, width=self.winfo_width(),
                                 height=self.winfo_height())

    def adapt(self, event):
        """小屏幕压缩装饰区，优先给可操作的表单和列表留空间。"""
        narrow = event.width < 1000
        # 连续拖动时只在布局参数真的改变后才重排控件。
        height = max(78, min(120, event.height - 400))
        compact = event.height < 520
        layout_size = (narrow, height, compact)
        if self.layout_size == layout_size:
            return
        self.layout_size = layout_size
        if not self.active:
            self.after_idle(self.freeze_size)
        self.columnconfigure(1, minsize=302 if narrow else 334)
        self.overview.banner.config(width=252 if narrow else 310)
        self.overview.config(height=height)
        self.editor.config(padding=(19, 12 if compact else 20))

    def build_list(self):
        """列表卡片依次容纳标题、筛选栏、可滚动表格和操作提示。"""
        card = ttk.Frame(self, style="Card.TFrame", padding=(18, 16, 18, 12))
        card.grid(row=1, column=0, sticky="nsew", padx=(0, 16))
        head = tk.Frame(card, bg=WHITE)
        head.pack(fill="x")
        label(head, "事务清单" if self.tasks else "收支明细", 18, bold=True).pack(side="left")
        button(head, "导出 CSV", self.export_data, symbol="export").pack(side="right")
        button(head, "导入 CSV", self.import_data, symbol="import").pack(side="right")

        bar = tk.Frame(card, bg=WHITE)
        bar.pack(fill="x", pady=(12, 17))
        hint = "YYYY-MM-DD" if self.tasks else "YYYY-MM"
        search = Field(bar, self.filter, hint, "calendar", height=36)
        search.config(width=150)
        search.pack(side="left")
        search.entry.bind("<Return>", lambda event: self.search())
        button(bar, "筛选", self.search, "Outline").pack(side="left", padx=8)
        self.today_button = button(bar, "今天" if self.tasks else "本月", self.current)
        self.today_button.pack(side="left", padx=(5, 3))
        self.all_button = button(bar, "全部", self.all_rows)
        self.all_button.pack(side="left")
        if not self.tasks:
            button(bar, "月度报表", self.monthly, "Soft", "chart").pack(side="right")

        footer = tk.Frame(card, bg=WHITE)
        footer.pack(side="bottom", fill="x", pady=(12, 0))
        self.info = label(footer, "", 13, MUTED)
        self.info.pack(side="left")
        hint = "点击圆圈切换完成状态" if self.tasks else "选中记录后可在右侧编辑"
        label(footer, hint, 13, MUTED).pack(side="right")
        tk.Frame(card, height=1, bg=LINE).pack(side="bottom", fill="x", pady=(12, 0))

        # #0 是图标列，其余列按名称读取。displaycolumns 只改变视觉顺序。
        order = [2, 1, 0, 4, 3] if self.tasks else [2, 1, 0, 3, 4]
        self.tree = scrollable_tree(card, columns=self.headers, displaycolumns=order, height=3)
        self.tree.column("#0", width=41, minwidth=41, stretch=False, anchor="center")
        widths = [105, 62, 95, 78, 83] if self.tasks else [105, 58, 74, 103, 80]
        for index, (col, width) in enumerate(zip(self.headers, widths)):
            anchor = "w" if index == 2 else "center"
            title = "提醒" if col == "提醒 HH:MM" else col
            self.tree.heading(col, text=title, anchor=anchor)
            self.tree.column(col, width=width, minwidth=width, anchor=anchor,
                             stretch=index == 2 or (not self.tasks and index == 4))

        self.tree.tag_configure("stripe", background="#f8faf9")
        self.tree.tag_configure("已完成", foreground=MUTED)
        self.tree.bind("<<TreeviewSelect>>", self.load_row)
        self.tree.bind("<Escape>", lambda event: self.reset_form())
        if self.tasks:
            self.tree.bind("<Button-1>", self.click_status)
            self.tree.bind("<space>", self.toggle)

        self.empty = tk.Frame(self.tree.master, bg=WHITE)
        symbol = "calendar" if self.tasks else "wallet"
        label(self.empty, "", image=icon(symbol, JADE, 54, MINT)).pack()
        self.empty_title = label(self.empty, "", 16, bold=True)
        self.empty_title.pack(pady=(10, 4))
        self.empty_hint = label(self.empty, "", 13, MUTED)
        self.empty_hint.pack()

    def build_editor(self):
        """表单按填写习惯排版，字段仍按 headers 中的固定下标绑定变量。"""
        self.editor = ttk.Frame(self, style="Card.TFrame", padding=19)
        self.editor.grid(row=1, column=1, sticky="nsew")
        self.editor.columnconfigure(0, weight=1)
        head = tk.Frame(self.editor, bg=WHITE)
        head.grid(row=0, column=0, sticky="ew")
        self.title = label(head, "", 18, bold=True)
        self.title.pack(side="left")
        self.reset = button(head, "重置", self.reset_form, padding=(6, 4))
        self.reset.pack(side="right")

        # 用四个等比例可伸缩的间隔适应不同窗口高度，控件本身保持固定高度。
        groups = []
        for i in range(1, 5):
            self.editor.rowconfigure(i, weight=1)
            group = tk.Frame(self.editor, bg=WHITE)
            group.grid(row=i, column=0, sticky="ew")
            groups.append(group)

        def field(parent, index, title, hint, symbol=None):
            label(parent, title).pack(anchor="w", pady=(0, 5))
            control = Field(parent, self.inputs[index], hint, symbol)
            control.pack(fill="x")
            control.entry.bind("<Return>", lambda event: self.save())
            control.entry.bind("<Escape>", lambda event: self.reset_form())

        def options(parent, index, choices):
            label(parent, self.headers[index]).pack(anchor="w", pady=(0, 5))
            line = tk.Frame(parent, bg=WHITE)
            line.pack(fill="x")
            for col, text in enumerate(choices):
                line.columnconfigure(col, weight=1, uniform="pair")
                choice = ttk.Radiobutton(line, text=text, value=text, variable=self.inputs[index],
                                         style="Choice.TRadiobutton")
                choice.grid(row=0, column=col, sticky="ew", padx=(0, 4) if col == 0 else (4, 0))

        options(groups[0], 1, ("待办", "日程") if self.tasks else ("支出", "收入"))
        if self.tasks:
            field(groups[1], 2, "事项", "输入事项内容")
            dates = tk.Frame(groups[2], bg=WHITE)
            times = tk.Frame(groups[2], bg=WHITE)
            # 日期比 HH:MM 更长，窄窗口也应完整显示 10 位日期。
            groups[2].columnconfigure(0, weight=1, minsize=150)
            groups[2].columnconfigure(1, weight=1, minsize=110)
            dates.grid(row=0, column=0, sticky="ew", padx=(0, 10))
            times.grid(row=0, column=1, sticky="ew")
            field(dates, 0, "日期", "YYYY-MM-DD", "calendar")
            field(times, 4, "提醒（选填）", "HH:MM", "clock")
            options(groups[3], 3, ("未完成", "已完成"))
        else:
            field(groups[1], 0, "日期", "YYYY-MM-DD", "calendar")
            category = tk.Frame(groups[2], bg=WHITE)
            amount = tk.Frame(groups[2], bg=WHITE)
            category.pack(side="left", fill="x", expand=True, padx=(0, 12))
            amount.pack(side="left", fill="x", expand=True)
            field(category, 2, "分类", "如餐饮、交通")
            field(amount, 3, "金额（元）", "0.00")
            field(groups[3], 4, "备注（选填）", "填写备注")

        actions = tk.Frame(self.editor, bg=WHITE)
        actions.grid(row=5, column=0, sticky="ew")
        self.delete_button = button(actions, "删除", self.remove, "Danger", padding=(13, 10))
        self.submit = button(actions, "", self.save, "Primary", padding=(12, 10))
        self.submit.pack(side="right", fill="x", expand=True)

    def refresh(self):
        """重新查询并刷新列表、统计和默认表单，始终从同一份查询结果渲染。"""
        rows = self.db.rows(self.table, self.period)
        self.tree.delete(*self.tree.get_children())
        for index, (key, *values) in enumerate(rows):
            if self.tasks:
                tag = values[3]
                image = icon("done", JADE, 20) if tag == "已完成" else icon("empty", "#89a5a1", 20)
            else:
                tag = values[1]
                values[3] = f"{values[3]:.2f}"
                image = (icon("income", JADE, 26, MINT) if tag == "收入" else
                         icon("cost", CORAL, 26, "#ffede7"))
            tags = (tag, "stripe") if index % 2 else (tag,)
            self.tree.insert("", "end", iid=str(key), values=values, image=image, tags=tags)

        if rows:
            self.empty.place_forget()
        else:
            self.empty_title.config(text=f"暂无{self.noun}记录")
            hint = "可切换至全部，或在右侧添加记录" if self.period else f"在右侧添加第一条{self.noun}"
            self.empty_hint.config(text=hint)
            self.empty.place(relx=0.5, rely=0.57, anchor="center")

        self.overview.update_rows(rows, self.period)
        self.info.config(text=f"共 {len(rows)} 条记录")
        active = "Soft.TButton"
        normal = "Plain.TButton"
        self.today_button.config(style=active if self.period == self.today() else normal)
        self.all_button.config(style=normal if self.period else active)
        self.reset_form()

    def form_mode(self, key=None):
        """是否有主键决定新增或更新，避免选中旧记录后误新增一条副本。"""
        self.edit_id = key
        self.title.config(text=("编辑" if key else "新增") + self.noun)
        self.reset.config(text="取消编辑" if key else "重置")
        self.submit.config(text="  保存修改" if key else "  添加" + self.noun,
                           image=icon("check" if key else "plus", WHITE), compound="left")
        if key:
            self.delete_button.pack(side="left", padx=(0, 9))
        else:
            self.delete_button.pack_forget()

    def reset_form(self):
        self.tree.selection_remove(*self.tree.selection())
        self.form_mode()
        # 选定日期后新增事务沿用该日。非本月的账单默认填所选月的第一天。
        day = date.today().isoformat()
        if self.tasks and self.period:
            day = self.period
        elif self.period and self.period != day[:7]:
            day = self.period + "-01"
        defaults = [day, "待办", "", "未完成", ""] if self.tasks else [day, "支出", "", "", ""]
        for var, value in zip(self.inputs, defaults):
            var.set(value)

    def load_row(self, event):
        if self.tree.selection():
            key = self.tree.selection()[0]
            self.form_mode(key)
            # 按列名读取字符串，保留分类名或事项开头的 0。
            for var, col in zip(self.inputs, self.headers):
                var.set(self.tree.set(key, col))

    def today(self):
        return date.today().strftime("%Y-%m-%d" if self.tasks else "%Y-%m")

    def current(self):
        self.filter.set(self.today())
        self.search()

    def all_rows(self):
        self.filter.set("")
        self.search()

    def search(self):
        """先验证，再应用筛选条件，错误输入不会清空当前列表。"""
        value = self.filter.get().strip()
        try:
            pattern = "%Y-%m-%d" if self.tasks else "%Y-%m"
            self.period = check_date(value, pattern) if value else ""
            self.filter.set(self.period)
            self.refresh()
        except ValueError as error:
            messagebox.showwarning("筛选", str(error), parent=self)

    def monthly(self):
        try:
            month = self.filter.get().strip() or self.today()
            show_report(self, self.db, check_date(month, "%Y-%m"))
        except ValueError as error:
            messagebox.showwarning("月报", str(error), parent=self)
        except ImportError:
            messagebox.showwarning("月报", "请先安装 matplotlib。", parent=self)

    def save(self):
        """with 确保保存成功才提交，输入有误时保留表单供用户修改。"""
        values = [var.get() for var in self.inputs]
        try:
            with self.db.conn:
                self.db.save(self.table, values, self.edit_id)
            # 用户把日期改到了其他月份或日期时，跟随记录切换筛选范围。
            if self.period:
                day = check_date(values[0].strip())
                self.period = day if self.tasks else day[:7]
            self.filter.set(self.period)
            self.refresh()
        except ValueError as error:
            messagebox.showwarning("输入有误", str(error), parent=self)
        except sqlite3.Error as error:
            messagebox.showerror("保存失败", str(error), parent=self)

    def remove(self):
        if self.edit_id and messagebox.askyesno("删除", "确定删除选中的记录吗？", parent=self):
            try:
                self.db.delete(self.table, self.edit_id)
                self.refresh()
            except sqlite3.Error as error:
                messagebox.showerror("删除失败", str(error), parent=self)

    def click_status(self, event):
        # 只拦截图标列，其他区域继续使用 Treeview 原有的选中行为。
        key = self.tree.identify_row(event.y)
        if key and self.tree.identify_column(event.x) == "#0":
            self.toggle(key=key)
            return "break"

    def toggle(self, event=None, key=None):
        """鼠标点圆圈或键盘按空格，都只更新该条事务的完成状态。"""
        if key is None and self.tree.selection():
            key = self.tree.selection()[0]
        if key:
            try:
                self.db.toggle_task(key)
            except sqlite3.Error as error:
                messagebox.showerror("更新失败", str(error), parent=self)
                return "break"
            # 只替换这一行的状态和图标，保留滚动位置及右侧尚未提交的输入。
            done = self.tree.set(key, "状态") == "未完成"
            status = "已完成" if done else "未完成"
            picture = icon("done", JADE, 20) if done else icon("empty", "#89a5a1", 20)
            stripe = ("stripe",) if self.tree.index(key) % 2 else ()
            self.tree.set(key, "状态", status)
            self.tree.item(key, image=picture, tags=(status, *stripe))
            if self.edit_id == key:
                self.inputs[3].set(status)
            self.overview.update_rows(self.db.rows(self.table, self.period), self.period)
        return "break"

    def import_data(self):
        path = filedialog.askopenfilename(filetypes=[("CSV", "*.csv")], parent=self)
        if path:
            try:
                count = self.db.import_csv(self.table, self.headers, path)
                self.all_rows()
                messagebox.showinfo("导入", f"新增了 {count} 条记录。", parent=self)
            except (OSError, ValueError, sqlite3.Error) as error:
                messagebox.showerror("导入失败", str(error), parent=self)

    def export_data(self):
        path = filedialog.asksaveasfilename(defaultextension=".csv", filetypes=[("CSV", "*.csv")],
                                            parent=self)
        if path:
            try:
                self.db.export_csv(self.table, self.headers, self.period, path)
            except (OSError, sqlite3.Error) as error:
                messagebox.showerror("导出失败", str(error), parent=self)
