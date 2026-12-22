"""月度报表。将数据库的分类汇总转换成两张环形图和可滚动明细。"""

import tkinter as tk
from tkinter import messagebox, ttk

from ui import BG, CORAL, INK, JADE, MUTED, WHITE, icon, label, scrollable_tree


def show_report(parent, db, month):
    """月报始终只统计指定月份。没有记录时无需加载绘图库。"""
    rows = db.report(month)
    if not rows:
        messagebox.showinfo("月报", "这个月还没有收支记录。", parent=parent)
        return

    # 延迟导入，减少首次打开登录窗口的等待时间。
    from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
    from matplotlib.figure import Figure

    groups = {kind: [(name, amount) for k, name, amount in rows if k == kind]
              for kind in ("收入", "支出")}
    totals = {kind: round(sum(amount for _, amount in items), 2) for kind, items in groups.items()}
    balance = totals["收入"] - totals["支出"]

    win = tk.Toplevel(parent)
    win.title(f"{month}  ·  月度报表")
    win.configure(bg=BG)
    win.transient(parent.winfo_toplevel())
    win.minsize(780, 474)
    height = max(474, min(630, win.winfo_screenheight() - 94))
    x = parent.winfo_rootx() + (parent.winfo_width() - 860) // 2
    y = max(20, (win.winfo_screenheight() - height) // 2 - 16)
    win.geometry(f"860x{height}+{max(0, x)}+{y}")
    win.bind("<Escape>", lambda event: win.destroy())
    heading = tk.Frame(win, bg=BG)
    heading.pack(fill="x", padx=25, pady=20)
    label(heading, f"{month}   月度报表", 21, INK, True, BG).pack(side="left")
    label(heading, f"本月结余   ¥ {balance:,.2f}", 18, JADE if balance >= 0 else CORAL,
          True, BG).pack(side="right")

    panels = tk.Frame(win, bg=BG)
    panels.pack(fill="both", expand=True, padx=18, pady=(0, 19))
    panels.rowconfigure(0, weight=1)
    for column, (kind, items) in enumerate(groups.items()):
        panels.columnconfigure(column, weight=1, uniform="half")
        card = ttk.Frame(panels, style="Card.TFrame", padding=17)
        card.grid(row=0, column=column, sticky="nsew", padx=6)
        color = JADE if kind == "收入" else CORAL
        label(card, f"{kind}   ¥ {totals[kind]:,.2f}", 17, color, True).pack(anchor="w")
        if not items:
            label(card, f"本月暂无{kind}", 15, MUTED).pack(expand=True)
            continue

        # 百分比放在明细列里，避免很多小扇区的文字相互覆盖。
        colors = [color, "#eab068", "#6c9dc2", "#9988c2", "#77bdb2", "#d7879c", "#8daba0"]
        figure = Figure(figsize=(3, 2.05), dpi=100, facecolor=WHITE)
        axes = figure.add_axes((0, 0, 1, 1))
        axes.pie([value for _, value in items], colors=colors, startangle=90,
                 counterclock=False, wedgeprops={"width": 0.32, "edgecolor": WHITE})
        canvas = FigureCanvasTkAgg(figure, master=card)
        canvas.draw()
        canvas.get_tk_widget().pack(fill="x", pady=5)

        details = scrollable_tree(card, columns=("金额（元）", "占比"), height=2)
        details.heading("#0", text="分类", anchor="w")
        details.column("#0", width=115)
        for col, width in [("金额（元）", 115), ("占比", 65)]:
            details.heading(col, text=col)
            details.column(col, width=width, anchor="center")
        for i, (name, amount) in enumerate(items):
            details.insert("", "end", text=" " + name, image=icon("empty", colors[i % len(colors)], 15),
                           values=(f"{amount:,.2f}", f"{amount / totals[kind]:.1%}"))
