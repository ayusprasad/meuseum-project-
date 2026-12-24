import { incomplete, unavailable } from './notices';

export type Folder = {
  folder_id: string;
  folder_name: string;
  display_name: string;
  description?: string;
  description_verified?: boolean;
  details?: Record<string, string>;
  image_url?: string | null;
};

export type Source = {
  doc_id: string;
  doc_name: string;
  page: number;
  text?: string;
};

export type Answer = {
  outcome: 'answered' | 'unknown' | 'incomplete';
  verified?: boolean;
  answer: string;
  sources: Source[];
};

const token = /^[A-Za-z0-9_-]{43}$/;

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
  if (token.test(value)) return value;
  // Only extract the token. All requests go to the configured museum server.
  const match = /^(?:(?:https?:\/\/[^/?#@]+)?\/f\/|museumguide:\/\/f\/)([A-Za-z0-9_-]{43})$/i.exec(value);
  return match?.[1] ?? null;
}

export function picture(folder: Folder | null): string | null {
  if (!folder || !origin || !folder.image_url) return null;
  const ref = /^\/api\/folders\/([A-Za-z0-9_-]+)\/documents\/[A-Za-z0-9]{1,64}\/image$/.exec(folder.image_url);
  if (ref?.[1] !== folder.folder_id) return null;
  return origin + folder.image_url;
}

export class ApiError extends Error {
  constructor(public readonly status: number) {
    super(`Request failed (${status})`);
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  if (!origin) throw new Error('Missing API URL');
  const controller = new AbortController();
  // Allow the backend's 240-second inference deadline and a bridge response.
  const timer = setTimeout(() => controller.abort(), path === '/api/chat' ? 260000 : 120000);
  try {
    const response = await fetch(`${origin}${path}`, { ...init, signal: controller.signal });
    if (!response.ok) throw new ApiError(response.status);
    return await response.json() as T;
  } finally {
    clearTimeout(timer);
  }
}

export async function getFolder(code: string): Promise<Folder> {
  if (!token.test(code)) throw new ApiError(422);
  const folder = await request<Folder>(`/api/qr/resolve?code=${code}`);
  if (!folder || !folder.display_name || typeof folder.folder_id !== 'string'
    || !/^[A-Za-z0-9_-]+$/.test(folder.folder_id)) throw new Error('Unexpected folder record');
  return { ...folder, description: liveDescription(folder) };
}

export function liveDescription(folder: Folder): string | undefined {
  return folder.description_verified === true && typeof folder.description === 'string'
    ? folder.description.trim() : undefined;
}

// Cached descriptions, images and facts may have been revoked since the last visit.
// Apply this whitelist when reading as well, including records saved by old clients.
export function offlineFolder({ folder_id, folder_name, display_name }: Folder): Folder {
  return { folder_id, folder_name, display_name };
}

export async function askFolder(id: string, question: string, turnstileToken?: string, previous?: string): Promise<Answer> {
  const result = await request<unknown>('/api/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ folder_id: id, artifact_id: id, question, previous, turnstile_token: turnstileToken }),
  });
  return parseAnswer(result, id);
}

export function parseAnswer(result: unknown, folder: string): Answer {
  if (!result || typeof result !== 'object') throw new Error('Unexpected answer');
  const { outcome, answer, sources, verified } = result as Partial<Answer>;
  if (outcome === 'incomplete') {
    return { outcome, answer: incomplete, sources: [] };
  }
  if (outcome === 'unknown') {
    return { outcome, answer: unavailable, sources: [] };
  }
  if (outcome !== 'answered' || verified !== true || typeof answer !== 'string' || !answer.trim()
    || !Array.isArray(sources) || !sources.length || !sources.every(source =>
      source && typeof source === 'object' && (!('folder_id' in source) || source.folder_id === folder)
      && typeof source.doc_id === 'string' && source.doc_id.trim()
      && typeof source.doc_name === 'string' && source.doc_name.trim()
      && Number.isSafeInteger(source.page) && source.page > 0
      && (source.text === undefined || typeof source.text === 'string'))) {
    throw new Error('Unexpected answer');
  }
  return { outcome, answer, sources, verified };
}
