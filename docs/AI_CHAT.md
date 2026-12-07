# AI 第一步：模型配置、多会话与加密历史

> 2026-12-07 部署修正：旧安装器可能将依赖装成 root 专用权限。已部署服务器使用小修复包，之后完整部署使用 r2 包，详见 [依赖权限修复](AI_DEPENDENCY_PERMISSIONS.md)。原交付结果保留为历史记录。

> 同日权限更新：站点启用后，所有登录用户均可使用自己的 Key，旧账号白名单已移除。当前规则、管理命令与最新更新包见 [AI_OPEN_ACCESS.md](AI_OPEN_ACCESS.md)。

实施日期：2026-12-07。对应 [AI 分步计划](AI_MODULE_PLAN.md) 第一步，包含用户补充的“在页面填写 API Key、模型标识，并在聊天中选择已接入模型”。本次完成本机开发与验证，服务器更新和真实 DeepSeek 调用尚待执行。

> 同日补充已完成：DeepSeek、千问、Kimi、智谱配置和 Markdown 阅读展示。新增文件、最新测试与当前更新包见 [多服务商与阅读模式](AI_MODELS_READING.md)。

## 1. 完成内容与使用方法

- 左侧新增可用的“AI 助手”入口 `/ai`，提供模型配置、独立会话列表、消息区域。
- 添加配置时填写显示名称、服务商、API 地址、API Key、模型名称 / 版本 ID。支持 DeepSeek、通义千问、Kimi 和智谱的官方地址，详见补充说明；模型标识可手动填写，不接受任意代理地址。
- “保存配置”只加密入库，不调用模型；“保存并测试连接”会额外发送一条简短测试请求，可能产生少量 API 费用。
- 编辑配置时 Key 留空表示保留原 Key；填写新值则替换。服务器不会把原 Key 返回页面。成功保存后清空页面中的临时 Key 输入。
- 新建、切换、重命名、确认删除聊天；每个聊天记录默认选择的配置，顶部下拉框可切换。历史消息保留实际回复使用的模型与配置名称。
- 刷新后重新读取会话列表，默认打开最近更新的聊天。各聊天互不自动共享上下文；每页 30 个会话、每次读取 50 条消息，可加载更早消息。
- 发送采用普通非流式回复，页面显示处理状态；支持 Ctrl / Command + Enter 发送、Enter 换行。模型回复使用安全 Markdown 阅读展示，支持标题、列表、表格与代码块；用户消息保持文字展示，不执行原始 HTML 或自动加载远程图片。
- 重命名、删除、放弃输入使用页面内对话框，路由切换与退出登录复用现有草稿保护入口。
- 站点 AI 尚未启用或内容密钥不可用时，展示原因并停止使用，不降级为明文保存。

站点启用后，所有登录用户均可使用各自的配置。**不会把某个账号的 Key 作为平台公用额度。**

本步没有接入 Tool Calling、Skill、附件、联网搜索或工作区读取；AI 无法操作任务、灵感、日程、日记、笔记和文档。下一步仍需用户确认开始。

## 2. 数据流与隐私

```text
填写模型配置
  → 登录鉴权与站点开关
  → 校验服务商、官方 HTTPS 地址、模型标识与 Key 格式
  → 使用独立内容密钥加密配置
  → MySQL 保存密文
  → 返回不含 Key 的配置摘要

发送聊天
  → 校验会话归属与版本
  → 持久化请求编号、调用占用与加密的用户消息
  → 提交数据库事务，释放锁
  → 解密当前配置和当前会话选取的成功历史
  → 当前配置的官方模型 API
  → 重新校验请求状态
  → 加密保存回复、模型快照并返回状态
```

配置（含 API Key）、会话标题和消息正文使用现有 `ContentCrypto` 加密，密钥仍位于项目外的受限文件。加密上下文绑定账号、对象类型、记录 ID、字段和版本，防止跨记录替换密文。

服务器端加密保护存储；后端在授权请求中仍需解密，选中的上下文会发送至当前服务商；跨服务商或地址切换需要确认。服务器具备使用 Key 的能力。归属、关联 ID、角色、序号、调用状态、时间与用量等必要元数据保留可查询形式，不能宣称整个数据库全部不可见。

页面只在本次编辑期间暂存手动输入的 Key，不写入 localStorage 或前端环境变量；后端不回传明文 Key，不向日志写入 Prompt、Key 或厂商原始错误。AI API 响应统一设置 `Cache-Control: no-store`。

## 3. 数据库变化

迁移：`0020_ideas → 0021_ai_chat`，新增四张表，不修改已有业务表字段。

| 表 | 用途 | 主要字段 |
| --- | --- | --- |
| `ai_model_configs` | 个人模型配置 | user_id、revision、encrypted_payload、时间；密文内有名称、服务商、地址、模型和 API Key |
| `ai_conversations` | 独立聊天 | user_id、config_id、revision、加密标题、next_sequence、时间 |
| `ai_messages` | 聊天消息 | user_id、conversation_id、run_id、role、sequence、revision、加密正文与模型快照、时间 |
| `ai_runs` | 请求去重、占用、限额和用量 | 请求 UUID、user_id、kind、配置 ID 与版本、状态、active_user_id、到期时间、错误码和 Token 用量 |

`active_user_id` 唯一约束配合用户行锁，使同账号同时只能有一个付费请求。`conversation_id + sequence` 与 `run_id + role` 唯一约束保护消息顺序和请求对应关系。

删除模型配置保留聊天消息，并将相关聊天的默认模型清空，用户需重新选择。删除聊天会删除其消息；最小调用元数据保留用于限额和追踪，避免通过删除聊天绕过限额。数据库降级会在任何 AI 表有记录时拒绝执行，防止直接丢失数据。

本机在迁移前生成受限 MySQL 备份：`D:\FocusNest\releases\ai-development-backup-20261207-103647\focusnest-before-ai.sql`。迁移前后既有表记录数一致，新 AI 表均为 0。MySQL 专项测试使用虚构账号并回滚。

## 4. 请求与上下文规则

- 每账号最多 20 个配置、200 个聊天，每聊天最多 500 次提问；单条输入最多 4000 字符，普通回复上限 2048 输出 Token。
- 每分钟最多 6 次、滚动 24 小时最多 200 次调用，包含连接测试和已提交的失败请求。首次校验失败、未发起调用的请求不计入。
- 每次最多携带最近 10 轮成功的完整问答，历史内容合计最多 12000 字符，另加当前问题和固定系统提示。较早记录继续保存，但不保证进入每次模型上下文。
- 失败和结果未知的消息不作为成功历史发送。上下文被截取时显示提示，模型回复达到长度上限时也显示提示。
- 浏览器为调用生成 `request_id`。相同账号、会话、内容和请求编号的重复提交只返回原状态，不再次调用厂商；改变内容需新请求编号。
- 测试请求也有请求编号，绑定配置 ID 与版本。刷新状态只查询后端，不产生模型调用。
- 进程中断或调用超过 3 分钟占用期限，记录变为结果未知并解除占用，不自动重发。接口超时不保证厂商没有计费，用户先查状态再决定是否重新发送。
- Provider 禁止跳转、忽略环境代理，限制响应体大小、等待时间与格式，只调用官方地址，不执行返回的工具请求，也不保存推理字段作为回答。

## 5. 新增文件与关键函数

| 文件 | 主要作用 |
| --- | --- |
| `backend/app/ai/providers/base.py` | `Reply` 定义回复结构，`LLMProvider` 定义模型调用接口 |
| `backend/app/ai/providers/deepseek.py` | `DeepSeekProvider.complete` 调用官方接口，控制请求和回复上限、错误脱敏，关闭工具及思考模式输入 |
| `backend/app/ai/schemas/chat.py` | Pydantic 输入结构、官方地址与模型标识校验、SecretStr Key 输入、UUID 版本与请求编号 |
| `backend/app/ai/services/chat.py` | `save_model` 保存配置；`save_conversation` 管理会话；`send` 组织上下文与占用；`execute` 调用并存回复；`request_status` 查状态 |
| `backend/app/models/ai.py` | 四张 AI 表的 SQLAlchemy 模型、外键、索引及唯一约束 |
| `backend/app/api/v1/endpoints/ai.py` | AI 登录入口、白名单依赖、配置、会话、发送及查询接口 |
| `backend/alembic/versions/0021_ai_chat.py` | 创建 AI 表，检查降级前是否已有数据 |
| `backend/scripts/manage_ai.py` | 启用或停用全站登录用户的 AI 功能；不处理 DeepSeek Key；保留配置文件原有权限 |
| `backend/tests/test_ai.py` | 加密 CRUD、账号隔离、上下文、版本、重复请求、占用恢复和限额测试 |
| `backend/tests/test_ai_provider.py` | 使用 HTTPX MockTransport 验证接口适配、错误、超时、不跟随重定向和迁移保护 |
| `frontend/src/api/ai.ts` | AI 类型与请求封装；模型调用等待与普通接口区分，提供厂商错误解释 |
| `frontend/src/views/AIView.vue` | 模型表单、会话列表、聊天、内嵌确认对话框、旧响应隔离及草稿保护 |
| `frontend/tests/ai.test.mjs` | 输入保存、失败保留、响应隔离、同步不重发、HTML 转义、重命名与离开提醒 |
| `deploy/install_ai_chat.py` | 既有 Ubuntu 服务器更新：预检、备份、依赖、迁移、记录数核对、重启及静态资源发布 |
| `docs/AI_CHAT.md` | 本说明、代码清单、知识与部署上传步骤 |

修改文件：

| 文件 | 修改作用 |
| --- | --- |
| `backend/app/ai/providers/__init__.py` | Provider 工厂；业务服务通过接口获取适配器 |
| `backend/app/ai/README.md` | 更新 AI 当前实现范围及文档入口 |
| `backend/app/core/config.py`、`backend/.env.example` | 使用 `AI_ENABLED` 全局开关，旧白名单已移除；不加入真实 API Key |
| `backend/requirements.txt` | 正式声明运行时使用的 HTTPX 依赖 |
| `backend/app/models/__init__.py` | 注册 AI 模型，供 ORM 和迁移使用 |
| `backend/app/api/v1/router.py`、`backend/app/main.py` | 注册 AI 路由，增加禁止缓存范围 |
| `frontend/src/router/index.ts`、`frontend/src/layouts/AppLayout.vue` | 注册 `/ai` 并启用菜单 |
| `frontend/src/api/client.ts`、`frontend/package.json` | 增加错误提示、接入 AI 前端测试 |
| `README.md`、`PROJECT_SPEC.md`、`docs/AI_MODULE_PLAN.md` | 同步本机完成、生产待部署和后续阶段边界 |

工作区此前已存在灵感及工作流改动，继续保留；上表说明本轮 AI 改动，不能把 Git 当前所有未提交文件都当成本轮新写的代码。

## 6. API 清单

统一前缀 `/api/v1/ai`，均需登录；除 `/status` 外还需站点 AI 开关已启用。列表和详情仅返回当前账号自己的数据，管理员角色也不能越权读取他人的配置或消息。

| 方法与路径 | 用途 |
| --- | --- |
| GET `/status` | 当前账号测试权限、加密是否就绪、支持的 Provider |
| GET / POST `/models` | 列出配置 / 新增配置 |
| PUT / DELETE `/models/{id}` | 修改或删除配置，携带最新 revision |
| POST `/models/{id}/test` | 保存后的配置连接测试，需请求编号和配置版本 |
| GET / POST `/conversations` | 会话列表分页 / 新建会话 |
| GET `/conversations/{id}` | 最近消息，`before` 可读取更早消息 |
| PUT / DELETE `/conversations/{id}` | 重命名、选择模型 / 确认删除，需最新 revision |
| POST `/conversations/{id}/messages` | 发送，携带 content、expected_revision、request_id |
| GET `/requests/{id}` | 读取请求状态与用量，不重新调用模型 |

厂商失败以请求状态 `failed` 与安全错误码返回，页面不能只依据 HTTP 200 认定生成成功。常见错误包括无测试权限 40350、资源不存在 40450、版本冲突 40950、已有请求 40951、限额 42950、Key 无效 50251、余额不足 50252、超时/结果未知 50450。

## 7. 知识与语法

- `Protocol` 描述业务层需要的接口，今后可替换 Provider；`@dataclass(frozen=True)` 用于固定的回复结果结构。
- `SecretStr` 避免对象打印时直接显示 Key，但它本身不负责数据库加密；实际加密由 `ContentCrypto.encrypt` 完成。
- `Literal`、`Field`、`field_validator` 限定输入；`extra="forbid"` 拒绝客户端追加 user_id 等字段。
- UUID 版本用于乐观并发检查；持久化请求编号用于幂等，避免一次网络重试触发两次模型调用。两者用途不同。
- `with_for_update` 与数据库唯一约束协调并发；调用外部 API 前提交事务，避免长时间持有数据库锁。
- 调用记录先保存，再执行外部请求；进程可能在外部成功后、本地保存前中断，因此需要“结果未知”状态，不能承诺外部计费与本地事务完全原子化。
- Vue `ref/reactive/computed` 管理状态；`watch` 监听账号变化；请求代次和会话编号阻止旧响应覆盖新页面。
- `async/await` 用于前端网络流程。后端仍沿用同步 Session 与同步 HTTPX，在 FastAPI 同步端点中运行，没有改成异步数据库。
- Vue 文本插值转义模型输出；`dialog.showModal()` 提供页面内确认；草稿与临时 Key 在退出账号时清理。

## 8. 初次交付验证结果与边界（补充后的统计见 AI_MODELS_READING.md）

- 后端完整回归：340 项通过、9 项环境相关并发测试跳过，2 条上游弃用提示。初次沙箱内执行的既有密钥 ACL 测试受权限影响失败，正常 Windows 权限下重跑全部通过。
- AI 后端与 Provider / 迁移专项：35 项通过；Provider 接口拆分后复验通过。
- 本机 MySQL AI 专项：22 项通过，虚构数据均在事务中回滚。
- 前端完整测试：120 项通过；TypeScript 检查、Vite 构建、Ruff 和部署脚本 Python 语法检查通过。
- 隔离浏览器：验证添加模型、模拟连接测试、消息发送、不同聊天内容独立、刷新恢复、页面内重命名、删除确认打开与取消、未保存消息离开提醒。浏览器没有实际删除操作；删除已由 API 测试验证。
- 页面验收使用独立 SQLite、虚构账号、内存测试密钥和模拟 Provider，不连接 DeepSeek，不修改真实个人聊天或 Key。验收服务已停止。
- 本机数据库已升级；指定邮箱匹配的原账号已在本机配置中启用 AI，需重新启动现有后端进程以读取配置。账号标识与白名单值不写入公开项目文档。
- **没有真实 API Key，未验证真实模型回复、计费或服务器出站连通性。正式 Ubuntu 安装脚本未在生产执行。**

自动审批拒绝了另存完整 `.env` 的动作，原因是额外长期秘密副本。该动作未执行；后续只记录不含密钥的 AI 开关与白名单，并成功启用本机测试账号。SQL 备份位于受限目录，项目配置和内容密钥没有被打入更新包。

## 9. 本机如何开始测试

本机 AI 表与账号开关已处理，正常情况下只需重启后端与前端。两个 PowerShell 终端分别运行：

```powershell
Set-Location D:\FocusNest\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

```powershell
Set-Location D:\FocusNest\frontend
npm run dev
```

如果对应进程原本正在运行，先在该终端按 Ctrl+C，再运行上面命令。前端默认将 `/api` 代理到 8000，后端与代理端口需对应。

登录指定的 FocusNest 账号，打开 `http://127.0.0.1:5173/ai`。添加自己的 DeepSeek 配置，Key 直接填写在网站密码框里；先保存或自愿测试，再新建聊天发送一条非敏感问题。无需把 Key 发给助手。

其他开发机在迁移和已有内容密钥就绪后，可用下面命令启用全站登录用户的 AI 功能，再重启后端：

```powershell
.\.venv\Scripts\python.exe scripts\manage_ai.py enable
```

停用命令为 `scripts/manage_ai.py disable`，只关闭入口，不删除配置与聊天。

## 10. 本次服务器更新步骤

**以下是待用户执行的生产更新步骤，本次未连接或部署服务器。**

### 上传与安装

1. 将 `D:\FocusNest\releases\focusnest-ai-models-reading-update-20261207.zip` 上传至服务器 `/home/ubuntu/`。
2. 在服务器终端执行：

```bash
cd /home/ubuntu
unzip -n focusnest-ai-models-reading-update-20261207.zip
sudo /srv/focusnest/backend/.venv/bin/python /home/ubuntu/focusnest-ai-models-reading-update/install_ai_chat.py
```

安装时按提示隐藏输入 MySQL `focusnest_migrate` 的密码。脚本接受现有 `0019_admin_and_presence`、`0020_ideas` 或 `0021_ai_chat`，包含此前灵感模块需要的代码和迁移。

脚本会预检现有内容密钥对 focusnest 服务账号可用，暂停后端，在 `/var/backups/focusnest/ai-chat-...` 创建 root 专用 SQL 与代码备份，然后复制业务代码、安装运行依赖（包括 HTTPX）、运行 `pip check` 和 Alembic 迁移，核对原有表记录数，再启动并检查后端，最后先安装前端 assets，再原子切换 index.html。

沿用现有 `.env`、数据库账号、内容密钥和 `.venv`。**不生成新内容密钥、不覆盖真实配置、不预置 API Key。** 现有密钥的独立安全备份继续按既有密钥管理流程保管。

成功标志：

```text
AI_CHAT_UPDATE_READY: schema 0021, backend healthy, frontend installed.
```

### 启用生产站点 AI

安装保留已有站点开关；AI_ENABLED=true 时所有登录用户均可用。若尚未开启，使用以下命令全站启用：

```bash
cd /srv/focusnest/backend
sudo /srv/focusnest/backend/.venv/bin/python scripts/manage_ai.py enable
sudo systemctl restart focusnest
sudo systemctl status focusnest --no-pager
curl -fsS 'http://127.0.0.1:8000/api/v1/health?check_database=true'
```

`manage_ai.py` 只设置全局开关并移除旧白名单，保留 `.env` 原有权限。Key 随后在 HTTPS 网站中手动填写。后端重启是必需的；本次不需要修改 Nginx，既有 HTTPS 代理配置含 120 秒等待。若服务器代理配置已经另行调整，应核对其等待时间能覆盖模型请求。

### 页面验证

1. Ctrl+F5 刷新网站，用指定账号登录并进入 AI 助手。
2. 添加配置，确认成功后 Key 输入清空、再次编辑不回显原 Key。
3. 自愿发送一条简短连接测试或聊天，核对实际成功/失败提示。
4. 新建两个聊天，检查切换、重命名、刷新恢复和模型选择。
5. 用第二个普通账号检查可配置自己的模型，但无法访问第一个账号的模型、会话或消耗其额度。
6. 核对原有任务、笔记、日程、灵感与登录功能正常。

### 失败与恢复

安装脚本保留备份路径。迁移或依赖安装失败且代码已替换时，会保持后端停止以便排查，避免继续启动不兼容代码。不要反复导入旧 SQL或无备份直接降级。

先检查 `sudo journalctl -u focusnest --no-pager -n 80`、备份路径、实际迁移版本与依赖状态；日志只在本机检查，分享前去掉隐私信息。需要回退时结合实际故障恢复 `previous-code.tar.gz`，按备份版本恢复依赖；只有明确需要恢复数据库时才在停服并再次备份当前数据后导入 SQL。AI 表有记录时迁移降级会拒绝，不能把数据库恢复当成无损撤销。

## 11. GitHub 上传流程

本次未执行 Git 暂存、提交或推送。仓库为 `https://github.com/wfb318/FocusNest.git`，分支 `main`；工作区还包含此前灵感与工作流的未提交文件，需要一起检查依赖，不能只上传 AI 页面而漏掉新 API、模型或迁移。

建议在 VS Code 源代码管理中选中 FocusNest，检查以上新增/修改文件，确认排除真实 `.env`、Key、数据库备份、`.codex-tmp`、构建目录和 `releases`；暂存要发布的完整代码、测试及文档，提交说明可用“新增个人 DeepSeek 多会话聊天与加密模型配置”，然后推送。

终端核对命令：

```powershell
Set-Location D:\FocusNest
git status --short
git diff
git diff --cached --name-only
git diff --cached
```

在 VS Code 暂存确认范围后，执行：

```powershell
git commit -m "feat: add encrypted personal DeepSeek multi-session chat"
git log --oneline origin/main..HEAD
git push origin main
```

推送会上传所有尚未推送的本地提交，先检查它们；只有本地提交并推送完成，GitHub 才更新。GitHub 推送不会自动更新这台服务器，生产仍按上面的更新包步骤执行。本次已有改动保持原样，未替用户自动提交或推送。

## 12. 后续事项

用户在页面填写 Key 后，完成真实小范围调用；按需要执行生产更新，再确认第二步工具范围。第二步候选仍为授权查询任务与确认创建灵感，Skill 留在后续步骤。

官方接口依据：[DeepSeek 首次接入](https://api-docs.deepseek.com/zh-cn/)、[Chat Completions](https://api-docs.deepseek.com/zh-cn/api/create-chat-completion/)、[HTTPX 超时](https://www.python-httpx.org/advanced/timeouts/)。实际模型和价格以后续官方规则为准。
