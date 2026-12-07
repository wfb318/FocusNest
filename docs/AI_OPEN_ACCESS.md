# AI 使用权限：所有登录用户使用自己的模型

> 2026-12-07 部署修正：旧安装器依赖权限已修复。已部署服务器使用小修复包；之后完整部署使用 `focusnest-ai-open-access-update-20261207-r2.zip`，替代原始 ZIP。命令和执行状态见 [依赖权限修复](AI_DEPENDENCY_PERMISSIONS.md)。

实施日期：2026-12-07。用户确认将 AI 从指定账号测试调整为所有登录用户可用，每人使用自己的 API Key，配置与聊天继续按账号隔离。本轮属于第一步的使用权限调整，没有启动工作区工具或 Skill 阶段。

## 1. 实际完成内容

- 移除账号白名单判断。站点 `AI_ENABLED=true` 且内容加密就绪时，所有有效登录用户都能添加自己的模型、聊天和查看自己的历史，新注册账号不需要维护者逐个授权。
- 保留站点级 AI 开关。关闭时所有账号的 AI 接口停止使用，普通登录和其他业务不受影响；模型配置和聊天不删除。
- 未登录请求仍返回 401。用户模型、聊天、消息和请求状态仍验证归属，管理员角色也不能读取别人的个人 AI 数据。
- 新账号的模型与会话列表为空，需要自行填写 API Key，不继承其他账号的配置，也不共用维护者的 Key 或调用额度。
- 同一账号的调用限制和请求占用保持原规则；不同账号的限额、处理中请求分别计算。
- 前端取消“指定账号测试权限”提示，改为明确的全局开关状态及个人 Key 说明。

原有 DeepSeek、千问、Kimi、智谱适配、安全 Markdown 阅读展示、跨服务商确认、内容加密和不自动读取私人工作区等规则继续保留。

## 2. 配置与管理命令

现在只使用一个 AI 使用权限配置：

```dotenv
AI_ENABLED=true
```

示例配置默认仍是 false，由站点维护者决定是否启用。旧 `AI_ALLOWED_USER_IDS` 不再参与判断；已有 `.env` 即使保留旧字段也不会限制账号。运行新版管理命令时会移除这个过期字段。

本机维护命令（在 `D:\FocusNest\backend` 执行）：

```powershell
.\.venv\Scripts\python.exe scripts\manage_ai.py enable
.\.venv\Scripts\python.exe scripts\manage_ai.py disable
```

两条命令分别用于启用和停用，按需要执行其中一条；修改后重启后端才能应用。命令只更新开关、移除旧白名单，保留 `.env` 中其他设置与原有文件权限，不查数据库、不处理厂商 Key，不打印私密配置。

**不再使用 `--account`。** 旧的指定账号命令会在参数检查时拒绝执行，不静默执行不同含义的操作。需要开启时改用不带账号参数的 `enable`。

本轮已在本机实际执行 `enable`，读回确认开关为 true、旧白名单字段已移除；没有另存完整 `.env`，也没有修改正式模型配置或聊天内容。现有后端进程需重新加载新代码和配置。

## 3. 新增与修改文件

| 文件 | 本轮变化与作用 |
| --- | --- |
| `backend/app/ai/services/chat.py` | `allowed` 从“开关且用户在白名单”改为检查全局开关；`owned` 等资源归属判断保留 |
| `backend/app/core/config.py` | 删除 `ai_allowed_user_ids` 设置，保留 `ai_enabled`；旧环境字段通过既有 extra=ignore 兼容忽略 |
| `backend/.env.example` | 说明全局开关和每人自己的 Key，移除白名单示例 |
| `backend/app/api/v1/endpoints/ai.py` | 将 beta_user 改为 ai_user，继续依赖 CurrentUser，再检查站点功能开关；返回类型明确为 User |
| `backend/scripts/manage_ai.py` | 简化为全站 enable/disable，去掉账号查询；移除旧白名单，保留其他配置和文件权限 |
| `backend/tests/test_ai.py` | 原测试去除白名单设置，更新全局开关断言，继续验证隔离和加密 |
| `backend/tests/test_ai_access.py` | 新增：新账号使用自己的 Key、跨账号拒绝、独立额度与请求占用、开关、旧配置兼容及管理命令 |
| `frontend/src/views/AIView.vue` | 更新全局开关提示与个人 Key 说明 |
| `frontend/src/api/client.ts` | 40350 改为站点 AI 功能未启用提示 |
| `frontend/tests/ai.test.mjs` | 验证关闭时提示全局开关，不再要求单独启用账号 |
| `deploy/install_ai_chat.py` | 安装后的提示改为全局启用命令 |
| `docs/AI_OPEN_ACCESS.md` | 新增本轮使用规则、代码解释、验证和部署上传说明 |
| `README.md`、`PROJECT_SPEC.md`、`docs/AI_CHAT.md`、`docs/AI_MODELS_READING.md`、`docs/AI_MODULE_PLAN.md`、`backend/app/ai/README.md` | 同步当前开放范围与命令入口 |

`backend/.env` 是本机被 Git 忽略的真实配置，仅按上述范围实际更新，不纳入上传。工作区仍有此前未提交的 AI、灵感和工作流代码，本轮保留它们，没有替用户暂存、提交或推送。

## 4. 数据库、API 与知识点

- 没有新数据库表、字段或 Alembic 迁移，版本仍为 `0021_ai_chat`。没有批量复制模型配置、迁移密钥或修改历史记录。
- API 路径和输入输出结构沿用原接口。`/ai/status` 的 enabled 表示站点开关；其余 AI 路由继续要求登录和开关启用。40350 的含义变为全局停用，401、404 归属保护保留。
- **功能准入与数据归属是两层判断。** 允许大家进入 AI，不代表任意账号能操作别人的资源；资源查询仍同时匹配记录 ID 和当前 user_id。
- `Depends(CurrentUser)` 所依赖的登录鉴权继续执行；去掉白名单不等于移除登录依赖。
- `extra="ignore"` 让旧环境字段在移除配置项后仍可被兼容，不再影响运行；管理命令会清除旧行，避免日后误解。
- `argparse` 在写文件前校验命令参数，旧 `--account` 用法不会触发配置更新。`set_key/unset_key` 只调整对应配置项，不输出值。
- 测试用两个虚构账号分别验证真实 API 行为，区别于只判断一个权限函数是否返回 true；模型调用使用模拟 Provider，不花费用户额度。

## 5. 验证结果和边界

本轮新增 7 项后端访问规则测试及 1 项前端提示测试，覆盖新用户不需白名单、私有 Key 不继承、上下文独立、跨账号拒绝、额度独立、请求同时占用互不阻塞、全局停用、旧配置兼容与 CLI 参数行为。

- 后端完整回归 362 项通过、9 项环境相关并发测试跳过，保留两条上游弃用提示。
- MySQL 环境专项 44 项通过，包含 AI、模型适配与本轮访问规则验证；使用虚构账号并事务回滚，没有清理正式账号或聊天。
- 前端完整测试 126 项通过，TypeScript 检查和 Vite 生产构建通过。
- Ruff、Git 空白检查和管理命令 / 部署脚本的 Python 语法检查通过。

本轮没有真实调用模型厂商，没有读取正式聊天正文或 API Key，没有连接或部署生产服务器。界面仅修改说明文字，前端测试和生产构建用于验证；本轮没有另做浏览器页面验收。

## 6. 服务器更新步骤

本轮需要更新后端权限与前端提示，**已为 0021 的服务器无需新增迁移**。当前更新包包含此前第一步、多服务商与阅读模式，未装过旧 AI 包也可以直接安装本包。

1. 上传 `D:\FocusNest\releases\focusnest-ai-open-access-update-20261207.zip` 至服务器 `/home/ubuntu/`。
2. 在服务器终端执行：

```bash
cd /home/ubuntu
unzip -n focusnest-ai-open-access-update-20261207.zip
sudo /srv/focusnest/backend/.venv/bin/python /home/ubuntu/focusnest-ai-open-access-update/install_ai_chat.py
```

沿用既有安装器，接受 0019、0020、0021。它先检查现有内容密钥、暂停服务，在 `/var/backups/focusnest/ai-chat-...` 创建受限 SQL 和代码备份，再安装完整代码与依赖、升级到 0021（已是该版本时为空操作）、核对原有表记录数、启动并检查服务，最后发布前端资源。不会覆盖 `.env`、内容密钥、用户 API Key 或个人文件。

安装成功标志：

```text
AI_CHAT_UPDATE_READY: schema 0021, backend healthy, frontend installed.
```

3. 若服务器原本 `AI_ENABLED=true`，安装器重启后就会对所有登录用户生效，旧白名单即使仍在也不再限制。若需要明确开启并清除旧白名单，执行：

```bash
cd /srv/focusnest/backend
sudo /srv/focusnest/backend/.venv/bin/python scripts/manage_ai.py enable
sudo systemctl restart focusnest
sudo systemctl status focusnest --no-pager
curl -fsS 'http://127.0.0.1:8000/api/v1/health?check_database=true'
```

不要再加 `--account`。安装器已负责正常更新后的重启；额外更新配置后才需要再重启。本轮无需调整 Nginx。

4. Ctrl+F5 刷新，用两个普通账号分别验收：都能进入 AI；新账号为空，需要自行添加 Key；彼此看不到配置和聊天；各自新建会话可以使用自己的模型；匿名仍要求登录。维护者原有数据应保持不变。

安装失败时保留输出的备份路径，检查 `sudo journalctl -u focusnest --no-pager -n 80`、实际版本和依赖。安装器不会自动恢复旧 SQL；代码已替换但迁移或依赖未确认成功时保持停服，结合当前状态处理，避免丢失上线后新增数据。详细恢复边界沿用 [AI 基础部署说明](AI_CHAT.md)。

这些是待执行步骤，本轮没有替用户更新服务器。

## 7. GitHub 上传流程

仓库仍为 `https://github.com/wfb318/FocusNest.git`，常用分支 main。先检查本轮文件及此前尚未提交的完整依赖，不能只上传权限判断而漏掉 AI 模型、路由、页面或 0021 基础迁移。

```powershell
Set-Location D:\FocusNest
git status --short
git diff
git diff --cached --name-only
git diff --cached
```

在 VS Code 的 FocusNest 源代码管理中暂存要发布的代码、测试、部署脚本和项目文档，确认排除真实配置、Key、数据库备份、`.codex-tmp`、dist 和 releases。然后提交并推送：

```powershell
git commit -m "feat: allow all signed-in users to use personal AI models"
git log --oneline origin/main..HEAD
git push origin main
```

本地提交之后需要推送，GitHub 才更新；推送也会上传此前未推送的提交，先检查它们。生产服务器单独按上方步骤安装，不会因 GitHub 推送自动更新。本轮未执行暂存、本地提交或 GitHub 推送。

## 8. 下一步

先按需要完成服务器更新，让其他账号用自己的 Key 验收。本轮没有新增工作区工具，后续授权查询任务、确认创建灵感或 Skill 仍等待用户明确确认。
