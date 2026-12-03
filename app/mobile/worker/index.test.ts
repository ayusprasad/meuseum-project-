import assert from 'node:assert/strict';
import { test } from 'node:test';
import worker from './index';

const fakeBearer = 'x'.repeat(48);
const origin = 'https://meuseum-project.workers.dev';

function env(overrides: Record<string, unknown> = {}) {
  return {
    ASSETS: {
      fetch: async (request: Request) => request.url.endsWith('/data/exhibits/CMA-101358.json')
        ? Response.json({ exhibit_id: 'CMA-101358', title: 'Portrait' })
        : new Response('missing', { status: 404 }),
    },
    CHAT_LIMITER: { limit: async () => ({ success: true }) },
    MUSEUM_RAG_URL: 'https://demo.trycloudflare.com',
    MUSEUM_RAG_TOKEN: fakeBearer,
    ...overrides,
  } as never;
}

async function withFetch(handler: typeof fetch, action: () => Promise<void>) {
  const original = globalThis.fetch;
  globalThis.fetch = handler;
  try {
    await action();
  } finally {
    globalThis.fetch = original;
  }
}

test('serves a known exhibit from generated static catalogue data', async () => {
  const response = await worker.fetch(new Request(`${origin}/api/exhibits/CMA-101358`), env());
  assert.equal(response.status, 200);
  assert.equal((await response.json() as { title: string }).title, 'Portrait');
});

test('rejects unknown or malformed exhibit IDs', async () => {
  const invalid = await worker.fetch(new Request(`${origin}/api/exhibits/../../secret`), env());
  assert.equal(invalid.status, 404);
  const missing = await worker.fetch(new Request(`${origin}/api/exhibits/WAM-123`), env());
  assert.equal(missing.status, 404);
});

test('enforces same-origin requests, rate limits and server-side Turnstile validation', async () => {
  const noOrigin = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: 'https://attacker.example' }, body: '{}' });
  assert.equal((await worker.fetch(noOrigin, env())).status, 403);

  const limited = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin }, body: '{}' });
  assert.equal((await worker.fetch(limited, env({ CHAT_LIMITER: { limit: async () => ({ success: false }) } } as Record<string, unknown>))).status, 429);

  const invalidChallenge = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin }, body: JSON.stringify({ exhibit_id: 'CMA-101358', question: 'question', turnstile_token: 'bad' }) });
  await withFetch(async () => Response.json({ success: false }), async () => {
    assert.equal((await worker.fetch(invalidChallenge, env({ TURNSTILE_SITE_KEY: 'site', TURNSTILE_SECRET_KEY: 'secret' }))).status, 403);
  });
});

test('forwards only the scoped question with the server token and returns cited local RAG output', async () => {
  let receivedAuthorization = '';
  let receivedBody: Record<string, unknown> = {};
  await withFetch(async (input, init) => {
    const url = String(input);
    if (url.endsWith('/siteverify')) return Response.json({ success: true, action: 'museum_chat', hostname: 'meuseum-project.workers.dev' });
    receivedAuthorization = new Headers(init?.headers).get('Authorization') || '';
    receivedBody = JSON.parse(String(init?.body));
    return Response.json({ status: 'accepted', answer: 'It is a painted portrait.', sources: [{ chunk_id: 'CMA-101358:p2:test', page: 2, section: 'Description', text: 'The portrait is painted.' }] });
  }, async () => {
    const request = new Request(`${origin}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Origin: origin, Authorization: 'Bearer attacker-value' },
      body: JSON.stringify({ exhibit_id: 'cma-101358', question: 'What is it?', turnstile_token: 'valid-single-use-token', secret: 'must-not-forward' }),
    });
    const response = await worker.fetch(request, env({ TURNSTILE_SITE_KEY: 'site', TURNSTILE_SECRET_KEY: 'secret' }));
    assert.equal(response.status, 200);
    const result = await response.json() as { outcome: string; sources: Array<{ page: number }> };
    assert.equal(result.outcome, 'answered');
    assert.equal(result.sources[0].page, 2);
  });
  assert.equal(receivedAuthorization, `Bearer ${fakeBearer}`);
  assert.deepEqual(receivedBody, { exhibit_id: 'CMA-101358', question: 'What is it?' });
});

test('fails closed when the local RAG backend is unavailable and withholds unverified answers', async (t) => {
  await t.test('backend error', async () => withFetch(async () => new Response('private details', { status: 503 }), async () => {
    const request = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin }, body: JSON.stringify({ exhibit_id: 'CMA-101358', question: 'What is it?' }) });
    const response = await worker.fetch(request, env());
    assert.equal(response.status, 503);
    assert.doesNotMatch(await response.text(), /private details|Bearer/);
  }));
  await t.test('unverified model output', async () => withFetch(async () => Response.json({ status: 'grounding_check_rejected', answer: 'unsupported', sources: [] }), async () => {
    const request = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin }, body: JSON.stringify({ exhibit_id: 'CMA-101358', question: 'What is it?' }) });
    const response = await worker.fetch(request, env());
    const result = await response.json() as { outcome: string; sources: unknown[]; answer: string };
    assert.equal(result.outcome, 'unknown');
    assert.deepEqual(result.sources, []);
    assert.doesNotMatch(result.answer, /unsupported/);
  }));
});
