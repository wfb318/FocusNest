import { renderMarkdown } from './markdown'

export function renderChatReply(content: string): string {
  // Some models put the entire answer in a Markdown source fence. Read its body normally.
  const wrapped = content.match(/^\s*```(?:markdown|md)[ \t]*\r?\n([\s\S]*?)\r?\n```\s*$/i)
  const body = wrapped?.[1] ?? content
  try { return renderMarkdown(body) }
  catch {
    // Parsing must never make a saved answer disappear or turn raw HTML executable.
    const entities: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }
    return body.replace(/[&<>"']/g, char => entities[char]!).replace(/\r?\n/g, '<br>')
  }
}
