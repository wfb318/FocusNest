import { apiClient } from './client'
import type { ApiResponse } from '../types/api'

export interface Idea {
  id: string
  content: string
  pinned: boolean
  revision: string
  created_at: string
  updated_at: string
}

export interface IdeaPage {
  items: Idea[]
  total: number
  page: number
  page_size: number
}

export async function listIdeas(q: string, page: number): Promise<IdeaPage> {
  const response = await apiClient.get<ApiResponse<IdeaPage>>('/ideas', {
    params: { q: q || undefined, page, page_size: 20 },
  })
  return response.data.data!
}

export async function createIdea(content: string): Promise<Idea> {
  return (await apiClient.post<ApiResponse<Idea>>('/ideas', { content })).data.data!
}

export async function editIdea(item: Idea, content: string): Promise<Idea> {
  return (await apiClient.put<ApiResponse<Idea>>(`/ideas/${item.id}`, {
    content, expected_revision: item.revision,
  })).data.data!
}

export async function pinIdea(item: Idea): Promise<Idea> {
  return (await apiClient.patch<ApiResponse<Idea>>(`/ideas/${item.id}/pin`, {
    pinned: !item.pinned, expected_revision: item.revision,
  })).data.data!
}

export async function deleteIdea(item: Idea): Promise<void> {
  await apiClient.delete(`/ideas/${item.id}`, { params: { revision: item.revision } })
}
