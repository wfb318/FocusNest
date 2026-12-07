# AI 模块

当前已向所有登录用户开放个人 AI（受站点 AI_ENABLED 控制），不再检查账号白名单；每个账号使用自己的 Key，归属检查保持。管理命令为 scripts/manage_ai.py enable/disable，不再传 --account。最新交付见 [AI_OPEN_ACCESS.md](../../../docs/AI_OPEN_ACCESS.md)。

同日补充：已增加千问、Kimi、智谱官方接口适配和跨服务商确认；回复采用安全 Markdown 阅读展示。目的地白名单在 providers/catalog.py，参数适配在 providers/compatible.py。最新交付见 [AI_MODELS_READING.md](../../../docs/AI_MODELS_READING.md)。

2026-12-07 已实现第一步：个人模型配置、DeepSeek 普通聊天、多会话和加密历史。流程为 API → AIService → LLMProvider；只允许显式开放的测试账号使用自己的配置。

providers/base.py 定义接口，providers/deepseek.py 负责受限的官方 API 调用，providers/__init__.py 提供工厂；schemas/chat.py 校验输入，services/chat.py 负责归属、加密、并发、上下文和请求状态。

默认不读取工作区内容，不执行工具，不加载 Skill。API Key 由用户在网站输入并加密保存，不放入前端源码或环境变量。使用与部署见 [AI_CHAT.md](../../../docs/AI_CHAT.md)，后续阶段见 [AI_MODULE_PLAN.md](../../../docs/AI_MODULE_PLAN.md)。
