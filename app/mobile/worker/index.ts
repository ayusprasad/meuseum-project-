import { incomplete, unavailable } from '../notices';

interface RateLimitBinding {
  limit(options: { key: string }): Promise<{ success: boolean }>;
}

interface AssetBinding {
  fetch(request: Request): Promise<Response>;
}

interface Env {
  ASSETS: AssetBinding;
  CHAT_LIMITER: RateLimitBinding;
  MUSEUM_RAG_URL?: string;
  MUSEUM_RAG_TOKEN?: string;
  TURNSTILE_SITE_KEY?: string;
  TURNSTILE_SECRET_KEY?: string;
}

const exhibitIdPattern = /^(?:CMA|WAM)-\d{1,12}$/;
const folderIdPattern = /^[A-Za-z0-9_-]+$/;
const questionLimit = 400;
const responseHeaders = {
  'Cache-Control': 'no-store',
  'X-Content-Type-Options': 'nosniff',
  'Referrer-Policy': 'strict-origin-when-cross-origin',
};

function json(body: unknown, status = 200, extraHeaders: HeadersInit = {}): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { ...responseHeaders, 'Content-Type': 'application/json; charset=utf-8', ...extraHeaders },
  });
}

function withSecurityHeaders(response: Response): Response {
  const headers = new Headers(response.headers);
  headers.set('X-Content-Type-Options', 'nosniff');
  headers.set('Referrer-Policy', 'strict-origin-when-cross-origin');
  headers.set('X-Frame-Options', 'DENY');
  headers.set('Permissions-Policy', 'camera=(self), microphone=()');
  if ((headers.get('Content-Type') || '').startsWith('text/html')) {
    // Expo's web camera creates a blob worker that imports the same-origin jsQR module.
    headers.set('Content-Security-Policy', "default-src 'self'; worker-src 'self' blob:; script-src 'self' 'unsafe-inline' https://challenges.cloudflare.com; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://openaccess-cdn.clevelandart.org https://*.thewalters.org; connect-src 'self' https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'");
  }
  return new Response(response.body, { status: response.status, statusText: response.statusText, headers });
}

function validBackendUrl(value: string | undefined): URL | null {
  if (!value) return null;
  try {
    const url = new URL(value);
    if (url.protocol !== 'https:' || !url.hostname.endsWith('.trycloudflare.com')
      || url.username || url.password || url.port || (url.pathname !== '/' && url.pathname !== '')) return null;
    url.pathname = '';
    url.search = '';
    url.hash = '';
    return url;
  } catch {
    return null;
  }
}

function validCredentials(env: Env): URL | null {
  if (!env.MUSEUM_RAG_TOKEN || env.MUSEUM_RAG_TOKEN.length < 40) return null;
  return validBackendUrl(env.MUSEUM_RAG_URL);
}

function sameOrigin(request: Request): boolean {
  const origin = request.headers.get('Origin');
  if (!origin) return true;
  try {
    return new URL(origin).origin === new URL(request.url).origin;
  } catch {
    return false;
  }
}

async function getClientKey(request: Request): Promise<string> {
  const ip = request.headers.get('CF-Connecting-IP') || 'unknown';
  const digest = await crypto.subtle.digest('SHA-256', new TextEncoder().encode(ip));
  return [...new Uint8Array(digest)].map((part) => part.toString(16).padStart(2, '0')).join('');
}

async function applyRateLimit(request: Request, env: Env): Promise<Response | null> {
  if (!env.CHAT_LIMITER) return json({ error: 'service_unavailable' }, 503);
  try {
    const { success } = await env.CHAT_LIMITER.limit({ key: await getClientKey(request) });
    if (!success) return json({ error: 'rate_limited', message: 'Please wait before asking another question.' }, 429, { 'Retry-After': '60' });
    return null;
  } catch {
    return json({ error: 'service_unavailable' }, 503);
  }
}

async function verifyTurnstile(token: unknown, request: Request, env: Env): Promise<boolean> {
  const siteKey = env.TURNSTILE_SITE_KEY?.trim();
  const secret = env.TURNSTILE_SECRET_KEY?.trim();
  if (!siteKey && !secret) return true;
  if (!siteKey || !secret || typeof token !== 'string' || token.length < 1 || token.length > 2048) return false;
  try {
    const response = await fetch('https://challenges.cloudflare.com/turnstile/v0/siteverify', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ secret, response: token, remoteip: request.headers.get('CF-Connecting-IP') || undefined }),
      signal: AbortSignal.timeout(8000),
    });
    if (!response.ok) return false;
    const result = await response.json() as { success?: boolean; action?: string; hostname?: string };
    return result.success === true && result.action === 'museum_chat'
      && result.hostname === new URL(request.url).hostname;
  } catch {
    return false;
  }
}

type BackendPath = '/health' | '/chat' | `/api/qr/resolve?code=${string}` | `/api/folders/${string}/documents/${string}/image`;

async function proxyRag(path: BackendPath, env: Env, body?: Record<string, unknown>): Promise<Response> {
  const backend = validCredentials(env);
  if (!backend) return json({ error: 'service_unavailable' }, 503);
  try {
    const headers = new Headers({ Authorization: `Bearer ${env.MUSEUM_RAG_TOKEN}` });
    // Allow the bridge's 250s deadline plus optional Turnstile (8s) within
    // the mobile client's 260s budget. Keep the existing non-chat timeout.
    const timeout = path === '/chat' ? 251_000 : 115_000;
    const init: RequestInit = { method: path === '/chat' ? 'POST' : 'GET', headers, redirect: 'error', signal: AbortSignal.timeout(timeout) };
    if (body !== undefined) {
      headers.set('Content-Type', 'application/json');
      init.body = JSON.stringify(body);
    }
    const response = await fetch(new URL(path, backend), init);
    if (!response.ok) {
      if (response.status === 404) return json({ error: 'unknown_folder' }, 404);
      if (response.status === 422 && path === '/chat') return json({ error: 'invalid_question' }, 422);
      if (response.status === 503) return json({ error: 'rag_unavailable' }, 503, { 'Retry-After': '5' });
      return json({ error: 'rag_unavailable' }, 502);
    }
    if (path.startsWith('/api/folders/')) {
      if (response.headers.get('Content-Type') !== 'image/png') return json({ error: 'image_unavailable' }, 404);
      return new Response(response.body, { headers: { ...responseHeaders, 'Content-Type': 'image/png' } });
    }
    const result = await response.json() as Record<string, unknown>;
    if (path.startsWith('/api/qr/resolve?')) {
      const { folder_id, folder_name, display_name, description, details, image_url } = result;
      if (typeof folder_id !== 'string' || !folderIdPattern.test(folder_id)
        || typeof display_name !== 'string' || typeof folder_name !== 'string') return json({ error: 'unknown_folder' }, 404);
      const caption = result.description_verified === true && typeof description === 'string' && description.trim()
        ? { description, description_verified: true } : {};
      return json({ folder_id, folder_name, display_name, ...caption, details, image_url });
    }
    if (path === '/health') {
      return json({ status: result.status === 'ready' ? 'ready' : 'unavailable' }, result.status === 'ready' ? 200 : 503);
    }
    if (result.status === 'incomplete') return json({ outcome: 'incomplete', answer: incomplete, sources: [] });
    const answer = typeof result.answer === 'string' ? result.answer.trim() : '';
    const rawSources = Array.isArray(result.sources) ? result.sources : [];
    if (result.status !== 'accepted' || result.verified !== true || !answer || rawSources.length === 0
      || ('folder_id' in result && result.folder_id !== body?.folder_id)) {
      return json({
        outcome: 'unknown',
        answer: unavailable,
        sources: [],
      });
    }
    const sources = rawSources.flatMap((source: unknown) => {
      if (!source || typeof source !== 'object') return [];
      const item = source as Record<string, unknown>;
      const page = item.page;
      if (typeof page !== 'number' || !Number.isSafeInteger(page) || page < 1
        || ('folder_id' in item && item.folder_id !== body?.folder_id)
        || typeof item.doc_id !== 'string' || !item.doc_id.trim()
        || typeof item.doc_name !== 'string' || !item.doc_name.trim()
        || ('text' in item && typeof item.text !== 'string')) return [];
      return [{
        doc_id: item.doc_id, doc_name: item.doc_name, page,
        text: typeof item.text === 'string' ? item.text.slice(0, 1200) : '',
      }];
    });
    if (sources.length !== rawSources.length) return json({ outcome: 'unknown', answer: unavailable, sources: [] });
    return json({ outcome: 'answered', verified: true, answer, sources });
  } catch {
    return json({ error: 'rag_unavailable' }, 502);
  }
}

async function readJson(request: Request): Promise<Record<string, unknown> | null> {
  const contentType = request.headers.get('Content-Type')?.split(';', 1)[0].trim().toLowerCase();
  const declaredLength = Number(request.headers.get('Content-Length') || 0);
  if (contentType !== 'application/json' || !Number.isFinite(declaredLength) || declaredLength > 8192) return null;
  try {
    if (!request.body) return null;
    const reader = request.body.getReader();
    const chunks: Uint8Array[] = [];
    let size = 0;
    while (true) {
      const { done, value } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > 8192) {
        await reader.cancel();
        return null;
      }
      chunks.push(value);
    }
    const bytes = new Uint8Array(size);
    let offset = 0;
    for (const chunk of chunks) {
      bytes.set(chunk, offset);
      offset += chunk.byteLength;
    }
    const text = new TextDecoder('utf-8', { fatal: true }).decode(bytes);
    const value = JSON.parse(text);
    return value && typeof value === 'object' && !Array.isArray(value) ? value as Record<string, unknown> : null;
  } catch {
    return null;
  }
}

async function exhibitAsset(id: string, request: Request, env: Env): Promise<Response> {
  const path = `/data/exhibits/${id}.json`;
  const assetRequest = new Request(new URL(path, request.url), { method: 'GET' });
  const response = await env.ASSETS.fetch(assetRequest);
  if (response.status === 404) return json({ error: 'unknown_exhibit' }, 404);
  if (!response.ok) return json({ error: 'catalogue_unavailable' }, 503);
  return new Response(response.body, {
    status: 200,
    headers: { 'Content-Type': 'application/json; charset=utf-8', 'Cache-Control': 'public, max-age=300', 'X-Content-Type-Options': 'nosniff' },
  });
}

export default {
  async fetch(request: Request, env: Env): Promise<Response> {
    const url = new URL(request.url);
    if (url.pathname === '/api/config') {
      if (request.method !== 'GET') return json({ error: 'method_not_allowed' }, 405, { Allow: 'GET' });
      return json({ turnstileSiteKey: env.TURNSTILE_SITE_KEY?.trim() || null });
    }
    if (url.pathname === '/api/health') {
      if (request.method !== 'GET') return json({ error: 'method_not_allowed' }, 405, { Allow: 'GET' });
      return proxyRag('/health', env);
    }
    if (url.pathname === '/api/qr/resolve') {
      if (request.method !== 'GET') return json({ error: 'method_not_allowed' }, 405, { Allow: 'GET' });
      const code = url.searchParams.get('code');
      if (!code || !/^[A-Za-z0-9_-]{43}$/.test(code)) return json({ error: 'unknown_folder' }, 404);
      return proxyRag(`/api/qr/resolve?code=${code}`, env);
    }
    const image = /^\/api\/folders\/([A-Za-z0-9_-]+)\/documents\/([A-Za-z0-9]{1,64})\/image$/.exec(url.pathname);
    if (image) {
      if (request.method !== 'GET') return json({ error: 'method_not_allowed' }, 405, { Allow: 'GET' });
      return proxyRag(`/api/folders/${image[1]}/documents/${image[2]}/image`, env);
    }
    const exhibitMatch = /^\/api\/exhibits\/([^/]+)$/.exec(url.pathname);
    if (exhibitMatch) {
      if (request.method !== 'GET') return json({ error: 'method_not_allowed' }, 405, { Allow: 'GET' });
      const id = exhibitMatch[1].toUpperCase();
      if (!exhibitIdPattern.test(id)) return json({ error: 'unknown_exhibit' }, 404);
      return exhibitAsset(id, request, env);
    }
    if (url.pathname === '/api/chat') {
      if (request.method !== 'POST') return json({ error: 'method_not_allowed' }, 405, { Allow: 'POST' });
      if (!sameOrigin(request)) return json({ error: 'forbidden' }, 403);
      const limited = await applyRateLimit(request, env);
      if (limited) return limited;
      const body = await readJson(request);
      if (!body || typeof body.folder_id !== 'string' || typeof body.question !== 'string') return json({ error: 'invalid_request' }, 400);
      const folderId = body.folder_id.trim();
      const question = body.question.trim();
      if (!folderIdPattern.test(folderId) || question.length < 1 || question.length > questionLimit) return json({ error: 'invalid_request' }, 422);
      if (!await verifyTurnstile(body.turnstile_token, request, env)) return json({ error: 'verification_required' }, 403);
      if (body.artifact_id !== undefined && body.artifact_id !== folderId) return json({ error: 'unknown_artifact' }, 404);
      const previous = typeof body.previous === 'string' ? body.previous.slice(0, questionLimit) : undefined;
      return proxyRag('/chat', env, { folder_id: folderId, artifact_id: body.artifact_id, question, previous });
    }
    if (url.pathname.startsWith('/api/')) return json({ error: 'not_found' }, 404);
    return withSecurityHeaders(await env.ASSETS.fetch(request));
  },
};
