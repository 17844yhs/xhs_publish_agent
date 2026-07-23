# 智能运营平台：小红书内容发布助手

一个面向内容运营场景的 AI 辅助平台，支持从主题输入到内容生成、封面图生成、图文排版和自动发布到小红书的一整套流程。

项目包含前后端两部分：

- 前端：Vue 3 + Vite + Element Plus
- 后端：FastAPI + Tortoise ORM + MySQL

---

## 项目简介

本项目致力于帮助内容运营者快速完成以下工作：

- 输入主题后，自动生成运营板块和标题
- 调用 AI 生成文案内容
- 生成封面图并进行图文排版
- 管理素材库与发布历史
- 通过自动化流程发布到小红书

整个流程可以概括为：

输入主题 → AI 生成选题/标题 → AI 生成文案 → AI 生成封面 → 编辑排版 → 一键发布

---

## 核心功能

- 🔐 用户登录与认证
- 🤖 AI 生成选题、标题和文案
- 🎨 AI 生成封面图
- 📸 支持正文图片上传与素材管理
- 📝 历史发布记录与复用
- 🚀 自动化发布到小红书
- ⚙️ 支持多小红书账号配置

---

## 技术栈

### 后端

- Python 3.12+
- FastAPI
- Tortoise ORM
- MySQL
- PyJWT
- Coze API
- DashScope / 通义千问
- Aliyun OSS
- Playwright + xhs 发布库

### 前端

- Vue 3
- Vite
- Element Plus
- Pinia
- Vue Router
- Axios

---

## 项目结构

```text
xhs_publish_agent/
├── flask_api_operation/   # 后端服务
│   ├── app/                # 核心业务代码
│   ├── migrations/         # 数据库迁移文件
│   ├── main.py             # FastAPI 启动入口
│   └── pyproject.toml      # Python 依赖配置
├── vue_operation/          # 前端页面
│   ├── src/                # Vue 源码
│   ├── scripts/            # 发布脚本
│   └── package.json        # 前端依赖配置
└── README.md               # 项目说明
```

---

## 快速开始

### 1. 环境要求

- Python >= 3.12
- Node.js >= 18
- MySQL 数据库
- pnpm
- uv

### 2. 后端启动

```bash
cd flask_api_operation
uv sync
uv run python main.py
```

默认后端服务会启动在：

- http://127.0.0.1:8000

### 3. 前端启动

```bash
cd vue_operation
pnpm install
pnpm dev
```

默认前端访问地址：

- http://localhost:5173

---

## 环境变量配置

### 后端环境变量

在 [flask_api_operation](flask_api_operation) 目录下创建 `.env` 文件，配置如下内容：

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_password
DB_NAME=xhs_operation

JWT_SECRET=your-secret-key

COZE_TOKEN=your_coze_token
BOT_ID_TOPIC=your_topic_bot_id
BOT_ID_CONTENT=your_content_bot_id
BOT_ID_XHS_STAT=your_note_stat_bot_id
USER_ID=your_coze_user_id

QWEN_KEY=your_qwen_api_key

OSS_ACCESS_KEY_ID=your_oss_access_key_id
OSS_ACCESS_KEY_SECRET=your_oss_access_key_secret
OSS_REGION=your_oss_region
OSS_BUCKET=your_oss_bucket
OSS_ENDPOINT=your_oss_endpoint
```

### 前端环境变量

在 [vue_operation](vue_operation) 目录下创建 `.env` 文件：

```env
VITE_API_BASE=/api
```

---

## 数据库初始化

首次部署时，需要准备数据库并执行初始化 SQL：

```bash
cd flask_api_operation
mysql -h localhost -u root -p xhs_operation < app/operation.sql
```

也可以结合 Aerich 进行迁移管理：

```bash
uv run aerich migrate
uv run aerich upgrade
```

---

## 使用说明

1. 启动后端和前端
2. 登录系统
3. 输入主题，生成板块和标题
4. 生成文案与封面图
5. 编辑图文内容并上传图片
6. 选择账号并发布到小红书

---

## 注意事项

- 当前项目中密码为明文存储，生产环境建议改为哈希加密
- 小红书账号 Cookie 可能会过期，需要定期更新
- 发布流程依赖外部服务（Coze、通义千问、阿里云 OSS、小红书账号状态）
- 由于自动化发布涉及浏览器登录与账号环境，实际可用性取决于账号和平台规则

---

## 许可证

当前项目未声明正式开源许可证，若需要用于商业或二次开发，请先确认代码归属与授权情况。

---

## 贡献说明

欢迎提交 Issue 或 Pull Request。

如果你希望继续完善这个项目，可以从以下方向入手：

- 优化前端交互和页面体验
- 增加测试覆盖
- 增强发布稳定性
- 接入更多内容平台

---

如果你需要，我也可以继续帮你把这个 README 再整理成更适合 GitHub 展示的英文版或更精美的版本。