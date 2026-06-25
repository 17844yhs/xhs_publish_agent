# CLAUDE.md

本文件为 Claude Code（claude.ai/code）在此仓库中工作时提供指导。

## 项目概述

AI 驱动的小红书内容运营平台 — 支持「输入主题 → AI 生成板块与标题 → AI 撰写文案 → AI 生成封面图 → 图文排版编辑 → 浏览器自动化一键发布」的完整创作链路。

- **前端：** Vue 3 + Vite + Element Plus + Pinia (`vue_operation/`)
- **后端：** FastAPI（目录名虽叫 flask_api_operation，但实际是 FastAPI）+ Tortoise ORM + MySQL (`flask_api_operation/`)

## 常用命令

### 前端
```bash
cd vue_operation
pnpm dev          # 启动开发服务器，端口 5173
pnpm build        # 生产构建
```

### 后端
```bash
cd flask_api_operation
uv run python main.py           # 启动 API 服务，端口 8000（带 --reload 热重载）
uv run aerich migrate           # 生成数据库迁移文件
uv run aerich upgrade           # 执行数据库迁移
```

### 发布脚本
```bash
# 已从 Puppeteer (Node) 改为 Playwright + xhs 库 (Python)，由后端 /v1/create/publish 接口调用
cd flask_api_operation
uv run python -c "from app.util.xhs_publish import publish_xhs_note; ..."
```

## 架构说明

### 前端 (`vue_operation/`)

- **`src/main.js`** — 应用入口。挂载 Vue 实例，全局注册 Element Plus（含所有图标）、Pinia、Vue Router。将 `$http`（Axios 实例）和 `$enums` 作为全局属性注入。
- **`src/router/index.js`** — 路由配置：`/login`（游客可访问）、`/`（需登录，Layout 布局壳）、`/create`（CreatePublish 创作中心）、`/home/history`（历史记录）、`/home/material`（素材库）、`/home/xiaohongshu-settings`（小红书设置）。路由守卫通过 `isLoggedIn` + `userId` 两个 cookie 判断登录态。
- **`src/apis/index.js`** — 所有 API 函数定义（`login`、`createStart`、`createCopy`、`generateCover`、`publishXiaohongshu`、素材 CRUD、历史记录等）。每个函数返回 Axios Promise；请求拦截器自动附加 JWT Bearer 令牌。
- **`src/apis/request.js`** — Axios 实例，`baseURL` 来自 `VITE_API_BASE` 环境变量。**响应拦截器：当 `code === 200` 时自动解包 `res.data`**（重要：前端拿到的是解包后的数据，不需要再取 `.data`），否则触发 `handleError` 错误通知。
- **`src/views/Layout.vue`** — 登录后的布局壳：顶部导航栏（Logo、用户下拉菜单含小红书设置和退出）、侧边栏（创作中心 / 历史记录 / 素材库）、`<router-view />` 内容区。
- **`src/views/CreatePublish.vue`** — 核心的五步创作流程：
  1. **热词搜索** — 输入运营主题 → 调用 Coze 智能体生成板块与标题。折叠面板展示板块，用户点选标题。
  2. **文案编导** — AI 通过 Coze 生成文案，可在 textarea 中编辑。支持从历史记录复用文案和标题。
  3. **图片生成** — 选择风格（来自 `t_style` 表）→ 调用通义千问生成封面图；支持多选封面；可选素材库图片。
  4. **图文排版** — 上传/排序图片（最多 4 张），支持本地上传和网络 URL 上传，编辑标题/正文，右侧手机模型实时预览。
  5. **发布** — 选择小红书账号（支持多选）→ 调用发布 API（后端 Playwright + xhs 库多账号并发发布）。
- **`src/views/History.vue`** — 已发布内容列表，支持搜索/筛选/分页/详情弹窗/复用（将文案和标题带入创作流程）。
- **`src/views/Material.vue`** — 素材库：图片 Tab（本地上传/网络 URL 上传/预览，走 OSS）和文案 Tab。
- **`src/views/XiaohongshuSettings.vue`** — 小红书多账号管理（a1 + web_session），调用后端 API 存储到数据库，支持增删改查。
- **`src/store/userStore.js`** — Pinia store，管理当前登录用户信息（userId、userName、nickName）。
- **`src/utils/cookie.js`** — Cookie 读取/写入工具函数（默认 7 天过期）。
- **`vite.config.ts`** — 开发服务器将 `/api` 和 `/login` 代理到 `http://127.0.0.1:8000`，代理时去掉 `/api` 前缀。

### 后端 (`flask_api_operation/`)

- **`main.py`** — FastAPI 应用创建，CORS 配置（允许 `127.0.0.1:5173`），注册路由 + Tortoise ORM 启停生命周期。监听 8000 端口。
- **`app/config.py`** — 加载 `.env`，构建 MySQL 连接串，JWT 配置（HS256 算法，7 天过期），Tortoise ORM 配置（模型路径：`app.models` + `aerich.models`）。
- **`app/database.py`** — Tortoise ORM 生命周期钩子（启动时初始化连接，关闭时断开）。
- **`app/models/__init__.py`** — Tortoise ORM 数据模型：
  - `User`（`t_users`）— id、username、password（明文）、name、department
  - `Section`（`t_sections`）— user_id、source_name（主题）、name（板块名）
  - `Title`（`t_titles`）— section_id、title、content、status（0=未生成 / 1=已生成 / 2=已发布 / 3=已废弃）
  - `TitleImage`（`t_title_images`）— title_id、image_url、image_type（0=正文图 / 1=封面图 / 2=缩略图）
  - `Style`（`t_style`）— name、fengge（风格描述提示词），供图片生成使用
  - `AIModel`（`t_models`）— AI 模型注册表（text / image），version、status
  - `PublishRecord`（`t_publish_records`）— platform（1=小红书）、publish_status、title_title、xhs_id、xhs_name、note_url、complete_url、collected_count 等
  - `PublishImage`（`t_publish_images`）— publish_id、image_id、image_url、image_type、sort_order
  - `XhsAccount`（`t_xhs_accounts`）— 小红书账号 cookie 管理（a1、web_session）
  - `MaterialText`（`t_material_text`）— 文案素材（title、content）
  - `MaterialImage`（`t_material_image`）— 图片素材（image_url）
  - `GenerationTask`（`t_generation_tasks`）— AI 生成任务记录（预留，暂未使用）
- **`app/routers/__init__.py`** — 路由注册中心，导入全部子路由并挂载到 `v1_router`（`/v1` 前缀）+ `auth_router`（无前缀）。含 test、auth、create、material、history、records、publish_images、xhs 八个子路由。
- **`app/routers/auth.py`** — `POST /login`：校验用户名密码（明文比对），返回 JWT。`get_current_user_id` 依赖注入函数从 Bearer 令牌中解析用户 ID。
- **`app/routers/create.py`** — 核心创作链路：
  `POST /v1/create/start`（Coze 主题→板块+标题）、
  `GET /v1/create/themes`（已有主题列表）、
  `GET /v1/create/load`（按主题加载板块）、
  `POST /v1/create/copy`（Coze 文案生成）、
  `POST /v1/create/save-copy`（保存文案）、
  `GET /v1/create/title/{id}`（标题详情）、
  `PUT /v1/create/title/{title_id}`（修改标题/文案）、
  `GET /v1/create/styles`（风格列表）、
  `GET /v1/create/models`（AI 模型列表）、
  `POST /v1/create/cover`（AI 生成封面图 → OSS → DB）、
  `GET /v1/create/covers/{title_id}`（获取封面图）、
  `POST /v1/create/cover/upload`（上传封面图文件）、
  `POST /v1/create/cover-image`（从素材库选封面图）、
  `POST /v1/create/image/upload`（上传正文图到 OSS）、
  `POST /v1/create/image/upload-url`（通过网络 URL 上传正文图/封面图到 OSS）、
  `GET /v1/create/images/{title_id}`（获取正文图列表）、
  `DELETE /v1/create/image/{image_id}`（删除正文图）、
  `POST /v1/create/material-image`（从素材库选正文图）、
  `POST /v1/create/publish-xiaohongshu`（多账号发布到小红书，Playwright + xhs 库，支持 account_ids 参数）。
- **`app/routers/material.py`** — 素材库（基于 MaterialText / MaterialImage 模型）：
  `GET /v1/material/texts`（文案列表）、`POST /v1/material/text`（新增）、`PUT /v1/material/text/{id}`（修改）、`DELETE /v1/material/text/{id}`（删除）、
  `GET /v1/material/images`（图片列表）、`POST /v1/material/image/upload`（本地上传）、`POST /v1/material/image/upload-url`（网络 URL 上传）、`DELETE /v1/material/image/{id}`（删除）。
- **`app/routers/history.py`** — 历史记录：`GET /v1/history/list`（已发布列表）、`GET /v1/history/get_publish_images`（查发布图片）、`PUT /v1/history/update_complete_url`（维护完整 URL）、`POST /v1/history/sync_note_data`（同步笔记互动数据）。
- **`app/routers/xhs.py`** — 小红书账号管理：`GET /v1/xhs/accounts`（列表）、`POST /v1/xhs/accounts`（新增）、`PUT /v1/xhs/accounts`（修改）、`DELETE /v1/xhs/accounts/{id}`（删除）。
- **`app/routers/records.py`** — 发布记录：`POST /v1/records/create_publish_records`、`GET /v1/records/list`。
- **`app/routers/publish_images.py`** — 发布图片关联：`GET /v1/publish_images/get_publish_images`、`POST /v1/publish_images/create_publish_images`。
- **`app/agent/coze_agent.py`** — 调用 Coze API（`COZE_CN_BASE_URL`）。三个 Bot：`BOT_ID_TOPIC`（主题 → JSON 板块与标题）、`BOT_ID_CONTENT`（标题 → 文章文案）、`BOT_ID_XHS_STAT`（笔记 URL → 互动数据 JSON）。`fetch_xhs_note()` 用于获取笔记浏览量/点赞量/收藏量等。使用 `coze.chat.create_and_poll` 同步等待结果。
- **`app/agent/qwen_agent.py`** — 调用阿里云 DashScope（通义千问）生成图片。`generate_cover_prompt()` 将标题 + 风格 + 可选文字生成详细提示词。`generate_image()` 调用 `MultiModalConversation.call`，模型为 `qwen-image-2.0-pro`。
- **`app/util/upload.py`** — 阿里云 OSS 图片上传（`alibabacloud_oss_v2`）。`upload_image(local_path)` 上传本地文件；`upload_image_from_url(image_url)` 下载网络图片后上传。自动生成随机文件名，存储在 `images/` 路径下。
- **`app/util/xhs_publish.py`** — 小红书笔记发布工具。`PlaywrightSigner` 用 headless Chromium 生成 x-s 签名；`publish_xhs_note()` 调用 `xhs` 库 `create_image_note` 发布图文笔记。**注意：Playwright 是同步 API，通过 `ThreadPoolExecutor` 在线程池中执行。**
- **`migrations/`** — Aerich 数据库迁移文件目录。

### AI 服务调用流程

```
用户输入主题 → Coze BOT_ID_TOPIC → { "板块名": ["标题1", "标题2", ...] }
选中标题 → Coze BOT_ID_CONTENT → 文章文案文本
调用 generate_cover_prompt(标题+风格) → 通义千问 DashScope → 封面图 URL → OSS 上传
标题 + 文案 + 图片 + 选中账号列表 → PlaywrightSigner + xhs 库 → 多账号并发发布到小红书
发布成功 → 自动存入素材库（MaterialText + MaterialImage）
已发布笔记 → complete_url → Coze BOT_ID_XHS_STAT → 同步互动数据
```

> 注意：封面图生成现在走 `/cover` 接口先调用 `generate_cover_prompt()` 构建提示词，生成后通过 `upload_image_from_url()` 上传 OSS 再存 DB，避免 AI 临时 URL 过期。
> 发布流程已从 Puppeteer 改为 Playwright + xhs 库，通过线程池 (`ThreadPoolExecutor(max_workers=3)`) 执行同步代码。

### 图片上传功能

图片上传支持两种方式：

1. **本地上传** — 用户选择本地文件，通过 `upload_image(local_path)` 上传到 OSS
2. **网络 URL 上传** — 用户输入网络图片 URL，通过 `upload_image_from_url(image_url)` 下载后上传到 OSS

适用场景：
- **创作中心（图文排版）** — 支持本地上传和网络 URL 上传正文图/封面图
- **素材库** — 支持本地上传和网络 URL 上传素材图片

### 环境变量

后端 `.env`（位于 `flask_api_operation/`）：
- `DB_HOST`、`DB_PORT`、`DB_USER`、`DB_PASSWORD`、`DB_NAME` — MySQL 数据库连接
- `JWT_SECRET` — JWT 签名密钥
- `COZE_TOKEN`、`BOT_ID_TOPIC`、`BOT_ID_CONTENT`、`BOT_ID_XHS_STAT`、`USER_ID` — Coze API 配置（含笔记数据获取 Bot）
- `QWEN_KEY` — 阿里云 DashScope API 密钥
- `OSS_ACCESS_KEY_ID`、`OSS_ACCESS_KEY_SECRET`、`OSS_REGION`、`OSS_BUCKET`、`OSS_ENDPOINT` — 阿里云 OSS 配置

前端 `.env`（位于 `vue_operation/`）：
- `VITE_API_BASE=/api` — API 基础路径

### 关键设计要点

- 密码以明文形式存储和比对，未做哈希处理。
- 基于 Cookie 的认证机制：JWT 保存在 `accessToken` cookie 中；登录状态通过 `isLoggedIn` + `userId` 两个 cookie 追踪。
- Vite 开发代理会将 `/api` 前缀去掉后再转发给 FastAPI，因此后端路由中不包含 `/api`。
- **响应拦截器自动解包**：后端返回 `{ code: 200, data: {...} }` 时，前端直接拿到 `{...}`，不需要再取 `.data`。
- 小红书账号 Cookie（a1 + web_session）在后端 `t_xhs_accounts` 表中管理，支持多账号。
- **小红书 Cookie 会过期**（通常 7-30 天），发布失败时提示"无登录信息"表示 Cookie 已失效，需重新获取。
- 发布时支持多账号并发发布，用户可在发布步骤选择一个或多个账号。
- 历史记录复用功能：将文案和标题信息通过 sessionStorage 传递到创作流程。
- Coze 智能体返回的内容包裹在 markdown 代码块中 — `_extract_json()` 函数负责将其剥离提取。
- 发布流程使用 Playwright + xhs 库 (Python)，通过 `ThreadPoolExecutor` 线程池执行同步代码。
- `PublishRecord.note_url` 存储笔记短链接，`complete_url` 存储含 `xsec_token` 的完整 URL（用于后续数据同步）。
- 发布成功后自动将标题/文案/图片去重存入素材库（MaterialText + MaterialImage）。
- Python 版本要求 3.12+；包管理使用 `uv`。

### 数据库初始化

首次部署或重建数据库时，执行 `flask_api_operation/app/operation.sql`：

```bash
cd flask_api_operation
mysql -h localhost -u root -p xhs_operation < app/operation.sql
```

或使用 Python 执行（需安装 asyncmy）：

```bash
cd flask_api_operation
uv run python -c "import asyncio; import asyncmy; ..."
```

该 SQL 包含所有表结构、初始数据（用户、风格、模型）以及后续新增的字段（小红书账号表、素材表、发布记录扩展字段等）。
