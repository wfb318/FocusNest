# AI 服务器依赖权限修复

实施日期：2026-12-07。用户确认按“修复依赖读取权限、修正安装脚本、验证后重启”的方案执行。

## 1. 原因与实际状态

生产截图已确认：无 Key 的 curl 请求 `/models` 返回 401；服务账号导入 HTTPX 后 `__file__` 为 None、`Client` 不存在。httpx、httpcore、certifi 目录归 root 所有且权限为 0700，httpx 的 `__init__.py` 为 0600。

旧安装器在 `os.umask(0o077)` 下以 root 执行 pip，新依赖只有 root 能读取。网站由 focusnest 账号运行，无法加载完整依赖，请求在调用厂商前就失败。curl 的 401 仅代表该次网络请求收到 HTTP 响应，不能验证个人 Key。

本机已修复代码、完成相关验证并准备更新包。**生产权限修复、服务重启及真实模型验收仍待用户在服务器执行。** 本次未读取个人 API Key、私密配置或聊天，未发起付费生成；未修改本机配置和数据库；Git 未暂存、提交或推送。

## 2. 新增与修改文件

| 文件 | 作用 |
| --- | --- |
| `deploy/repair_ai_dependencies.py` | 新增独立修复工具；为安装器提供共用的权限修复与服务账号验证 |
| `deploy/install_ai_chat.py` | pip 子进程单独使用 umask 0022；修复旧依赖权限；在迁移和启动前检查服务账号能否加载 HTTPX 与证书 |
| `backend/tests/test_ai_deployment.py` | 新增部署回归：权限范围、备份、重复执行、异常目录、链接拒绝、无网络验证、失败中止 |
| `docs/AI_DEPENDENCY_PERMISSIONS.md` | 原因、代码、验证、知识、服务器步骤与 GitHub 流程 |
| `README.md`、`docs/AI_CHAT.md`、`docs/AI_OPEN_ACCESS.md`、`docs/AI_MODELS_READING.md` | 加入当前故障和修正后的更新包入口，保留历史工作记录 |

本地被忽略的发布辅助脚本同步纳入修复工具；旧 ZIP 保留，以后完整部署使用 r2 包。

### 主要函数及代码流程

1. `permission_plan(site_packages, venv)`：限定虚拟环境内的三个依赖及各自唯一的 `.dist-info` 目录；先检查全部节点，发现缺失、重复版本信息、符号/硬链接、特殊文件或越界目录时中止。
2. `repair_permissions(...)`：先保存原权限清单，再将选定目录设为 0755，普通文件设为 0644；原有执行位的文件使用 0755。保留文件内容和属主。
3. `verify_runtime(...)`：用 `runuser -u focusnest` 启动虚拟环境的隔离 Python，导入 httpx/httpcore/certifi、加载 TLS 证书并构造客户端。不读取业务配置、不请求外部模型。
4. `install_dependencies(...)`：pip 安装 → 权限修复 → pip check → 服务账号 HTTPX/TLS 检查。检查失败停止后续安装，沿用完整安装器的备份与停服处理。
5. 修复工具 `main()`：要求 Linux/root/指定服务器虚拟环境，完成备份、修复、检查后输出成功标志；重启由维护者按后续命令执行。

配置、密钥和数据库备份继续使用原来的严格权限。修复范围仅为公共依赖文件及安装信息。

## 3. 数据库、API 与前端

无新增表、字段、迁移或业务 API 变化，版本仍为 `0021_ai_chat`。无前端代码变化，本次不需要重新构建前端。模型、聊天和用户记录继续使用原数据；独立修复工具不连接数据库、不更改 AI 开关或 Key。

## 4. 当前已部署服务器：小修复包

本机文件：`D:\FocusNest\releases\focusnest-ai-dependency-fix-20261207.zip`。

1. 在腾讯云 OrcaTerm 文件管理器中，将 ZIP 上传到 `/home/ubuntu/`。
2. 在**服务器终端**执行：

```bash
cd /home/ubuntu
unzip -n focusnest-ai-dependency-fix-20261207.zip
sudo /srv/focusnest/backend/.venv/bin/python /home/ubuntu/focusnest-ai-dependency-fix/repair_ai_dependencies.py
```

3. 成功时输出权限备份路径，以及：

```text
AI_DEPENDENCIES_OK: service account imports HTTPX and loads TLS certificates.
AI_DEPENDENCY_PERMISSIONS_READY: restart focusnest, then check website AI.
```

4. **出现成功标志后**重启后端并检查：

```bash
sudo systemctl restart focusnest
sudo systemctl is-active focusnest
curl --noproxy '*' -fsS 'http://127.0.0.1:8000/api/v1/health?check_database=true'
```

预期服务为 `active`，接口 data.database 为 `connected`。Nginx 无需重启。

5. 可选：用实际服务账号验证无 Key 的 HTTPS 通路，不发送聊天：

```bash
cd /srv/focusnest/backend
sudo -u focusnest .venv/bin/python - <<'PY'
import httpx
with httpx.Client(trust_env=False, timeout=15) as client:
    response = client.get("https://api.deepseek.com/models")
print("HTTPX_HTTP =", response.status_code)
PY
```

预期 `HTTPX_HTTP = 401`，因为没有 Key。该步骤只验证 Python 出站 HTTPS，不验证个人模型配置或余额。

6. 刷新网站 `/ai`，编辑已有模型，保留原 Key，点击“保存并测试连接”，再发简短问题。网页测试与聊天会请求厂商，可能产生少量费用，由用户主动执行。

如果仍失败，保留新的页面错误和命令输出继续排查。依赖修复后可能进一步暴露模型标识、Key、余额或网络方面的其他问题，不能预先宣称聊天已经成功。

### 备份及失败处理

修改前的权限清单保存到：

```text
/var/backups/focusnest/ai-dependency-permissions-时间戳-随机串/permissions.json
```

目录为 0700、清单为 0600，只有路径及修改前后权限，不复制 `.env`、Key、依赖内容或 SQL。每次执行创建独立清单，不覆盖旧备份。可用 `sudo ls -dt /var/backups/focusnest/ai-dependency-permissions-*` 定位目录。

独立工具只改依赖权限，无需数据库备份。报错时停止后续重启，把输出发回；保留清单供逐项核查。人工回退时可按清单的 before 数值还原对应文件权限，但恢复原 0700/0600 会重现故障，通常无需回退。不要用恢复旧 SQL、批量放宽整个项目权限或关闭 TLS 校验来处理本问题。

## 5. 之后完整部署使用 r2 包

修正后的完整包：`D:\FocusNest\releases\focusnest-ai-open-access-update-20261207-r2.zip`。

上传到 `/home/ubuntu/` 后执行：

```bash
cd /home/ubuntu
unzip -n focusnest-ai-open-access-update-20261207-r2.zip
sudo /srv/focusnest/backend/.venv/bin/python /home/ubuntu/focusnest-ai-open-access-update-r2/install_ai_chat.py
```

安装器和 `repair_ai_dependencies.py` 必须位于解压目录同一层，使用完整新包，不从旧包单独取安装器。安装器仍会隐藏询问迁移账号密码，按既有规则备份 SQL 与代码、检查记录数、迁移至 0021、重启后端并发布包内现成前端。已有 0021 时迁移为空操作；服务账号依赖检查发生在迁移和启动之前。

成功标志仍为 `AI_CHAT_UPDATE_READY: schema 0021, backend healthy, frontend installed.`。已经启用 AI 则沿用原配置；尚未启用时按 [全站 AI 说明](AI_OPEN_ACCESS.md) 启用后重启。**当前已部署服务器只需要第 4 节小修复包，不必两个包各运行一次。**

## 6. 验证结果与边界

- 部署修复及既有 Provider、多服务商相关回归共 39 项通过，另有 2 条已有上游弃用提示。
- 覆盖仅选定目录被处理、字节内容不变、配置和其他目录不进入计划、原权限备份、重复执行不覆盖、异常安装信息/越界/链接拒绝、真实本机客户端及 TLS 构造、无网络检查、pip 子进程掩码与父进程隔离、失败中止。
- Ruff、Python 语法检查通过；发布包有逐文件 SHA-256 清单，并做 ZIP 读取和清单校验。
- 本机为 Windows；未在独立 Ubuntu 环境执行真实 chmod/runuser/systemd 验收。Windows 测试不能替代生产权限和真实模型验证，服务器实际结果等待第 4 节反馈。

## 7. 本次涉及的知识与语法

- `rwx` 为读/写/执行。对目录来说执行位允许穿过目录访问文件；文件可读但上级目录不可进入也无法使用。
- 0700 目录和 0600 文件只允许属主访问。root 能导入不代表运行网站的 focusnest 账号能导入。
- Python 八进制整数写作 `0o755`。0755 目录、0644 文件允许其他账号读/进入，只有属主可以写入。
- umask 屏蔽新文件的默认权限。常规目录 0777/文件 0666，在 0077 下通常变成 0700/0600，在 0022 下通常变成 0755/0644。
- `subprocess.run(..., umask=0o022)` 在本 Linux 安装器中仅调整 pip 子进程，父进程继续使用 0077 保护私密备份。
- `.dist-info` 是安装信息。`pip check` 检查版本依赖关系，不能替代服务账号真实导入和证书读取。
- `-I` 启动隔离 Python；`runuser` 切换实际服务账号。`with httpx.Client(...)` 负责关闭资源，构造客户端本身不发送请求。
- `lstat()` 检查链接本身；先检查完整目标集合，再备份和修改，避免跟随链接改到范围外文件。

## 8. GitHub 上传

本次未暂存、提交或推送。仓库还保留此前 AI、灵感和工作流等未提交改动，先检查实际范围：

```powershell
Set-Location D:\FocusNest
git status --short
git diff
git diff --cached
```

如果此前 AI 代码已提交，暂存本次文件：

```powershell
git add deploy/install_ai_chat.py deploy/repair_ai_dependencies.py backend/tests/test_ai_deployment.py docs/AI_DEPENDENCY_PERMISSIONS.md README.md docs/AI_CHAT.md docs/AI_OPEN_ACCESS.md docs/AI_MODELS_READING.md
git diff --cached --name-only
git diff --cached
git commit -m "fix: make AI dependencies readable by the service account"
git log --oneline origin/main..HEAD
git push origin main
```

若此前 AI 功能尚未提交，先按 [AI_OPEN_ACCESS.md](AI_OPEN_ACCESS.md) 检查其完整依赖，再一起暂存需要发布的文件，不能只上传修复测试而遗漏 AI 模块。也可在 VS Code 的 FocusNest 源代码管理中检查、暂存、提交、推送。

提交只保存本地历史，推送才更新 GitHub，GitHub 更新不会自动修复服务器。真实配置、Key、SQL、releases、`.codex-tmp`、前端 dist 继续按 `.gitignore` 排除。

## 9. 尚未完成与下一步

当前本机代码、文档和更新包已准备；生产修复/重启/网页模型验收待执行；Git 提交和 GitHub 推送未执行。下一步只完成本次生产验收，不自动进入 AI 工具、Skill 或其他阶段。
