# 新用户欢迎、使用指南与项目宣传

实施日期：2026-12-07。用户确认继续开发，并补充外观介绍、GitHub 链接、朋友圈/抖音文案及截图排版；配图最多 9 张，本轮完成 6 张。图像工具未返回后，用户明确选择改用 HTML/CSS 原截图精确拼版。

## 1. 实际完成与边界

- 登录后的各功能页面顶部增加“关于项目”“使用指南”“更新说明”。入口透明，阅读面板独立滚动，保留当前页面和未保存输入。
- 新注册用户第一次登录自动看到欢迎介绍。确认或进入教程后，将当前公告版本记入账号；换设备登录继续读取同一状态。
- 迁移前已有账号标记为当前版本，本次不强制弹欢迎；仍可从顶部主动查看。以后发布更高版本公告时，旧版本账号显示更新摘要，确认后不再重复。
- 已读提交失败时显示错误，可以暂时关闭；未成功记录时，下次进入可能再次提醒，不冒充已经同步到服务器。
- 教程共 9 章，介绍任务/日程/模板、计时与统计、本地日记、笔记/文档、灵感/问题、外观、AI、隐私与常见问题。正文以阅读形式展示，GitHub 链接使用新标签打开。
- 欢迎介绍加入个人发起、与 AI 协作开发的背景和图片/GIF/视频、字号/字色/磨砂底色等外观功能；更新说明分清已实现和后续计划。
- 本机 MySQL 已在受限备份后升级至 `0022_welcome_notice`，既有表记录数不变。

本轮没有启动 AI 工具操作或 Skill 阶段，没有替用户发朋友圈/抖音，没有替用户购买域名、修改 DNS、Nginx、HTTPS 或生产站点，也没有 Git 暂存、提交或推送。此前依赖权限修复的生产效果由用户新截图确认：AI 聊天已显示真实回复；本轮没有读取其 Key 或额外调用厂商。

## 2. 文件清单与关键代码

| 文件 | 新增/修改及作用 |
| --- | --- |
| `backend/alembic/versions/0022_welcome_notice.py` | 新增迁移；users 增加 notice_seen_version，已有账号回填初始公告版本，新账号默认空 |
| `backend/app/models/user.py` | 用户 ORM 映射新增可空的 32 字符公告版本 |
| `backend/app/schemas/user.py` | UserRead 返回已读版本；NoticeReadInput 严格接收 version |
| `backend/app/services/notices.py` | 当前公告版本与 acknowledge；只允许确认当前发布版本，提交后读回 |
| `backend/app/api/v1/endpoints/users.py` | 登录用户确认公告接口，只修改本人记录 |
| `backend/tests/test_notices.py` | 新账号、持久化、重复确认、账号隔离、未登录/伪造/旧版本拒绝、迁移兼容 |
| `frontend/src/content/guide.ts` | 欢迎文字、教程、更新说明、GitHub 地址及当前版本的内容入口 |
| `frontend/src/utils/notices.ts` | noticeKind 区分欢迎、更新和无需提示；未知旧后端状态不擅自当成新用户 |
| `frontend/src/components/WorkspaceGuide.vue` | 顶部入口、原生对话框、目录、阅读、确认与错误处理；按账号和请求代次隔离迟到结果 |
| `frontend/src/layouts/AppLayout.vue` | 在全站主内容顶部挂载指南，按账号 id 重建 |
| `frontend/src/api/auth.ts`、`frontend/src/types/auth.ts` | 确认公告 API 及用户版本字段 |
| `frontend/src/stores/auth.ts` | acknowledgeNotice；会话/账号变化时忽略旧返回，仅合并公告字段，不覆盖其他资料 |
| `frontend/src/api/client.ts` | 公告版本变化时的中文错误说明 |
| `frontend/src/assets/main.css` | 阅读面板背景与现有全局玻璃样式协调，保证正文可读 |
| `frontend/tests/guide.test.mjs`、`frontend/package.json` | 接入公告判断、前后端版本一致、教程覆盖与介绍内容检查 |
| `deploy/install_ai_chat.py` | 共用安装器提取目标迁移/允许版本/成功标记；迁移固定到目标版本，避免误推进未来阶段 |
| `deploy/install_welcome.py` | 新增 0022 安装入口，复用 SQL/代码备份、依赖权限检查、迁移、健康检查与发布 |
| `docs/USER_GUIDE.md` | 从网站教程内容导出的独立可阅读文档 |
| `docs/PUBLIC_INTRO_AND_COPY.md` | 欢迎文案及朋友圈/抖音文案，附配图使用说明 |
| `docs/WELCOME_GUIDE.md`、`README.md`、`PROJECT_SPEC.md` | 本次使用、代码、验证、部署和实施状态 |

本地 `.codex-tmp` 中的演示、导出、迁移和打包脚本为被忽略的工作辅助，不是产品功能文件。演示使用内存 SQLite、虚构账号与示例数据，完成后停止。

## 3. 数据流、数据库与 API

```text
登录/刷新会话 → UserRead.notice_seen_version
  空值：欢迎介绍
  等于当前公告版本：不自动弹窗
  不同的已读版本：更新摘要
点击确认 → POST /api/v1/users/me/notice/read → 当前账号写入当前版本
顶部手动打开教程 → 原页面继续保留 → 关闭后继续编辑
```

迁移为 `0021_ai_chat → 0022_welcome_notice`，仅增加 `users.notice_seen_version VARCHAR(32) NULL`，没有新业务表，不改变密码、角色、文档正文或 AI 密文。已有账号回填 `2026-12-07.1`，历史迁移中的版本值以后保持不变。

新接口 `POST /api/v1/users/me/notice/read`，输入 `{"version":"2026-12-07.1"}`，返回当前 UserRead；需要登录，响应继承 no-store。重复确认幂等。未登录 401，额外字段 422，非当前公告版本 409 / 40960。普通修改资料接口不能直接写该字段。

本机数据库备份：`D:\FocusNest\releases\welcome-development-backup-20261207-124632\focusnest-before-welcome.sql`。目录使用受限 ACL；同目录有迁移前后记录数清单，不包含完整 `.env` 副本。SQL 和密钥材料不纳入 Git 或部署包。

## 4. 相关知识与维护方式

- `NULL` 表示尚未读过欢迎；字符串版本表示已读到哪个公告。状态保存在账号中，因此不依赖某台浏览器的 localStorage。
- 原生 `<dialog>` 的 showModal/close 提供模态与焦点处理；正文 v-html 仅接收已有安全 Markdown 渲染器的结果，原始 HTML 与远程图片不直接执行或加载。
- Vue ref/computed/watch 管理打开状态、章节与账号变化；nextTick 等待对话框挂载。请求代次和账号 id 检查防止退出登录后的旧响应恢复内容。
- 教程面板不跳转 RouterView，因此不需要放弃原页面草稿。章节目录可独立选择，手机使用折行目录和受限高度阅读区。
- `NOTICE_VERSION` 的前后端值需一致；测试会核对。以后更新 `guide.ts` 的更新说明和版本、`services/notices.py` 的版本即可，通常不用新迁移；不要修改历史 0022 的回填版本。
- 当前提示是发布包中的静态内容，更新公告需重新构建和部署代码，没有新增管理员在线编辑公告后台。

## 5. 验证结果

- 正常 Windows 权限下完整后端回归：376 通过、9 跳过，2 条已有上游弃用提示。沙箱内既有 ACL/受限密钥测试受到环境权限影响，未改变安全规则，改在正常权限下通过完整回归。
- 前端完整测试 130 项通过；TypeScript 检查与生产构建通过。
- 新公告接口在本机 MySQL 的专项测试使用虚构用户并在事务中回滚；迁移测试另用独立 SQLite。Ruff 与安装脚本语法检查通过。
- 隔离浏览器实际验证：新账号自动欢迎、进入教程、外观章节阅读、确认后刷新不重复、顶部手动打开更新说明、390px 手机布局，以及灵感草稿打开关闭教程后仍保留。
- 本机备份/迁移和既有表记录数核对已执行；生产服务器上本次迁移、欢迎弹窗与教程尚未验收。未新增真实模型调用。

## 6. 服务器更新

更新包：`D:\FocusNest\releases\focusnest-welcome-update-20261207.zip`。

1. 将 ZIP 上传到 `/home/ubuntu/`。
2. 在服务器终端执行：

```bash
cd /home/ubuntu
unzip -n focusnest-welcome-update-20261207.zip
sudo /srv/focusnest/backend/.venv/bin/python /home/ubuntu/focusnest-welcome-update/install_welcome.py
```

完整新包包含 `install_welcome.py`、共用的 `install_ai_chat.py` 和 `repair_ai_dependencies.py`，三者在同层，不能只上传一个入口文件。安装器隐藏输入 focusnest_migrate 密码，先做 SQL 和代码备份，再停服更新、检查依赖权限、迁移到固定的 0022、核对原表行数、启动服务并发布包内已构建前端。

备份在 `/var/backups/focusnest/ai-chat-时间戳-随机串/`，沿用共用安装器的历史目录前缀，目录 0700，保存 SQL/旧代码；配置与内容密钥继续沿用，不复制进发布包。依赖权限单独保存清单。

成功标志：

```text
WELCOME_UPDATE_READY: schema 0022, backend healthy, frontend installed.
```

3. 安装器已完成后端重启，通常无需再手动重启。检查：

```bash
sudo systemctl is-active focusnest
curl --noproxy '*' -fsS 'http://127.0.0.1:8000/api/v1/health?check_database=true'
```

预期 active 和 database=connected。Nginx 配置没有变化，无需重载。前端已在本机构建，服务器无需 npm build。

4. Ctrl+F5 刷新网站，已有账号从顶部查看三项入口；新注册测试账号登录后应自动欢迎，确认后刷新不重复。写一点未保存草稿，再打开关闭教程，确认输入保留。

失败时记录输出备份路径和 `sudo journalctl -u focusnest --no-pager -n 80`。已替换代码但迁移未完成时保持停服，先处理原因；安装器不自动恢复 SQL，避免覆盖上线后的新数据。不能仅上传前端或在迁移前用新后端接入旧数据库。

本轮没有替用户在生产执行这些步骤。

## 7. GitHub 上传

仓库：[wfb318/FocusNest](https://github.com/wfb318/FocusNest)，常用分支 main。本轮未暂存、提交或推送。收尾检查读到已有本地提交 `09c724c ai聊天功能上线`，这是用户在本次工作期间自行完成的此前代码提交，不计作本轮助手执行。本轮欢迎/教程文件仍在工作区待提交，发布前按实际状态检查。

```powershell
Set-Location D:\FocusNest
git status --short
git diff
git diff --cached
```

本次主要暂存文件可按第 2 节清单选择；VS Code 中选择 FocusNest 仓库，暂存本次代码、迁移、测试和 docs。不要暂存真实配置、Key、SQL、原截图、releases、dist 或 `.codex-tmp`。

```powershell
git add backend/alembic/versions/0022_welcome_notice.py backend/app/models/user.py backend/app/schemas/user.py backend/app/services/notices.py backend/app/api/v1/endpoints/users.py backend/tests/test_notices.py deploy/install_ai_chat.py deploy/install_welcome.py frontend/src/content/guide.ts frontend/src/utils/notices.ts frontend/src/components/WorkspaceGuide.vue frontend/src/layouts/AppLayout.vue frontend/src/types/auth.ts frontend/src/api/auth.ts frontend/src/stores/auth.ts frontend/src/api/client.ts frontend/src/assets/main.css frontend/tests/guide.test.mjs frontend/package.json docs/WELCOME_GUIDE.md docs/USER_GUIDE.md docs/PUBLIC_INTRO_AND_COPY.md README.md PROJECT_SPEC.md
```

```powershell
git diff --cached --name-only
git diff --cached
git commit -m "feat: add welcome notices and an in-app user guide"
git log --oneline origin/main..HEAD
git push origin main
```

若此前 AI 等仍未提交，先把需要发布的完整模块一并核对，避免缺少依赖。提交不会自动推送，推送也不会自动部署服务器。宣传图和工作记录保存在本机，不自动传到 GitHub。

## 8. 网址说明与下一步

用户希望用 `https://focusnest/settings`。这涉及访问地址，不是网站标题；单独的 focusnest 不能直接用作普通公网用户通用的域名。公共 HTTPS 需要可以验证控制权的公开域名或支持的 IP 标识，证书不得使用 Internal Name，见 [ISRG 证书策略](https://letsencrypt.org/documents/isrg-cp-cps-v6.1/)。

本轮保留现有 IP，没有购买域名、修改本机 hosts、关闭 TLS 校验或调整生产入口。若之后使用完整域名，先确认域名与解析，再配置 Nginx 和证书、验证后切换；浏览器背景和本地文件夹授权按网站来源保存，改域名后需要重新选择/绑定，原磁盘日记仍保留。

下一步：用户安装本次包并验收新用户流程；域名选择另行确认，不自动花费或进入新开发阶段。教程和宣传文案分别见 [USER_GUIDE.md](USER_GUIDE.md)、[PUBLIC_INTRO_AND_COPY.md](PUBLIC_INTRO_AND_COPY.md)。
