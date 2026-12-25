# QuickDoc

轻量级自托管在线文档管理器，基于 **Flask + SQLite + Markdown**，单文件即可运行，无需任何数据库配置。

支持三种文档形态：**Markdown 文档**、**表格**、**HTML 页面**。

A lightweight self-hosted online documentation manager built with **Flask + SQLite + Markdown**. Single file, zero database setup.

Three document types are supported: **Markdown**, **Table**, and **HTML page**.

**语言 / Language：** [中文](#中文文档) | [English](#english)

---

## 在线演示 / Live Demo

<https://service.hotblaz.com>

| 演示账号 / Demo account | 密码 / Password |
|---|---|
| `user001` | `123456` |
| `user002` | `123456` |
| `user003` | `123456` |

> 需要更多账号，请发送邮件至 **mark@hotblaz.com**，标题注明「QuickDoc 账号申请」。
>
> Need more accounts? Email **mark@hotblaz.com** with the subject "QuickDoc account request".

> 演示站数据会被其他访客修改，请勿存放真实内容。/ The demo is shared — please don't store real data in it.

---

## 界面预览 / Screenshots

| 文档阅读 / Document view | Markdown 编辑器 / Markdown editor |
|---|---|
| ![文档阅读](docs/screenshots/02-document.png) | ![Markdown 编辑器](docs/screenshots/03-editor.png) |

| 表格编辑器 / Table editor | 表格视图 / Table view |
|---|---|
| ![表格编辑器](docs/screenshots/06-table-editor.png) | ![表格视图](docs/screenshots/07-table-view.png) |

| HTML 文档 / HTML document | 新建文档 / New document |
|---|---|
| ![HTML 文档](docs/screenshots/08-html-doc.png) | ![新建文档](docs/screenshots/09-new-doc.png) |

| 用户管理 / User management | 公开分享 / Public share |
|---|---|
| ![用户管理](docs/screenshots/04-admin.png) | ![公开分享](docs/screenshots/05-share.png) |

---

## 中文文档

### 功能特性

**三种文档类型**

- **Markdown 文档**：标准 Markdown 渲染，代码块一键复制、全文复制、表格、引用，正文含两个及以上二级/三级标题时自动生成目录
- **表格**：Excel 式网格编辑器，点单元格直接改，支持增删行列、表头开关、Tab/Enter 移动，停止输入自动保存
- **HTML 页面**：直接写完整 HTML，按真实网页渲染，支持 `<style>`、`<script>` 与外部资源

**编辑体验**

- 工具栏：标题、粗体、斜体、行内代码、删除线、列表、引用、代码块、表格、分割线、链接
- 右侧实时预览，由服务端渲染，所见即最终效果
- `Tab` 缩进、`⌘/Ctrl + S` 保存、底部实时字数与行数

**文档管理**

- 界面支持**中文 / English 一键切换**，登录页与顶栏均可切换，选择记在会话里
- 文档按列表归档，共享 / 私有可见性一键切换
- 公开分享链接，无需登录即可只读查看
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
| 新建文档 | 右上角「+ 新建文档」，选择 Markdown / 表格 / HTML |
| 新建列表 | 左侧栏输入名称，选择共享或私有 |
| 切换可见性 | 列表右侧「⋯」菜单 |
| 编辑表格 | 表格页「编辑表格」，点单元格直接改，自动保存 |
| 编辑 HTML | HTML 页「编辑源码」，左侧写代码、右侧看渲染 |
| 分享文档 | 文档页「分享」生成只读链接 |
| 用户管理 | 管理员访问 `/admin` |

### 数据存储

`documents.content` 字段按类型存不同内容：

| 类型 | `kind` | `content` 格式 |
|---|---|---|
| Markdown | `doc` | Markdown 纯文本 |
| 表格 | `table` | JSON：`{"header":true,"cols":[...],"rows":[[...]]}` |
| HTML | `html` | 完整 HTML 源码 |

老版本数据库启动时会自动补 `kind` 字段，已有文档默认按 Markdown 处理，内容不受影响。

### 配置

| 配置项 | 说明 | 默认值 |
|---|---|---|
| `QUICKDOC_SECRET_KEY` 环境变量 | Flask 会话密钥，生产环境建议固定 | 每次启动随机生成 |
| 端口 | 修改 `app.run(port=8900)` | `8900` |

```bash
# 生产环境固定密钥示例
QUICKDOC_SECRET_KEY=your-secret-key python app.py
```

### 安全提示

- 请务必修改默认管理员密码，并设置固定的 `QUICKDOC_SECRET_KEY`
- HTML 文档以沙箱 iframe 渲染，并附带 `Content-Security-Policy: sandbox` 响应头，脚本可以运行但无法访问本站会话与接口
- 公开演示环境建议限制写入权限，或定期重置数据库

### 技术栈

`Flask` · `SQLite` · `python-markdown` · `Werkzeug`

### 许可证

[MIT](LICENSE)

---

## English

### Features

**Three document types**

- **Markdown**: standard Markdown rendering with one-click code copy, copy-all, tables and blockquotes; a table of contents is generated automatically when a document has two or more H2/H3 headings
- **Table**: spreadsheet-style grid editor — click a cell to edit, add or remove rows and columns, toggle the header row, move with Tab/Enter, autosave
- **HTML page**: write full HTML and have it rendered as a real web page, with `<style>`, `<script>` and external assets supported

**Editing experience**

- Toolbar for headings, bold, italic, inline code, strikethrough, lists, quotes, code blocks, tables, dividers and links
- Live preview on the right, rendered server-side, so what you see is the final output
- `Tab` to indent, `⌘/Ctrl + S` to save, live character and line count

**Document management**

- **Chinese / English UI switching** from the login page or the top bar, remembered per session
- Organize documents into lists with one-click shared / private visibility switching
- Public read-only share links, accessible without login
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
| Create a document | Click "+ New Doc" and pick Markdown / Table / HTML |
| Create a list | Enter a name in the sidebar and pick shared or private |
| Toggle visibility | Use the "⋯" menu next to the list |
| Edit a table | Open "Edit table" and click any cell; changes save automatically |
| Edit HTML | Open "Edit source"; code on the left, rendering on the right |
| Share a document | Click "Share" to generate a read-only link |
| Manage users | Admins visit `/admin` |

### Data model

The `documents.content` column stores different payloads per type:

| Type | `kind` | `content` format |
|---|---|---|
| Markdown | `doc` | Plain Markdown text |
| Table | `table` | JSON: `{"header":true,"cols":[...],"rows":[[...]]}` |
| HTML | `html` | Full HTML source |

Old databases get the `kind` column added automatically on startup; existing documents are treated as Markdown and left untouched.

### Configuration

| Item | Description | Default |
|---|---|---|
| `QUICKDOC_SECRET_KEY` environment variable | Flask session key; set a fixed value in production | Random per start |
| Port | Edit `app.run(port=8900)` | `8900` |

```bash
# Fixed key example for production
QUICKDOC_SECRET_KEY=your-secret-key python app.py
```

### Security notes

- Always change the default admin password and set a fixed `QUICKDOC_SECRET_KEY`
- HTML documents are rendered inside a sandboxed iframe with a `Content-Security-Policy: sandbox` header, so scripts run but cannot reach the app's session or APIs
- On a public demo, restrict write access or reset the database periodically

### Tech Stack

`Flask` · `SQLite` · `python-markdown` · `Werkzeug`

### License

[MIT](LICENSE)
