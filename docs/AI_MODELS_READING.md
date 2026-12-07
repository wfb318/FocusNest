# AI 第一步补充：多服务商与回复阅读模式

> 2026-12-07 部署修正：旧安装器可能导致依赖无法被服务账号读取。当前修复工具和 r2 完整安装包见 [依赖权限修复](AI_DEPENDENCY_PERMISSIONS.md)，后续安装使用修正后的包。

> 同日权限更新：站点启用后，所有登录用户均可使用自己的 Key，旧账号白名单已移除。当前规则、管理命令与最新更新包见 [AI_OPEN_ACCESS.md](AI_OPEN_ACCESS.md)。

实施日期：2026-12-07。用户确认补充其他模型，并要求回复能以阅读模式显示，避免直接展示 Markdown 源码。本轮只补充第一步，不启用工作区工具或 Skill。

## 1. 实际完成内容

### 多服务商配置

模型配置页面支持 DeepSeek、通义千问 / 百炼、Kimi / Moonshot、智谱 / GLM。选择服务商后预填对应官方地址，继续支持手动填写模型 ID；Kimi、智谱不强行预置可能过期的模型版本，按用户开放平台实际可用模型填写。

| 服务商 | 支持的官方地址 |
| --- | --- |
| DeepSeek | `https://api.deepseek.com`、`https://api.deepseek.com/v1` |
| 千问 / 百炼 | `https://dashscope.aliyuncs.com/compatible-mode/v1`、`https://dashscope-intl.aliyuncs.com/compatible-mode/v1`，以及受限校验的官方地域业务空间域名 |
| Kimi | `https://api.moonshot.cn/v1` |
| 智谱 | `https://open.bigmodel.cn/api/paas/v4` |

百炼业务空间地址形如 `https://你的业务空间ID.cn-beijing.maas.aliyuncs.com/compatible-mode/v1`，须与 Key 所在地域一致。支持的地域限定为官方文档列出的北京、香港、新加坡、弗吉尼亚、法兰克福和东京。其他域名、代理地址、内网 IP、额外端口、用户凭据、查询参数与片段均拒绝，不通过一个“通用地址”绕过网络限制。

后端按配置的 provider 获取适配器，保存回复时记录实际服务商；页面不再把所有回复标为 DeepSeek。API Key、标题与消息仍加密保存，既有账号隔离、限额、幂等和不自动重试规则保留。

已保存配置的服务商及地址固定，编辑时可改名称、模型 ID 和 Key。更换服务商或地址需新建配置，避免旧 Key 被转发到新的目的地，或已有会话在无提示时改变接收方。

### 跨服务商切换确认

已有消息的会话切换至其他服务商或其他接口地址时，先展示新服务商、地址及历史发送范围。用户确认后才保存选择；之后发送消息时，选取的历史才随请求交给新服务商。

后端也检查确认标记，并绑定目标配置 revision；只在前端弹框无法代替后端校验。聊天自身版本继续参与并发检查。旧会话未保存目的地快照时，从原配置推导；若原配置已删除而历史仍在，则保守要求重新确认。

### 回复阅读展示

- 模型回复使用项目已有的安全 Markdown 渲染器，显示标题、加粗、列表、表格、引用和代码块。
- 用户自己输入的消息保留普通文字样式；历史模型回复无需修改数据库，重新打开就使用阅读展示。
- 模型把整段回答包进 `markdown` / `md` 代码围栏时，展示其内部正文的阅读样式。普通编程语言代码块仍按代码展示。
- 原始 HTML 被转义，远程图片不自动加载；长代码和表格可滚动，不撑开消息区域。
- 解析异常时回退为转义的普通文字，保留换行和原始内容，避免消息消失或执行 HTML。无需靠强制模型完全禁止 Markdown 才能阅读。
- 系统提示补充面向阅读的输出要求，避免模型把整篇回复包装成 Markdown 源码块。

## 2. 数据库、API 与兼容性

本轮没有新增 Alembic 文件、数据库表或字段，版本仍是 `0021_ai_chat`。复用已有加密 JSON，新增会话目的地快照；旧记录可继续读取，不批量改写用户数据。

API 变化：

- `/ai/status` 返回四种支持的 provider。
- 模型配置的 provider 接受 `deepseek`、`qwen`、`moonshot`、`zhipu`，地址按服务商配对校验。
- 修改会话新增可选字段 `confirm_context_transfer`、`expected_config_revision`；跨目的地时必须有效，否则返回 `40952`。
- 修改已保存配置的服务商或地址返回 `40953`，要求新建配置。
- 模型只返回思考内容、没有回答正文时，正常聊天返回明确错误 `50254`。简短连接测试可将有效的思考响应视为接口接受请求，不代表完整回答质量已通过。

复用受限的非流式 Chat Completions 传输。DeepSeek 保留自己的 `thinking` 参数；千问原生 qwen 模型使用 `enable_thinking=false`；Kimi K3.1 使用官方支持的低推理强度；其他适配不盲目携带 DeepSeek 专有参数。不开放工具或联网功能，非文本输入和特殊模型能力不在本轮范围。

## 3. 本轮新增文件

| 文件 | 作用与关键函数 |
| --- | --- |
| `backend/app/ai/providers/catalog.py` | `validate_endpoint` 配对校验服务商与官方目的地，包含百炼地域业务空间域名 |
| `backend/app/ai/providers/compatible.py` | `CompatibleProvider.options` 为不同服务商提供请求参数，复用受限传输 |
| `backend/tests/test_ai_multimodel.py` | 四厂商请求、地址防绕过、目的地不可静默变更、跨服务商确认及短测试响应 |
| `frontend/src/utils/aiProviders.ts` | 服务商类型、中文名称、预填地址及默认模型；`providerLabel` 展示实际厂商 |
| `frontend/src/utils/chatMarkdown.ts` | `renderChatReply` 渲染阅读内容、处理整体 Markdown 围栏、解析异常安全回退 |
| `docs/AI_MODELS_READING.md` | 本轮功能、代码说明、验证与部署上传流程 |

## 4. 本轮修改文件

| 文件 | 本轮变化 |
| --- | --- |
| `backend/app/ai/providers/__init__.py` | `get_provider(provider)` 根据服务商选适配器 |
| `backend/app/ai/providers/deepseek.py` | 抽出服务商参数方法；共用官方地址校验；区分没有回答正文与短连接测试 |
| `backend/app/ai/schemas/chat.py` | provider 扩展、跨字段校验、历史转移确认字段 |
| `backend/app/ai/services/chat.py` | 目的地固定、会话目的地快照、后端确认与版本绑定、实际厂商快照、阅读提示 |
| `backend/app/api/v1/endpoints/ai.py` | 返回支持的服务商清单 |
| `backend/tests/test_ai.py` | 更新 Provider 注入；测试查询和断言限定到虚构账号，兼容本机已有正式 AI 数据 |
| `backend/tests/test_ai_provider.py` | 区分没有正文的安全错误码 |
| `frontend/src/api/ai.ts` | 多服务商类型、切换确认字段、通用厂商错误提示 |
| `frontend/src/api/client.ts` | 新增确认和目的地变更错误解释 |
| `frontend/src/views/AIView.vue` | 服务商下拉、自动预填、跨厂商确认、正确厂商标签、模型回复渲染与排版 |
| `frontend/tests/ai.test.mjs` | 阅读格式、源码围栏、异常回退、服务商切换和确认版本测试 |
| `README.md`、`PROJECT_SPEC.md`、`docs/AI_CHAT.md`、`docs/AI_MODULE_PLAN.md`、`backend/app/ai/README.md` | 同步当前实现范围与交付入口 |

上述部分文件在前一轮还是未提交的新文件，本表描述它们在本轮的进一步修改。此前灵感与工作流改动继续保留，没有替用户执行提交或推送。

## 5. 相关知识与语法

- `Literal` 扩展服务商枚举；`model_validator(mode="after")` 同时检查 provider 与 base_url，避免单个字段合法、组合却错误。
- `urlsplit` 与锚定正则校验官方地址的协议、主机、路径和其他组成，避免后缀伪装、额外端口或参数扩大访问范围。
- Provider 工厂把业务服务与厂商参数分开；继承复用传输，但通过 `options` 区分各家参数。
- 加密 JSON 可兼容增加少量业务字段，因而本轮无需增加数据库列；旧格式读取仍需要显式兼容。
- `v-html` 只接收安全渲染器的结果，禁止直接放入模型原文。原始 HTML 禁用、图片不自动加载、代码内容转义均由既有渲染器提供。
- `try/catch` 为解析异常提供安全回退；整体 Markdown 围栏的处理只影响展示，不覆盖数据库原始回答。
- 跨厂商确认绑定当前会话版本与目标配置版本，避免用户审阅的目标和实际执行目标不同。

## 6. 验证结果与限制

- 后端完整回归：355 项通过、9 项环境相关并发测试跳过，保留 2 条上游弃用提示。
- AI / Provider 专项：50 项通过，含新增 15 项多服务商测试。
- MySQL 环境专项：37 项通过，含模拟 HTTP 适配与输入校验；数据库用例使用虚构账号并事务回滚。初次有两处全表为空断言因正式记录存在而失败，已改为仅检查测试账号后重跑通过，没有删除正式记录。
- 前端完整测试 125 项通过，类型检查及生产构建通过；Ruff 与 Git 空白检查通过。
- 浏览器用独立 SQLite、虚构账号、内存测试密钥和模拟 Provider 验收：服务商选择、千问预填与保存、历史消息阅读格式、跨服务商确认、新回复厂商标识均通过；已观察标题、列表、表格及代码块正常显示。
- 本轮没有读取正式聊天内容或 API Key，没有调用真实厂商验证新增服务商，也未连接生产服务器。实际可用模型、权限、余额、地域与生成速度需用户用各自 Key 在页面测试。
- 目前新增的是千问、Kimi、智谱；GPT、Claude、Gemini、任意代理及本地模型未在本轮适配。工作区工具和 Skill 仍未启用。

## 7. 本机使用

前后端需要加载最新代码，开发模式通常会自动重载。页面未刷新时按 Ctrl+F5，必要时在对应终端 Ctrl+C 后重新运行后端和 `npm run dev`。

打开 `/ai`，添加模型配置并选择服务商，填写官方模型 ID 和该服务商的 API Key；API Key 只在页面输入，不发给助手，不进入 GitHub。先保存配置，再按需运行连接测试和一条非敏感聊天。切换到其他服务商时审阅并确认上下文发送提示。

原来已保存的 Markdown 回答会自动按阅读模式显示，无需重新调用模型，也无需删除聊天。

## 8. 服务器更新步骤

本轮是前后端更新。**已处于 0021 的服务器无需新建表或新增迁移；还没有安装 AI 第一步的服务器可直接使用本次完整更新包。**

1. 上传 `D:\FocusNest\releases\focusnest-ai-models-reading-update-20261207.zip` 至服务器 `/home/ubuntu/`。
2. 在服务器终端执行：

```bash
cd /home/ubuntu
unzip -n focusnest-ai-models-reading-update-20261207.zip
sudo /srv/focusnest/backend/.venv/bin/python /home/ubuntu/focusnest-ai-models-reading-update/install_ai_chat.py
```

更新包沿用已交付的安装器，接受 `0019_admin_and_presence`、`0020_ideas`、`0021_ai_chat`。暂停后端后，在 `/var/backups/focusnest/ai-chat-...` 保存受限 SQL 和代码备份；安装完整代码与依赖、运行迁移至当前 head（已是 0021 时为空操作）、核对原表记录数、重启并检查后端、安装前端静态资源。Key、真实 `.env`、内容密钥和用户文件均不在更新包内，也不会被覆盖。

成功标志沿用：

```text
AI_CHAT_UPDATE_READY: schema 0021, backend healthy, frontend installed.
```

站点 AI_ENABLED=true 时无需重复启用。首次安装或开关关闭时，按以下命令启用所有登录用户的个人 AI，再重启：

```bash
cd /srv/focusnest/backend
sudo /srv/focusnest/backend/.venv/bin/python scripts/manage_ai.py enable
sudo systemctl restart focusnest
```

安装器已经负责正常更新后的后端重启；额外改变站点 AI 开关才需要再重启。无需修改 Nginx。Ctrl+F5 后检查四个服务商选项、旧回复的标题/表格/代码块、新配置保存、跨服务商确认与原有业务功能。

安装异常保留备份路径，检查 `sudo journalctl -u focusnest --no-pager -n 80`。代码已经替换、迁移或依赖未确认成功时安装器保持后端停止，避免启动不兼容代码；不自动导入旧 SQL。回退时先结合实际 schema、依赖和新数据判断，按 [AI 第一步部署说明](AI_CHAT.md) 的失败处理流程操作。

本轮没有实际执行生产安装。使用本轮新包即可，不需要先上传前一轮同日旧包。

## 9. GitHub 上传流程

本轮没有暂存、提交或推送。VS Code 中选择 FocusNest 仓库，检查本轮文件及尚未提交的第一步依赖，暂存完整代码、测试和文档；排除 `.env`、API Key、内容密钥、备份、`.codex-tmp` 与 `releases`。

```powershell
Set-Location D:\FocusNest
git status --short
git diff
git diff --cached --name-only
git diff --cached
```

确认暂存范围后提交并推送：

```powershell
git commit -m "feat: add AI providers and readable Markdown replies"
git log --oneline origin/main..HEAD
git push origin main
```

GitHub 上传后在远端核对最新提交；服务器另外按上面的更新包流程安装，不会因推送自动更新。Obsidian 工作记录位于仓库外，项目内长期说明随代码提交。

## 10. 官方依据与下一步

- [百炼 OpenAI Chat 兼容说明](https://help.aliyun.com/zh/model-studio/compatibility-of-openai-with-dashscope)：官方域名、地域与 Key 配套要求。
- [百炼请求参数](https://help.aliyun.com/zh/model-studio/qwen-api-via-openai-chat-completions/)：非流式对话与思考参数。
- [Kimi 官方快速开始](https://platform.kimi.com/docs/get-api-key)：Moonshot 官方地址、兼容格式及 K3.1 推理强度。
- [智谱官方示例](https://docs.bigmodel.cn/cn/best-practice/case/ai-search-engine)：官方 API 基础地址与对话调用。

下一步先由用户测试自己实际拥有 Key 的模型；工作区操作工具仍需另行确认开始。
