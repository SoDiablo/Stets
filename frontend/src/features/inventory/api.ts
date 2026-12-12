/**
 * /categories (api-contracts §4). Owner: Lina (Linassar) - [L2] #10, M2-LIN-02.
 * No delete: categories are never deleted (team policy P-04).
 */
import { api } from '../../shared/api/client'

export interface Category {
  category_id: number
  category_name: string
  description: string | null
}

export interface CategoryBody {
  category_name: string
  description: string | null
}

export const inventoryKeys = {
  all: ['inventory'] as const,
  categories: ['inventory', 'categories'] as const,
}

export const categoriesApi = {
  list: (signal?: AbortSignal) => api.get<Category[]>('/categories', undefined, { signal }),
  create: (body: CategoryBody) => api.post<Category>('/categories', body),
  update: (id: number, body: Partial<CategoryBody>) =>
    api.patch<Category>(`/categories/${id}`, body),
}
