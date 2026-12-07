import { readFileSync } from 'node:fs'
import { test } from 'node:test'
import assert from 'node:assert/strict'
import ts from 'typescript'

const moduleFrom = async name => {
  const source = readFileSync(new URL('../src/' + name, import.meta.url), 'utf8')
  const code = ts.transpile(source, { target: ts.ScriptTarget.ES2022, module: ts.ModuleKind.ES2022 })
  return import(`data:text/javascript;base64,${Buffer.from(code).toString('base64')}`)
}
const { noticeKind } = await moduleFrom('utils/notices.ts')
const content = await moduleFrom('content/guide.ts')

test('new accounts welcome, older versions notify, current versions stay quiet', () => {
  assert.equal(noticeKind(null, content.NOTICE_VERSION), 'welcome')
  assert.equal(noticeKind('older-release', content.NOTICE_VERSION), 'updates')
  assert.equal(noticeKind(content.NOTICE_VERSION, content.NOTICE_VERSION), null)
  assert.equal(noticeKind(undefined, content.NOTICE_VERSION), null)
})
test('published notice version matches server acknowledgement contract', () => {
  const server = readFileSync(new URL('../../backend/app/services/notices.py', import.meta.url), 'utf8')
  assert.equal(server.match(/NOTICE_VERSION = "([^"]+)"/)[1], content.NOTICE_VERSION)
})
test('guide covers workflows, local storage and actual AI boundaries', () => {
  assert.equal(new Set(content.GUIDE_SECTIONS.map(s => s.id)).size, content.GUIDE_SECTIONS.length)
  for (const section of content.GUIDE_SECTIONS) {
    assert.ok(section.body.length > 130)
    assert.ok(section.title.includes('·'))
  }
  const text = content.GUIDE_SECTIONS.map(s => s.body).join('\n')
  for (const phrase of ['临时日程', '另存为新模板', '同一账号', '本地文件夹', '不是端到端加密', '不自动读取', '不自动同步']) assert.ok(text.includes(phrase), phrase)
  assert.equal(content.GITHUB_URL, 'https://github.com/wfb318/FocusNest')
})
test('public introduction includes appearance options and keeps plans distinct', () => {
  assert.match(content.INTRODUCTION, /GIF.*静音视频/)
  assert.match(content.RELEASE_NOTES, /## 后续计划/)
  assert.match(content.RELEASE_NOTES, /当前尚未启用/)
})
