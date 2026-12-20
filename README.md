# AI 保险商城 · 安心保

用户可以在商城筛选保险产品、模拟试算保费，也可以直接向 AI 顾问描述预算和保障需求。咨询具体条款时，点击回答中的引用编号，就能核对产品、章节和原文。

项目采用 React、TypeScript 和 Ant Design 构建前端，FastAPI 提供业务接口。LangChain 与 LangGraph 编排对话，PostgreSQL 保存业务数据和会话状态，Milvus 检索条款，Redis 缓存商城产品和用户展示资料。

[本地运行](#本地运行) · [完整图文演示](docs/demo/README.md) · [主要接口](#主要接口) · [智能体评测](agent-service/tests/evaluation/REPORT.md)

## 运行效果

| 商城按险种筛选 | 顾问回答与条款原文 |
| --- | --- |
| [![筛选医疗险后展示 3 款产品](docs/demo/products.png)](docs/demo/products.png) | [![点击回答中的引用，查看条款原文](docs/demo/source.png)](docs/demo/source.png) |

点击图片可看大图。[图文演示](docs/demo/README.md) 以同一款百万医疗险为例，展示条款问答、保费试算、演示订单和理赔指引，并提供 Redis 验证步骤。截图来自本地运行的应用，问答使用本机 Qwen3.5 0.8B 和 Milvus RRF 融合检索。

## 智能体评测

在 60 道固定检索题上，向量检索按产品 ID 过滤后，前三条结果包含全部标注证据的题数从 **33 道增加到 48 道**。这一指标衡量检索结果，最终回答和引用另行评测。

查看 [评测报告](agent-service/tests/evaluation/REPORT.md)、[离线交互版](agent-service/tests/evaluation/REPORT.html) 或 [Notebook](agent-service/tests/evaluation/evaluation.ipynb)，可对照文档解析、切分、检索和重排实验。

## 功能介绍

| 模块 | 当前能力 |
| --- | --- |
| 保险产品商城 | 展示产品卡片、产品详情，支持按医疗险、重疾险、寿险、意外险筛选；初始化脚本包含 12 款演示产品 |
| AI 保险顾问 | 根据险种和保费条件查询候选产品，通过工具调用辅助回答产品咨询和推荐问题 |
| 保险条款问答 | 按产品检索条款，点击正文引用可查看章节和原文，历史消息保留来源快照 |
| 流式对话 | 通过 SSE 逐步返回 AI 回复，前端支持 Markdown 消息展示 |
| 会话管理 | 支持新建、查询、重命名、删除会话，以及查看历史消息 |
| 多轮记忆 | 使用 PostgreSQL Checkpointer 持久化 LangGraph 状态，按会话恢复对话上下文 |
| 意图分流 | 结合规则和模型区分保险咨询、闲聊、理赔、人工服务等意图，并提供兜底回复 |
| 用户认证 | 注册、用户名或邮箱登录、令牌刷新和退出，按账号隔离私有数据 |
| 保费试算 | 根据产品模板展示投保选项，按模拟费率生成报价，登录后可创建演示订单 |
| 方案管理 | 组合推荐、人工确认和拒绝调整，支持恢复待确认任务并保留方案项状态 |
| 我的保障 | 查看方案、教学保单、理赔记录、理赔指引和演示订单，下载申请表 |

### 演示范围

产品 2、6、10 已配置模拟试算。产品详情页支持匿名试算，登录后生成的报价可以创建演示订单。订单与方案投保流程独立，只有待支付订单可以取消。

从已保存的方案进入投保流程。完成模拟支付后生成教学保单。未配置试算的产品可按方案预算演示。商城不实际扣款、承保、受理或支付理赔。人工服务仍是占位节点。

## 技术栈

| 层次 | 技术与用途 |
| --- | --- |
| 前端 | React 18、TypeScript、Vite 6、Ant Design 5 |
| Web 服务 | Python 3.14+、FastAPI、Uvicorn、Pydantic Settings |
| 智能体 | LangChain、LangGraph，负责意图识别、工具调用和工作流编排 |
| 对话模型 | 通过 DashScope 的 OpenAI 兼容接口配置模型 |
| 数据持久化 | PostgreSQL 16、SQLAlchemy 异步 ORM、asyncpg、psycopg |
| 缓存 | Redis 7、redis-py 异步客户端 |
| 知识库 | MinerU 文档解析、Ollama Embedding、Milvus 向量检索与 BM25 混合检索、DashScope 重排 |
| 部署与工具 | Docker Compose、Nginx、uv、npm、Attu |

## 系统架构

```mermaid
flowchart TD
    UI[React 商城 / 顾问页面] --> API[FastAPI 接口]
    API --> Products[产品查询]
    API --> Auth[账号鉴权与个人资料]
    API --> Threads[会话管理]
    API --> Graph[LangGraph 意图分流]
    Graph --> Advisor[保险顾问 Agent]
    Graph --> Chat[闲聊工作流]
    Graph --> Claim[保单 / 理赔记录 / 指引]
    Claim --> PG
    Graph --> Placeholder[人工占位节点与兜底回复]
    Advisor --> Tools[产品查询 / 条款检索 / 方案确认与保存]
    Tools --> PG[(PostgreSQL)]
    Tools --> Milvus[(Milvus)]
    Products --> PG
    Products -->|列表和详情| Redis[(Redis)]
    Auth -->|展示资料| Redis
    Auth -->|账号状态和资料| PG
    Threads --> PG
    Graph --> Checkpoint[会话状态 Checkpointer]
    Checkpoint --> PG
```

### Redis 缓存

商城列表按险种区分，详情按产品 ID 区分，“我的保障”按登录用户 ID 读取展示资料。首次查询从 PostgreSQL 读取并缓存 5 分钟，命中时直接返回。Redis 不可用时自动查库。手动更新数据库后，展示内容最多可能延迟 5 分钟更新。

账号是否停用每次请求都查库。密码、令牌、邮箱、保费试算、订单、保单和理赔记录均不写入 Redis。详见 [缓存键与验证命令](docs/demo/README.md#验证-redis-缓存)。

### 条款知识库流程

1. 从数据库读取产品信息，定位 `data/raw/kb/` 中对应的条款 PDF。
2. 使用 MinerU 解析 PDF，再通过模型整理 Markdown 标题结构。
3. 按章节生成父块，进一步切分为用于检索的子块。
4. 父块存入 PostgreSQL，子块通过 Ollama 生成向量后存入 Milvus。
5. 提问时按产品 ID 过滤，进行向量与 BM25 混合检索及语义重排，再读取父块作为顾问回答的上下文。

## 项目结构

```text
ai-insurance/
├── docs/demo/                   # 功能演示与运行截图
├── frontend/                    # 商城与 AI 顾问前端
│   ├── src/                     # 商城、聊天、投保演示页面与接口封装
│   ├── .env.example             # 本地开发代理配置示例
│   ├── Dockerfile               # 前端构建与 Nginx 镜像
│   └── nginx.conf               # 静态资源与 API / SSE 代理配置
├── agent-service/               # FastAPI 与智能体服务
│   ├── app/
│   │   ├── agents/              # 意图路由、顾问、闲聊及工具定义
│   │   ├── modules/             # 认证、产品、试算、方案、保单、理赔、订单与会话
│   │   ├── rag/                 # 文档入库、父子块与检索逻辑
│   │   ├── infra/               # 数据库连接池、Redis、模型与 Checkpointer
│   │   ├── core/                # 配置、日志、异常处理
│   │   └── main.py              # 应用入口
│   ├── data/raw/kb/             # 保险条款 PDF
│   ├── data/raw/rate_tables/    # 费率表资料
│   ├── scripts/ingest_rag.py    # 条款知识库导入脚本
│   ├── tests/                   # 单元测试、智能体评测与 Notebook
│   └── pyproject.toml           # Python 依赖与版本要求
└── deploy/
    ├── docker-compose.yml       # PostgreSQL、Redis、Milvus 及配套服务
    ├── docker-compose.silo.yml  # 对象存储 Silo 可选覆盖配置
    ├── postgres/init/           # 建表与演示数据初始化脚本
    └── milvus/user.yaml         # Milvus 重排模型配置
```

## 本地运行

### 1. 准备环境与配置

准备 Python 3.14+、uv、Node.js 20+、npm 和 Docker Compose。体验商城、试算和我的保障可跳过向量模型与知识库导入。使用 AI 顾问需要配置对话模型，条款检索还需要 Ollama 和 Milvus，首次解析 PDF 需要 MinerU 凭据。

首次运行将 [配置示例](agent-service/.env-example) 复制到 `agent-service/.env`。保留配置项并按需替换模型名称、接口地址和凭据。

```dotenv
APP_NAME=安心保AI保险商城
APP_HOST=127.0.0.1
APP_PORT=8001
APP_DEBUG=true
LOGGING_LEVEL=INFO

DB_HOST=127.0.0.1
DB_PORT=5432
DB_NAME=insurance
DB_USER=insurance
DB_PASSWORD=insurance123

REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_DB=0

DASHSCOPE_NAME=your-dashscope-model
DASHSCOPE_API_KEY=your-dashscope-api-key
DASHSCOPE_BASE_URL=your-openai-compatible-base-url

# 用 openssl rand -hex 32 生成 JWT_SECRET 并保存到 .env
# 未设置时每个进程启动时随机生成，多进程部署需共用密钥
ACCESS_TOKEN_MINUTES=30
REFRESH_TOKEN_DAYS=7
COOKIE_SECURE=false

MINERU_TOKEN=your-mineru-token
MILVUS_HOST=127.0.0.1
MILVUS_PORT=19530
```

数据库连接参数应与 Compose 配置一致。首次配置 Milvus 时，将 `deploy/milvus/user.example.yaml` 复制为同目录下的 `user.yaml`，再设置 `credential.dashscope_apikey.apikey`，供条款检索的语义重排功能使用。本地 `user.yaml` 已加入 Git 忽略规则，其中的凭据不会自动读取后端 `.env`。

### 2. 启动基础设施

仅运行商城、试算、我的保障和缓存时，在项目根目录启动这两项即可。

```bash
docker compose -f deploy/docker-compose.yml up -d postgres redis
docker compose -f deploy/docker-compose.yml exec redis redis-cli PING
```

如果返回 `PONG`，说明 Redis 已就绪。默认仅绑定本机 `127.0.0.1:6379`。改端口时，需同时设置 Compose 启动环境和后端 `.env` 中的 `REDIS_PORT`。

运行完整条款问答时，使用仓库提供的 Silo 对象存储覆盖配置启动全部服务。

```bash
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.silo.yml up -d
docker compose -f deploy/docker-compose.yml -f deploy/docker-compose.silo.yml ps
```

完整配置包含 PostgreSQL、Redis、etcd、对象存储、Milvus 和 Attu。PostgreSQL 在首次初始化空数据目录时执行建表及演示数据脚本。后端启动时会自动创建 LangGraph Checkpointer 的表。

已有数据库请在项目根目录单独运行增量迁移。脚本可重复执行，保留现有数据。自定义数据库名和用户时相应替换命令参数。

```bash
docker compose -f deploy/docker-compose.yml exec -T postgres psql -v ON_ERROR_STOP=1 -U insurance -d insurance < deploy/postgres/init/03-insurance.sql
```

详细的镜像选择、端口和网络说明见 [部署文档](deploy/README.md)。当前 Compose 配置只包含基础设施，前后端按以下步骤单独运行。

### 3. 准备向量模型

确保本机 Ollama 服务已启动，然后下载项目使用的 Embedding 模型：

```bash
ollama pull qwen3-embedding:0.6b
```

当前代码使用 Ollama 默认连接地址，模型名称与 1024 维配置见 `agent-service/app/rag/__init__.py` 和知识库导入脚本。

### 4. 导入知识库并启动后端

从项目根目录进入后端目录，安装依赖：

```bash
cd agent-service
uv sync --locked
```

首次使用条款问答前，在该目录执行导入脚本。导入会调用 MinerU、模型接口和 Ollama，并将结果写入 PostgreSQL 与 Milvus：

```bash
uv run python -m scripts.ingest_rag
```

条款 PDF 文件名需要与数据库产品记录的 `clause_name` 一致。更新条款后可重新运行脚本，它会替换对应产品的旧知识块。

随后启动服务：

```bash
uv run python -m app.main
```

默认地址：

- 健康检查：<http://127.0.0.1:8001/health>
- Swagger 接口文档：<http://127.0.0.1:8001/docs>

### 5. 启动前端

在新的终端中，从项目根目录执行：

```bash
cd frontend
npm ci
npm run dev
```

访问 <http://localhost:5173>。开发服务器默认将 `/api` 代理到 `http://127.0.0.1:8001`，需要调整时将 `frontend/.env.example` 复制为 `frontend/.env.local`，修改 `VITE_BACKEND_HOST` 和 `VITE_BACKEND_PORT`。

点击“登录”注册自己的账号。要体验已有的两张教学保单和理赔案件，可以在 `agent-service` 目录运行 `uv run python -m scripts.init_demo_password`，为预置的 `demo` 账号首次设置本地密码。

可向顾问提问

- “我想了解医疗险，有哪些产品？”
- “帮我找最低保费在 500 元以内的意外险产品。”
- “请查询达尔文 12 号的条款，说明等待期和责任免除。”

## 主要接口

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/health` | 健康检查 |
| GET | `/api/v1/products` | 产品列表，支持 `category` 筛选 |
| GET | `/api/v1/products/candidates` | 按险种与保费条件查询候选产品 |
| GET | `/api/v1/products/{product_id}`、`/api/v1/products/{product_id}/pricing-schema` | 产品详情、试算表单 |
| POST | `/api/v1/auth/register`、`/api/v1/auth/login`、`/api/v1/auth/refresh`、`/api/v1/auth/logout` | 注册、登录、刷新和退出 |
| GET | `/api/v1/auth/me` | 登录用户的 ID、用户名和展示名 |
| POST | `/api/v1/premium/calculate` | 试算，支持嵌套和点分字段，报价有效期 30 分钟 |
| GET | `/api/v1/premium/quotes/{quote_id}` | 查询本人有效报价 |
| GET | `/api/v1/insurance-plans`、`/api/v1/insurance-plans/{plan_id}` | 方案列表和详情 |
| GET / PUT | `/api/v1/insurance-plans/current` | 查询或保存最近更新且未全部投保的方案 |
| PATCH | `/api/v1/insurance-plans/{plan_id}/items/{item_id}/insured` | 模拟投保，可用查询参数 `quote_id` 指定本人同产品报价，省略时按方案项预算演示 |
| GET | `/api/v1/policies`、`/api/v1/claims` | 保单和理赔列表，追加对应 ID 查详情 |
| GET | `/api/v1/claim-guides/{policy_id}`、`/api/v1/claim-guides/application-form` | 理赔指引和申请表 |
| GET / POST | `/api/v1/orders` | 查询、创建订单，支持 `idempotency_key` |
| GET / POST | `/api/v1/orders/{order_id}`、`/api/v1/orders/{order_id}/cancel` | 查询详情、取消订单 |
| POST | `/api/v1/chat-threads` | 创建会话 |
| GET | `/api/v1/chat-threads` | 查询当前用户的会话列表 |
| PATCH | `/api/v1/chat-threads/{thread_id}` | 重命名会话 |
| DELETE | `/api/v1/chat-threads/{thread_id}` | 删除会话及历史状态 |
| GET | `/api/v1/chat-threads/{thread_id}/messages` | 查询历史消息 |
| POST | `/api/v1/chat` | SSE 流式对话 |

产品查询、公开试算、申请表下载、注册、登录、刷新和退出可不带访问令牌。`/api/v1/auth/me` 及其他私有接口需要 `Authorization: Bearer <access_token>`。刷新令牌通过 HttpOnly Cookie 传递，启用 HTTPS 时请设置 `COOKIE_SECURE=true`。

### 对话与方案确认

创建会话后向 `/api/v1/chat` 提交 `thread_id` 和 `message` 或 `decision`，二者互斥。`payload` 预留，当前仅接受空对象。普通消息和删除操作在会话执行期间返回 409。等待确认时请先提交决策。

- `message` 为文本片段，`additional_info` 携带产品、方案项、保单或条款来源。
- `interrupt` 返回确认对象数组，历史接口返回单个对象或 `null`。将当前的 `confirmation_id` 放入 `decision`。同一会话首次确认可省略该字段。批准用 `{"action":"approve","confirmation_id":"..."}`，拒绝用 `{"action":"reject","confirmation_id":"...","reject_reason":"预算偏高"}`。
- `done` 返回 `{"thread_id":"...","finish_reason":"stop"}`。流中错误以 `error` 和 `{"code":"...","message":"..."}` 结束。异常断流时重读历史，避免重复提交。
- 顾问工具与 PUT 共用保存逻辑。无当前方案时新建，更新和投保时递增版本，保留已投保项。全部投保后再保存将创建新方案。

### 验证

在 `agent-service` 目录运行 `uv run python -m unittest discover -s tests -v`。单元测试使用本地测试数据，不写业务库。

[评测运行说明](agent-service/tests/evaluation/README.md) 包含离线复核、读取现有 PostgreSQL 和 Milvus 索引、重新运行模型评测的步骤。

前端在 `frontend` 目录运行 `npm run build` 进行类型检查与构建。
