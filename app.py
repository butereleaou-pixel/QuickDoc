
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
# 模板
# ----------------------------
BASE_HTML = """
<!doctype html>
<html lang="zh-CN">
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

  /* v7 目录 */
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

  @media (max-width: 820px){
    .layout{flex-direction:column}
    .sidebar{width:100%;flex:none;position:static;height:auto;border-right:none;border-bottom:1px solid var(--line)}
    .main{padding:16px}
  }
</style>
</head>
<body>
{% if user %}
<div class="topbar">
  <div class="brand">⚡ quick-doc <small>在线文档</small></div>
  <div class="actions">
    <span class="muted">当前用户: {{ user.username }}
      {% if is_admin(user) %}<span class="badge badge-admin">管理员</span>{% else %}<span class="badge badge-user">普通用户</span>{% endif %}
    </span>
    <a class="btn btn-sm btn-primary" href="{{ url_for('new_doc') }}">+ 新建文档</a>
    {% if is_admin(user) %}
    <a class="btn btn-sm" href="{{ url_for('admin_home') }}">⚙ 管理</a>
    {% endif %}
    <a class="btn btn-sm" href="{{ url_for('logout') }}">退出</a>
  </div>
</div>
{% endif %}

{% if user %}
<div class="layout">
  <aside class="sidebar">
    <div class="sidebar-title">
      <span>List 列表</span>
      <span class="muted">{{ folders|length }} 个</span>
    </div>

    <form method="post" action="{{ url_for('new_folder') }}" style="margin-bottom:10px">
      <input name="name" placeholder="新建列表名称" required>
      <div class="actions" style="margin-top:6px">
        <select name="visibility" style="flex:1">
          <option value="private">🔒 私有（仅自己可见）</option>
          <option value="shared">🌐 共享（所有人可见）</option>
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
                <span class="badge badge-shared">共享</span>
              {% else %}
                <span class="badge badge-private">私有</span>
              {% endif %}
            </span>
            <span class="folder-actions">
              <span class="muted">{{ docs|length }}</span>
              {% if is_admin(user) or f.owner_id == user.id %}
              <button type="button" class="btn btn-sm more-btn"
                      onclick="event.stopPropagation(); openMoreMenu(this, {{ f.id }}, '{{ f.visibility }}')"
                      title="更多操作">⋯</button>
              {% endif %}
            </span>
          </div>
          <div class="folder-body">
            {% if docs %}
              <ul class="doc-list">
              {% for d in docs %}
                <li class="{% if active_doc_id == d.id %}active{% endif %}">
                  <a href="{{ url_for('view_doc', doc_id=d.id) }}">{{ d.title }}</a>
                  <span class="doc-actions">
                    <a class="btn btn-sm" href="{{ url_for('edit_doc', doc_id=d.id) }}">编辑</a>
                    <form method="post" action="{{ url_for('delete_doc', doc_id=d.id) }}"
                          onsubmit="return confirm('确认删除该文档？')" style="display:inline">
                      <button class="btn btn-sm btn-danger" type="submit">删</button>
                    </form>
                  </span>
                </li>
              {% endfor %}
              </ul>
            {% else %}
              <div class="empty">暂无文档</div>
            {% endif %}
          </div>
        </div>
      {% endfor %}
    {% else %}
      <div class="empty">还没有任何列表</div>
    {% endif %}

    {% set unfiled = docs_by_folder.get(None, []) %}
    {% if unfiled %}
      <div class="folder-block collapsed">
        <div class="folder-head" onclick="toggleFolder(this)">
          <span class="folder-name"><span class="caret">▼</span>📄 未归档</span>
          <span class="muted">{{ unfiled|length }}</span>
        </div>
        <div class="folder-body">
          <ul class="doc-list">
          {% for d in unfiled %}
            <li class="{% if active_doc_id == d.id %}active{% endif %}">
              <a href="{{ url_for('view_doc', doc_id=d.id) }}">{{ d.title }}</a>
              <span class="doc-actions">
                <a class="btn btn-sm" href="{{ url_for('edit_doc', doc_id=d.id) }}">编辑</a>
                <form method="post" action="{{ url_for('delete_doc', doc_id=d.id) }}"
                      onsubmit="return confirm('确认删除该文档？')" style="display:inline">
                  <button class="btn btn-sm btn-danger" type="submit">删</button>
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
    <h3 style="margin:0 0 12px">🔗 分享链接</h3>
    <p class="muted" style="margin:0 0 8px">点击「确定」复制链接到剪切板：</p>
    <input id="shareUrlInput" readonly style="margin-bottom:16px;font-size:13px;color:var(--primary)">
    <div class="actions" style="justify-content:flex-end">
      <button class="btn" onclick="closeShareModal()">取消</button>
      <button class="btn btn-primary" onclick="copyShareUrl()">确定</button>
    </div>
  </div>
</div>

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

  var toggleLabel = (visibility === 'shared') ? '🔒 设为私有' : '🌐 设为共享';

  menu.innerHTML =
    '<form method="post" action="/folder/' + folderId + '/toggle" style="margin:0">' +
      '<button type="submit">' + toggleLabel + '</button>' +
    '</form>' +
    '<div class="sep"></div>' +
    '<button type="button" data-act="edit">✏️ 编辑列表</button>' +
    '<div class="sep"></div>' +
    '<form method="post" action="/folder/' + folderId + '/delete" style="margin:0">' +
      '<button type="submit" class="danger" data-act="delete">🗑 删除列表</button>' +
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
      if (!confirm('确认删除该列表？列表下的文档会变为未归档，不会被删除。')){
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
  alert('已复制分享链接到剪切板：\\n' + url);
}
document.getElementById('shareModal').addEventListener('click', function(e){
  if (e.target === this) closeShareModal();
});

function copyText(text, btn, okLabel){
  var done = function(){
    if (!btn) return;
    var old = btn.textContent;
    btn.textContent = okLabel || '已复制';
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
    btn.textContent = '复制';
    btn.addEventListener('click', function(e){
      e.preventDefault();
      var code = pre.querySelector('code');
      var text = code ? code.innerText : pre.innerText;
      copyText(text, btn, '已复制');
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
  copyText(el.value || el.textContent || '', btn, '已复制全文');
}

/* v7：自动生成目录 */
function buildDocToc(){
  var content = document.getElementById('doc-content');
  var toc = document.getElementById('doc-toc');
  if (!content || !toc) return;

  var heads = content.querySelectorAll('h2, h3');
  if (heads.length < 2) { toc.style.display = 'none'; return; }

  var html = '<div class="toc-title">目录</div><ul>';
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
  <p class="muted" style="text-align:center;margin-top:-6px">在线文档管理器</p>
  <form method="post">
    <label>用户名</label>
    <input name="username" autofocus required>
    <label>密码</label>
    <input name="password" type="password" required>
    <div style="margin-top:16px">
      <button class="btn btn-primary" style="width:100%" type="submit">登录</button>
    </div>
  </form>
  <p class="muted" style="margin-top:12px;text-align:center">初始管理员: admin / admin123456</p>
</div>
""")

VIEW_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="doc-header">
  <div>
    <h2>{{ doc.title }}</h2>
    <div class="muted">
      所属列表:
      {% if folder %}
        {{ folder.name }}
        {% if folder.visibility == 'shared' %}
          <span class="badge badge-shared">共享</span>
        {% else %}
          <span class="badge badge-private">私有</span>
        {% endif %}
      {% else %}未归档{% endif %}
      · 更新于 {{ doc.updated_at }}
    </div>
  </div>
  <div class="actions">
    <button class="btn" onclick="copyFullDoc(this)">📋 复制全文</button>
    <button class="btn btn-primary" onclick="shareDoc({{ doc.id }})">🔗 分享</button>
    <a class="btn" href="{{ url_for('edit_doc', doc_id=doc.id) }}">编辑</a>
  </div>
</div>

<div id="doc-toc" class="doc-toc"></div>

<div class="md-body" id="doc-content">
  {{ html | safe }}
</div>

<textarea id="doc-raw" style="display:none">{{ doc.content }}</textarea>
""")

EDIT_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="card">
  <h2 style="margin-top:0">{{ '编辑文档' if doc else '新建文档' }}</h2>
  <form method="post">
    <label>标题</label>
    <input name="title" value="{{ doc.title if doc else '' }}" required>

    <label>所属列表</label>
    <select name="folder_id">
      <option value="">（未归档）</option>
      {% for f in folders %}
        <option value="{{ f.id }}"
          {% if doc and doc.folder_id == f.id %}selected{% endif %}>
          {{ f.name }} {% if f.visibility == 'shared' %}（共享）{% else %}（私有）{% endif %}
        </option>
      {% endfor %}
    </select>

    <label>内容（支持 Markdown）</label>
    <textarea name="content">{{ doc.content if doc else '' }}</textarea>

    <div class="actions" style="margin-top:16px">
      <button class="btn btn-primary" type="submit">保存</button>
      {% if doc %}
      <a class="btn" href="{{ url_for('view_doc', doc_id=doc.id) }}">预览</a>
      {% endif %}
    </div>
  </form>
</div>
""")

MOVE_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="card" style="max-width:520px">
  <h2 style="margin-top:0">移动文档</h2>
  <p>文档：<strong>{{ doc.title }}</strong></p>
  <form method="post">
    <label>移动到列表</label>
    <select name="folder_id">
      <option value="">（未归档）</option>
      {% for f in folders %}
        <option value="{{ f.id }}" {% if doc.folder_id == f.id %}selected{% endif %}>
          {{ f.name }} {% if f.visibility == 'shared' %}（共享）{% else %}（私有）{% endif %}
        </option>
      {% endfor %}
    </select>
    <div class="actions" style="margin-top:16px">
      <button class="btn btn-primary" type="submit">确认移动</button>
      <a class="btn" href="{{ url_for('index') }}">取消</a>
    </div>
  </form>
</div>
""")

FOLDER_EDIT_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="card" style="max-width:520px">
  <h2 style="margin-top:0">编辑列表</h2>
  <form method="post">
    <label>列表名称</label>
    <input name="name" value="{{ folder.name }}" required>

    <label>可见性</label>
    <select name="visibility">
      <option value="private" {% if folder.visibility == 'private' %}selected{% endif %}>🔒 私有（仅自己可见）</option>
      <option value="shared"  {% if folder.visibility == 'shared'  %}selected{% endif %}>🌐 共享（所有人可见）</option>
    </select>

    <div class="actions" style="margin-top:16px">
      <button class="btn btn-primary" type="submit">保存</button>
      <a class="btn" href="{{ url_for('index') }}">取消</a>
    </div>
  </form>
</div>
""")

ADMIN_HTML = BASE_HTML.replace("{% block body %}{% endblock %}", """
<div class="card">
  <h2 style="margin-top:0">⚙ 用户管理</h2>
  <p class="muted">仅管理员可见。这里可以创建普通账号、重置密码、删除账号。</p>

  <h3>新建用户</h3>
  <form method="post" action="{{ url_for('admin_create_user') }}" class="actions" style="gap:10px">
    <input name="username" placeholder="用户名" required style="flex:1">
    <input name="password" placeholder="密码" required style="flex:1">
    <button class="btn btn-primary" type="submit">+ 创建</button>
  </form>

  <h3 style="margin-top:24px">用户列表</h3>
  <table class="md-body" style="width:100%;padding:0">
    <thead>
      <tr>
        <th style="width:60px">ID</th>
        <th>用户名</th>
        <th style="width:100px">角色</th>
        <th style="width:160px">创建时间</th>
        <th style="width:280px">操作</th>
      </tr>
    </thead>
    <tbody>
      {% for u in users %}
      <tr>
        <td>{{ u.id }}</td>
        <td>{{ u.username }}</td>
        <td>
          {% if is_admin(u) %}<span class="badge badge-admin">管理员</span>
          {% else %}<span class="badge badge-user">普通</span>{% endif %}
        </td>
        <td class="muted">{{ u.created_at or '-' }}</td>
        <td>
          <form method="post" action="{{ url_for('admin_reset_password', user_id=u.id) }}"
                class="actions" style="display:inline-flex;gap:4px">
            <input name="password" placeholder="新密码" required style="width:120px">
            <button class="btn btn-sm" type="submit">重置</button>
          </form>
          {% if u.username != admin_name %}
          <form method="post" action="{{ url_for('admin_delete_user', user_id=u.id) }}"
                style="display:inline" onsubmit="return confirm('确认删除用户 {{ u.username }}？')">
            <button class="btn btn-sm btn-danger" type="submit">删除</button>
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
<html lang="zh-CN">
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
    btn.textContent='已复制';btn.classList.add('copied');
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
    btn.className='code-copy-btn';btn.type='button';btn.textContent='复制';
    btn.addEventListener('click',function(e){
      e.preventDefault();
      var code=pre.querySelector('code');
      copyText(code?code.innerText:pre.innerText,btn);
    });
    pre.appendChild(btn);
  });

  // v7：生成目录
  var content = document.getElementById('doc-content');
  var toc = document.getElementById('doc-toc');
  if (content && toc){
    var heads = content.querySelectorAll('h2, h3');
    if (heads.length < 2){ toc.style.display = 'none'; }
    else {
      var html = '<div class="toc-title">目录</div><ul>';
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
            flash("登录成功", "success")
            return redirect(request.args.get("next") or url_for("index"))
        flash("用户名或密码错误", "error")
    return render_template_string(LOGIN_HTML, title="登录", user=None, is_admin=is_admin)


@app.route("/logout")
def logout():
    session.clear()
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
                          "<div class='card'><h2>还没有文档</h2>"
                          "<p class='muted'>点击右上角「+ 新建文档」开始。</p></div>"),
        title="首页", user=user, folders=folders, docs_by_folder=docs_by_folder,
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
        flash("列表名称不能为空", "error")
        return redirect(url_for("index"))
    conn = get_db()
    conn.execute(
        "INSERT INTO folders (name, owner_id, created_at, visibility) VALUES (?,?,?,?)",
        (name, user["id"], datetime.now().strftime("%Y-%m-%d %H:%M"), visibility)
    )
    conn.commit()
    conn.close()
    flash("列表创建成功（%s）" % ("共享" if visibility == "shared" else "私有"), "success")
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
        flash("列表已更新", "success")
        return redirect(url_for("index"))

    conn.close()
    _, docs_by_folder = sidebar_context(user, active_doc_id=None)
    return render_template_string(
        FOLDER_EDIT_HTML, title="编辑列表", user=user, folder=folder,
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
    flash("列表「%s」已切换为 %s" % (
        folder["name"], "共享" if new_vis == "shared" else "私有"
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
    flash("列表已删除，原列表下的文档已移到未归档", "success")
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
        title = request.form.get("title", "").strip() or "未命名文档"
        content = request.form.get("content", "")
        folder_id = request.form.get("folder_id") or None

        if folder_id and not can_view_folder(conn, user, folder_id):
            folder_id = None

        cur = conn.execute(
            "INSERT INTO documents (title, content, folder_id, owner_id, updated_at) VALUES (?,?,?,?,?)",
            (title, content, folder_id, user["id"], datetime.now().strftime("%Y-%m-%d %H:%M"))
        )
        new_id = cur.lastrowid
        conn.commit()
        conn.close()
        flash("文档已创建", "success")
        return redirect(url_for("view_doc", doc_id=new_id))

    conn.close()
    _, docs_by_folder = sidebar_context(user)
    return render_template_string(
        EDIT_HTML, title="新建文档", user=user, doc=None, folders=folders,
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

    if request.method == "POST":
        title = request.form.get("title", "").strip() or "未命名文档"
        content = request.form.get("content", "")
        folder_id = request.form.get("folder_id") or None

        if folder_id and not can_view_folder(conn, user, folder_id):
            folder_id = None

        conn.execute(
            "UPDATE documents SET title=?, content=?, folder_id=?, updated_at=? WHERE id=?",
            (title, content, folder_id, datetime.now().strftime("%Y-%m-%d %H:%M"), doc_id)
        )
        conn.commit()
        conn.close()
        flash("文档已保存", "success")
        return redirect(url_for("view_doc", doc_id=doc_id))

    conn.close()
    _, docs_by_folder = sidebar_context(user, active_doc_id=doc_id)
    return render_template_string(
        EDIT_HTML, title="编辑文档", user=user, doc=doc, folders=folders,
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
    html = render_markdown(doc["content"])
    return render_template_string(
        VIEW_HTML, title=doc["title"], user=user, doc=doc, folder=folder, html=html,
        folders=folders, docs_by_folder=docs_by_folder, active_doc_id=doc_id, is_admin=is_admin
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
    flash("文档已删除", "success")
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
        flash("文档已移动", "success")
        return redirect(url_for("index"))

    conn.close()
    _, docs_by_folder = sidebar_context(user, active_doc_id=doc_id)
    return render_template_string(
        MOVE_HTML, title="移动文档", user=user, doc=doc, folders=folders,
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
        ADMIN_HTML, title="用户管理", user=user, users=users,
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
        flash("用户名和密码不能为空", "error")
        return redirect(url_for("admin_home"))
    conn = get_db()
    exists = conn.execute("SELECT id FROM users WHERE username=?", (username,)).fetchone()
    if exists:
        conn.close()
        flash("用户名已存在", "error")
        return redirect(url_for("admin_home"))
    conn.execute(
        "INSERT INTO users (username, password_hash, is_admin, created_at) VALUES (?,?,0,?)",
        (username, hash_password(password), datetime.now().strftime("%Y-%m-%d %H:%M"))
    )
    conn.commit()
    conn.close()
    flash("用户 %s 创建成功" % username, "success")
    return redirect(url_for("admin_home"))


@app.route("/admin/user/<int:user_id>/password", methods=["POST"])
@login_required
@admin_required
def admin_reset_password(user_id):
    password = request.form.get("password", "")
    if not password:
        flash("新密码不能为空", "error")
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
    flash("已重置用户 %s 的密码" % u["username"], "success")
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
        flash("不能删除管理员账号", "error")
        return redirect(url_for("admin_home"))
    conn.execute("DELETE FROM users WHERE id=?", (user_id,))
    conn.commit()
    conn.close()
    flash("用户 %s 已删除" % u["username"], "success")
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
    html = render_markdown(doc["content"])
    return render_template_string(SHARE_HTML, doc=doc, html=html)


# ----------------------------
if __name__ == "__main__":
    init_db()
    app.run(host="0.0.0.0", port=8900, debug=False)





