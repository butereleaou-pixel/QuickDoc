# QuickDoc

> 开箱即用的轻量级在线文档管理器
> A ready-to-use lightweight online documentation manager

基于 **Flask + SQLite + Markdown**，单文件即可运行，无需任何数据库配置。

Built with **Flask + SQLite + Markdown**. Single file, zero database setup.

---

## 功能特性 / Features

| 中文 | English |
|---|---|
| Markdown 编辑，支持代码块一键复制、全文复制、表格、引用 | Markdown editing with one-click code copy, copy-all, tables and quotes |
| 文档按列表归档，共享 / 私有可见性一键切换 | Organize docs into lists with one-click shared / private switching |
| 公开分享链接，无需登录即可只读查看 | Public read-only share links, no login required |
| 正文含两个及以上二级/三级标题时自动生成目录 | Auto-generated table of contents when the document has 2+ H2/H3 headings |
| 多用户支持，管理员可创建账号、重置密码、删除账号 | Multi-user support: create accounts, reset passwords, delete accounts |
| SQLite 存储，克隆即用 | SQLite storage, ready after clone |
| 响应式布局，适配桌面与移动端 | Responsive layout for desktop and mobile |

## 快速开始 / Quick Start

### 1. 克隆并安装 / Clone and install

```bash
git clone https://github.com/butereleaou-pixel/QuickDoc.git
cd QuickDoc
pip install -r requirements.txt
```

### 2. 启动 / Run

```bash
python app.py
```

### 3. 访问 / Open

浏览器打开 <http://localhost:8900>

Open <http://localhost:8900> in your browser.

### 4. 登录 / Log in

| 角色 Role | 用户名 Username | 密码 Password |
|---|---|---|
| 管理员 Admin | `admin` | `admin123456` |

> 首次登录后请立即修改密码：右上角「管理」→ 重置密码。
> Change the default password right after the first login: top-right "Admin" → reset password.

## 使用指南 / Usage Guide

| 功能 Feature | 操作 How to |
|---|---|
| 新建文档 / Create a doc | 点击右上角「+ 新建文档」 / Click "+ New Doc" |
| 新建列表 / Create a list | 左侧栏输入名称，选择共享或私有 / Enter a name in the sidebar and pick visibility |
| 切换可见性 / Toggle visibility | 列表右侧「⋯」菜单 / The "⋯" menu next to the list |
| 编辑、移动、删除 / Edit, move, delete | 文档页「编辑」按钮 / "Edit" button on the doc page |
| 分享文档 / Share a doc | 文档页「分享」生成只读链接 / "Share" generates a read-only link |
| 用户管理 / User management | 管理员访问 `/admin` / Admins visit `/admin` |

## 配置 / Configuration

| 配置项 Item | 说明 Description | 默认 Default |
|---|---|---|
| `QUICKDOC_SECRET_KEY` 环境变量 | Flask 会话密钥，生产环境建议固定 / Flask session key, set a fixed value in production | 每次启动随机生成 / random per start |
| 端口 Port | 修改 `app.run(port=8900)` / Edit `app.run(port=8900)` | `8900` |

```bash
# 生产环境固定密钥示例 / Fixed key example for production
QUICKDOC_SECRET_KEY=your-secret-key python app.py
```

## 技术栈 / Tech Stack

`Flask` · `SQLite` · `python-markdown` · `Werkzeug`

## 许可证 / License

[MIT](LICENSE)
