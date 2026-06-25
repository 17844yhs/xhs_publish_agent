# 智能运营平台 - 前端

AI 驱动的小红书内容运营平台前端，支持从主题输入到一键发布的完整创作流程。

## 功能

- 🔐 用户登录认证（JWT）
- 🤖 AI 选题生成 — 输入主题，自动生成板块与标题
- ✍️ AI 文案创作 — 根据选中标题自动撰写文章
- 🎨 AI 封面生成 — 多风格选择，通义千问生成封面图
- 📱 图文排版 — 拖拽编排，手机模型实时预览
- 🚀 一键发布 — Puppeteer 自动化发布到小红书
- 📋 历史记录 — 查看过往发布内容与状态
- 🗂️ 素材库 — 图片与文案素材管理
- ⚙️ 多账号管理 — 小红书 Cookie 配置

## 技术栈

| 类别 | 技术 |
|------|------|
| 框架 | Vue 3 (Composition API + Options API) |
| 构建 | Vite 6 |
| UI 库 | Element Plus |
| 状态管理 | Pinia |
| 路由 | Vue Router 4 |
| HTTP | Axios |
| 样式 | SCSS |
| 自动化 | Puppeteer（发布脚本） |

## 快速开始

### 环境要求

- Node.js >= 18
- pnpm

### 安装与运行

```bash
# 安装依赖
pnpm install

# 启动开发服务器（端口 5173）
pnpm dev

# 生产构建
pnpm build

# 预览构建产物
pnpm preview
```

### 环境变量

复制 `.env.example` 为 `.env`：

```bash
cp .env.example .env
```

```env
VITE_API_BASE=/api   # API 基础路径，开发时由 Vite 代理转发到后端
```

开发环境下，Vite 会自动将 `/api` 前缀的请求代理到 `http://127.0.0.1:8000`，并去掉 `/api` 前缀。

## 目录结构

```
vue_operation/
├── src/
│   ├── apis/              # API 接口定义
│   │   ├── index.js       # 所有业务接口函数
│   │   └── request.js     # Axios 实例（拦截器、统一错误处理）
│   ├── assets/            # 静态资源
│   ├── components/        # 公共组件
│   ├── config/            # 配置
│   │   ├── index.js       # Axios 基础配置
│   │   └── enums.js       # 枚举常量
│   ├── router/
│   │   └── index.js       # 路由配置（含登录鉴权守卫）
│   ├── store/
│   │   └── userStore.js   # 用户信息 Pinia store
│   ├── utils/
│   │   ├── cookie.js      # Cookie 读写工具
│   │   ├── handleError.js # 统一错误通知
│   │   └── xiaohongshu.js # 小红书多账号 localStorage 管理
│   ├── views/
│   │   ├── Login.vue              # 登录页
│   │   ├── Layout.vue             # 布局壳（顶栏 + 侧栏）
│   │   ├── HomeContainer.vue      # 子路由容器
│   │   ├── Home.vue               # 首页（旧版）
│   │   ├── CreatePublish.vue      # 创作中心（五步流程）
│   │   ├── History.vue            # 历史记录
│   │   ├── Material.vue           # 素材库
│   │   └── XiaohongshuSettings.vue # 小红书账号配置
│   ├── App.vue            # 根组件
│   └── main.js            # 入口文件
├── scripts/
│   └── publish-xiaohongshu.mjs  # Puppeteer 发布脚本
├── index.html
├── vite.config.ts
├── package.json
└── .env.example
```

## 与后端协作

前端通过 Vite 开发代理与后端通信：

```
浏览器 → http://localhost:5173/api/v1/create/start
         ↓ (Vite proxy)
         http://127.0.0.1:8000/v1/create/start
```

所有 API 请求由 `src/apis/request.js` 中的 Axios 实例统一处理，自动携带 JWT 令牌、解包响应数据、处理错误。

## 发布脚本

```bash
node scripts/publish-xiaohongshu.mjs <payload.json>
```

Payload 结构：
```json
{
  "cookie": "小红书登录 Cookie 字符串",
  "title": "标题",
  "content": "正文",
  "images": ["图片路径..."]
}
```