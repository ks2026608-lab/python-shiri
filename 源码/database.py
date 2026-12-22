"""本地存储层。账号、事务和账目保存在同一个账号专属的 SQLite 文件中。"""

import csv
import hashlib
import secrets
import sqlite3
from datetime import datetime
from pathlib import Path


def check_date(value, pattern="%Y-%m-%d"):
    """先解析以排除无效日期，再统一补零，保证字符串排序和按前缀查询正确。"""
    try:
        return datetime.strptime(value, pattern).strftime(pattern)
    except ValueError:
        raise ValueError("请按 YYYY-MM-DD 填写日期，按 YYYY-MM 填写月份。")


class Database:
    """每次登录只打开一个账号的连接，退出时由 App.end_session 关闭。"""

    # SQL 参数占位符只能代替值。表名和字段名从这份固定映射取得。
    FIELDS = {
        "tasks": "day, kind, title, status, reminder",
        "bills": "day, kind, category, amount, note",
    }

    def __init__(self, path):
        self.path = Path(path)
        self.conn = sqlite3.connect(path)
        # 首次注册时建表，已有账号沿用原表。notified 是内部标志，不显示也不导出。
        self.conn.executescript("""
            CREATE TABLE IF NOT EXISTS account (salt BLOB, password_hash BLOB);
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY, day TEXT, kind TEXT, title TEXT, status TEXT,
                reminder TEXT, notified INTEGER DEFAULT 0
            );
            CREATE TABLE IF NOT EXISTS bills (
                id INTEGER PRIMARY KEY, day TEXT, kind TEXT, category TEXT,
                amount REAL, note TEXT
            );
        """)

    @classmethod
    def login(cls, folder, name, password, register=False):
        """注册与登录共用同一套文件命名和密码派生规则，兼容已存在的账号。"""
        if not name or not password.strip():
            raise ValueError("请输入用户名和密码。")
        # 账号名的摘要只用于生成合法且稳定的文件名，数据库文件本身没有加密。
        folder.mkdir(parents=True, exist_ok=True)
        path = folder / (hashlib.sha256(name.encode()).hexdigest() + ".db")
        if register and path.exists():
            raise ValueError("用户名已存在。")
        if not register and not path.exists():
            raise ValueError("请先注册。")
        db = cls(path)
        # 新账号生成随机盐，即便两人密码一样，保存的摘要也会不同。
        # 老账号必须读取原来的盐并使用相同的迭代次数，才能比较两次计算的结果。
        if register:
            salt = secrets.token_bytes(16)
        else:
            account = db.conn.execute("SELECT salt, password_hash FROM account").fetchone()
            if account is None:
                db.conn.close()
                raise ValueError("账号信息不完整，请检查数据文件或恢复备份。")
            salt, stored = account
        digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)
        if register:
            with db.conn:
                db.conn.execute("INSERT INTO account VALUES (?, ?)", (salt, digest))
        elif not secrets.compare_digest(stored, digest):
            db.conn.close()
            raise ValueError("密码错误。")
        return db

    def backup(self, folder):
        """使用 SQLite 自带的在线备份接口，保留所有表且避免覆盖旧备份。"""
        target = Path(folder) / self.path.name
        if target.exists():
            raise ValueError("该目录已存在同名文件，请选择空文件夹。")
        copy = sqlite3.connect(target)
        try:
            self.conn.backup(copy)
        finally:
            copy.close()

    def due(self, now):
        """找出今天已到时间、尚未完成且未提醒的事务。"""
        # 时间以 HH:MM 保存，按字符串比较即可。用 <= 也能补上今天启动前的提醒。
        rows = self.conn.execute("""
            SELECT id, reminder, title FROM tasks
            WHERE day=? AND status='未完成' AND reminder!=''
            AND reminder<=? AND notified=0 ORDER BY reminder
        """, (now.strftime("%Y-%m-%d"), now.strftime("%H:%M"))).fetchall()
        # 先记下已提醒的主键，再返回弹窗内容，下一轮轮询不会重复取到它们。
        with self.conn:
            self.conn.executemany("UPDATE tasks SET notified=1 WHERE id=?",
                                  [(row[0],) for row in rows])
        return [f"{time}  {title}" for _, time, title in rows]

    def rows(self, table, period):
        """返回主键和五个可编辑字段。主键用于定位记录，不参与 CSV 导出。"""
        # 日期前缀既能筛选某一天，也能筛选整个月。空前缀加 % 即查询全部。
        columns = self.FIELDS[table]
        return self.conn.execute(
            f"SELECT id, {columns} FROM {table} WHERE day LIKE ? ORDER BY day DESC, id DESC",
            (period + "%",)
        ).fetchall()

    def save(self, table, values, row_id=None):
        """校验五个字段，并按主键是否存在决定新增还是修改。

        本方法不单独提交事务，由调用者决定提交范围。页面一次保存一条，
        CSV 导入则整批提交，任意一行出错都可以回滚。
        """
        fields = self.FIELDS[table]
        day, kind, name, *other = [v.strip() for v in values]
        day = check_date(day)
        if not name:
            raise ValueError("请填写事项或分类。")
        if table == "tasks":
            status, reminder = other
            if reminder:
                try:
                    reminder = datetime.strptime(reminder, "%H:%M").strftime("%H:%M")
                except ValueError:
                    raise ValueError("提醒时间请填 24 小时制，例如 14:30，或留空。")
            if kind not in ("待办", "日程") or status not in ("未完成", "已完成"):
                raise ValueError("事务类型或状态有误。")
            data = (day, kind, name, status, reminder)
        else:
            # 收入和支出均录入正数，收支方向由 kind 区分。
            amount, note = other
            try:
                amount = round(float(amount), 2)
            except ValueError:
                raise ValueError("金额应为数字。")
            if kind not in ("收入", "支出") or not 0 < amount < float("inf"):
                raise ValueError("请选择收入或支出，并输入正数金额。")
            data = (day, kind, name, amount, note)

        # 这里只拼接固定字段名和占位符，用户输入的值由 SQLite 参数绑定。
        if row_id is None:
            marks = ",".join("?" for _ in data)
            self.conn.execute(f"INSERT INTO {table} ({fields}) VALUES ({marks})", data)
        else:
            assignments = ", ".join(field + "=?" for field in fields.split(", "))
            if table == "tasks":
                # 只修改标题或状态时保留提醒标志。日期或提醒时间变动才重新计时。
                assignments += ", notified=CASE WHEN day=? AND reminder=? THEN notified ELSE 0 END"
                data += (day, reminder)
            self.conn.execute(f"UPDATE {table} SET {assignments} WHERE id=?", (*data, row_id))

    def delete(self, table, row_id):
        """先检查目标表，再按主键删除。同名事项不受影响。"""
        if table not in self.FIELDS:
            raise ValueError("未知的数据表。")
        with self.conn:
            self.conn.execute(f"DELETE FROM {table} WHERE id=?", (row_id,))

    def toggle_task(self, row_id):
        """直接在数据库中切换状态，无需提交右侧表单里尚未保存的内容。"""
        with self.conn:
            self.conn.execute("""
                UPDATE tasks SET status = CASE status
                    WHEN '未完成' THEN '已完成' ELSE '未完成' END
                WHERE id=?
            """, (row_id,))

    def report(self, month):
        """按收支方向和分类分组，分别计算各类金额，最大的分类排在最前面。"""
        return self.conn.execute("""
            SELECT kind, category, SUM(amount) FROM bills
            WHERE day LIKE ? GROUP BY kind, category ORDER BY kind, SUM(amount) DESC
        """, (month + "%",)).fetchall()

    def import_csv(self, table, headers, path):
        """首行验证表头，其余行与表单共用 save 的校验规则，默认追加记录。"""
        with open(path, encoding="utf-8-sig", newline="") as file, self.conn:
            reader = csv.reader(file)
            header = next(reader, None)
            # 最初版本的事务表只有四列，遇到旧文件时自动补一个空提醒时间。
            old_format = table == "tasks" and header == headers[:-1]
            if not old_format and header != headers:
                raise ValueError("表头不匹配，请参考本页导出的 CSV。")
            count = 0
            for row in reader:
                if row:
                    if old_format:
                        row.append("")
                    if len(row) != len(headers):
                        raise ValueError("CSV 列数有误。")
                    try:
                        self.save(table, row)
                    except ValueError as error:
                        raise ValueError(f"CSV 第 {reader.line_num} 行：{error}") from error
                    count += 1
            return count

    def export_csv(self, table, headers, period, path):
        """只导出当前筛选结果。带 BOM 的 UTF-8 方便 Excel 识别中文表头。"""
        with open(path, "w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(headers)
            for row in self.rows(table, period):
                writer.writerow(row[1:])
