import { readSession, saveSession } from './auth';
import type {
  Account,
  AuthFormValues,
  AuthSession,
  ChatHistory,
  ChatInput,
  ChatThread,
  Claim,
  ClaimGuide,
  InsuranceCategory,
  ListResponse,
  Order,
  Plan,
  PlanInterrupt,
  Policy,
  PricingTemplate,
  Product,
  Quote,
  UserProfile,
} from './types';

export const API_BASE = '/api/v1';

export class ApiError extends Error {
  constructor(
    message: string,
    readonly status: number,
    readonly code?: string,
  ) {
    super(message);
    this.name = 'ApiError';
  }
}

export function isUnauthorized(reason: unknown): boolean {
  return reason instanceof ApiError && reason.status === 401;
}

let refreshing: Promise<AuthSession> | null = null;

async function fetchApi(path: string, init?: RequestInit): Promise<Response> {
  const session = path.startsWith('/auth/') && path !== '/auth/me' ? null : readSession();
  const send = (token?: string) =>
    fetch(`${API_BASE}${path}`, {
      ...init,
      credentials: 'include',
      headers: {
        'Content-Type': 'application/json',
        ...(token ? { Authorization: `Bearer ${token}` } : {}),
      },
    });
  let response = await send(session?.access_token);
  if (response.status === 401 && session) {
    refreshing ??= request<AuthSession>('/auth/refresh', { method: 'POST' }).finally(() => {
      refreshing = null;
    });
    const renewed = await refreshing;
    if (renewed.user.id !== session.user.id) throw new ApiError('登录账号已变更', 401);
    saveSession(renewed);
    response = await send(renewed.access_token);
  }
  if (!response.ok) {
    const error = await response.json().catch(() => null);
    const detail = Array.isArray(error?.detail) ? error.detail[0]?.msg : error?.detail;
    throw new ApiError(error?.message ?? detail ?? '请求失败，请稍后重试', response.status, error?.code);
  }
  return response;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetchApi(path, init);
  if (response.status === 204) return undefined as T;
  return response.json();
}

export function authenticate(values: AuthFormValues) {
  return request<AuthSession>(values.email ? '/auth/register' : '/auth/login', {
    method: 'POST',
    body: JSON.stringify(values),
  });
}

export function logout() {
  return request<{ ok: boolean }>('/auth/logout', { method: 'POST' });
}

export function listProducts(category: InsuranceCategory | 'all', signal?: AbortSignal) {
  const query = category === 'all' ? '' : `?category=${category}`;
  return request<Product[]>(`/products${query}`, { signal });
}

export function getProduct(productId: number) {
  return request<Product>(`/products/${productId}`);
}

export function getPricingSchema(productId: number) {
  return request<PricingTemplate>(`/products/${productId}/pricing-schema`);
}

export function calculatePremium(template: PricingTemplate, answers: Record<string, unknown>) {
  const { product_id, scenario, schema_version } = template;
  return request<Quote>('/premium/calculate', {
    method: 'POST',
    body: JSON.stringify({ product_id, scenario, schema_version, answers }),
  });
}

export function markPlanItemInsured(planId: string, itemId: string, quoteId?: string) {
  const query = quoteId ? `?quote_id=${encodeURIComponent(quoteId)}` : '';
  return request<Plan>(
    `/insurance-plans/${encodeURIComponent(planId)}/items/${encodeURIComponent(itemId)}/insured${query}`,
    { method: 'PATCH' },
  );
}

export function getInsurancePlan(planId: string) {
  return request<Plan>(`/insurance-plans/${encodeURIComponent(planId)}`);
}

export function listChatThreads() {
  return request<ChatThread[]>('/chat-threads');
}

export function createChatThread(title = '保险咨询') {
  return request<ChatThread>('/chat-threads', { method: 'POST', body: JSON.stringify({ title }) });
}

export function getChatHistory(threadId: string) {
  return request<ChatHistory>(`/chat-threads/${threadId}/messages`);
}

export function renameChatThread(threadId: string, title: string) {
  return request<ChatThread>(`/chat-threads/${threadId}`, {
    method: 'PATCH',
    body: JSON.stringify({ title }),
  });
}

export function deleteChatThread(threadId: string) {
  return request<void>(`/chat-threads/${threadId}`, { method: 'DELETE' });
}

interface ChatHandlers {
  onMessage: (chunk: string) => void;
  onAdditionalInfo: (info: unknown) => void;
  onInterrupt: (interrupt: PlanInterrupt) => void;
}

export async function streamChat(threadId: string, input: ChatInput, handlers: ChatHandlers): Promise<void> {
  const response = await fetchApi('/chat', {
    method: 'POST',
    body: JSON.stringify({ thread_id: threadId, ...input }),
  });
  if (!response.body) throw new Error('未收到对话内容');

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = '';
  while (true) {
    const { value, done } = await reader.read();
    buffer += decoder.decode(value, { stream: !done });
    const parts = buffer.split(/\r?\n\r?\n/);
    buffer = parts.pop() ?? '';
    for (const part of parts) {
      const lines = part.split(/\r?\n/);
      const event = lines
        .find((line) => line.startsWith('event:'))
        ?.slice(6)
        .trim();
      if (!event) continue;
      const data = JSON.parse(
        lines
          .filter((line) => line.startsWith('data:'))
          .map((line) => line.slice(5).trimStart())
          .join('\n'),
      );
      if (event === 'message') handlers.onMessage(data);
      if (event === 'additional_info') handlers.onAdditionalInfo(data);
      if (event === 'interrupt') handlers.onInterrupt(Array.isArray(data) ? data[0] : data);
      if (event === 'error') throw new Error(data.message);
      if (event === 'done' && data.thread_id === threadId && data.finish_reason === 'stop') return;
    }
    if (done) throw new Error('对话连接中断，请核对会话记录');
  }
}

export async function getAccount(): Promise<Account> {
  const [user, plans, policies, claims, orders] = await Promise.all([
    request<UserProfile>('/auth/me'),
    request<ListResponse<Plan>>('/insurance-plans'),
    request<ListResponse<Policy>>('/policies?status=all'),
    request<ListResponse<Claim>>('/claims'),
    request<ListResponse<Order>>('/orders'),
  ]);
  return { user, plans: plans.items, policies: policies.items, claims: claims.items, orders: orders.items };
}

export function getClaimGuide(policyId: string) {
  return request<ClaimGuide>(`/claim-guides/${policyId}`);
}

export function createOrder(quoteId: string) {
  return request<Order>('/orders', {
    method: 'POST',
    body: JSON.stringify({ quote_ids: [quoteId], idempotency_key: quoteId }),
  });
}

export function cancelOrder(orderId: string) {
  return request<Order>(`/orders/${orderId}/cancel`, { method: 'POST' });
}
