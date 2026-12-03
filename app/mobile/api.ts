export type Exhibit = {
  exhibit_id: string;
  title: string;
  museum: string;
  accession_number?: string;
  description?: string;
  fields?: Record<string, string>;
  image_url?: string;
  catalogue_url?: string;
  pdf_url?: string;
  page_count?: number;
};

export type Source = {
  chunk_id: string;
  page: number;
  pdf_url?: string;
  section?: string;
  text?: string;
  excerpt?: string;
};

export type Answer = {
  outcome: 'answered' | 'unknown';
  answer: string;
  sources: Source[];
};

const exhibitCode = /^(?:CMA|WAM)-\d+$/i;

function configuredOrigin(value: string | undefined): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    if (url.protocol === 'http:' || url.protocol === 'https:') return url.origin;
  } catch {
    return null;
  }
  return null;
}

export const origin = configuredOrigin(process.env.EXPO_PUBLIC_API_URL)
  ?? (typeof window !== 'undefined' ? window.location.origin : null);

export async function getConfig(): Promise<{ turnstileSiteKey: string | null }> {
  const result = await request<{ turnstileSiteKey?: unknown }>('/api/config');
  return { turnstileSiteKey: typeof result.turnstileSiteKey === 'string' ? result.turnstileSiteKey : null };
}

export function parseCode(raw: string): string | null {
  const value = raw.trim();
  if (exhibitCode.test(value)) return value.toUpperCase();
  try {
    const url = new URL(value);
    const match = url.protocol === 'museumguide:' && url.hostname === 'e'
      ? /^\/([^/]+)\/?$/.exec(url.pathname)
      : url.origin === origin ? /^\/e\/([^/]+)\/?$/.exec(url.pathname) : null;
    if (match && exhibitCode.test(match[1])) return match[1].toUpperCase();
  } catch {
    return null;
  }
  return null;
}

export function asset(value?: string, page?: number): string | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    const host = url.hostname.toLowerCase();
    const museumImageHost = host === 'openaccess-cdn.clevelandart.org'
      || host === 'art.thewalters.org'
      || host.endsWith('.thewalters.org');
    if (url.protocol !== 'https:' || !museumImageHost) return null;
    if (page !== undefined) url.hash = `page=${page}`;
    return url.href;
  } catch {
    return null;
  }
}

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(`Request failed (${status})`);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (!origin) throw new Error('Missing API URL');
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), 120000);
  try {
    const response = await fetch(`${origin}${path}`, { ...init, signal: controller.signal });
    if (!response.ok) throw new ApiError(response.status);
    return await response.json() as T;
  } finally {
    clearTimeout(timer);
  }
}

export async function getExhibit(id: string): Promise<Exhibit> {
  const record = await request<Exhibit>(`/api/exhibits/${encodeURIComponent(id)}`);
  if (!record || record.exhibit_id !== id) throw new Error('Unexpected exhibit record');
  return record;
}

export async function askExhibit(id: string, question: string, turnstileToken?: string): Promise<Answer> {
  const result = await request<Answer>('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ exhibit_id: id, question, turnstile_token: turnstileToken }),
  });
  if (!result || typeof result.answer !== 'string' || !Array.isArray(result.sources)) {
    throw new Error('Unexpected answer');
  }
  return result;
}
