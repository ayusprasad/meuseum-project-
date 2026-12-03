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
    headers.set('Content-Security-Policy', "default-src 'self'; script-src 'self' 'unsafe-inline' https://challenges.cloudflare.com; style-src 'self' 'unsafe-inline'; img-src 'self' data: https://openaccess-cdn.clevelandart.org https://*.thewalters.org; connect-src 'self' https://challenges.cloudflare.com; frame-src https://challenges.cloudflare.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'");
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

async function proxyRag(path: '/health' | '/chat', request: Request, env: Env, body?: unknown): Promise<Response> {
  const backend = validCredentials(env);
  if (!backend) return json({ error: 'service_unavailable' }, 503);
  try {
    const headers = new Headers({ Authorization: `Bearer ${env.MUSEUM_RAG_TOKEN}` });
    const init: RequestInit = { method: path === '/chat' ? 'POST' : 'GET', headers, signal: AbortSignal.timeout(115000) };
    if (body !== undefined) {
      headers.set('Content-Type', 'application/json');
      init.body = JSON.stringify(body);
    }
    const response = await fetch(new URL(path, backend), init);
    if (!response.ok) {
      if (response.status === 404 && path === '/chat') return json({ error: 'unknown_exhibit' }, 404);
      if (response.status === 422 && path === '/chat') return json({ error: 'invalid_question' }, 422);
      if (response.status === 503) return json({ error: 'rag_unavailable' }, 503, { 'Retry-After': '5' });
      return json({ error: 'rag_unavailable' }, 502);
    }
    const result = await response.json() as Record<string, unknown>;
    if (path === '/health') {
      return json({ status: result.status === 'ready' ? 'ready' : 'unavailable' }, result.status === 'ready' ? 200 : 503);
    }
    const answer = typeof result.answer === 'string' ? result.answer.trim() : '';
    const rawSources = Array.isArray(result.sources) ? result.sources : [];
    if (result.status !== 'accepted' || !answer || rawSources.length === 0) {
      return json({
        outcome: 'unknown',
        answer: "I couldn't find enough support for that question in this exhibit's profile.",
        sources: [],
      });
    }
    const sources = rawSources.slice(0, 5).flatMap((source: unknown) => {
      if (!source || typeof source !== 'object') return [];
      const item = source as Record<string, unknown>;
      const page = Number(item.page);
      if (!Number.isInteger(page) || page < 1 || page > 10000) return [];
      return [{
        chunk_id: typeof item.chunk_id === 'string' ? item.chunk_id.slice(0, 150) : `page-${page}`,
        page,
        section: typeof item.section === 'string' ? item.section.slice(0, 160) : '',
        text: typeof item.text === 'string' ? item.text.slice(0, 1200) : '',
      }];
    });
    if (sources.length === 0) return json({ outcome: 'unknown', answer: "I couldn't verify a page citation for that answer.", sources: [] });
    return json({ outcome: 'answered', answer: answer.slice(0, 4000), sources });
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
      return proxyRag('/health', request, env);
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
      if (!body || typeof body.exhibit_id !== 'string' || typeof body.question !== 'string') return json({ error: 'invalid_request' }, 400);
      const exhibitId = body.exhibit_id.trim().toUpperCase();
      const question = body.question.trim();
      if (!exhibitIdPattern.test(exhibitId) || question.length < 1 || question.length > questionLimit) return json({ error: 'invalid_request' }, 422);
      if (!await verifyTurnstile(body.turnstile_token, request, env)) return json({ error: 'verification_required' }, 403);
      return proxyRag('/chat', request, env, { exhibit_id: exhibitId, question });
    }
    if (url.pathname.startsWith('/api/')) return json({ error: 'not_found' }, 404);
    return withSecurityHeaders(await env.ASSETS.fetch(request));
  },
};
