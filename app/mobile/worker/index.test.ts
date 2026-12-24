import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { URL as NodeURL } from 'node:url';
import { test } from 'node:test';
import worker from './index';
import { liveDescription, offlineFolder, parseAnswer, parseCode, picture } from '../api';

const fakeBearer = 'x'.repeat(48);
const origin = 'https://meuseum-project.workers.dev';

test('both Wrangler entry points build assets and isolate preview chat limits', () => {
  const [root, mobile] = ['../../../wrangler.jsonc', '../wrangler.jsonc'].map(path =>
    JSON.parse(readFileSync(new NodeURL(path, import.meta.url), 'utf8')));
  assert.deepEqual(root.previews, mobile.previews);
  for (const config of [root, mobile]) {
    const [preview] = config.previews.ratelimits;
    assert.equal(preview.name, 'CHAT_LIMITER');
    assert.deepEqual(preview.simple, { limit: 15, period: 60 });
    assert.match(preview.namespace_id, /^\d+$/);
    assert.notEqual(preview.namespace_id, config.ratelimits[0].namespace_id);
    assert.match(config.build.command, /scripts\/build-worker-assets\.mjs$/);
  }
});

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

test('allows the local camera decoder worker on the visitor page', async () => {
  const ASSETS = { fetch: async () => new Response('<html>', { headers: { 'Content-Type': 'text/html' } }) };
  const page = await worker.fetch(new Request(origin + '/'), env({ ASSETS }));
  assert.match(page.headers.get('Content-Security-Policy') ?? '', /worker-src 'self' blob:;/);
  assert.match(page.headers.get('Permissions-Policy') ?? '', /camera=\(self\)/);
});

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

test('folder QR resolves on the trusted bridge, preserves token case and handles missing images', async () => {
  const code = 'a-B_' + 'c'.repeat(39);
  const record = { folder_id: 'folder_a', folder_name: 'folder_a', display_name: 'Folder A', image_url: null };
  assert.equal(parseCode('https://old.example.invalid/f/' + code), code);
  assert.equal(parseCode('museumguide://f/' + code), code);
  assert.equal(parseCode(code), code);
  assert.equal(parseCode('https://old.example.invalid/e/folder_a'), null);
  assert.equal(parseCode('shared_doc.pdf'), null);
  assert.equal(picture(record), null);
  await withFetch(async (input, init) => {
    assert.equal(String(input), 'https://demo.trycloudflare.com/api/qr/resolve?code=' + code);
    assert.equal(new Headers(init?.headers).get('Authorization'), 'Bearer ' + fakeBearer);
    return Response.json({ ...record, private_note: 'internal' });
  }, async () => {
    const response = await worker.fetch(new Request(origin + '/api/qr/resolve?code=' + code), env());
    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), record);
    const invalid = await worker.fetch(new Request(origin + '/api/qr/resolve?code=folder_a'), env());
    assert.equal(invalid.status, 404);
  });
});

test('only a live verified description reaches the visitor, even with old cache records', async () => {
  const folder = { folder_id: 'folder_a', folder_name: 'folder_a', display_name: 'Folder A' };
  for (const flag of [true, false, undefined, 'true']) {
    const record = { ...folder, description: 'A blue bowl.', description_verified: flag };
    await withFetch(async () => Response.json(record), async () => {
      const result = await worker.fetch(new Request(origin + '/api/qr/resolve?code=' + 'x'.repeat(43)), env());
      assert.equal(result.headers.get('cache-control'), 'no-store');
      const data = await result.json() as typeof folder;
      assert.deepEqual(data, flag === true ? record : folder);
      assert.equal(liveDescription(data), flag === true ? 'A blue bowl.' : undefined);
      assert.deepEqual(offlineFolder(record as typeof folder), folder);
    });
  }
  assert.equal(liveDescription({ ...folder, description: 'unverified' }), undefined);
});

test('forwards the approved document thumbnail and excludes unsupported image types', async () => {
  const path = '/api/folders/folder_a/documents/a1/image';
  for (const type of ['image/png', 'text/html']) {
    await withFetch(async (input, init) => {
      assert.equal(String(input), 'https://demo.trycloudflare.com' + path);
      assert.equal(new Headers(init?.headers).get('Authorization'), 'Bearer ' + fakeBearer);
      return new Response('thumbnail', { headers: { 'Content-Type': type } });
    }, async () => {
      const response = await worker.fetch(new Request(origin + path), env());
      assert.equal(response.status, type === 'image/png' ? 200 : 404);
      if (response.ok) {
        assert.equal(response.headers.get('Content-Type'), type);
        assert.equal(await response.text(), 'thumbnail');
      }
    });
  }
});

test('enforces same-origin requests, rate limits and server-side Turnstile validation', async () => {
  const noOrigin = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: 'https://attacker.example' }, body: '{}' });
  assert.equal((await worker.fetch(noOrigin, env())).status, 403);

  const limited = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin }, body: '{}' });
  assert.equal((await worker.fetch(limited, env({ CHAT_LIMITER: { limit: async () => ({ success: false }) } } as Record<string, unknown>))).status, 429);

  const invalidChallenge = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin }, body: JSON.stringify({ folder_id: 'folder_a', question: 'question', turnstile_token: 'bad' }) });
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
    return Response.json({ status: 'accepted', verified: true, answer: 'It is a painted portrait.', sources: [{ doc_id: 'a1', doc_name: 'shared_doc.pdf', page: 2, text: 'The portrait is painted.' }] });
  }, async () => {
    const request = new Request(`${origin}/api/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Origin: origin, Authorization: 'Bearer attacker-value' },
      body: JSON.stringify({ folder_id: 'folder_a', question: 'What is it?', turnstile_token: 'valid-single-use-token', secret: 'must-not-forward' }),
    });
    const response = await worker.fetch(request, env({ TURNSTILE_SITE_KEY: 'site', TURNSTILE_SECRET_KEY: 'secret' }));
    assert.equal(response.status, 200);
    const result = await response.json() as { outcome: string; sources: Array<{ doc_id: string; doc_name: string; page: number }> };
    assert.equal(result.outcome, 'answered');
    assert.equal(parseAnswer(result, 'folder_a').answer, 'It is a painted portrait.');
    assert.equal(result.sources[0].page, 2);
    assert.equal(result.sources[0].doc_name, 'shared_doc.pdf');
    assert.equal(result.sources[0].doc_id, 'a1');
  });
  assert.equal(receivedAuthorization, `Bearer ${fakeBearer}`);
  assert.deepEqual(receivedBody, { folder_id: 'folder_a', question: 'What is it?' });
});

test('fails closed when the local RAG backend is unavailable and withholds unverified answers', async (t) => {
  await t.test('backend error', async () => withFetch(async () => new Response('private details', { status: 503 }), async () => {
    const request = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin }, body: JSON.stringify({ folder_id: 'folder_a', question: 'What is it?' }) });
    const response = await worker.fetch(request, env());
    assert.equal(response.status, 503);
    assert.doesNotMatch(await response.text(), /private details|Bearer/);
  }));
  await t.test('unverified model output', async () => withFetch(async () => Response.json({ status: 'grounding_check_rejected', answer: 'unsupported', sources: [] }), async () => {
    const request = new Request(`${origin}/api/chat`, { method: 'POST', headers: { 'Content-Type': 'application/json', Origin: origin }, body: JSON.stringify({ folder_id: 'folder_a', question: 'What is it?' }) });
    const response = await worker.fetch(request, env());
    const result = await response.json() as { outcome: string; sources: unknown[]; answer: string };
    assert.equal(result.outcome, 'unknown');
    assert.deepEqual(result.sources, []);
    assert.match(result.answer, /not available/);
    assert.doesNotMatch(result.answer, /unsupported/);
  }));
});

test('preserves an explicit matching artifact and previous question only in the same folder', async () => {
  const prompt = { folder_id: 'folder_a', artifact_id: 'folder_a', question: 'Colour?', previous: 'What is this?' };
  const chat = (body: object) => worker.fetch(new Request(origin + '/api/chat', {
    method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body),
  }), env());
  let calls = 0;
  await withFetch(async (_url, init) => {
    calls++;
    assert.deepEqual(JSON.parse(String(init?.body)), prompt);
    return Response.json({ status: 'grounding_check_rejected', answer: null, sources: [] });
  }, async () => {
    assert.equal((await chat({ ...prompt, artifact_id: 'folder_b' })).status, 404);
    const response = await chat(prompt);
    assert.equal(response.status, 200);
    assert.deepEqual(await response.json(), {
      outcome: 'unknown', answer: 'This information is not available in the documents of this folder.', sources: [],
    });
    assert.equal(calls, 1);
  });
});

test('budget exhaustion shows only a local incomplete notice and never any unverified text', async () => {
  const draft = { answer: 'unverified', sources: [{ doc_id: 'a1', doc_name: 'draft.pdf', page: 1 }] };
  for (const status of ['incomplete', 'accepted']) {
    await withFetch(async () => Response.json({ ...draft, status, verified: false }), async () => {
      const response = await worker.fetch(new Request(origin + '/api/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder_id: 'folder_a', question: 'What is the material?' }),
      }), env());
      const data = await response.json() as { outcome: string; answer: string; sources: unknown[] };
      assert.equal(data.outcome, status === 'incomplete' ? 'incomplete' : 'unknown');
      assert.deepEqual(data.sources, []);
      assert.doesNotMatch(data.answer, /unverified/);
      if (status === 'incomplete') assert.match(data.answer, /answer may be incomplete/);
      assert.deepEqual(parseAnswer({ ...draft, outcome: data.outcome }, 'folder_a'), data);
    });
  }
  assert.throws(() => parseAnswer({ ...draft, outcome: 'answered' }, 'folder_a'));
});

test('the proxy and visitor never expose drafts with malformed or contradictory evidence', async () => {
  const source = { doc_id: 'a1', doc_name: 'example.pdf', page: 2 };
  const valid = { outcome: 'answered', verified: true, answer: 'Blue', sources: [source] };
  assert.deepEqual(parseAnswer(valid, 'folder_a'), valid);
  assert.throws(() => parseAnswer(null, 'folder_a'));
  assert.throws(() => parseAnswer({ ...valid, outcome: 'unchecked' }, 'folder_a'));
  assert.doesNotMatch(parseAnswer({ ...valid, outcome: 'unknown' }, 'folder_a').answer, /Blue/);
  for (const sources of [[], [null], [{ ...source, page: true }], [{ ...source, page: 0 }],
    [{ ...source, doc_id: ' ' }], [source, { ...source, folder_id: 'folder_b' }]]) {
    assert.throws(() => parseAnswer({ ...valid, sources }, 'folder_a'));
    await withFetch(async () => Response.json({ status: 'accepted', verified: true, answer: 'Blue', sources }), async () => {
      const request = new Request(origin + '/api/chat', {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ folder_id: 'folder_a', question: 'Colour?' }),
      });
      const response = await worker.fetch(request, env());
      assert.equal(response.status, 200);
      assert.deepEqual(await response.json(), {
        outcome: 'unknown', answer: 'This information is not available in the documents of this folder.', sources: [],
      });
    });
  }
});

test('the chat proxy waits for the bridge deadline within the mobile request budget', async t => {
  const deadlines: number[] = [];
  t.mock.method(AbortSignal, 'timeout', (ms: number) => {
    deadlines.push(ms);
    return new AbortController().signal;
  });
  await withFetch(async () => new Response(null, { status: 503 }), async () => {
    const request = new Request(origin + '/api/chat', {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ folder_id: 'folder_a', question: 'Colour?' }),
    });
    assert.equal((await worker.fetch(request, env())).status, 503);
  });
  assert.equal(deadlines.length, 1);
  assert.ok(deadlines[0] > 250_000 && deadlines[0] < 260_000);
});
