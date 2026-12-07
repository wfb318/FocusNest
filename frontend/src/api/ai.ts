import { apiClient } from './client'
import type { Provider } from '../utils/aiProviders'
export type { Provider } from '../utils/aiProviders'

export interface ModelConfig {
  id: string; name: string; provider: Provider; base_url: string; model: string
  revision: string; key_configured: boolean
}
export interface ModelInput {
  name: string; provider: Provider; base_url: string; model: string; api_key?: string
}
export interface Conversation {
  id: string; title: string; config_id: string | null; revision: string
  created_at: string; updated_at: string
}
export interface Message {
  id: string; role: 'user' | 'assistant'; content: string; sequence: number; created_at: string
  run_id: string; status: string; error_code: number | null; context_truncated: boolean
  model?: string; config_name?: string; provider?: string; length_limited?: boolean
}
export interface ChatDetail { conversation: Conversation; messages: Message[]; has_older: boolean }
export interface RunResult {
  request_id: string; status: string; error_code: number | null; context_truncated: boolean
  prompt_tokens: number; completion_tokens: number
}
const base = '/ai'
export async function aiStatus() {
  return (await apiClient.get<{ data: { enabled: boolean; encryption_ready: boolean } }>(base + '/status')).data.data
}
export async function listModels(): Promise<ModelConfig[]> {
  return (await apiClient.get(base + '/models')).data.data
}
export async function saveModel(body: ModelInput, current?: ModelConfig): Promise<ModelConfig> {
  const result = current
    ? await apiClient.put(base + '/models/' + current.id, { ...body, expected_revision: current.revision })
    : await apiClient.post(base + '/models', body)
  return result.data.data
}
export async function deleteModel(model: ModelConfig) {
  await apiClient.delete(base + '/models/' + model.id, { params: { revision: model.revision } })
}
export async function testModel(model: ModelConfig, requestId: string): Promise<RunResult> {
  return (await apiClient.post(base + '/models/' + model.id + '/test', {
    request_id: requestId, expected_revision: model.revision,
  }, { timeout: 90000 })).data.data
}
export async function listConversations(page: number): Promise<{ items: Conversation[]; total: number }> {
  return (await apiClient.get(base + '/conversations', { params: { page } })).data.data
}
export async function createConversation(configId: string): Promise<Conversation> {
  return (await apiClient.post(base + '/conversations', { config_id: configId })).data.data
}
export async function getConversation(id: string, before?: number): Promise<ChatDetail> {
  return (await apiClient.get(base + '/conversations/' + id, { params: { before } })).data.data
}
export async function updateConversation(chat: Conversation, title: string, configId: string, transfer = false, configRevision?: string): Promise<Conversation> {
  return (await apiClient.put(base + '/conversations/' + chat.id, {
    title, config_id: configId, expected_revision: chat.revision,
    confirm_context_transfer: transfer, ...(configRevision ? { expected_config_revision: configRevision } : {}),
  })).data.data
}
export async function deleteConversation(chat: Conversation) {
  await apiClient.delete(base + '/conversations/' + chat.id, { params: { revision: chat.revision } })
}
export async function sendMessage(chat: Conversation, content: string, requestId: string): Promise<RunResult> {
  return (await apiClient.post(base + '/conversations/' + chat.id + '/messages', {
    content, request_id: requestId, expected_revision: chat.revision,
  }, { timeout: 90000 })).data.data
}
export async function getRequest(id: string): Promise<RunResult> {
  return (await apiClient.get(base + '/requests/' + id)).data.data
}
export function aiFailure(code: number | null): string {
  return ({
    50251: '模型服务 API Key 无效、没有权限或与地域不匹配，请检查配置。',
    50252: '模型服务账户余额不足，请在对应开放平台检查余额。',
    50253: '模型服务请求过于频繁，请稍后再试。',
    50450: '请求超时或结果未知，可能已产生费用。请先刷新状态；再次发送会产生新调用。',
    50250: '模型服务暂时不可用、模型标识无效或返回格式异常。请检查配置后再试。',
    50254: '模型未返回可展示的正文，可能用完了思考额度。请尝试其他模型；不要反复重试。',
  } as Record<number, string>)[code || 0] || '请求未完成，请刷新状态后检查。'
}
