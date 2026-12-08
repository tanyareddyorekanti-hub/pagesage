export type User = { id: number; email: string; name: string };
export type DocumentItem = {
  id: string; filename: string; title: string; page_count: number; text_chars: number;
  status: 'ready' | 'needs_ocr'; created_at: string; question_count?: number; chunk_count?: number; message_count?: number;
};
export type Source = { page: number; excerpt: string; chunk_id: number };
export type Message = {
  id: number; role: 'user' | 'assistant'; content: string; sources: Source[];
  answer_mode: string; created_at: string;
};
export type Stats = { documents: number; pages: number; questions: number };

const API_BASE = import.meta.env.VITE_API_URL || '';

export class ApiError extends Error {
  status: number;
  constructor(message: string, status: number) { super(message); this.name = 'ApiError'; this.status = status; }
}

async function parseError(response: Response): Promise<never> {
  let message = `Request failed (${response.status})`;
  try {
    const data = await response.json();
    message = typeof data.detail === 'string' ? data.detail : message;
  } catch { /* response was not JSON */ }
  throw new ApiError(message, response.status);
}

export async function api<T>(path: string, token?: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers || {});
  if (token) headers.set('Authorization', `Bearer ${token}`);
  if (options.body && !(options.body instanceof FormData) && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json');
  }
  const response = await fetch(`${API_BASE}${path}`, { ...options, headers });
  if (!response.ok) return parseError(response);
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function apiBlob(path: string, token: string): Promise<Blob> {
  const response = await fetch(`${API_BASE}${path}`, { headers: { Authorization: `Bearer ${token}` } });
  if (!response.ok) return parseError(response);
  return response.blob();
}
