export type Provider = 'deepseek' | 'qwen' | 'moonshot' | 'zhipu'
export const providerOptions = [
  { id: 'deepseek', label: 'DeepSeek', url: 'https://api.deepseek.com', model: 'deepseek-flash' },
  { id: 'qwen', label: '通义千问 / 百炼', url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
  { id: 'moonshot', label: 'Kimi / Moonshot', url: 'https://api.moonshot.cn/v1', model: '' },
  { id: 'zhipu', label: '智谱 / GLM', url: 'https://open.bigmodel.cn/api/paas/v4', model: '' },
] as const
export function providerLabel(value?: string) {
  return providerOptions.find(item => item.id === value)?.label || 'AI'
}
