# AI-WAF · 智能 Web 应用防火墙

<p align="center">
  基于 AI 大模型 + 传统规则引擎的双引擎 Web 应用防火墙
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.11-blue?logo=python" alt="Python">
  <img src="https://img.shields.io/badge/Vue-3.5-green?logo=vue.js" alt="Vue 3">
  <img src="https://img.shields.io/badge/FastAPI-0.116-teal?logo=fastapi" alt="FastAPI">
  <img src="https://img.shields.io/badge/Docker-Compose-blue?logo=docker" alt="Docker">
  <img src="https://img.shields.io/badge/License-MIT-yellow" alt="License">
</p>

---

## 简介

AI-WAF 是一款面向中小型网站的智能 Web 应用防火墙，以反向代理模式工作，在传统规则引擎基础上集成 AI 大模型分析能力，为 Web 应用提供全方位安全防护。

### 核心亮点

- **双引擎检测** — 规则引擎实时拦截 + AI 大模型深度分析，兼顾速度与准确率
- **可视化管理** — 美观的 Vue 3 管理面板，攻击态势、地理分布一目了然
- **开箱即用** — Docker 一键部署，内置常见攻击检测规则，零配置即可防护
- **灵活扩展** — 支持 OpenAI / Ollama 等多种 AI 后端，规则可自定义导入导出

## 功能一览

| 模块 | 能力 |
|------|------|
| **规则引擎** | SQL 注入、XSS、路径遍历、命令注入、文件包含等 20+ 内置规则，支持自定义 |
| **AI 分析** | 对接 OpenAI / Ollama 大模型，对可疑请求进行智能研判 |
| **速率限制** | 多维度频率控制（IP/URL/全局），支持滑动窗口、验证码挑战 |
| **Bot 防护** | JavaScript 挑战 + Cookie 验证，有效区分人机流量 |
| **地理封锁** | 基于 GeoIP + ip2region 的国家/省份级访问控制 |
| **IP 管理** | 黑白名单手动管理 + 基于攻击频率的自动封禁策略 |
| **响应检测** | 出站流量敏感信息泄露检测（身份证、手机号、银行卡等） |
| **URL 白名单** | 可信路径免检放行，避免误判 |
| **SSL/TLS** | HTTPS 证书上传与管理，支持 SNI 多站点 |
| **攻击日志** | 完整请求记录，支持详情查看、误报标记、批量导出 |
| **访问日志** | 全量访问记录，支持多维筛选与导出 |
| **数据看板** | 实时攻击态势、趋势图、Top IP/URL、省份地图、AI 分析概览 |
| **通知告警** | 邮件 / Webhook 告警通道，可配置告警规则 |
| **多用户** | 管理员/操作员角色，操作审计日志 |

## 技术栈

```
┌─────────────────────────────────────────────────────────┐
│                    Nginx (管理面板 :9443)                 │
│                    Vue 3 + Ant Design Vue                │
├─────────────────────────────────────────────────────────┤
│          FastAPI 后端 (:8000)        │  aiohttp 代理 (:80/443)  │
│     SQLAlchemy · Pydantic · JWT      │  规则引擎 · AI引擎 · Bot防护  │
├─────────────────────────────────────────────────────────┤
│         PostgreSQL 15          │          Redis 7            │
│        数据持久化存储           │      缓存 · 速率计数          │
└─────────────────────────────────────────────────────────┘
```

| 层级 | 技术 |
|------|------|
| 前端 | Vue 3.5、Ant Design Vue 4、ECharts 6、Pinia、Vue Router |
| 后端 | Python 3.11、FastAPI、SQLAlchemy 2 (async)、Pydantic 2 |
| 代理 | aiohttp、httpx、h2 (HTTP/2) |
| AI | OpenAI API / Ollama（可选） |
| 数据 | PostgreSQL 15、Redis 7 |
| 地理 | MaxMind GeoLite2 + ip2region |
| 部署 | Docker Compose |

## 项目结构

```
ai-waf/
├── backend/                    # 后端 API 服务
│   ├── api/                    #   路由层（23 个模块）
│   ├── models/                 #   ORM 数据模型（21 张表）
│   ├── schemas/                #   Pydantic 验证模型
│   ├── services/               #   业务逻辑层
│   ├── middleware/              #   JWT认证 · 权限 · 审计
│   ├── tasks/                  #   后台任务（告警/清理/报表）
│   ├── utils/                  #   工具（加密/IP查询）
│   ├── main.py                 #   应用入口
│   └── config.py               #   配置管理
├── proxy/                      # 反向代理服务
│   ├── middleware/              #   中间件链
│   │   ├── ip_filter.py        #     IP 黑白名单
│   │   ├── url_whitelist.py    #     URL 白名单
│   │   ├── rate_limiter.py     #     速率限制
│   │   ├── bot_protection.py   #     Bot 防护
│   │   ├── rule_engine.py      #     规则匹配引擎
│   │   ├── ai_engine.py        #     AI 分析引擎
│   │   └── response_filter.py  #     响应检测
│   ├── ai/                     #   AI 适配器（OpenAI/Ollama）
│   ├── geo/                    #   地理数据库
│   ├── rules/                  #   默认规则集
│   └── proxy_server.py         #   代理核心
├── frontend/                   # 前端管理面板
│   └── src/
│       ├── api/                #   API 接口层
│       │   ├── monitoring/     #     监控（日志/看板/分析）
│       │   ├── protection/     #     防护（规则/IP/速率...）
│       │   ├── ai/             #     AI（模型/配置/日志）
│       │   └── system/         #     系统（站点/用户/证书...）
│       ├── components/         #   组件库
│       │   ├── charts/         #     图表组件
│       │   └── common/         #     通用组件
│       ├── views/              #   页面
│       ├── store/              #   状态管理
│       ├── router/             #   路由
│       └── layouts/            #   布局
├── database/
│   └── init.sql                # 数据库初始化（21 张表）
├── docker-compose.yml          # 容器编排
├── .env.example                # 环境变量模板
└── Makefile                    # 常用命令快捷方式
```

## 快速开始

### 环境要求

- Docker 20.10+
- Docker Compose V2
- 2 核 CPU / 4GB 内存 / 2GB 磁盘

### 一键部署

```bash
# 1. 克隆项目
git clone <repo-url> ai-waf
cd ai-waf

# 2. 配置环境变量
cp .env.example .env
# 编辑 .env，修改数据库密码、Redis密码、JWT密钥等

# 3. 启动所有服务
docker compose up -d

# 4. 查看运行状态
docker compose ps
```

### 访问地址

| 服务 | 地址 | 说明 |
|------|------|------|
| 管理面板 | `http://localhost:9443` | Web 管理界面 |
| WAF 代理 | `http://localhost:80` | HTTP 代理入口 |
| WAF 代理 | `https://localhost:443` | HTTPS 代理入口 |
| 后端 API | `http://localhost:8000` | RESTful API |

### 默认账号

- 用户名：`admin`
- 密 码：见 `.env` 中 `DEFAULT_ADMIN_PASSWORD`

> ⚠️ 首次登录后请立即修改管理员密码

### 启用 AI 分析（可选）

```bash
# 启动本地 Ollama 并下载模型
make ollama-pull

# 或在管理面板 → AI 模型中配置 OpenAI API
```

## 常用命令

```bash
make up          # 启动服务
make down        # 停止服务
make restart     # 重启服务
make logs        # 查看实时日志
make build       # 重新构建镜像
make backup      # 备份数据库
make clean       # 清理所有数据（危险）
```

## 配置说明

所有配置通过 `.env` 文件管理，主要配置项：

| 变量 | 说明 | 默认值 |
|------|------|--------|
| `DB_PASSWORD` | PostgreSQL 密码 | 必填 |
| `REDIS_PASSWORD` | Redis 密码 | 必填 |
| `JWT_SECRET` | JWT 签名密钥（≥32位） | 必填 |
| `AES_KEY` | AES 加密密钥（32位） | 必填 |
| `DEFAULT_ADMIN_PASSWORD` | 管理员初始密码 | 必填 |
| `LOG_LEVEL` | 日志级别 | `INFO` |
| `TRUST_XFF` | 信任 X-Forwarded-For | `true` |
| `TZ` | 时区 | `Asia/Shanghai` |

## 请求处理流程

```
客户端请求
    │
    ▼
┌──────────────┐
│  IP 黑白名单  │ ── 命中黑名单 → 403 拦截
└──────┬───────┘
       ▼
┌──────────────┐
│  URL 白名单   │ ── 命中白名单 → 直接放行
└──────┬───────┘
       ▼
┌──────────────┐
│  速率限制     │ ── 超出阈值 → 429 / 验证码
└──────┬───────┘
       ▼
┌──────────────┐
│  Bot 防护     │ ── JS 挑战未通过 → 拦截
└──────┬───────┘
       ▼
┌──────────────┐
│  规则引擎     │ ── 规则匹配 → 403 拦截
└──────┬───────┘
       ▼
┌──────────────┐
│  AI 分析引擎  │ ── AI 判定恶意 → 403 拦截
└──────┬───────┘
       ▼
   转发至源站
       │
       ▼
┌──────────────┐
│  响应检测     │ ── 检测敏感信息泄露
└──────┬───────┘
       ▼
  返回给客户端
```

## 数据库

PostgreSQL 15，共 21 张表：

- `users` / `audit_logs` — 用户与审计
- `sites` / `certificates` — 站点与证书
- `rules` — 安全规则
- `ip_blacklist` / `ip_whitelist` — IP 名单
- `url_whitelist` — URL 白名单
- `rate_limit_rules` — 速率限制规则
- `geo_rules` — 地理封锁规则
- `bot_protection_config` — Bot 防护配置
- `auto_ban_policies` — 自动封禁策略
- `response_detection_rules` — 响应检测规则
- `attack_logs` / `access_logs` — 攻击与访问日志
- `ai_models` / `ai_config` — AI 模型与配置
- `notification_channels` / `alert_rules` — 通知与告警
- `block_page_config` — 拦截页配置
- `system_settings` — 系统设置

## License

MIT
