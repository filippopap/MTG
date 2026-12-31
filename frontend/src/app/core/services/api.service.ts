import { Injectable } from '@angular/core';

export class ApiError extends Error {
  constructor(public readonly status: number, message: string) {
    super(message);
    this.name = 'ApiError';
  }
}

/** HTTP transport only: session invalidation and loading state belong to Studio. */
@Injectable({ providedIn: 'root' })
export class ApiService {
  async request<T = any>(path: string, method = 'GET', data?: unknown): Promise<T> {
    const response = await fetch('/api' + path, {
      method,
      credentials: 'same-origin',
      headers: {
        'X-MTG-Request': '1',
        ...(method === 'GET' ? {} : { 'Content-Type': 'application/json' })
      },
      ...(method === 'GET' ? {} : { body: JSON.stringify(data ?? {}) })
    });
    const result = await response.json().catch(() => ({ detail: 'Risposta del server non valida.' }));
    if (!response.ok) throw new ApiError(response.status, result.detail || 'Operazione non riuscita');
    return result as T;
  }
}
