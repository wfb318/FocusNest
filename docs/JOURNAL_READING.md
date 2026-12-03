# 日记阅读模式与服务器更新

实现日期为 2026-12-03。

## 使用方式

打开本地或云端加密日记中的已有记录时，页面直接展示日期、标题和 Markdown 排版后的正文。正文使用整行宽度，长内容可在正文区域滚动。

点击“编辑日记”进入原有 Markdown 编辑器。保存成功后回到阅读状态。取消编辑时恢复已保存版本，有未保存输入时会先询问是否放弃。保存失败时继续展示草稿及错误信息。

选择尚未记录的日期会直接进入编辑。取消新建后，可以点击“开始记录”继续写入。历史云端只读入口继续使用已有的正文阅读界面。

## 代码变化

| 文件 | 作用 |
| --- | --- |
| `frontend/src/components/LocalJournalEditor.vue` | 新增 editing 状态。apply 根据是否已有记录选择阅读或编辑。beginEditing 处理主动编辑，cancelEditing 复用未保存确认并校验账号和请求版本。阅读区域渲染正文，保存成功后通过 apply 返回阅读。 |
| `frontend/tests/journalReading.test.mjs` | 使用实际页面脚本、Vue 服务端渲染和日记 Markdown 渲染器检查阅读内容、源码框隐藏、编辑保存、取消、失败草稿及账号切换保护。 |
| `frontend/package.json` | 将新增 9 项日记阅读测试加入 npm test。 |
| `deploy/install_journal_reading.py` | 备份现有前端，安装构建资源，最后切换入口文件。 |

本次涉及 Vue 条件渲染 v-if / v-else-if、ref 状态、async / await，以及复用已有版本检查来处理异步确认。数据库及 API 契约沿用现有实现。

## 验证

- 前端 100 项测试通过，包含本次新增的 9 项测试。
- TypeScript 类型检查和 Vite 生产构建通过。
- 部署脚本通过 Python 语法检查及 Ruff 检查。
- 更新包已检查完整性，并核对内容与本机构建结果一致。
- 本机开发与验证已完成，线上安装待执行。部署脚本的实际 Linux 安装结果需在服务器执行后确认。

## 部署到当前服务器

### 1. 上传更新包

将 `D:\FocusNest\releases\focusnest-journal-reading-20261203.zip` 上传到服务器的 `/home/ubuntu`。可以使用腾讯云远程终端右侧文件管理器。

### 2. 在服务器终端解压

以下命令在腾讯云服务器终端执行。

```bash
cd /home/ubuntu
unzip -n focusnest-journal-reading-20261203.zip
```

解压后应出现 `/home/ubuntu/focusnest-journal-reading` 文件夹，内含 frontend、说明文档及安装脚本。

### 3. 安装新的前端

```bash
sudo /srv/focusnest/backend/.venv/bin/python /home/ubuntu/focusnest-journal-reading/install_journal_reading.py
```

脚本会先打印备份目录 `/var/backups/focusnest/journal-reading-...`，保存旧入口及前端归档，然后安装 assets，最后替换 index.html。看到以下文字表示安装完成。

```text
JOURNAL_READING_READY: frontend installed. Refresh the website with Ctrl+F5.
```

这是前端静态文件更新，完成后可以直接刷新浏览器使用，无需重启服务器、FocusNest 后端或 Nginx。

### 4. 刷新并确认效果

1. 打开网站并按 Ctrl+F5 强制刷新。
2. 进入日记页，在历史列表中打开一篇已有日记，确认默认只显示标题、日期和排版后的正文。
3. 点击“编辑日记”，确认出现 Markdown 编辑区。
4. 使用“取消编辑”返回阅读，或在需要修改时保存后返回阅读。

本次更新包仅包含前端构建资源、安装脚本和本说明。安装时沿用服务器现有账号、目录绑定、API 和存储设置。
