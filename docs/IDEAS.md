# 灵感 Idea 模块

实施日期为 2026-12-03，按用户确认的方案实现。

| 交付项 | 当前状态 |
| --- | --- |
| 本机实现与验证 | 已完成 |
| 本机数据库 | 已备份并迁移至 0020_ideas |
| 服务器部署 | 更新包已准备，线上安装待执行 |
| GitHub | 本次修改尚未提交或推送 |

## 使用方式

左侧导航增加“灵感”，页面地址为 `/ideas`。输入想法后点击“记录灵感”，正文和记录时间会保存到当前账号的 MySQL 数据中，可以跨设备访问。

记录按置顶优先、创建时间倒序排列，每页 20 条。卡片直接显示正文，长内容可以展开。支持编辑、关键词搜索、置顶、取消置顶和确认删除。

正文为 1–10000 字符，不能全为空白，原有换行和空格会保存。页面把正文作为文字展示。实际修改保留最初创建时间，并更新修改时间。离开页面、刷新浏览器或退出登录时，有未保存输入会提示确认。保存失败时保留当前输入。

## 新增文件

| 文件 | 作用与关键函数 |
| --- | --- |
| `backend/app/models/idea.py` | Idea 模型映射 ideas 表，保存归属、正文、置顶、版本和时间。 |
| `backend/app/schemas/idea.py` | IdeaCreate / IdeaEdit / IdeaPin 校验输入，IdeaRead / IdeaPage 定义返回值。 |
| `backend/app/repositories/ideas.py` | list_owned 按账号搜索和分页；find_owned 查找当前账号的记录。 |
| `backend/app/services/ideas.py` | create 创建；edit 修改或置顶；remove 删除；owned_revision 检查归属和版本。 |
| `backend/app/api/v1/endpoints/ideas.py` | 注册查询、创建、详情、编辑、置顶和删除接口。 |
| `backend/alembic/versions/0020_ideas.py` | 创建 ideas 表及复合索引，衔接 0019_admin_and_presence。 |
| `backend/tests/test_ideas.py` | API 生命周期、权限隔离、版本冲突、搜索、分页和输入校验。 |
| `backend/tests/test_idea_migration.py` | 验证新表迁移保留已有数据，降级保护已保存的灵感。 |
| `frontend/src/api/ideas.ts` | Idea / IdeaPage 类型及 API 请求函数。 |
| `frontend/src/views/IdeasView.vue` | 快速记录、卡片、搜索、编辑、置顶、删除、分页及草稿保护。 |
| `frontend/tests/ideas.test.mjs` | 实际页面脚本和模板的 10 项交互测试，覆盖失败输入、账号切换和文字展示。 |
| `deploy/install_ideas.py` | 现有 Ubuntu 服务器的备份、迁移、代码更新、重启及健康检查。 |
| `docs/IDEAS.md` | 本说明，包含修改清单、知识点和两套更新步骤。 |

## 修改文件

| 文件 | 变化 |
| --- | --- |
| `backend/app/models/__init__.py` | 注册 Idea，使数据库元数据和迁移检查识别新表。 |
| `backend/app/api/v1/router.py` | 注册 ideas API 路由。 |
| `backend/app/main.py` | 对灵感 API 响应应用 Cache-Control no-store。 |
| `frontend/src/router/index.ts` | 新增需要登录的 /ideas 页面。 |
| `frontend/src/layouts/AppLayout.vue` | 新增左侧“灵感”导航。 |
| `frontend/src/api/client.ts` | 新增灵感输入、记录不存在和版本冲突的中文提示。 |
| `frontend/package.json` | 将灵感测试加入 npm test。 |
| `README.md`、`PROJECT_SPEC.md` | 记录已实现功能、数据库版本及说明入口。 |

本次开始前，AGENTS.md、README.md 和 docs/WORKFLOW.md 已有工作流相关的待提交修改，实施时保留这些内容。

## 数据库

版本从 `0019_admin_and_presence` 升级到 `0020_ideas`。

| ideas 字段 | 用途 |
| --- | --- |
| id | 服务端生成的 UUID 主键 |
| user_id | 当前用户 ID，关联 users，查询和写入都按该字段隔离 |
| content | 灵感正文，普通云端文本存储 |
| pinned | 是否置顶，默认 false |
| revision | 每次实际修改后生成的新 UUID，用于并发冲突检查 |
| created_at / updated_at | UTC 时间，MySQL 使用带 6 位小数的 DATETIME，页面按账号时区显示 |

复合索引为 `user_id, pinned, created_at, id`。API 仅允许当前账号访问其灵感，管理员调用这些业务接口时也执行相同归属检查。

本机开发库 `127.0.0.1:3307/focusnest` 已在受限备份后迁移。备份位置为 `D:\FocusNest\releases\ideas-development-backup-20261203-123336`，其中数据库备份属于本机私有文件。升级前后的所有既有表记录数保持一致，迁移后新表为空，Alembic check 通过。

## API

以下路径均以 `/api/v1` 开头，且要求登录。

| 方法与路径 | 输入或用途 |
| --- | --- |
| GET /ideas | q 关键词，最长 100 字符；page 从 1 开始；page_size 为 1–100 |
| POST /ideas | content 正文，创建后返回完整记录 |
| GET /ideas/{id} | 读取自己的灵感详情 |
| PUT /ideas/{id} | content 和 expected_revision，保存编辑 |
| PATCH /ideas/{id}/pin | pinned 布尔值和 expected_revision，调整置顶 |
| DELETE /ideas/{id}?revision=... | 携带最新版本删除记录 |

创建接口拒绝客户端指定 user_id、置顶状态或创建时间。编辑、置顶和删除都会核对最新 revision。冲突返回 40941，归属不匹配或不存在返回 40441。搜索中的百分号、下划线等按普通字符匹配。

## 主要代码流程

记录灵感的调用顺序为 IdeasView.add → createIdea → POST /ideas → ideas.create → Idea 入库 → 返回记录 → 清空已保存草稿并刷新列表。

修改或置顶的调用顺序为页面操作 → API → owned_revision 锁定用户及目标记录 → 核对账号和版本 → 更新正文或 pinned → 生成新 revision → 提交并刷新。删除也执行版本检查。

页面使用请求编号和账号代次检查异步结果。账号切换或页面卸载后，旧请求的结果会被丢弃。退出登录复用现有工作区草稿确认入口，路由切换使用 onBeforeRouteLeave，浏览器关闭或刷新使用 beforeunload。

## 本次知识与语法

- SQLAlchemy Mapped / mapped_column 将 Python 字段映射到数据库列。
- ForeignKey 和复合索引用于数据归属与常用查询排序。
- Pydantic extra="forbid" 拒绝请求中的额外字段，strict=True 确保置顶参数为布尔值。
- expected_revision 实现乐观并发检查，with_for_update 配合用户行锁串行处理同账号写操作。
- icontains(autoescape=True) 生成按字面内容搜索的 SQL 条件，避免输入符号扩大匹配范围。
- Vue ref、computed 和 watch 管理页面状态、派生状态与账号切换清理。
- async / await 配合请求编号处理网络异步结果，失败时保留用户输入。
- Vue 文本插值展示正文，Array.from 按 Unicode 码点截取长文本预览。
- Alembic 迁移记录结构版本，前端构建生成可供 Nginx 直接提供的静态资源。

## 验证结果

- 后端完整回归 305 项通过、9 项并发环境相关测试跳过，存在两条上游库弃用提示。
- MySQL 灵感 API 专项 11 项测试通过，虚构记录在事务中回滚。
- 前端 110 项测试通过，包括新增的 10 项灵感交互测试。
- TypeScript 类型检查、Vite 生产构建、Ruff 和部署脚本语法检查通过。
- 隔离 SQLite 与虚构账号的页面验收通过，包括记录、置顶、编辑、草稿提醒、搜索、删除确认和跨账号可见性。页面删除确认选择返回，实际删除由 API 与交互测试验证。
- 本机数据库迁移完成，服务器安装尚待执行。部署脚本在本机通过语法和静态检查，实际 Linux 执行结果待服务器确认。

## 服务器更新步骤

### 1. 上传更新包

将 `D:\FocusNest\releases\focusnest-ideas-update-20261203.zip` 上传到服务器 `/home/ubuntu`。

### 2. 在服务器终端解压

```bash
cd /home/ubuntu
unzip -n focusnest-ideas-update-20261203.zip
```

### 3. 运行安装脚本

```bash
sudo /srv/focusnest/backend/.venv/bin/python /home/ubuntu/focusnest-ideas-update/install_ideas.py
```

按提示隐藏输入 MySQL `focusnest_migrate` 的密码，这是数据库迁移账号密码。

脚本针对当前 `/srv/focusnest` 和 `127.0.0.1:3306/focusnest` 布局，接受 0019 或 0020 版本。它会先检查迁移连接，暂停后端并备份当前数据库与代码，再安装后端、运行 alembic upgrade head、核对已有表记录数、启动后端并检查数据库连接，最后安装前端资源并切换入口。

备份保存到 `/var/backups/focusnest/ideas-...`，临时 MySQL 客户端凭据在备份结束后清除。安装沿用现有 .env、虚拟环境、内容密钥及网站账号配置。迁移账号通过临时进程环境使用。

看到以下输出表示安装成功。

```text
IDEAS_UPDATE_READY: schema 0020, backend healthy, frontend installed.
```

更新脚本自动重启 FocusNest 后端。数据库迁移失败时，请保留错误和备份路径；脚本会保留备份，并在代码已更新但迁移未确认成功时保持后端停止，以便处理错误。数据库恢复需结合实际故障决定，脚本不会直接导入旧 SQL。

### 4. 刷新网站验证

1. 按 Ctrl+F5 刷新网站，点击左侧“灵感”。
2. 记录一条测试想法，刷新后确认仍存在。
3. 检查搜索、置顶、取消置顶和编辑保存。
4. 写入未保存内容后切换页面，确认出现提醒。
5. 有第二个账号时，检查两个账号的灵感列表独立。

## GitHub 上传步骤

当前本次修改仍在本地工作区，尚未为本次实施创建 Git 提交或推送。开始时本地 main 的跟踪状态显示另有一个既有提交领先 origin/main。

在 VS Code 中按以下步骤操作。

1. 源代码管理选中 FocusNest 仓库。
2. 检查本次新增的 idea 模型、API、迁移、页面、测试、部署脚本和文档，以及待同步的工作流文档。
3. 暂存要上传的更改，填写“新增灵感 Idea 模块”，点击“提交”。
4. 点击“推送”或“同步更改”，将本地提交上传到 GitHub。
5. 刷新 GitHub 仓库，检查本次提交、IdeasView.vue 和 0020_ideas.py。

项目忽略规则继续排除真实 .env、密钥、虚拟环境、node_modules、dist、数据库备份及 releases 更新包。服务器上线按上方步骤单独执行。
