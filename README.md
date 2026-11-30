# QuickDoc

轻量级自托管在线文档管理器，基于 **Flask + SQLite + Markdown**，单文件即可运行，无需任何数据库配置。

A lightweight self-hosted online documentation manager built with **Flask + SQLite + Markdown**. Single file, zero database setup.

**语言 / Language：** [中文](#中文文档) | [English](#english)

---

## 界面预览 / Screenshots

| 文档阅读 / Document view | 在线编辑 / Markdown editor |
|---|---|
| ![文档阅读](docs/screenshots/02-document.png) | ![在线编辑](docs/screenshots/03-editor.png) |

| 用户管理 / User management | 公开分享 / Public share |
|---|---|
| ![用户管理](docs/screenshots/04-admin.png) | ![公开分享](docs/screenshots/05-share.png) |

| 登录页 / Login |
|---|
| ![登录页](docs/screenshots/01-login.png) |

---

## 中文文档

### 功能特性

- Markdown 编辑，支持代码块一键复制、全文复制、表格与引用
- 文档按列表归档，共享 / 私有可见性一键切换
- 公开分享链接，无需登录即可只读查看
- 正文含两个及以上二级/三级标题时自动生成目录
- 多用户支持，管理员可创建账号、重置密码、删除账号
- SQLite 存储，克隆即用
- 响应式布局，适配桌面与移动端

### 快速开始

#### 1. 克隆并安装

```bash
git clone https://github.com/butereleaou-pixel/QuickDoc.git
cd QuickDoc
pip install -r requirements.txt
```

#### 2. 启动

```bash
python app.py
```

#### 3. 访问

浏览器打开 <http://localhost:8900>

#### 4. 登录

| 角色 | 用户名 | 密码 |
|---|---|---|
| 管理员 | `admin` | `admin123456` |

> 首次登录后请立即修改密码：右上角「管理」→ 重置密码。

### 使用指南

| 功能 | 操作 |
|---|---|
| 新建文档 | 点击右上角「+ 新建文档」 |
| 新建列表 | 左侧栏输入名称，选择共享或私有 |
| 切换可见性 | 列表右侧「⋯」菜单 |
| 编辑、移动、删除 | 文档页「编辑」按钮 |
| 分享文档 | 文档页「分享」生成只读链接 |
| 用户管理 | 管理员访问 `/admin` |

### 配置

| 配置项 | 说明 | 默认值 |
|---|---|---|
| `QUICKDOC_SECRET_KEY` 环境变量 | Flask 会话密钥，生产环境建议固定 | 每次启动随机生成 |
| 端口 | 修改 `app.run(port=8900)` | `8900` |

```bash
# 生产环境固定密钥示例
QUICKDOC_SECRET_KEY=your-secret-key python app.py
```

### 技术栈

`Flask` · `SQLite` · `python-markdown` · `Werkzeug`

### 许可证

[MIT](LICENSE)

---

## English

### Features

- Markdown editing with one-click code copy, copy-all, tables and blockquotes
- Organize documents into lists with one-click shared / private visibility switching
- Public read-only share links, accessible without login
- Auto-generated table of contents when a document has two or more H2/H3 headings
- Multi-user support: admins can create accounts, reset passwords and delete accounts
- SQLite storage, ready to use after cloning
- Responsive layout for desktop and mobile

### Quick Start

#### 1. Clone and install

```bash
git clone https://github.com/butereleaou-pixel/QuickDoc.git
cd QuickDoc
pip install -r requirements.txt
```

#### 2. Run

```bash
python app.py
```

#### 3. Open

Open <http://localhost:8900> in your browser.

#### 4. Log in

| Role | Username | Password |
|---|---|---|
| Admin | `admin` | `admin123456` |

> Change the default password right after the first login: top-right "Admin" → reset password.

### Usage

| Action | How to |
|---|---|
| Create a document | Click "+ New Doc" in the top-right corner |
| Create a list | Enter a name in the sidebar and pick shared or private |
| Toggle visibility | Use the "⋯" menu next to the list |
| Edit, move, delete | Use the "Edit" button on the document page |
| Share a document | Click "Share" on the document page to generate a read-only link |
| Manage users | Admins visit `/admin` |

### Configuration

| Item | Description | Default |
|---|---|---|
| `QUICKDOC_SECRET_KEY` environment variable | Flask session key; set a fixed value in production | Random per start |
| Port | Edit `app.run(port=8900)` | `8900` |

```bash
# Fixed key example for production
QUICKDOC_SECRET_KEY=your-secret-key python app.py
```

### Tech Stack

`Flask` · `SQLite` · `python-markdown` · `Werkzeug`

### License

[MIT](LICENSE)
