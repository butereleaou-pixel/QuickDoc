
# -*- coding: utf-8 -*-
"""
quick-doc 在线文档管理器 (v7)
- 端口: 8900
- 管理员: admin（唯一管理账号，/admin 管理用户）
- 普通用户: 由管理员在 /admin 页面创建
- 列表支持 共享(shared) / 私有(private)，创建时可指定，已创建的通过 ⋯ 菜单一键切换
- 文档支持 Markdown、代码块复制、全文复制、公开分享链接
- ⋯ 菜单动态挂载到 <body>，不受任何祖先 overflow/transform 影响
- v7 新增：文档正文若含 ≥2 个 h2/h3，自动在顶部生成可点击跳转的目录
"""

import json
import os
import secrets
import sqlite3
from datetime import datetime
from functools import wraps

from flask import (
    Flask, request, redirect, url_for, render_template_string,
    session, flash, abort
)
from werkzeug.security import generate_password_hash, check_password_hash
import markdown as md
from markdown.extensions.toc import TocExtension

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "docs.db")

app = Flask(__name__)
app.secret_key = os.environ.get("QUICKDOC_SECRET_KEY") or secrets.token_hex(32)

ADMIN_USERNAME = "admin"


# ----------------------------
# 国际化（i18n）：中文为默认语言，English 可选
# 每个 key 对应 (中文, English)
# ----------------------------
DEFAULT_LANG = "zh"
SUPPORTED_LANGS = ("zh", "en")

TRANSLATIONS = {
    # ---- 通用 ----
    "common.cancel": ("取消", "Cancel"),
    "common.save": ("保存", "Save"),
    "common.view": ("查看", "View"),
    "common.edit": ("编辑", "Edit"),
    "common.delete": ("删除", "Delete"),
    "common.create": ("创建", "Create"),
    "common.confirm": ("确定", "OK"),
    "common.untitled_doc": ("未命名文档", "Untitled document"),
    "common.untitled_table": ("未命名表格", "Untitled table"),
    "common.admin": ("管理员", "Admin"),
    "common.user": ("普通用户", "User"),

    # ---- 顶栏 ----
    "app.tagline": ("在线文档", "Online docs"),
    "nav.current_user": ("当前用户", "Signed in as"),
    "nav.new_doc": ("新建文档", "New document"),
    "nav.admin": ("管理", "Admin"),
    "nav.logout": ("退出", "Sign out"),
    "lang.zh": ("中文", "ZH"),
    "lang.en": ("EN", "EN"),

    # ---- 侧栏 ----
    "sidebar.lists": ("List 列表", "Lists"),
    "sidebar.count_unit": ("个", "items"),
    "sidebar.count_unit_one": ("个", "item"),
    "sidebar.new_folder_placeholder": ("新建列表名称", "New list name"),
    "sidebar.more_actions": ("更多操作", "More actions"),
    "sidebar.no_docs": ("暂无文档", "No documents"),
    "sidebar.no_folders": ("还没有任何列表", "No lists yet"),
    "sidebar.delete_doc_confirm": ("确认删除该文档？", "Delete this document?"),
    "sidebar.delete_doc_short": ("删", "Del"),
    "folder.private": ("私有", "Private"),
    "folder.shared": ("共享", "Shared"),
    "folder.unfiled": ("未归档", "Unfiled"),
    "folder.private_opt": ("🔒 私有（仅自己可见）", "🔒 Private (only me)"),
    "folder.shared_opt": ("🌐 共享（所有人可见）", "🌐 Shared (everyone)"),
    "folder_opt.private": ("（私有）", " (private)"),
    "folder_opt.shared": ("（共享）", " (shared)"),
    "folder_opt.unfiled": ("（未归档）", "(unfiled)"),
    "folder_opt.delete_confirm": ("确认删除该列表？列表下的文档会变为未归档，不会被删除。",
                                  "Delete this list? Its documents become unfiled, not deleted."),
    "menu.set_private": ("🔒 设为私有", "🔒 Set private"),
    "menu.set_shared": ("🌐 设为共享", "🌐 Set shared"),
    "menu.edit_folder": ("✏️ 编辑列表", "✏️ Edit list"),
    "menu.delete_folder": ("🗑 删除列表", "🗑 Delete list"),
    "kind.table_badge": ("表", "Table"),
    "kind.table": ("表格", "Table"),

    # ---- 分享弹窗 / 复制 ----
    "share.title": ("🔗 分享链接", "🔗 Share link"),
    "share.hint": ("点击「确定」复制链接到剪切板：", "Click \"OK\" to copy the link to the clipboard:"),
    "share.copied_alert": ("已复制分享链接到剪切板：", "Share link copied to clipboard:"),
    "copy.button": ("复制", "Copy"),
    "copy.done": ("已复制", "Copied"),
    "copy.full": ("📋 复制全文", "📋 Copy all"),
    "copy.full_done": ("已复制全文", "Copied"),

    # ---- 目录 ----
    "toc.title": ("目录", "Contents"),

    # ---- 文档阅读页 ----
    "doc.folder": ("所属列表", "List"),
    "doc.updated_at": ("更新于", "Updated"),
    "doc.share": ("🔗 分享", "🔗 Share"),
    "doc.edit_table": ("✏️ 编辑表格", "✏️ Edit table"),
    "html.open_new": ("↗ 新窗口打开", "↗ Open in new window"),
    "html.edit_source": ("编辑源码", "Edit source"),
    "html.sandbox_note": ("沙箱渲染：脚本可运行，但无法访问本站数据",
                          "Sandboxed: scripts run but cannot access this site's data"),
    "html.chars": ("%s 字符", "%s chars"),
    "html.chars_js": ("{chars} 字符", "{chars} chars"),

    # ---- Markdown 编辑器 ----
    "md.title_placeholder": ("文档标题", "Document title"),
    "md.h1": ("一级标题", "Heading 1"),
    "md.h2": ("二级标题", "Heading 2"),
    "md.h3": ("三级标题", "Heading 3"),
    "md.bold": ("粗体", "Bold"),
    "md.italic": ("斜体", "Italic"),
    "md.inline_code": ("行内代码", "Inline code"),
    "md.strike": ("删除线", "Strikethrough"),
    "md.ul": ("无序列表", "Bullet list"),
    "md.ol": ("有序列表", "Numbered list"),
    "md.quote": ("引用", "Quote"),
    "md.codeblock": ("代码块", "Code block"),
    "md.table": ("插入表格", "Insert table"),
    "md.hr": ("分割线", "Divider"),
    "md.link": ("链接", "Link"),
    "md.preview": ("显示/隐藏实时预览", "Show/hide live preview"),
    "md.ul_label": ("• 列表", "• List"),
    "md.ol_label": ("1. 列表", "1. List"),
    "md.preview_label": ("👁 预览", "👁 Preview"),
    "md.source_pane": ("Markdown 源码", "Markdown source"),
    "md.preview_pane": ("实时预览", "Live preview"),
    "md.stat": ("{chars} 字 · {lines} 行", "{chars} chars · {lines} lines"),
    "md.hint": ("⌘/Ctrl + S 保存 · Tab 缩进 · 预览为服务端渲染，所见即最终效果",
                "⌘/Ctrl + S saves · Tab indents · preview is server-rendered, exactly what you get"),
    "md.sel_text": ("文字", "text"),
    "md.sel_link": ("链接文字", "link text"),
    "md.table_snippet": ("| 列1 | 列2 | 列3 |\n|---|---|---|\n|  |  |  |\n|  |  |  |\n",
                         "| Col1 | Col2 | Col3 |\n|---|---|---|\n|  |  |  |\n|  |  |  |\n"),

    # ---- 表格编辑器 ----
    "table.title_placeholder": ("表格标题", "Table title"),
    "table.add_row": ("+ 行", "+ Row"),
    "table.add_col": ("+ 列", "+ Col"),
    "table.header_on": ("表头：开", "Header: on"),
    "table.header_off": ("表头：关", "Header: off"),
    "table.dimensions": ("%s 行 × %s 列", "%s rows × %s cols"),
    "table.dims_js": ("{rows} 行 × {cols} 列", "{rows} rows × {cols} cols"),
    "table.dirty": (" · 未保存", " · unsaved"),
    "table.saved": (" · 已保存", " · saved"),
    "table.del_col": ("删除该列", "Delete this column"),
    "table.new_col_prefix": ("列 ", "Column "),
    "table.default_col1": ("列 1", "Column 1"),
    "table.save_failed": ("保存失败", "Save failed"),
    "table.hint": ("点单元格直接编辑 · Tab 右移 · Enter 下移 · ⌘/Ctrl + S 保存 · 改动会自动保存",
                   "Click a cell to edit · Tab moves right · Enter moves down · ⌘/Ctrl + S saves · changes autosave"),

    # ---- HTML 编辑器 ----
    "html.title_placeholder": ("页面标题", "Page title"),
    "html.source_pane": ("HTML 源码（可写完整文档，含 <style> / <script>）",
                         "HTML source (a full document is fine, incl. <style> / <script>)"),
    "html.preview_pane": ("渲染效果（沙箱隔离）", "Rendered output (sandboxed)"),
    "html.hint": ("⌘/Ctrl + S 保存 · Tab 缩进 · 右侧为真实浏览器渲染结果",
                  "⌘/Ctrl + S saves · Tab indents · the right side shows the real browser rendering"),
    "html.empty_preview": ("在左侧写入 HTML，这里显示渲染结果",
                           "Write HTML on the left; the result shows here"),
    "html.placeholder": ("<!doctype html>\n<html>\n  <body>\n    <h1>Hello</h1>\n  </body>\n</html>",
                         "<!doctype html>\n<html>\n  <body>\n    <h1>Hello</h1>\n  </body>\n</html>"),

    # ---- 新建文档页 ----
    "newdoc.heading": ("新建", "New"),
    "newdoc.choose_kind": ("选择类型", "Choose a type"),
    "newdoc.kind_doc": ("Markdown 文档", "Markdown document"),
    "newdoc.kind_doc_desc": ("写作主力：标题、列表、代码块、表格、自动目录、实时预览",
                             "Main writing mode: headings, lists, code blocks, tables, auto TOC, live preview"),
    "newdoc.kind_table": ("表格", "Table"),
    "newdoc.kind_table_desc": ("网格编辑器：点格直接改，增删行列，自动保存",
                               "Grid editor: click a cell to edit, add/remove rows and columns, autosave"),
    "newdoc.kind_html": ("HTML 页面", "HTML page"),
    "newdoc.kind_html_desc": ("直接写完整 HTML，按真实网页渲染，可含样式与脚本",
                              "Write full HTML and render it as a real page, styles and scripts included"),
    "newdoc.title_label": ("标题", "Title"),
    "newdoc.folder_label": ("所属列表", "List"),

    # ---- 移动文档 ----
    "move.heading": ("移动文档", "Move document"),
    "move.doc_label": ("文档：", "Document:"),
    "move.target_label": ("移动到列表", "Move to list"),
    "move.confirm": ("确认移动", "Move"),

    # ---- 编辑列表 ----
    "folder_edit.heading": ("编辑列表", "Edit list"),
    "folder_edit.name_label": ("列表名称", "List name"),
    "folder_edit.visibility_label": ("可见性", "Visibility"),

    # ---- 用户管理 ----
    "admin.heading": ("⚙ 用户管理", "⚙ User management"),
    "admin.desc": ("仅管理员可见。这里可以创建普通账号、重置密码、删除账号。",
                   "Admins only. Create regular accounts, reset passwords, delete accounts."),
    "admin.new_user": ("新建用户", "New user"),
    "admin.username": ("用户名", "Username"),
    "admin.password": ("密码", "Password"),
    "admin.create": ("+ 创建", "+ Create"),
    "admin.user_list": ("用户列表", "Users"),
    "admin.id": ("ID", "ID"),
    "admin.role": ("角色", "Role"),
    "admin.created_at": ("创建时间", "Created"),
    "admin.actions": ("操作", "Actions"),
    "admin.role_user": ("普通", "User"),
    "admin.new_password": ("新密码", "New password"),
    "admin.reset": ("重置", "Reset"),
    "admin.delete_confirm": ("确认删除用户 %s？", "Delete user %s?"),

    # ---- 登录页 ----
    "login.subtitle": ("在线文档管理器", "Online document manager"),
    "login.username": ("用户名", "Username"),
    "login.password": ("密码", "Password"),
    "login.submit": ("登录", "Sign in"),
    "login.no_account": ("还没有账号？", "No account yet?"),
    "login.apply": ("申请账号", "Request an account"),
    "login.apply_subject": ("QuickDoc 账号申请", "QuickDoc account request"),
    "login.apply_body": (
        "请填写下面的信息：\n\n姓名：\n单位 / 用途：\n期望的用户名：",
        "Please fill in the details below:\n\nName:\nOrganization / purpose:\nUsername you want:",
    ),

    # ---- 页面标题 ----
    "title.login": ("登录", "Sign in"),
    "title.home": ("首页", "Home"),
    "title.new": ("新建", "New"),
    "title.edit_doc": ("编辑文档", "Edit document"),
    "title.edit_table": ("编辑表格", "Edit table"),
    "title.edit_folder": ("编辑列表", "Edit list"),
    "title.move": ("移动文档", "Move document"),
    "title.admin": ("用户管理", "User management"),

    # ---- 首页空状态 ----
    "index.empty_heading": ("还没有文档", "No documents yet"),
    "index.empty_hint": ("点击右上角「+ 新建文档」开始。",
                         "Click \"+ New document\" in the top right to get started."),

    # ---- flash 提示 ----
    "flash.login_ok": ("登录成功", "Signed in"),
    "flash.login_fail": ("用户名或密码错误", "Wrong username or password"),
    "flash.folder_name_required": ("列表名称不能为空", "List name cannot be empty"),
    "flash.folder_created": ("列表创建成功（%s）", "List created (%s)"),
    "flash.folder_updated": ("列表已更新", "List updated"),
    "flash.folder_toggled": ("列表「%s」已切换为 %s", "List \"%s\" switched to %s"),
    "flash.folder_deleted": ("列表已删除，原列表下的文档已移到未归档",
                             "List deleted; its documents moved to unfiled"),
    "flash.doc_created": ("文档已创建", "Document created"),
    "flash.doc_saved": ("文档已保存", "Document saved"),
    "flash.doc_deleted": ("文档已删除", "Document deleted"),
    "flash.doc_moved": ("文档已移动", "Document moved"),
    "flash.username_pwd_required": ("用户名和密码不能为空", "Username and password cannot be empty"),
    "flash.username_exists": ("用户名已存在", "Username already exists"),
    "flash.user_created": ("用户 %s 创建成功", "User %s created"),
    "flash.new_pwd_required": ("新密码不能为空", "New password cannot be empty"),
    "flash.pwd_reset": ("已重置用户 %s 的密码", "Password reset for user %s"),
    "flash.cannot_delete_admin": ("不能删除管理员账号", "The admin account cannot be deleted"),
    "flash.user_deleted": ("用户 %s 已删除", "User %s deleted"),

    # ---- 接口错误 ----
    "api.doc_not_found": ("文档不存在", "Document not found"),
    "api.not_table": ("不是表格文档", "Not a table document"),
    "api.no_permission": ("无编辑权限", "No edit permission"),
    "api.need_one_col": ("至少需要一列", "At least one column is required"),
}


def current_lang():
    """当前语言代码，只可能是 zh / en，默认 zh。"""
    lang = session.get("lang", DEFAULT_LANG)
    return lang if lang in SUPPORTED_LANGS else DEFAULT_LANG


def t(key):
    """按当前语言取译文；key 不存在时原样返回 key，不抛异常。"""
    pair = TRANSLATIONS.get(key)
    if not pair:
        return key
    return pair[1] if current_lang() == "en" else pair[0]


app.jinja_env.globals["t"] = t
app.jinja_env.globals["current_lang"] = current_lang


SAMPLE_TITLE = "欢迎使用 quick-doc"
SAMPLE_CONTENT = """# 欢迎使用 quick-doc

这是你的第一篇文档，我们自动为你创建了它。

## 快速开始

- 左侧是 **列表（List）**，可以折叠，用来组织你的文档
- 点击 **+ 新建文档** 创建新的文档
- 文档支持 **Markdown** 语法
- 代码块右上角悬停会出现「复制」按钮
- 文档标题右侧有「📋 复制全文」按钮
- 列表右侧的 **⋯** 按钮可以切换 共享/私有、编辑、删除

## Markdown 示例

### 代码块

```python
def hello():
    print("Hello, quick-doc!")
```

### 表格

| 功能 | 状态 |
|---|---|
| 登录 | ✅ |
| 文档编辑 | ✅ |
| 代码复制 | ✅ |
| 全文复制 | ✅ |
| 分享链接 | ✅ |

### 引用

> quick-doc，让文档管理更简单。
"""


PASSWORD_HASH_METHOD = "pbkdf2:sha256"


def hash_password(password):
    return generate_password_hash(password, method=PASSWORD_HASH_METHOD)


# ----------------------------
# 数据库
# ----------------------------
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _column_exists(cur, table, column):
    cur.execute("PRAGMA table_info(%s)" % table)
    return any(r[1] == column for r in cur.fetchall())


def init_db():
    conn = get_db()
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin INTEGER NOT NULL DEFAULT 0,
            created_at TEXT NOT NULL DEFAULT ''
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS folders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            owner_id INTEGER NOT NULL,
            created_at TEXT NOT NULL,
            visibility TEXT NOT NULL DEFAULT 'private',
            FOREIGN KEY(owner_id) REFERENCES users(id)
        )
    """)
    cur.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            title TEXT NOT NULL,
            content TEXT NOT NULL DEFAULT '',
            folder_id INTEGER,
            owner_id INTEGER NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY(folder_id) REFERENCES folders(id),
            FOREIGN KEY(owner_id) REFERENCES users(id)
        )
    """)

    if not _column_exists(cur, "users", "is_admin"):
        cur.execute("ALTER TABLE users ADD COLUMN is_admin INTEGER NOT NULL DEFAULT 0")
    if not _column_exists(cur, "users", "created_at"):
        cur.execute("ALTER TABLE users ADD COLUMN created_at TEXT NOT NULL DEFAULT ''")
    if not _column_exists(cur, "folders", "visibility"):
        cur.execute("ALTER TABLE folders ADD COLUMN visibility TEXT NOT NULL DEFAULT 'private'")
    # v8：文档类型 doc(默认,Markdown) / table(网格表格) / html(原生 HTML)
    if not _column_exists(cur, "documents", "kind"):
        cur.execute("ALTER TABLE documents ADD COLUMN kind TEXT NOT NULL DEFAULT 'doc'")
    conn.commit()

    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    users_init = [
        ("admin", "admin123456", 1),
    ]
    for uname, pwd, is_admin in users_init:
        cur.execute("SELECT id FROM users WHERE username=?", (uname,))
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?,?,?,?)",
                (uname, hash_password(pwd), is_admin, now)
            )
    cur.execute("UPDATE users SET is_admin=1 WHERE username=?", (ADMIN_USERNAME,))
    conn.commit()

    admin = cur.execute("SELECT id FROM users WHERE username=?", (ADMIN_USERNAME,)).fetchone()
    admin_id = admin["id"] if admin else 1

    cnt = cur.execute(
        "SELECT COUNT(*) AS c FROM documents WHERE owner_id=?", (admin_id,)
    ).fetchone()["c"]
    if cnt == 0:
        cur.execute(
            "INSERT INTO documents (title, content, folder_id, owner_id, updated_at) VALUES (?,?,?,?,?)",
            (SAMPLE_TITLE, SAMPLE_CONTENT, None, admin_id, now)
        )
    conn.commit()
    conn.close()


# ----------------------------
# 权限辅助
# ----------------------------
def is_admin(user):
    return user is not None and user["username"] == ADMIN_USERNAME


def current_user():
    uid = session.get("user_id")
    if not uid:
        return None
    conn = get_db()
    u = conn.execute("SELECT * FROM users WHERE id=?", (uid,)).fetchone()
    conn.close()
    return u


def login_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        if not session.get("user_id"):
            return redirect(url_for("login", next=request.path))
        return f(*args, **kwargs)
    return wrapper


def admin_required(f):
    @wraps(f)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not is_admin(user):
            abort(403)
        return f(*args, **kwargs)
    return wrapper


def visible_folders(conn, user):
    if is_admin(user):
        return conn.execute("SELECT * FROM folders ORDER BY id DESC").fetchall()
    return conn.execute(
        "SELECT * FROM folders WHERE owner_id=? OR visibility='shared' ORDER BY id DESC",
        (user["id"],)
    ).fetchall()


def can_view_folder(conn, user, folder_id):
    if folder_id is None:
        return None
    f = conn.execute("SELECT * FROM folders WHERE id=?", (folder_id,)).fetchone()
    if not f:
        return None
    if is_admin(user):
        return f
    if f["owner_id"] == user["id"]:
        return f
    if f["visibility"] == "shared":
        return f
    return None


def can_edit_folder(user, folder):
    return is_admin(user) or folder["owner_id"] == user["id"]


def get_accessible_doc(conn, user, doc_id):
    doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    if not doc:
        return None
    if is_admin(user):
        return doc
    if doc["owner_id"] == user["id"]:
        return doc
    if doc["folder_id"]:
        f = conn.execute("SELECT * FROM folders WHERE id=?", (doc["folder_id"],)).fetchone()
        if f and f["visibility"] == "shared":
            return doc
    return None


# ----------------------------
# Markdown 渲染（统一入口，v7 新增）
# ----------------------------
MD_EXTENSIONS = [
    "fenced_code",
    "tables",
    "nl2br",
    TocExtension(toc_depth="2-3", anchorlink=False, permalink=False),
]


def render_markdown(text):
    return md.markdown(text or "", extensions=MD_EXTENSIONS)


# ----------------------------
# 表格文档（kind='table'）
# 正文以 JSON 存储：{"header": True, "cols": [...], "rows": [[...], ...]}
# ----------------------------
MAX_TABLE_ROWS = 200
MAX_TABLE_COLS = 26
DEFAULT_TABLE_ROWS = 6
DEFAULT_TABLE_COLS = 4


def _esc(value):
    return (str(value)
            .replace("&", "&amp;")
            .replace("<", "&lt;")
            .replace(">", "&gt;")
            .replace('"', "&quot;"))


def new_table_content(rows=DEFAULT_TABLE_ROWS, cols=DEFAULT_TABLE_COLS):
    return json.dumps({
        "header": True,
        "cols": ["%s%d" % (t("table.new_col_prefix"), i + 1) for i in range(cols)],
        "rows": [["" for _ in range(cols)] for _ in range(rows)],
    }, ensure_ascii=False)


def load_table(content):
    """把表格文档正文解析成 (cols, rows, header)。坏数据一律回退为空表，不抛异常。"""
    try:
        data = json.loads(content or "{}")
        if not isinstance(data, dict):
            raise ValueError("not dict")
        cols = [str(c) for c in (data.get("cols") or [])][:MAX_TABLE_COLS]
        rows_in = data.get("rows") or []
        header = bool(data.get("header", True))
        if not cols:
            return [t("table.default_col1")], [[""]], header
        width = len(cols)
        rows = []
        for r in rows_in[:MAX_TABLE_ROWS]:
            if not isinstance(r, (list, tuple)):
                continue
            cells = [str(c) for c in r]
            cells = (cells + [""] * width)[:width]
            rows.append(cells)
        if not rows:
            rows = [[""] * width]
        return cols, rows, header
    except Exception:
        return [t("table.default_col1")], [[""]], True


def render_table_html(content):
    """把表格 JSON 渲染成只读的 HTML 表格。"""
    cols, rows, header = load_table(content)
    out = ['<div class="tbl-wrap"><table class="doc-table">']
    if header:
        out.append("<thead><tr>")
        for c in cols:
            out.append("<th>%s</th>" % _esc(c))
        out.append("</tr></thead>")
    out.append("<tbody>")
    for r in rows:
        out.append("<tr>")
        for c in r:
            out.append("<td>%s</td>" % _esc(c).replace("\n", "<br>"))
        out.append("</tr>")
    out.append("</tbody></table></div>")
    return "".join(out)


# ----------------------------
# 模板
# ----------------------------
BASE_HTML = """
<!doctype html>
<html lang="{{ 'zh-CN' if current_lang() == 'zh' else 'en' }}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ title }} · quick-doc</title>
<style>
  :root{
    --bg:#f5f7fb; --card:#ffffff; --line:#e6e9f0;
    --text:#1f2937; --muted:#6b7280; --primary:#4f46e5;
    --primary-hover:#4338ca; --danger:#dc2626; --ok:#059669;
    --radius:12px; --sidebar-w:280px;
  }
  *{box-sizing:border-box}
  html,body{height:100%}
  body{margin:0;font-family:-apple-system,"Segoe UI",Roboto,"Helvetica Neue","Microsoft YaHei",sans-serif;
       background:var(--bg);color:var(--text);line-height:1.6}
  a{color:var(--primary);text-decoration:none}
  a:hover{text-decoration:underline}
  .topbar{background:#fff;border-bottom:1px solid var(--line);padding:10px 20px;
          display:flex;align-items:center;justify-content:space-between;position:sticky;top:0;z-index:20}
  .brand{font-weight:700;font-size:18px;color:var(--primary);letter-spacing:.2px}
  .brand small{color:var(--muted);font-weight:400;font-size:12px;margin-left:6px}
  .layout{display:flex;min-height:calc(100vh - 53px)}
  .sidebar{width:var(--sidebar-w);flex:0 0 var(--sidebar-w);background:#fff;border-right:1px solid var(--line);
           padding:14px;overflow-y:auto;position:sticky;top:53px;height:calc(100vh - 53px)}
  .main{flex:1;padding:24px;overflow-x:auto}
  .card{background:var(--card);border:1px solid var(--line);border-radius:var(--radius);
        padding:20px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
  .btn{display:inline-block;padding:7px 12px;border-radius:8px;border:1px solid var(--line);
       background:#fff;color:var(--text);cursor:pointer;font-size:13px}
  .btn:hover{border-color:#c7cbd6}
  .btn-primary{background:var(--primary);border-color:var(--primary);color:#fff}
  .btn-primary:hover{background:var(--primary-hover)}
  .btn-danger{background:#fff;border-color:#f3c0c0;color:var(--danger)}
  .btn-danger:hover{background:#fff5f5}
  .btn-sm{padding:3px 8px;font-size:12px}
  input,textarea,select{width:100%;padding:9px 12px;border:1px solid var(--line);
        border-radius:8px;font-size:14px;background:#fff;color:var(--text)}
  input:focus,textarea:focus,select:focus{outline:none;border-color:var(--primary)}
  textarea{min-height:420px;font-family:"SFMono-Regular",Consolas,"Liberation Mono",monospace;
           line-height:1.6;resize:vertical}
  label{display:block;font-size:13px;color:var(--muted);margin:10px 0 4px}
  .muted{color:var(--muted);font-size:12px}
  .flash{padding:10px 14px;border-radius:8px;margin-bottom:14px;font-size:14px}
  .flash.error{background:#fef2f2;color:#991b1b;border:1px solid #fecaca}
  .flash.success{background:#ecfdf5;color:#065f46;border:1px solid #a7f3d0}
  .folder-block{margin-bottom:8px;border:1px solid var(--line);border-radius:10px;overflow:hidden}
  .folder-head{display:flex;align-items:center;justify-content:space-between;
        padding:8px 10px;background:#f9fafb;cursor:pointer;user-select:none;gap:6px;position:relative}
  .folder-head:hover{background:#f3f4f6}
  .folder-name{font-size:14px;font-weight:600;color:#374151;display:flex;align-items:center;gap:6px;
               flex:1;min-width:0;overflow:hidden}
  .folder-name .txt{overflow:hidden;text-overflow:ellipsis;white-space:nowrap;min-width:0}
  .caret{display:inline-block;transition:transform .15s;font-size:11px;color:var(--muted);flex-shrink:0}
  .folder-block.collapsed .caret{transform:rotate(-90deg)}
  .folder-block.collapsed .folder-body{display:none}
  .folder-body{padding:6px 8px 10px}
  .folder-actions{display:flex;gap:4px;align-items:center;flex-shrink:0;margin-left:auto}

  .more-btn{
    padding:0 8px;font-size:16px;line-height:1;font-weight:700;letter-spacing:1px;
    height:22px;display:inline-flex;align-items:center;
  }
  .more-menu{
    position:fixed;z-index:99999;
    background:#fff;border:1px solid var(--line);border-radius:8px;
    box-shadow:0 6px 24px rgba(16,24,40,.16);min-width:160px;padding:4px;
    display:block;
  }
  .more-menu button{
    display:block;width:100%;text-align:left;background:transparent;border:none;
    padding:7px 10px;border-radius:6px;font-size:13px;cursor:pointer;color:var(--text);
    font-family:inherit;
  }
  .more-menu button:hover{background:#f3f4f6}
  .more-menu button.danger{color:var(--danger)}
  .more-menu button.danger:hover{background:#fef2f2}
  .more-menu .sep{height:1px;background:var(--line);margin:4px 6px}

  .doc-list{list-style:none;padding:0;margin:0}
  .doc-list li{padding:6px 8px;border-radius:6px;margin-bottom:2px;
        display:flex;justify-content:space-between;align-items:center;gap:8px}
  .doc-list li:hover{background:#f3f4f6}
  .doc-list li a{flex:1;font-size:13px;color:var(--text);overflow:hidden;
        text-overflow:ellipsis;white-space:nowrap}
  .doc-list li.active{background:#eef2ff}
  .doc-list li.active a{color:var(--primary);font-weight:600}
  .doc-actions{display:none;gap:4px}
  .doc-list li:hover .doc-actions{display:flex}
  .empty{color:var(--muted);font-size:13px;padding:6px 0}
  .sidebar-title{font-size:12px;text-transform:uppercase;letter-spacing:.5px;
        color:var(--muted);margin:4px 0 8px;display:flex;justify-content:space-between;align-items:center}
  .md-body{background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:24px 28px}
  .md-body h1,.md-body h2,.md-body h3{border-bottom:1px solid var(--line);padding-bottom:6px}
  .md-body code{background:#f3f4f6;padding:2px 6px;border-radius:4px;font-size:13px}
  .md-body pre{background:#0f172a;color:#e2e8f0;padding:16px;border-radius:10px;overflow:auto;position:relative}
  .md-body pre code{background:transparent;color:inherit;padding:0}
  .md-body blockquote{border-left:4px solid var(--primary);margin:0;padding-left:14px;color:var(--muted)}
  .md-body table{border-collapse:collapse;width:100%}
  .md-body th,.md-body td{border:1px solid var(--line);padding:8px 10px;text-align:left}

  /* v7 table of contents */
  .doc-toc{
    background:#fff;border:1px solid var(--line);border-radius:var(--radius);
    padding:14px 18px;margin-bottom:16px;
  }
  .doc-toc .toc-title{
    font-size:13px;font-weight:700;color:var(--muted);
    letter-spacing:.5px;margin-bottom:8px;
  }
  .doc-toc ul{list-style:none;padding:0;margin:0}
  .doc-toc li{margin:3px 0;line-height:1.5}
  .doc-toc li.toc-lv2{padding-left:18px}
  .doc-toc a{font-size:13px;color:var(--text)}
  .doc-toc a:hover{color:var(--primary);text-decoration:none}
  .doc-toc li.toc-lv1 > a{font-weight:600}

  .actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
  .login-wrap{max-width:380px;margin:80px auto}
  .login-wrap h1{text-align:center;color:var(--primary)}
  .doc-header{display:flex;justify-content:space-between;align-items:flex-start;gap:16px;margin-bottom:16px}
  .doc-header h2{margin:0 0 4px}
  .badge{display:inline-block;padding:2px 8px;border-radius:10px;font-size:11px;font-weight:600;flex-shrink:0}
  .badge-admin{background:#ede9fe;color:#5b21b6}
  .badge-user{background:#e0e7ff;color:#3730a3}
  .badge-shared{background:#dcfce7;color:#166534}
  .badge-private{background:#fef3c7;color:#92400e}

  .md-body pre .code-copy-btn{
    position:absolute;top:8px;right:8px;
    background:rgba(255,255,255,.12);color:#e2e8f0;
    border:1px solid rgba(255,255,255,.25);border-radius:6px;
    padding:3px 10px;font-size:12px;cursor:pointer;
    opacity:0;transition:opacity .15s;
  }
  .md-body pre:hover .code-copy-btn{opacity:1}
  .md-body pre .code-copy-btn.copied{
    background:rgba(16,185,129,.35);border-color:rgba(16,185,129,.7);color:#fff;
  }

  /* ===== v8: editors (Markdown / HTML) ===== */
  .ed-shell{background:#fff;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden}
  .ed-head{padding:14px 18px;border-bottom:1px solid var(--line);display:flex;gap:12px;
           align-items:center;flex-wrap:wrap;background:#fbfcfe}
  .ed-head .grow{flex:1;min-width:200px}
  .ed-head input,.ed-head select{margin:0}
  .ed-toolbar{display:flex;gap:4px;align-items:center;flex-wrap:wrap;
              padding:8px 12px;border-bottom:1px solid var(--line);background:#fff;position:sticky;top:53px;z-index:5}
  .ed-toolbar .tb{border:1px solid transparent;background:transparent;border-radius:6px;
                  padding:5px 9px;font-size:13px;cursor:pointer;color:#374151;line-height:1.2}
  .ed-toolbar .tb:hover{background:#f3f4f6;border-color:var(--line)}
  .ed-toolbar .tb b{font-weight:700}
  .ed-toolbar .tb i{font-style:italic}
  .ed-toolbar .divider{width:1px;height:18px;background:var(--line);margin:0 4px}
  .ed-toolbar .spacer{flex:1}
  .ed-body{display:flex;align-items:stretch;min-height:60vh}
  .ed-pane{flex:1;min-width:0;display:flex;flex-direction:column}
  .ed-pane + .ed-pane{border-left:1px solid var(--line)}
  .ed-pane textarea{flex:1;border:0;border-radius:0;min-height:60vh;padding:18px 20px;
                    font-size:14px;line-height:1.8;resize:none;tab-size:2}
  .ed-pane textarea:focus{outline:none}
  .ed-pane .pane-label{padding:6px 14px;font-size:11px;letter-spacing:.5px;text-transform:uppercase;
                       color:var(--muted);background:#fbfcfe;border-bottom:1px solid var(--line)}
  .ed-preview{padding:20px 24px;overflow-y:auto;max-height:calc(100vh - 190px);flex:1}
  .ed-foot{padding:8px 14px;border-top:1px solid var(--line);display:flex;gap:14px;
           align-items:center;font-size:12px;color:var(--muted);background:#fbfcfe}
  .ed-foot .spacer{flex:1}
  .ed-hint{font-size:12px;color:var(--muted)}
  .ed-body.preview-off .ed-pane.preview{display:none}

  /* ===== v8: table grid editor ===== */
  .tbl-bar{padding:12px 16px;border-bottom:1px solid var(--line);display:flex;
           gap:8px;align-items:center;flex-wrap:wrap;background:#fbfcfe}
  .tbl-bar .grow{flex:1;min-width:180px}
  .tbl-bar input{margin:0}
  .tbl-scroll{overflow:auto;max-height:calc(100vh - 250px);background:#fff}
  table.tbl-grid{border-collapse:separate;border-spacing:0;font-size:13.5px;min-width:100%}
  table.tbl-grid th,table.tbl-grid td{border-right:1px solid var(--line);border-bottom:1px solid var(--line);
        padding:0;min-width:130px;vertical-align:top}
  table.tbl-grid th:first-child,table.tbl-grid td:first-child{border-left:1px solid var(--line)}
  table.tbl-grid thead th{position:sticky;top:0;z-index:2;background:#f3f4f6;font-weight:600}
  table.tbl-grid .rownum{min-width:44px;width:44px;text-align:center;background:#f9fafb;
        color:var(--muted);font-size:12px;vertical-align:middle;border-left:1px solid var(--line)}
  table.tbl-grid .cell{outline:none;padding:8px 10px;min-height:34px;line-height:1.5;
        white-space:pre-wrap;word-break:break-word}
  table.tbl-grid .cell:focus{background:#eef2ff;box-shadow:inset 0 0 0 2px var(--primary)}
  table.tbl-grid thead .cell{font-weight:600;color:#374151}
  table.tbl-grid .colhead{display:flex;align-items:center;gap:4px}
  table.tbl-grid .colhead .cell{flex:1}
  table.tbl-grid .colhead .x{border:0;background:transparent;color:#9ca3af;cursor:pointer;
        font-size:14px;padding:2px 6px;border-radius:4px}
  table.tbl-grid .colhead .x:hover{background:#fee2e2;color:var(--danger)}
  table.tbl-grid tbody tr:hover .rownum{background:#eef2ff;color:var(--primary)}

  /* ===== v8: read-only table view ===== */
  .tbl-wrap{overflow-x:auto;background:#fff;border:1px solid var(--line);border-radius:var(--radius);padding:4px}
  table.doc-table{border-collapse:collapse;width:100%;font-size:14px}
  table.doc-table th,table.doc-table td{border:1px solid var(--line);padding:10px 12px;text-align:left;
        vertical-align:top;line-height:1.6}
  table.doc-table thead th{background:#f6f8fc;font-weight:600;color:#374151;
        position:sticky;top:0;z-index:1}
  table.doc-table tbody tr:nth-child(even){background:#fbfcfe}
  table.doc-table tbody tr:hover{background:#f4f7ff}

  /* ===== v8: HTML document rendering (iframe isolated, real web page) ===== */
  .html-shell{background:#fff;border:1px solid var(--line);border-radius:var(--radius);overflow:hidden}
  .html-bar{padding:8px 14px;border-bottom:1px solid var(--line);display:flex;gap:10px;
            align-items:center;background:#fbfcfe;font-size:12px;color:var(--muted)}
  .html-frame{width:100%;height:calc(100vh - 210px);min-height:420px;border:0;display:block;background:#fff}

  /* ===== v8: typography tweaks ===== */
  .md-body{font-size:15.5px;line-height:1.85;color:#1f2937;max-width:100%}
  .md-body > *{max-width:880px}
  .md-body > .tbl-wrap,.md-body > pre,.md-body > table{max-width:100%}
  .md-body h1{font-size:1.65em;margin:1.4em 0 .6em}
  .md-body h2{font-size:1.32em;margin:1.5em 0 .55em}
  .md-body h3{font-size:1.12em;margin:1.3em 0 .5em}
  .md-body p{margin:.75em 0}
  .md-body ul,.md-body ol{padding-left:1.4em;margin:.7em 0}
  .md-body li{margin:.28em 0}
  .md-body img{max-width:100%;height:auto;border-radius:8px}
  .md-body hr{border:0;border-top:1px solid var(--line);margin:1.8em 0}
  .md-body table:not(.doc-table){border-collapse:collapse;width:100%;font-size:14px;margin:1em 0;
        display:block;overflow-x:auto}
  .md-body table:not(.doc-table) th{background:#f6f8fc}

  .kind-badge{display:inline-block;padding:1px 7px;border-radius:9px;font-size:10.5px;
        font-weight:600;vertical-align:middle;margin-left:6px}
  .kind-doc{background:#e0e7ff;color:#3730a3}
  .kind-table{background:#dcfce7;color:#166534}
  .kind-html{background:#fef3c7;color:#92400e}

  @media (max-width: 820px){
    .layout{flex-direction:column}
    .sidebar{width:100%;flex:none;position:static;height:auto;border-right:none;border-bottom:1px solid var(--line)}
    .main{padding:16px}
    .ed-body{flex-direction:column}
    .ed-pane + .ed-pane{border-left:0;border-top:1px solid var(--line)}
    .ed-preview{max-height:none}
    .html-frame{height:70vh}
  }
</style>
</head>
<body>
{% if user %}
<div class="topbar">
  <div class="brand">⚡ quick-doc <small>{{ t('app.tagline') }}</small></div>
  <div class="actions">
    <span class="muted">{{ t('nav.current_user') }}: {{ user.username }}
      {% if is_admin(user) %}<span class="badge badge-admin">{{ t('common.admin') }}</span>{% else %}<span class="badge badge-user">{{ t('common.user') }}</span>{% endif %}
    </span>
    <a class="btn btn-sm btn-primary" href="{{ url_for('new_doc') }}">+ {{ t('nav.new_doc') }}</a>
    {% if is_admin(user) %}
    <a class="btn btn-sm" href="{{ url_for('admin_home') }}">⚙ {{ t('nav.admin') }}</a>
    {% endif %}
    <a class="btn btn-sm {% if current_lang() == 'zh' %}btn-primary{% endif %}" href="{{ url_for('set_lang', code='zh') }}">{{ t('lang.zh') }}</a>
    <a class="btn btn-sm {% if current_lang() == 'en' %}btn-primary{% endif %}" href="{{ url_for('set_lang', code='en') }}">{{ t('lang.en') }}</a>
    <a class="btn btn-sm" href="{{ url_for('logout') }}">{{ t('nav.logout') }}</a>
  </div>
</div>
{% endif %}

{% if user %}
<div class="layout">
  <aside class="sidebar">
    <div class="sidebar-title">
      <span>{{ t('sidebar.lists') }}</span>
      <span class="muted">{{ folders|length }} {{ t('sidebar.count_unit_one') if folders|length == 1 else t('sidebar.count_unit') }}</span>
    </div>

    <form method="post" action="{{ url_for('new_folder') }}" style="margin-bottom:10px">
      <input name="name" placeholder="{{ t('sidebar.new_folder_placeholder') }}" required>
      <div class="actions" style="margin-top:6px">
        <select name="visibility" style="flex:1">
          <option value="private">{{ t('folder.private_opt') }}</option>
          <option value="shared">{{ t('folder.shared_opt') }}</option>
        </select>
        <button class="btn btn-sm btn-primary" type="submit">+</button>
      </div>
    </form>

    {% if folders %}
      {% for f in folders %}
        {% set docs = docs_by_folder.get(f.id, []) %}
        <div class="folder-block collapsed">
          <div class="folder-head" onclick="toggleFolder(this)">
            <span class="folder-name">
              <span class="caret">▼</span>
              📁 <span class="txt">{{ f.name }}</span>
              {% if f.visibility == 'shared' %}
                <span class="badge badge-shared">{{ t('folder.shared') }}</span>
              {% else %}
                <span class="badge badge-private">{{ t('folder.private') }}</span>
              {% endif %}
            </span>
            <span class="folder-actions">
              <span class="muted">{{ docs|length }}</span>
              {% if is_admin(user) or f.owner_id == user.id %}
              <button type="button" class="btn btn-sm more-btn"
                      onclick="event.stopPropagation(); openMoreMenu(this, {{ f.id }}, '{{ f.visibility }}')"
                      title="{{ t('sidebar.more_actions') }}">⋯</button>
              {% endif %}
            </span>
          </div>
          <div class="folder-body">
            {% if docs %}
              <ul class="doc-list">
              {% for d in docs %}
                <li class="{% if active_doc_id == d.id %}active{% endif %}">
                  <a href="{{ url_for('view_doc', doc_id=d.id) }}">{{ d.title }}{% if d.kind == 'table' %}<span class="kind-badge kind-table">{{ t('kind.table_badge') }}</span>{% elif d.kind == 'html' %}<span class="kind-badge kind-html">HTML</span>{% endif %}</a>
                  <span class="doc-actions">
                    <a class="btn btn-sm" href="{{ url_for('edit_doc', doc_id=d.id) }}">{{ t('common.edit') }}</a>
                    <form method="post" action="{{ url_for('delete_doc', doc_id=d.id) }}"
                          onsubmit="return confirm({{ t('sidebar.delete_doc_confirm')|tojson|forceescape }})" style="display:inline">
                      <button class="btn btn-sm btn-danger" type="submit">{{ t('sidebar.delete_doc_short') }}</button>
                    </form>
                  </span>
                </li>
              {% endfor %}
              </ul>
            {% else %}
              <div class="empty">{{ t('sidebar.no_docs') }}</div>
            {% endif %}
          </div>
        </div>
      {% endfor %}
    {% else %}
      <div class="empty">{{ t('sidebar.no_folders') }}</div>
    {% endif %}

    {% set unfiled = docs_by_folder.get(None, []) %}
    {% if unfiled %}
      <div class="folder-block collapsed">
        <div class="folder-head" onclick="toggleFolder(this)">
          <span class="folder-name"><span class="caret">▼</span>📄 {{ t('folder.unfiled') }}</span>
          <span class="muted">{{ unfiled|length }}</span>
        </div>
        <div class="folder-body">
          <ul class="doc-list">
          {% for d in unfiled %}
            <li class="{% if active_doc_id == d.id %}active{% endif %}">
              <a href="{{ url_for('view_doc', doc_id=d.id) }}">{{ d.title }}{% if d.kind == 'table' %}<span class="kind-badge kind-table">{{ t('kind.table_badge') }}</span>{% elif d.kind == 'html' %}<span class="kind-badge kind-html">HTML</span>{% endif %}</a>
              <span class="doc-actions">
                <a class="btn btn-sm" href="{{ url_for('edit_doc', doc_id=d.id) }}">{{ t('common.edit') }}</a>
                <form method="post" action="{{ url_for('delete_doc', doc_id=d.id) }}"
                      onsubmit="return confirm({{ t('sidebar.delete_doc_confirm')|tojson|forceescape }})" style="display:inline">
                  <button class="btn btn-sm btn-danger" type="submit">{{ t('sidebar.delete_doc_short') }}</button>
                </form>
              </span>
            </li>
          {% endfor %}
          </ul>
        </div>
      </div>
    {% endif %}
  </aside>

  <main class="main">
    {% with messages = get_flashed_messages(with_categories=true) %}
      {% if messages %}
        {% for cat, msg in messages %}
          <div class="flash {{ cat }}">{{ msg }}</div>
        {% endfor %}
      {% endif %}
    {% endwith %}
    {% block body %}{% endblock %}
  </main>
</div>
{% else %}
<div class="container">
  {% with messages = get_flashed_messages(with_categories=true) %}
    {% if messages %}
      {% for cat, msg in messages %}
        <div class="flash {{ cat }}">{{ msg }}</div>
      {% endfor %}
    {% endif %}
  {% endwith %}
  {% block login_body %}{% endblock %}
</div>
{% endif %}

<div id="shareModal" style="display:none;position:fixed;inset:0;background:rgba(0,0,0,.4);z-index:50;align-items:center;justify-content:center">
  <div style="background:#fff;border-radius:12px;padding:24px;max-width:480px;width:90%;box-shadow:0 8px 32px rgba(0,0,0,.15)">
    <h3 style="margin:0 0 12px">{{ t('share.title') }}</h3>
    <p class="muted" style="margin:0 0 8px">{{ t('share.hint') }}</p>
    <input id="shareUrlInput" readonly style="margin-bottom:16px;font-size:13px;color:var(--primary)">
    <div class="actions" style="justify-content:flex-end">
      <button class="btn" onclick="closeShareModal()">{{ t('common.cancel') }}</button>
      <button class="btn btn-primary" onclick="copyShareUrl()">{{ t('common.confirm') }}</button>
    </div>
  </div>
</div>

<script>
var I18N = {
  menuSetPrivate: {{ t('menu.set_private')|tojson }},
  menuSetShared: {{ t('menu.set_shared')|tojson }},
  menuEditFolder: {{ t('menu.edit_folder')|tojson }},
  menuDeleteFolder: {{ t('menu.delete_folder')|tojson }},
  folderDeleteConfirm: {{ t('folder_opt.delete_confirm')|tojson }},
  shareCopied: {{ t('share.copied_alert')|tojson }},
  copyButton: {{ t('copy.button')|tojson }},
  copyDone: {{ t('copy.done')|tojson }},
  copyFullDone: {{ t('copy.full_done')|tojson }},
  tocTitle: {{ t('toc.title')|tojson }}
};
</script>

<script>
function toggleFolder(el){
  const block = el.closest('.folder-block');
  block.classList.toggle('collapsed');
}

var _moreMenuEl = null;

function closeMoreMenu(){
  if (_moreMenuEl && _moreMenuEl.parentNode){
    _moreMenuEl.parentNode.removeChild(_moreMenuEl);
  }
  _moreMenuEl = null;
}

function openMoreMenu(btn, folderId, visibility){
  if (_moreMenuEl){ closeMoreMenu(); return; }

  var menu = document.createElement('div');
  menu.className = 'more-menu';

  var toggleLabel = (visibility === 'shared') ? I18N.menuSetPrivate : I18N.menuSetShared;

  menu.innerHTML =
    '<form method="post" action="/folder/' + folderId + '/toggle" style="margin:0">' +
      '<button type="submit">' + toggleLabel + '</button>' +
    '</form>' +
    '<div class="sep"></div>' +
    '<button type="button" data-act="edit">' + I18N.menuEditFolder + '</button>' +
    '<div class="sep"></div>' +
    '<form method="post" action="/folder/' + folderId + '/delete" style="margin:0">' +
      '<button type="submit" class="danger" data-act="delete">' + I18N.menuDeleteFolder + '</button>' +
    '</form>';

  document.body.appendChild(menu);
  _moreMenuEl = menu;

  menu.addEventListener('click', function(e){
    e.stopPropagation();

    var t = e.target;
    if (!t || !t.getAttribute) return;
    var act = t.getAttribute('data-act');

    if (act === 'edit'){
      location.href = '/folder/' + folderId + '/edit';
    }
    if (act === 'delete'){
      if (!confirm(I18N.folderDeleteConfirm)){
        e.preventDefault();
        return false;
      }
    }
  });

  var r = btn.getBoundingClientRect();
  var menuW = menu.offsetWidth  || 170;
  var menuH = menu.offsetHeight || 140;
  var pad = 6;

  var left = r.right - menuW;
  var top  = r.bottom + 4;

  if (left < pad) left = pad;
  if (left + menuW > window.innerWidth  - pad) left = window.innerWidth  - menuW - pad;
  if (top  + menuH > window.innerHeight - pad) top  = r.top - menuH - 4;
  if (top  < pad) top = pad;

  menu.style.left = left + 'px';
  menu.style.top  = top  + 'px';
}

document.addEventListener('click', function(){ closeMoreMenu(); });
window.addEventListener('scroll', function(){ closeMoreMenu(); }, true);
window.addEventListener('resize', function(){ closeMoreMenu(); });

function shareDoc(docId){
  var url = window.location.origin + '/share/' + docId;
  var modal = document.getElementById('shareModal');
  var input = document.getElementById('shareUrlInput');
  input.value = url;
  modal.style.display = 'flex';
  input.focus();
  input.select();
}
function closeShareModal(){
  document.getElementById('shareModal').style.display = 'none';
}
function copyShareUrl(){
  var input = document.getElementById('shareUrlInput');
  var url = input.value;
  if (navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(url).then(function(){ showCopyOk(url); })
      .catch(function(){ if (fallbackCopy(url)) showCopyOk(url); });
  } else {
    if (fallbackCopy(url)) showCopyOk(url);
  }
}
function fallbackCopy(text){
  try {
    var ta = document.createElement('textarea');
    ta.value = text;
    ta.style.position = 'fixed';
    ta.style.left = '-9999px';
    document.body.appendChild(ta);
    ta.focus(); ta.select();
    var ok = document.execCommand('copy');
    document.body.removeChild(ta);
    return ok;
  } catch(e){ return false; }
}
function showCopyOk(url){
  closeShareModal();
  alert(I18N.shareCopied + '\\n' + url);
}
document.getElementById('shareModal').addEventListener('click', function(e){
  if (e.target === this) closeShareModal();
});

function copyText(text, btn, okLabel){
  var done = function(){
    if (!btn) return;
    var old = btn.textContent;
    btn.textContent = okLabel || I18N.copyDone;
    btn.classList.add('copied');
    setTimeout(function(){
      btn.textContent = old;
      btn.classList.remove('copied');
    }, 1500);
  };
  if (navigator.clipboard && navigator.clipboard.writeText){
    navigator.clipboard.writeText(text).then(done).catch(function(){
      if (fallbackCopy(text)) done();
    });
  } else {
    if (fallbackCopy(text)) done();
  }
}

function attachCodeCopyButtons(root){
  var pres = (root || document).querySelectorAll('.md-body pre');
  pres.forEach(function(pre){
    if (pre.querySelector('.code-copy-btn')) return;
    var btn = document.createElement('button');
    btn.className = 'code-copy-btn';
    btn.type = 'button';
    btn.textContent = I18N.copyButton;
    btn.addEventListener('click', function(e){
      e.preventDefault();
      var code = pre.querySelector('code');
      var text = code ? code.innerText : pre.innerText;
      copyText(text, btn, I18N.copyDone);
    });
    pre.appendChild(btn);
  });
}
document.addEventListener('DOMContentLoaded', function(){
  attachCodeCopyButtons(document);
});

function copyFullDoc(btn){
  var el = document.getElementById('doc-raw');
  if (!el){ return; }
  copyText(el.value || el.textContent || '', btn, I18N.copyFullDone);
}

/* v7: build table of contents automatically */
function buildDocToc(){
  var content = document.getElementById('doc-content');
  var toc = document.getElementById('doc-toc');
  if (!content || !toc) return;

  var heads = content.querySelectorAll('h2, h3');
  if (heads.length < 2) { toc.style.display = 'none'; return; }

  var html = '<div class="toc-title">' + I18N.tocTitle + '</div><ul>';
  heads.forEach(function(h){
    if (!h.id) {
      h.id = 'h-' + Math.random().toString(36).slice(2, 8);
    }
    var level = h.tagName === 'H2' ? 1 : 2;
    html += '<li class="toc-lv' + level + '">'
          + '<a href="#' + h.id + '">' + h.textContent + '</a></li>';
  });
  html += '</ul>';
  toc.innerHTML = html;
}
document.addEventListener('DOMContentLoaded', buildDocToc);
</script>
</body>
</html>
"""

LOGIN_HTML = BASE_HTML.replace("{% block login_body %}{% endblock %}", """
<div class="login-wrap card">
  <h1>⚡ quick-doc</h1>
  <p class="muted" style="text-align:center;margin-top:-6px">{{ t('login.subtitle') }}</p>
  <form method="post">
    <label>{{ t('login.username') }}</label>
    <input name="username" autofocus required>
    <label>{{ t('login.password') }}</label>
    <input name="password" type="password" required>
    <div style="margin-top:16px">
      <button class="btn btn-primary" style="width:100%" type="submit">{{ t('login.submit') }}</button>
    </div>
  </form>
  <p class="muted" style="margin-top:14px;text-align:center">
    {{ t('login.no_account') }}
    <a href="mailto:mark@hotblaz.com?subject={{ t('login.apply_subject')|urlencode }}&amp;body={{ t('login.apply_body')|urlencode }}">{{ t('login.apply') }}</a>
  </p>
  <div class="actions" style="justify-content:center;margin-top:10px">
    <a class="btn btn-sm {% if current_lang() == 'zh' %}btn-primary{% endif %}" href="{{ url_for('set_lang', code='zh') }}">{{ t('lang.zh') }}</a>
    <a class="btn btn-sm {% if current_lang() == 'en' %}btn-primary{% endif %}" href="{{ url_for('set_lang', code='en') }}">{{ t('lang.en') }}</a>
  </div>
</div>
""")

VIEW_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="doc-header">
  <div>
    <h2>{{ doc.title }}</h2>
    <div class="muted">
      {{ t('doc.folder') }}:
      {% if folder %}
        {{ folder.name }}
        {% if folder.visibility == 'shared' %}
          <span class="badge badge-shared">{{ t('folder.shared') }}</span>
        {% else %}
          <span class="badge badge-private">{{ t('folder.private') }}</span>
        {% endif %}
      {% else %}{{ t('folder.unfiled') }}{% endif %}
      · {{ t('doc.updated_at') }} {{ doc.updated_at }}
    </div>
  </div>
  <div class="actions">
    <button class="btn" onclick="copyFullDoc(this)">{{ t('copy.full') }}</button>
    <button class="btn btn-primary" onclick="shareDoc({{ doc.id }})">{{ t('doc.share') }}</button>
    <a class="btn" href="{{ url_for('edit_doc', doc_id=doc.id) }}">{{ t('common.edit') }}</a>
  </div>
</div>

<div id="doc-toc" class="doc-toc"></div>

<div class="md-body" id="doc-content">
  {{ html | safe }}
</div>

<textarea id="doc-raw" style="display:none">{{ doc.content }}</textarea>
""")

TABLE_VIEW_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="doc-header">
  <div>
    <h2>{{ doc.title }} <span class="kind-badge kind-table">{{ t('kind.table') }}</span></h2>
    <div class="muted">
      {{ t('doc.folder') }}:
      {% if folder %}
        {{ folder.name }}
        {% if folder.visibility == 'shared' %}
          <span class="badge badge-shared">{{ t('folder.shared') }}</span>
        {% else %}
          <span class="badge badge-private">{{ t('folder.private') }}</span>
        {% endif %}
      {% else %}{{ t('folder.unfiled') }}{% endif %}
      · {{ t('table.dimensions') % (table_rows, table_cols) }} · {{ t('doc.updated_at') }} {{ doc.updated_at }}
    </div>
  </div>
  <div class="actions">
    <button class="btn" onclick="shareDoc({{ doc.id }})">{{ t('doc.share') }}</button>
    <a class="btn btn-primary" href="{{ url_for('edit_doc', doc_id=doc.id) }}">{{ t('doc.edit_table') }}</a>
  </div>
</div>

{{ html | safe }}
""")

HTML_VIEW_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="doc-header">
  <div>
    <h2>{{ doc.title }} <span class="kind-badge kind-html">HTML</span></h2>
    <div class="muted">
      {{ t('doc.folder') }}:
      {% if folder %}
        {{ folder.name }}
        {% if folder.visibility == 'shared' %}
          <span class="badge badge-shared">{{ t('folder.shared') }}</span>
        {% else %}
          <span class="badge badge-private">{{ t('folder.private') }}</span>
        {% endif %}
      {% else %}{{ t('folder.unfiled') }}{% endif %}
      · {{ t('doc.updated_at') }} {{ doc.updated_at }}
    </div>
  </div>
  <div class="actions">
    <button class="btn" onclick="shareDoc({{ doc.id }})">{{ t('doc.share') }}</button>
    <a class="btn" href="{{ url_for('raw_doc', doc_id=doc.id) }}" target="_blank">{{ t('html.open_new') }}</a>
    <a class="btn btn-primary" href="{{ url_for('edit_doc', doc_id=doc.id) }}">{{ t('html.edit_source') }}</a>
  </div>
</div>

<div class="html-shell">
  <div class="html-bar">
    <span>{{ t('html.sandbox_note') }}</span>
    <span style="flex:1"></span>
    <span>{{ t('html.chars') % html_bytes }}</span>
  </div>
  <iframe class="html-frame" src="{{ url_for('raw_doc', doc_id=doc.id) }}"
          sandbox="allow-scripts allow-popups allow-forms"></iframe>
</div>
""")

EDIT_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<form method="post" id="edForm">
<div class="ed-shell">
  <div class="ed-head">
    <input name="title" class="grow" value="{{ doc.title if doc else '' }}"
           placeholder="{{ t('md.title_placeholder') }}" required>
    <select name="folder_id" style="width:auto;min-width:176px">
      <option value="">{{ t('folder_opt.unfiled') }}</option>
      {% for f in folders %}
        <option value="{{ f.id }}"
          {% if doc and doc.folder_id == f.id %}selected{% endif %}>
          {{ f.name }} {% if f.visibility == 'shared' %}{{ t('folder_opt.shared') }}{% else %}{{ t('folder_opt.private') }}{% endif %}
        </option>
      {% endfor %}
    </select>
    <button class="btn btn-primary" type="submit">{{ t('common.save') }}</button>
    {% if doc %}<a class="btn" href="{{ url_for('view_doc', doc_id=doc.id) }}">{{ t('common.view') }}</a>{% endif %}
  </div>

  <div class="ed-toolbar">
    <button type="button" class="tb" title="{{ t('md.h1') }}" onclick="mdLine('# ')">H1</button>
    <button type="button" class="tb" title="{{ t('md.h2') }}" onclick="mdLine('## ')">H2</button>
    <button type="button" class="tb" title="{{ t('md.h3') }}" onclick="mdLine('### ')">H3</button>
    <span class="divider"></span>
    <button type="button" class="tb" title="{{ t('md.bold') }}" onclick="mdWrap('**','**')"><b>B</b></button>
    <button type="button" class="tb" title="{{ t('md.italic') }}" onclick="mdWrap('*','*')"><i>I</i></button>
    <button type="button" class="tb" title="{{ t('md.inline_code') }}" onclick="mdWrap('`','`')">&lt;/&gt;</button>
    <button type="button" class="tb" title="{{ t('md.strike') }}" onclick="mdWrap('~~','~~')">S</button>
    <span class="divider"></span>
    <button type="button" class="tb" title="{{ t('md.ul') }}" onclick="mdLine('- ')">{{ t('md.ul_label') }}</button>
    <button type="button" class="tb" title="{{ t('md.ol') }}" onclick="mdLine('1. ')">{{ t('md.ol_label') }}</button>
    <button type="button" class="tb" title="{{ t('md.quote') }}" onclick="mdLine('> ')">{{ t('md.quote') }}</button>
    <span class="divider"></span>
    <button type="button" class="tb" title="{{ t('md.codeblock') }}" onclick="mdBlock('```\\n','\\n```')">{{ t('md.codeblock') }}</button>
    <button type="button" class="tb" title="{{ t('md.table') }}" onclick="mdTable()">{{ t('kind.table') }}</button>
    <button type="button" class="tb" title="{{ t('md.hr') }}" onclick="mdLine('---\\n')">{{ t('md.hr') }}</button>
    <button type="button" class="tb" title="{{ t('md.link') }}" onclick="mdLink()">{{ t('md.link') }}</button>
    <span class="spacer"></span>
    <button type="button" class="tb" onclick="togglePreview()" title="{{ t('md.preview') }}">{{ t('md.preview_label') }}</button>
  </div>

  <div class="ed-body" id="edBody">
    <div class="ed-pane">
      <div class="pane-label">{{ t('md.source_pane') }}</div>
      <textarea name="content" id="edText" spellcheck="false">{{ doc.content if doc else '' }}</textarea>
    </div>
    <div class="ed-pane preview">
      <div class="pane-label">{{ t('md.preview_pane') }}</div>
      <div class="ed-preview md-body" id="edPreview"></div>
    </div>
  </div>

  <div class="ed-foot">
    <span id="edStat"></span>
    <span class="ed-hint">{{ t('md.hint') }}</span>
  </div>
</div>
</form>

<script>
var MD_I18N = {
  stat: {{ t('md.stat')|tojson }},
  selText: {{ t('md.sel_text')|tojson }},
  selLink: {{ t('md.sel_link')|tojson }},
  tableSnippet: {{ t('md.table_snippet')|tojson }}
};
</script>

<script>
(function(){
  var ta = document.getElementById('edText');
  var body = document.getElementById('edBody');
  var prev = document.getElementById('edPreview');
  var stat = document.getElementById('edStat');
  var timer = null, seq = 0;

  function count(){
    var t = ta.value || '';
    var chars = t.replace(/\\s/g, '').length;
    var lines = t ? t.split('\\n').length : 0;
    stat.textContent = MD_I18N.stat.replace('{chars}', chars).replace('{lines}', lines);
  }

  function render(){
    var n = ++seq;
    fetch('/api/preview', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({content: ta.value})
    }).then(function(r){ return r.json(); })
      .then(function(d){
        if (n !== seq) return;
        prev.innerHTML = d.html || '';
      }).catch(function(){});
  }

  function schedule(){
    count();
    clearTimeout(timer);
    timer = setTimeout(render, 320);
  }

  function insert(text, caretBack){
    var s = ta.selectionStart, e = ta.selectionEnd;
    ta.value = ta.value.slice(0, s) + text + ta.value.slice(e);
    var pos = s + text.length - (caretBack || 0);
    ta.selectionStart = ta.selectionEnd = pos;
    ta.focus();
    schedule();
  }

  window.mdWrap = function(before, after){
    var s = ta.selectionStart, e = ta.selectionEnd;
    var sel = ta.value.slice(s, e) || MD_I18N.selText;
    ta.value = ta.value.slice(0, s) + before + sel + after + ta.value.slice(e);
    ta.selectionStart = s + before.length;
    ta.selectionEnd = s + before.length + sel.length;
    ta.focus(); schedule();
  };

  window.mdLine = function(prefix){
    var s = ta.selectionStart;
    var lineStart = ta.value.lastIndexOf('\\n', s - 1) + 1;
    ta.value = ta.value.slice(0, lineStart) + prefix + ta.value.slice(lineStart);
    ta.selectionStart = ta.selectionEnd = s + prefix.length;
    ta.focus(); schedule();
  };

  window.mdBlock = function(open, close){
    insert(open + '\\n' + (ta.value.slice(ta.selectionStart, ta.selectionEnd) || '') + close, close.length + 1);
  };

  window.mdTable = function(){
    insert(MD_I18N.tableSnippet, 0);
  };

  window.mdLink = function(){
    var s = ta.selectionStart, e = ta.selectionEnd;
    var sel = ta.value.slice(s, e) || MD_I18N.selLink;
    insert('[' + sel + '](https://)', 1);
  };

  window.togglePreview = function(){
    body.classList.toggle('preview-off');
  };

  ta.addEventListener('input', schedule);

  ta.addEventListener('keydown', function(ev){
    if (ev.key === 'Tab'){
      ev.preventDefault();
      insert('  ', 0);
    }
  });

  document.addEventListener('keydown', function(ev){
    if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 's'){
      ev.preventDefault();
      document.getElementById('edForm').submit();
    }
  });

  document.getElementById('edForm').addEventListener('submit', function(ev){
    // avoid submitting while the IME is composing
    if (ev.isComposing) ev.preventDefault();
  });

  count();
  render();
})();
</script>
""")

TABLE_EDIT_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="ed-shell">
  <div class="tbl-bar">
    <input id="tblTitle" class="grow" value="{{ doc.title }}" placeholder="{{ t('table.title_placeholder') }}">
    <select id="tblFolder" style="width:auto;min-width:170px">
      <option value="">{{ t('folder_opt.unfiled') }}</option>
      {% for f in folders %}
        <option value="{{ f.id }}" {% if doc.folder_id == f.id %}selected{% endif %}>
          {{ f.name }} {% if f.visibility == 'shared' %}{{ t('folder_opt.shared') }}{% else %}{{ t('folder_opt.private') }}{% endif %}
        </option>
      {% endfor %}
    </select>
    <button class="btn" type="button" onclick="addRow()">{{ t('table.add_row') }}</button>
    <button class="btn" type="button" onclick="addCol()">{{ t('table.add_col') }}</button>
    <button class="btn" type="button" id="hdrBtn" onclick="toggleHeader()">{{ t('table.header_on') }}</button>
    <button class="btn btn-primary" type="button" onclick="saveTable(true)">{{ t('common.save') }}</button>
    <a class="btn" href="{{ url_for('view_doc', doc_id=doc.id) }}">{{ t('common.view') }}</a>
  </div>

  <div class="tbl-scroll">
    <table class="tbl-grid" id="tblGrid"></table>
  </div>

  <div class="ed-foot">
    <span id="tblStat"></span>
    <span class="ed-hint">{{ t('table.hint') }}</span>
  </div>
</div>

<script id="tblData" type="application/json">{{ table_data|tojson }}</script>
<script>
var TBL_I18N = {
  headerOn: {{ t('table.header_on')|tojson }},
  headerOff: {{ t('table.header_off')|tojson }},
  stat: {{ t('table.dims_js')|tojson }},
  dirty: {{ t('table.dirty')|tojson }},
  saved: {{ t('table.saved')|tojson }},
  delCol: {{ t('table.del_col')|tojson }},
  newColPrefix: {{ t('table.new_col_prefix')|tojson }},
  defaultCol: {{ t('table.default_col1')|tojson }},
  untitled: {{ t('common.untitled_table')|tojson }},
  saveFailed: {{ t('table.save_failed')|tojson }}
};
</script>
<script>
(function(){
  var DATA = JSON.parse(document.getElementById('tblData').textContent);
  var docId = {{ doc.id }};
  var cols = DATA.cols || [TBL_I18N.defaultCol];
  var rows = DATA.rows || [['']];
  var header = DATA.header !== false;
  var dirty = false, saving = false;
  var timer = null;

  var grid = document.getElementById('tblGrid');
  var stat = document.getElementById('tblStat');
  var hdrBtn = document.getElementById('hdrBtn');

  function makeCell(text, cls){
    var el = document.createElement('div');
    el.className = 'cell' + (cls ? ' ' + cls : '');
    el.contentEditable = 'true';
    el.spellcheck = false;
    el.textContent = text || '';
    return el;
  }

  function draw(){
    grid.innerHTML = '';
    var thead = document.createElement('thead');
    var hr = document.createElement('tr');
    var corner = document.createElement('th');
    corner.className = 'rownum';
    corner.textContent = '#';
    hr.appendChild(corner);
    cols.forEach(function(c, ci){
      var th = document.createElement('th');
      var wrap = document.createElement('div');
      wrap.className = 'colhead';
      var cell = makeCell(c, 'colname');
      cell.dataset.col = ci;
      cell.addEventListener('input', function(){ cols[ci] = cell.textContent; markDirty(); });
      wrap.appendChild(cell);
      var x = document.createElement('button');
      x.type = 'button'; x.className = 'x'; x.textContent = '×'; x.title = TBL_I18N.delCol;
      x.onclick = function(){ delCol(ci); };
      wrap.appendChild(x);
      th.appendChild(wrap);
      hr.appendChild(th);
    });
    thead.appendChild(hr);
    if (!header) thead.style.display = 'none';
    grid.appendChild(thead);

    var tbody = document.createElement('tbody');
    rows.forEach(function(r, ri){
      var tr = document.createElement('tr');
      var num = document.createElement('td');
      num.className = 'rownum';
      num.textContent = (ri + 1);
      tr.appendChild(num);
      for (var ci = 0; ci < cols.length; ci++){
        var td = document.createElement('td');
        var cell = makeCell(r[ci] || '');
        cell.dataset.r = ri; cell.dataset.c = ci;
        (function(rr, cc, el){
          el.addEventListener('input', function(){ rows[rr][cc] = el.textContent; markDirty(); });
          el.addEventListener('keydown', function(ev){ onCellKey(ev, el, rr, cc); });
        })(ri, ci, cell);
        td.appendChild(cell);
        tr.appendChild(td);
      }
      tbody.appendChild(tr);
    });
    grid.appendChild(tbody);
    updateStat();
  }

  function onCellKey(ev, el, ri, ci){
    if (ev.key === 'Tab'){
      ev.preventDefault();
      var next = el.parentNode.nextSibling;
      if (next){
        var c = next.querySelector('.cell');
        if (c) c.focus();
      } else if (ri + 1 < rows.length){
        var nrow = grid.querySelectorAll('tbody tr')[ri + 1];
        if (nrow){ var c2 = nrow.querySelector('.cell'); if (c2) c2.focus(); }
      }
    } else if (ev.key === 'Enter' && !ev.shiftKey){
      ev.preventDefault();
      var nrow = grid.querySelectorAll('tbody tr')[ri + 1];
      if (nrow){
        var c = nrow.querySelectorAll('.cell')[ci];
        if (c) c.focus();
      } else {
        addRow();
        var last = grid.querySelectorAll('tbody tr')[rows.length - 1];
        if (last){ var c3 = last.querySelectorAll('.cell')[ci]; if (c3) c3.focus(); }
      }
    }
  }

  function markDirty(){
    dirty = true;
    updateStat();
    clearTimeout(timer);
    timer = setTimeout(function(){ saveTable(false); }, 1200);
  }

  function updateStat(){
    stat.textContent = TBL_I18N.stat.replace('{rows}', rows.length).replace('{cols}', cols.length)
      + (dirty ? TBL_I18N.dirty : TBL_I18N.saved);
  }

  window.addRow = function(){
    rows.push(new Array(cols.length).fill(''));
    draw(); dirty = true; markDirty();
    var trs = grid.querySelectorAll('tbody tr');
    var last = trs[trs.length - 1];
    if (last){ var c = last.querySelector('.cell'); if (c) c.focus(); }
  };

  window.addCol = function(){
    if (cols.length >= 26) return;
    cols.push(TBL_I18N.newColPrefix + (cols.length + 1));
    rows.forEach(function(r){ r.push(''); });
    draw(); dirty = true; markDirty();
  };

  window.delCol = function(ci){
    if (cols.length <= 1) return;
    cols.splice(ci, 1);
    rows.forEach(function(r){ r.splice(ci, 1); });
    draw(); dirty = true; markDirty();
  };

  window.toggleHeader = function(){
    header = !header;
    hdrBtn.textContent = header ? TBL_I18N.headerOn : TBL_I18N.headerOff;
    draw(); dirty = true; markDirty();
  };

  window.saveTable = function(explicit){
    if (saving) return;
    saving = true;
    var payload = {
      title: document.getElementById('tblTitle').value || TBL_I18N.untitled,
      folder_id: document.getElementById('tblFolder').value || '',
      header: header, cols: cols, rows: rows
    };
    fetch('/api/table/' + docId + '/save', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify(payload)
    }).then(function(r){ return r.json(); })
      .then(function(d){
        saving = false;
        if (d.ok){ dirty = false; updateStat(); }
        else if (explicit){ alert(d.error || TBL_I18N.saveFailed); }
      }).catch(function(){ saving = false; });
  };

  document.getElementById('tblTitle').addEventListener('input', markDirty);
  document.getElementById('tblFolder').addEventListener('change', markDirty);

  document.addEventListener('keydown', function(ev){
    if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 's'){
      ev.preventDefault();
      saveTable(true);
    }
  });

  hdrBtn.textContent = header ? TBL_I18N.headerOn : TBL_I18N.headerOff;
  draw();
})();
</script>
""")

HTML_EDIT_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<form method="post" id="edForm">
<div class="ed-shell">
  <div class="ed-head">
    <input name="title" class="grow" value="{{ doc.title if doc else '' }}"
           placeholder="{{ t('html.title_placeholder') }}" required>
    <select name="folder_id" style="width:auto;min-width:176px">
      <option value="">{{ t('folder_opt.unfiled') }}</option>
      {% for f in folders %}
        <option value="{{ f.id }}"
          {% if doc and doc.folder_id == f.id %}selected{% endif %}>
          {{ f.name }} {% if f.visibility == 'shared' %}{{ t('folder_opt.shared') }}{% else %}{{ t('folder_opt.private') }}{% endif %}
        </option>
      {% endfor %}
    </select>
    <button class="btn btn-primary" type="submit">{{ t('common.save') }}</button>
    {% if doc %}<a class="btn" href="{{ url_for('view_doc', doc_id=doc.id) }}">{{ t('common.view') }}</a>{% endif %}
  </div>

  <div class="ed-body">
    <div class="ed-pane">
      <div class="pane-label">{{ t('html.source_pane') }}</div>
      <textarea name="content" id="edText" spellcheck="false"
                placeholder="{{ t('html.placeholder') }}">{{ doc.content if doc else '' }}</textarea>
    </div>
    <div class="ed-pane preview">
      <div class="pane-label">{{ t('html.preview_pane') }}</div>
      <iframe class="html-frame" id="htmlPrev" sandbox="allow-scripts allow-popups allow-forms"></iframe>
    </div>
  </div>

  <div class="ed-foot">
    <span id="edStat"></span>
    <span class="ed-hint">{{ t('html.hint') }}</span>
  </div>
</div>
</form>

<script>
var HTML_I18N = {
  chars: {{ t('html.chars_js')|tojson }},
  emptyPreview: {{ t('html.empty_preview')|tojson }}
};
</script>

<script>
(function(){
  var ta = document.getElementById('edText');
  var frame = document.getElementById('htmlPrev');
  var stat = document.getElementById('edStat');
  var timer = null;

  function refresh(){
    frame.srcdoc = ta.value || '<!doctype html><body style="font-family:-apple-system;padding:24px;color:#9ca3af">'
      + HTML_I18N.emptyPreview + '</body>';
    stat.textContent = HTML_I18N.chars.replace('{chars}', (ta.value || '').length);
  }

  ta.addEventListener('input', function(){
    clearTimeout(timer);
    timer = setTimeout(refresh, 420);
  });

  ta.addEventListener('keydown', function(ev){
    if (ev.key === 'Tab'){
      ev.preventDefault();
      var s = ta.selectionStart, e = ta.selectionEnd;
      ta.value = ta.value.slice(0, s) + '  ' + ta.value.slice(e);
      ta.selectionStart = ta.selectionEnd = s + 2;
    }
  });

  document.addEventListener('keydown', function(ev){
    if ((ev.metaKey || ev.ctrlKey) && ev.key.toLowerCase() === 's'){
      ev.preventDefault();
      document.getElementById('edForm').submit();
    }
  });

  refresh();
})();
</script>
""")

NEWDOC_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="card" style="max-width:780px;margin:0 auto">
  <h2 style="margin-top:0">{{ t('newdoc.heading') }}</h2>
  <form method="post">
    <label>{{ t('newdoc.choose_kind') }}</label>
    <div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px;margin:6px 0 4px">
      <label style="border:1px solid var(--line);border-radius:10px;padding:14px;cursor:pointer;display:block">
        <input type="radio" name="kind" value="doc" checked style="width:auto;margin:0 6px 0 0">
        <strong>{{ t('newdoc.kind_doc') }}</strong>
        <div class="muted" style="margin-top:6px;line-height:1.6">{{ t('newdoc.kind_doc_desc') }}</div>
      </label>
      <label style="border:1px solid var(--line);border-radius:10px;padding:14px;cursor:pointer;display:block">
        <input type="radio" name="kind" value="table" style="width:auto;margin:0 6px 0 0">
        <strong>{{ t('newdoc.kind_table') }}</strong>
        <div class="muted" style="margin-top:6px;line-height:1.6">{{ t('newdoc.kind_table_desc') }}</div>
      </label>
      <label style="border:1px solid var(--line);border-radius:10px;padding:14px;cursor:pointer;display:block">
        <input type="radio" name="kind" value="html" style="width:auto;margin:0 6px 0 0">
        <strong>{{ t('newdoc.kind_html') }}</strong>
        <div class="muted" style="margin-top:6px;line-height:1.6">{{ t('newdoc.kind_html_desc') }}</div>
      </label>
    </div>

    <label>{{ t('newdoc.title_label') }}</label>
    <input name="title" placeholder="{{ t('common.untitled_doc') }}" autofocus>

    <label>{{ t('newdoc.folder_label') }}</label>
    <select name="folder_id">
      <option value="">{{ t('folder_opt.unfiled') }}</option>
      {% for f in folders %}
        <option value="{{ f.id }}">
          {{ f.name }} {% if f.visibility == 'shared' %}{{ t('folder_opt.shared') }}{% else %}{{ t('folder_opt.private') }}{% endif %}
        </option>
      {% endfor %}
    </select>

    <div class="actions" style="margin-top:18px">
      <button class="btn btn-primary" type="submit">{{ t('common.create') }}</button>
      <a class="btn" href="{{ url_for('index') }}">{{ t('common.cancel') }}</a>
    </div>
  </form>
</div>
""")

MOVE_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="card" style="max-width:520px">
  <h2 style="margin-top:0">{{ t('move.heading') }}</h2>
  <p>{{ t('move.doc_label') }}<strong>{{ doc.title }}</strong></p>
  <form method="post">
    <label>{{ t('move.target_label') }}</label>
    <select name="folder_id">
      <option value="">{{ t('folder_opt.unfiled') }}</option>
      {% for f in folders %}
        <option value="{{ f.id }}" {% if doc.folder_id == f.id %}selected{% endif %}>
          {{ f.name }} {% if f.visibility == 'shared' %}{{ t('folder_opt.shared') }}{% else %}{{ t('folder_opt.private') }}{% endif %}
        </option>
      {% endfor %}
    </select>
    <div class="actions" style="margin-top:16px">
      <button class="btn btn-primary" type="submit">{{ t('move.confirm') }}</button>
      <a class="btn" href="{{ url_for('index') }}">{{ t('common.cancel') }}</a>
    </div>
  </form>
</div>
""")

FOLDER_EDIT_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="card" style="max-width:520px">
  <h2 style="margin-top:0">{{ t('folder_edit.heading') }}</h2>
  <form method="post">
    <label>{{ t('folder_edit.name_label') }}</label>
    <input name="name" value="{{ folder.name }}" required>

    <label>{{ t('folder_edit.visibility_label') }}</label>
    <select name="visibility">
      <option value="private" {% if folder.visibility == 'private' %}selected{% endif %}>{{ t('folder.private_opt') }}</option>
      <option value="shared"  {% if folder.visibility == 'shared'  %}selected{% endif %}>{{ t('folder.shared_opt') }}</option>
    </select>

    <div class="actions" style="margin-top:16px">
      <button class="btn btn-primary" type="submit">{{ t('common.save') }}</button>
      <a class="btn" href="{{ url_for('index') }}">{{ t('common.cancel') }}</a>
    </div>
  </form>
</div>
""")

ADMIN_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="card">
  <h2 style="margin-top:0">{{ t('admin.heading') }}</h2>
  <p class="muted">{{ t('admin.desc') }}</p>

  <h3>{{ t('admin.new_user') }}</h3>
  <form method="post" action="{{ url_for('admin_create_user') }}" class="actions" style="gap:10px">
    <input name="username" placeholder="{{ t('admin.username') }}" required style="flex:1">
    <input name="password" placeholder="{{ t('admin.password') }}" required style="flex:1">
    <button class="btn btn-primary" type="submit">{{ t('admin.create') }}</button>
  </form>

  <h3 style="margin-top:24px">{{ t('admin.user_list') }}</h3>
  <table class="md-body" style="width:100%;padding:0">
    <thead>
      <tr>
        <th style="width:60px">{{ t('admin.id') }}</th>
        <th>{{ t('admin.username') }}</th>
        <th style="width:100px">{{ t('admin.role') }}</th>
        <th style="width:160px">{{ t('admin.created_at') }}</th>
        <th style="width:280px">{{ t('admin.actions') }}</th>
      </tr>
    </thead>
    <tbody>
      {% for u in users %}
      <tr>
        <td>{{ u.id }}</td>
        <td>{{ u.username }}</td>
        <td>
          {% if is_admin(u) %}<span class="badge badge-admin">{{ t('common.admin') }}</span>
          {% else %}<span class="badge badge-user">{{ t('admin.role_user') }}</span>{% endif %}
        </td>
        <td class="muted">{{ u.created_at or '-' }}</td>
        <td>
          <form method="post" action="{{ url_for('admin_reset_password', user_id=u.id) }}"
                class="actions" style="display:inline-flex;gap:4px">
            <input name="password" placeholder="{{ t('admin.new_password') }}" required style="width:120px">
            <button class="btn btn-sm" type="submit">{{ t('admin.reset') }}</button>
          </form>
          {% if u.username != admin_name %}
          <form method="post" action="{{ url_for('admin_delete_user', user_id=u.id) }}"
                style="display:inline" onsubmit="return confirm({{ (t('admin.delete_confirm') % u.username)|tojson|forceescape }})">
            <button class="btn btn-sm btn-danger" type="submit">{{ t('common.delete') }}</button>
          </form>
          {% endif %}
        </td>
      </tr>
      {% endfor %}
    </tbody>
  </table>
</div>
""")

SHARE_HTML = """
<!doctype html>
<html lang="{{ 'zh-CN' if current_lang() == 'zh' else 'en' }}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{{ doc.title }} · quick-doc</title>
<style>
  body{margin:0;font-family:-apple-system,"Segoe UI",Roboto,"Helvetica Neue","Microsoft YaHei",sans-serif;
       background:#f5f7fb;color:#1f2937;line-height:1.6;padding:24px}
  .md-body{background:#fff;border:1px solid #e6e9f0;border-radius:12px;padding:24px 28px;max-width:800px;margin:0 auto}
  .md-body h1,.md-body h2,.md-body h3{border-bottom:1px solid #e6e9f0;padding-bottom:6px}
  .md-body code{background:#f3f4f6;padding:2px 6px;border-radius:4px;font-size:13px}
  .md-body pre{background:#0f172a;color:#e2e8f0;padding:16px;border-radius:10px;overflow:auto;position:relative}
  .md-body pre code{background:transparent;color:inherit;padding:0}
  .md-body blockquote{border-left:4px solid #4f46e5;margin:0;padding-left:14px;color:#6b7280}
  .md-body table{border-collapse:collapse;width:100%}
  .md-body th,.md-body td{border:1px solid #e6e9f0;padding:8px 10px;text-align:left}
  .header{text-align:center;margin-bottom:20px}
  .header a{color:#4f46e5;text-decoration:none;font-weight:700}

  .doc-toc{
    background:#fff;border:1px solid #e6e9f0;border-radius:12px;
    padding:14px 18px;margin:0 auto 16px;max-width:800px;
  }
  .doc-toc .toc-title{
    font-size:13px;font-weight:700;color:#6b7280;
    letter-spacing:.5px;margin-bottom:8px;
  }
  .doc-toc ul{list-style:none;padding:0;margin:0}
  .doc-toc li{margin:3px 0;line-height:1.5}
  .doc-toc li.toc-lv2{padding-left:18px}
  .doc-toc a{font-size:13px;color:#1f2937;text-decoration:none}
  .doc-toc a:hover{color:#4f46e5}
  .doc-toc li.toc-lv1 > a{font-weight:600}

  .md-body pre .code-copy-btn{
    position:absolute;top:8px;right:8px;
    background:rgba(255,255,255,.12);color:#e2e8f0;
    border:1px solid rgba(255,255,255,.25);border-radius:6px;
    padding:3px 10px;font-size:12px;cursor:pointer;
    opacity:0;transition:opacity .15s;
  }
  .md-body pre:hover .code-copy-btn{opacity:1}
  .md-body pre .code-copy-btn.copied{
    background:rgba(16,185,129,.35);border-color:rgba(16,185,129,.7);color:#fff;
  }
</style>
</head>
<body>
<div class="header"><a href="/login">⚡ quick-doc</a></div>

<div id="doc-toc" class="doc-toc"></div>

<div class="md-body" id="doc-content">
  <h1>{{ doc.title }}</h1>
  {{ html | safe }}
</div>

<script>
var SHARE_I18N = {
  copyButton: {{ t('copy.button')|tojson }},
  copyDone: {{ t('copy.done')|tojson }},
  tocTitle: {{ t('toc.title')|tojson }}
};
function fallbackCopy(text){
  try{
    var ta=document.createElement('textarea');
    ta.value=text;ta.style.position='fixed';ta.style.left='-9999px';
    document.body.appendChild(ta);ta.focus();ta.select();
    var ok=document.execCommand('copy');document.body.removeChild(ta);return ok;
  }catch(e){return false;}
}
function copyText(text,btn){
  var done=function(){
    if(!btn)return;
    var old=btn.textContent;
    btn.textContent=SHARE_I18N.copyDone;btn.classList.add('copied');
    setTimeout(function(){btn.textContent=old;btn.classList.remove('copied');},1500);
  };
  if(navigator.clipboard&&navigator.clipboard.writeText){
    navigator.clipboard.writeText(text).then(done).catch(function(){if(fallbackCopy(text))done();});
  }else{if(fallbackCopy(text))done();}
}
document.addEventListener('DOMContentLoaded',function(){
  document.querySelectorAll('.md-body pre').forEach(function(pre){
    if(pre.querySelector('.code-copy-btn'))return;
    var btn=document.createElement('button');
    btn.className='code-copy-btn';btn.type='button';btn.textContent=SHARE_I18N.copyButton;
    btn.addEventListener('click',function(e){
      e.preventDefault();
      var code=pre.querySelector('code');
      copyText(code?code.innerText:pre.innerText,btn);
    });
    pre.appendChild(btn);
  });

  // v7: build table of contents
  var content = document.getElementById('doc-content');
  var toc = document.getElementById('doc-toc');
  if (content && toc){
    var heads = content.querySelectorAll('h2, h3');
    if (heads.length < 2){ toc.style.display = 'none'; }
    else {
      var html = '<div class="toc-title">' + SHARE_I18N.tocTitle + '</div><ul>';
      heads.forEach(function(h){
        if (!h.id) h.id = 'h-' + Math.random().toString(36).slice(2, 8);
        var level = h.tagName === 'H2' ? 1 : 2;
        html += '<li class="toc-lv' + level + '">'
              + '<a href="#' + h.id + '">' + h.textContent + '</a></li>';
      });
      html += '</ul>';
      toc.innerHTML = html;
    }
  }
});
</script>
</body>
</html>
"""


# ----------------------------
# 侧栏上下文
# ----------------------------
def sidebar_context(user, active_doc_id=None):
    conn = get_db()
    folders = visible_folders(conn, user)
    docs_by_folder = {}
    for f in folders:
        docs_by_folder[f["id"]] = conn.execute(
            "SELECT * FROM documents WHERE folder_id=? ORDER BY updated_at DESC",
            (f["id"],)
        ).fetchall()
    docs_by_folder[None] = conn.execute(
        "SELECT * FROM documents WHERE folder_id IS NULL AND owner_id=? ORDER BY updated_at DESC",
        (user["id"],)
    ).fetchall()
    conn.close()
    return folders, docs_by_folder


def folders_for_select(conn, user):
    return visible_folders(conn, user)


# ----------------------------
# 路由：语言切换
# ----------------------------
@app.route("/lang/<code>")
def set_lang(code):
    session["lang"] = "en" if code == "en" else "zh"
    target = request.referrer
    if not target or not target.startswith(request.host_url):
        target = url_for("index")
    return redirect(target)


# ----------------------------
# 路由：认证
# ----------------------------
@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        conn = get_db()
        u = conn.execute("SELECT * FROM users WHERE username=?", (username,)).fetchone()
        conn.close()
        if u and check_password_hash(u["password_hash"], password):
            session["user_id"] = u["id"]
            flash(t("flash.login_ok"), "success")
            return redirect(request.args.get("next") or url_for("index"))
        flash(t("flash.login_fail"), "error")
    return render_template_string(LOGIN_HTML, title=t("title.login"), user=None, is_admin=is_admin)


@app.route("/logout")
def logout():
    lang = session.get("lang", DEFAULT_LANG)
    session.clear()
    session["lang"] = lang
    return redirect(url_for("login"))


# ----------------------------
# 路由：首页
# ----------------------------
@app.route("/")
@login_required
def index():
    user = current_user()
    folders, docs_by_folder = sidebar_context(user)

    conn = get_db()
    ids = [f["id"] for f in folders]
    first = None
    if ids:
        ph = ",".join("?" * len(ids))
        first = conn.execute(
            "SELECT * FROM documents WHERE folder_id IN (%s) ORDER BY updated_at DESC LIMIT 1" % ph,
            ids
        ).fetchone()
    if not first:
        first = conn.execute(
            "SELECT * FROM documents WHERE owner_id=? AND folder_id IS NULL ORDER BY updated_at DESC LIMIT 1",
            (user["id"],)
        ).fetchone()
    conn.close()

    if first:
        return redirect(url_for("view_doc", doc_id=first["id"]))

    return render_template_string(
        BASE_HTML.replace("{% block body %}{% endblock %}",
                          "<div class='card'><h2>{{ t('index.empty_heading') }}</h2>"
                          "<p class='muted'>{{ t('index.empty_hint') }}</p></div>"),
        title=t("title.home"), user=user, folders=folders, docs_by_folder=docs_by_folder,
        active_doc_id=None, is_admin=is_admin
    )


# ----------------------------
# 路由：列表
# ----------------------------
@app.route("/folder/new", methods=["POST"])
@login_required
def new_folder():
    user = current_user()
    name = request.form.get("name", "").strip()
    visibility = request.form.get("visibility", "private")
    if visibility not in ("private", "shared"):
        visibility = "private"
    if not name:
        flash(t("flash.folder_name_required"), "error")
        return redirect(url_for("index"))
    conn = get_db()
    conn.execute(
        "INSERT INTO folders (name, owner_id, created_at, visibility) VALUES (?,?,?,?)",
        (name, user["id"], datetime.now().strftime("%Y-%m-%d %H:%M"), visibility)
    )
    conn.commit()
    conn.close()
    flash(t("flash.folder_created") % (t("folder.shared") if visibility == "shared" else t("folder.private")),
          "success")
    return redirect(url_for("index"))


@app.route("/folder/<int:folder_id>/edit", methods=["GET", "POST"])
@login_required
def edit_folder(folder_id):
    user = current_user()
    conn = get_db()
    folder = conn.execute("SELECT * FROM folders WHERE id=?", (folder_id,)).fetchone()
    if not folder:
        conn.close(); abort(404)
    if not can_edit_folder(user, folder):
        conn.close(); abort(403)

    if request.method == "POST":
        name = request.form.get("name", "").strip() or folder["name"]
        visibility = request.form.get("visibility", folder["visibility"])
        if visibility not in ("private", "shared"):
            visibility = folder["visibility"]
        conn.execute(
            "UPDATE folders SET name=?, visibility=? WHERE id=?",
            (name, visibility, folder_id)
        )
        conn.commit()
        conn.close()
        flash(t("flash.folder_updated"), "success")
        return redirect(url_for("index"))

    conn.close()
    _, docs_by_folder = sidebar_context(user, active_doc_id=None)
    return render_template_string(
        FOLDER_EDIT_HTML, title=t("title.edit_folder"), user=user, folder=folder,
        folders=[], docs_by_folder=docs_by_folder, active_doc_id=None, is_admin=is_admin
    )


@app.route("/folder/<int:folder_id>/toggle", methods=["POST"])
@login_required
def toggle_folder_visibility(folder_id):
    user = current_user()
    conn = get_db()
    folder = conn.execute("SELECT * FROM folders WHERE id=?", (folder_id,)).fetchone()
    if not folder:
        conn.close(); abort(404)
    if not can_edit_folder(user, folder):
        conn.close(); abort(403)
    new_vis = "shared" if folder["visibility"] == "private" else "private"
    conn.execute("UPDATE folders SET visibility=? WHERE id=?", (new_vis, folder_id))
    conn.commit()
    conn.close()
    flash(t("flash.folder_toggled") % (
        folder["name"], t("folder.shared") if new_vis == "shared" else t("folder.private")
    ), "success")
    return redirect(url_for("index"))


@app.route("/folder/<int:folder_id>/delete", methods=["POST"])
@login_required
def delete_folder(folder_id):
    user = current_user()
    conn = get_db()
    folder = conn.execute("SELECT * FROM folders WHERE id=?", (folder_id,)).fetchone()
    if not folder:
        conn.close(); abort(404)
    if not can_edit_folder(user, folder):
        conn.close(); abort(403)
    conn.execute(
        "UPDATE documents SET folder_id=NULL, updated_at=? WHERE folder_id=?",
        (datetime.now().strftime("%Y-%m-%d %H:%M"), folder_id)
    )
    conn.execute("DELETE FROM folders WHERE id=?", (folder_id,))
    conn.commit()
    conn.close()
    flash(t("flash.folder_deleted"), "success")
    return redirect(url_for("index"))


# ----------------------------
# 路由：文档
# ----------------------------
@app.route("/doc/new", methods=["GET", "POST"])
@login_required
def new_doc():
    user = current_user()
    conn = get_db()
    folders = folders_for_select(conn, user)

    if request.method == "POST":
        title = request.form.get("title", "").strip() or t("common.untitled_doc")
        kind = request.form.get("kind", "doc")
        if kind not in ("doc", "table", "html"):
            kind = "doc"
        content = request.form.get("content", "")
        if kind == "table":
            content = new_table_content()
        folder_id = request.form.get("folder_id") or None

        if folder_id and not can_view_folder(conn, user, folder_id):
            folder_id = None

        cur = conn.execute(
            "INSERT INTO documents (title, content, folder_id, owner_id, updated_at, kind)"
            " VALUES (?,?,?,?,?,?)",
            (title, content, folder_id, user["id"],
             datetime.now().strftime("%Y-%m-%d %H:%M"), kind)
        )
        new_id = cur.lastrowid
        conn.commit()
        conn.close()
        flash(t("flash.doc_created"), "success")
        if kind == "table":
            return redirect(url_for("edit_doc", doc_id=new_id))
        return redirect(url_for("view_doc", doc_id=new_id))

    conn.close()
    _, docs_by_folder = sidebar_context(user)
    return render_template_string(
        NEWDOC_HTML, title=t("title.new"), user=user, folders=folders,
        docs_by_folder=docs_by_folder, active_doc_id=None, is_admin=is_admin
    )


@app.route("/doc/<int:doc_id>/edit", methods=["GET", "POST"])
@login_required
def edit_doc(doc_id):
    user = current_user()
    conn = get_db()
    doc = get_accessible_doc(conn, user, doc_id)
    if not doc:
        conn.close(); abort(404)
    folders = folders_for_select(conn, user)
    kind = (doc["kind"] if "kind" in doc.keys() else "doc") or "doc"

    if request.method == "POST":
        title = request.form.get("title", "").strip() or t("common.untitled_doc")
        folder_id = request.form.get("folder_id") or None

        if folder_id and not can_view_folder(conn, user, folder_id):
            folder_id = None

        if kind == "table":
            # 表格正文由 /api/table/<id>/save 以 JSON 提交，这里只更新标题与归档位置
            conn.execute(
                "UPDATE documents SET title=?, folder_id=?, updated_at=? WHERE id=?",
                (title, folder_id, datetime.now().strftime("%Y-%m-%d %H:%M"), doc_id)
            )
        else:
            content = request.form.get("content", "")
            conn.execute(
                "UPDATE documents SET title=?, content=?, folder_id=?, updated_at=? WHERE id=?",
                (title, content, folder_id, datetime.now().strftime("%Y-%m-%d %H:%M"), doc_id)
            )
        conn.commit()
        conn.close()
        flash(t("flash.doc_saved"), "success")
        return redirect(url_for("view_doc", doc_id=doc_id))

    conn.close()
    _, docs_by_folder = sidebar_context(user, active_doc_id=doc_id)

    if kind == "table":
        cols, rows, header = load_table(doc["content"])
        return render_template_string(
            TABLE_EDIT_HTML, title=t("title.edit_table"), user=user, doc=doc, folders=folders,
            docs_by_folder=docs_by_folder, active_doc_id=doc_id, is_admin=is_admin,
            table_data={"cols": cols, "rows": rows, "header": header}
        )

    template = HTML_EDIT_HTML if kind == "html" else EDIT_HTML
    return render_template_string(
        template, title=t("title.edit_doc"), user=user, doc=doc, folders=folders,
        docs_by_folder=docs_by_folder, active_doc_id=doc_id, is_admin=is_admin
    )


@app.route("/doc/<int:doc_id>")
@login_required
def view_doc(doc_id):
    user = current_user()
    conn = get_db()
    doc = get_accessible_doc(conn, user, doc_id)
    if not doc:
        conn.close(); abort(404)
    folder = None
    if doc["folder_id"]:
        folder = conn.execute("SELECT * FROM folders WHERE id=?", (doc["folder_id"],)).fetchone()
    conn.close()

    folders, docs_by_folder = sidebar_context(user, active_doc_id=doc_id)
    kind = (doc["kind"] if "kind" in doc.keys() else "doc") or "doc"

    if kind == "table":
        cols, rows, header = load_table(doc["content"])
        return render_template_string(
            TABLE_VIEW_HTML, title=doc["title"], user=user, doc=doc, folder=folder,
            html=render_table_html(doc["content"]),
            table_rows=len(rows), table_cols=len(cols),
            folders=folders, docs_by_folder=docs_by_folder, active_doc_id=doc_id,
            is_admin=is_admin
        )

    if kind == "html":
        return render_template_string(
            HTML_VIEW_HTML, title=doc["title"], user=user, doc=doc, folder=folder,
            html_bytes=len(doc["content"] or ""),
            folders=folders, docs_by_folder=docs_by_folder, active_doc_id=doc_id,
            is_admin=is_admin
        )

    html = render_markdown(doc["content"])
    return render_template_string(
        VIEW_HTML, title=doc["title"], user=user, doc=doc, folder=folder, html=html,
        folders=folders, docs_by_folder=docs_by_folder, active_doc_id=doc_id, is_admin=is_admin
    )


@app.route("/doc/<int:doc_id>/raw")
@login_required
def raw_doc(doc_id):
    """HTML 文档：原样输出，供 iframe / 新窗口按真实网页渲染。"""
    user = current_user()
    conn = get_db()
    doc = get_accessible_doc(conn, user, doc_id)
    conn.close()
    if not doc:
        abort(404)
    kind = (doc["kind"] if "kind" in doc.keys() else "doc") or "doc"
    if kind != "html":
        abort(404)
    resp = app.response_class(doc["content"] or "", mimetype="text/html")
    # 沙箱化：即使写了脚本，也拿不到本站 cookie 与接口
    resp.headers["Content-Security-Policy"] = "sandbox allow-scripts allow-popups allow-forms"
    resp.headers["X-Content-Type-Options"] = "nosniff"
    return resp


@app.route("/api/preview", methods=["POST"])
@login_required
def api_preview():
    """Markdown 实时预览：返回渲染后的 HTML 片段。"""
    data = request.get_json(silent=True) or {}
    return app.response_class(
        json.dumps({"html": render_markdown(data.get("content", ""))}, ensure_ascii=False),
        mimetype="application/json"
    )


@app.route("/api/table/<int:doc_id>/save", methods=["POST"])
@login_required
def api_table_save(doc_id):
    """表格网格编辑器保存接口。"""
    user = current_user()
    conn = get_db()
    doc = get_accessible_doc(conn, user, doc_id)
    if not doc:
        conn.close()
        return app.response_class(json.dumps({"ok": False, "error": t("api.doc_not_found")}),
                                  mimetype="application/json"), 404
    kind = (doc["kind"] if "kind" in doc.keys() else "doc") or "doc"
    if kind != "table":
        conn.close()
        return app.response_class(json.dumps({"ok": False, "error": t("api.not_table")}),
                                  mimetype="application/json"), 400
    if not (is_admin(user) or doc["owner_id"] == user["id"]):
        conn.close()
        return app.response_class(json.dumps({"ok": False, "error": t("api.no_permission")}),
                                  mimetype="application/json"), 403

    data = request.get_json(silent=True) or {}
    title = (data.get("title") or doc["title"] or t("common.untitled_table")).strip()[:200]
    folder_id = data.get("folder_id") or None
    if folder_id and not can_view_folder(conn, user, folder_id):
        folder_id = None

    cols = [str(c) for c in (data.get("cols") or [])][:MAX_TABLE_COLS]
    rows_in = data.get("rows") or []
    if not cols:
        conn.close()
        return app.response_class(json.dumps({"ok": False, "error": t("api.need_one_col")}),
                                  mimetype="application/json"), 400
    width = len(cols)
    rows = []
    for r in rows_in[:MAX_TABLE_ROWS]:
        if not isinstance(r, (list, tuple)):
            continue
        cells = [str(c) for c in r]
        rows.append((cells + [""] * width)[:width])
    if not rows:
        rows = [[""] * width]

    content = json.dumps({
        "header": bool(data.get("header", True)),
        "cols": cols,
        "rows": rows,
    }, ensure_ascii=False)

    conn.execute(
        "UPDATE documents SET title=?, content=?, folder_id=?, updated_at=? WHERE id=?",
        (title, content, folder_id, datetime.now().strftime("%Y-%m-%d %H:%M"), doc_id)
    )
    conn.commit()
    conn.close()
    return app.response_class(
        json.dumps({"ok": True, "saved_at": datetime.now().strftime("%H:%M:%S")},
                   ensure_ascii=False),
        mimetype="application/json"
    )


@app.route("/doc/<int:doc_id>/delete", methods=["POST"])
@login_required
def delete_doc(doc_id):
    user = current_user()
    conn = get_db()
    doc = get_accessible_doc(conn, user, doc_id)
    if not doc:
        conn.close(); abort(404)
    if not (is_admin(user) or doc["owner_id"] == user["id"]):
        conn.close(); abort(403)
    conn.execute("DELETE FROM documents WHERE id=?", (doc_id,))
    conn.commit()
    conn.close()
    flash(t("flash.doc_deleted"), "success")
    return redirect(url_for("index"))


@app.route("/doc/<int:doc_id>/move", methods=["GET", "POST"])
@login_required
def move_doc(doc_id):
    user = current_user()
    conn = get_db()
    doc = get_accessible_doc(conn, user, doc_id)
    if not doc:
        conn.close(); abort(404)
    folders = folders_for_select(conn, user)

    if request.method == "POST":
        folder_id = request.form.get("folder_id") or None
        if folder_id and not can_view_folder(conn, user, folder_id):
            folder_id = None
        conn.execute(
            "UPDATE documents SET folder_id=?, updated_at=? WHERE id=?",
            (folder_id, datetime.now().strftime("%Y-%m-%d %H:%M"), doc_id)
        )
        conn.commit()
        conn.close()
        flash(t("flash.doc_moved"), "success")
        return redirect(url_for("index"))

    conn.close()
    _, docs_by_folder = sidebar_context(user, active_doc_id=doc_id)
    return render_template_string(
        MOVE_HTML, title=t("title.move"), user=user, doc=doc, folders=folders,
        docs_by_folder=docs_by_folder, active_doc_id=doc_id, is_admin=is_admin
    )


# ----------------------------
# 路由：管理页面（仅管理员）
# ----------------------------
@app.route("/admin")
@login_required
@admin_required
def admin_home():
    user = current_user()
    conn = get_db()
    users = conn.execute("SELECT * FROM users ORDER BY id").fetchall()
    conn.close()
    _, docs_by_folder = sidebar_context(user)
    return render_template_string(
        ADMIN_HTML, title=t("title.admin"), user=user, users=users,
        folders=[], docs_by_folder=docs_by_folder, active_doc_id=None,
        is_admin=is_admin, admin_name=ADMIN_USERNAME
    )


@app.route("/admin/user/create", methods=["POST"])
@login_required
@admin_required
def admin_create_user():
    username = request.form.get("username", "").strip()
    password = request.form.get("password", "")
    if not username or not password:
        flash(t("flash.username_pwd_required"), "error")
        return redirect(url_for("admin_home"))
    conn = get_db()
    exists = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
    if exists:
        conn.close()
        flash(t("flash.username_exists"), "error")
        return redirect(url_for("admin_home"))
    conn.execute(
        "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?,?,0,?)",
        (username, hash_password(password), datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    conn.commit()
    conn.close()
    flash(t("flash.user_created") % username, "success")
    return redirect(url_for("admin_home"))


@app.route("/admin/user/<int:user_id>/password", methods=["POST"])
@login_required
@admin_required
def admin_reset_password(user_id):
    password = request.form.get("password", "")
    if not password:
        flash(t("flash.new_pwd_required"), "error")
        return redirect(url_for("admin_home"))
    conn = get_db()
    u = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not u:
        conn.close(); abort(404)
    conn.execute(
        "UPDATE users SET password_hash=? WHERE id=?",
        (hash_password(password), user_id)
    )
    conn.commit()
    conn.close()
    flash(t("flash.pwd_reset") % u["username"], "success")
    return redirect(url_for("admin_home"))


@app.route("/admin/user/<int:user_id>/delete", methods=["POST"])
@login_required
@admin_required
def admin_delete_user(user_id):
    conn = get_db()
    u = conn.execute("SELECT * FROM users WHERE id=?", (user_id,)).fetchone()
    if not u:
        conn.close(); abort(404)
    if u["username"] == ADMIN_USERNAME:
        conn.close()
        flash(t("flash.cannot_delete_admin"), "error")
        return redirect(url_for("admin_home"))
    conn.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit()
    conn.close()
    flash(t("flash.user_deleted") % u["username"], "success")
    return redirect(url_for("admin_home"))


# ----------------------------
# 公开分享
# ----------------------------
@app.route("/share/<int:doc_id>")
def share_view(doc_id):
    conn = get_db()
    doc = conn.execute("SELECT * FROM documents WHERE id=?", (doc_id,)).fetchone()
    conn.close()
    if not doc:
        abort(404)
    kind = (doc["kind"] if "kind" in doc.keys() else "doc") or "doc"
    if kind == "html":
        # HTML 文档直接按网页输出，保证分享出去的也是完整效果
        resp = app.response_class(doc["content"] or "", mimetype="text/html")
        resp.headers["Content-Security-Policy"] = "sandbox allow-scripts allow-popups allow-forms"
        return resp
    if kind == "table":
        html = render_table_html(doc["content"])
    else:
        html = render_markdown(doc["content"])
    return render_template_string(SHARE_HTML, doc=doc, html=html, kind=kind)


# ----------------------------
if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=8900, debug=False)





