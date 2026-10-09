import { test, afterEach } from 'node:test';
import assert from 'node:assert/strict';
import handler from '../api/waitlist.js';

const originalFetch = globalThis.fetch;
const originalEnv = { ...process.env };
afterEach(() => {
  globalThis.fetch = originalFetch;
  for (const key of ['RESEND_API_KEY', 'RESEND_WAITLIST_SEGMENT_ID']) {
    if (originalEnv[key] === undefined) delete process.env[key];
    else process.env[key] = originalEnv[key];
  }
});
function setup(replies = []) {
  process.env.RESEND_API_KEY = 'test-key';
  process.env.RESEND_WAITLIST_SEGMENT_ID = 'waitlist-segment';
  const calls = [];
  globalThis.fetch = async (url, options) => {
    calls.push({ url, ...options });
    const reply = replies.shift();
    if (reply instanceof Error) throw reply;
    assert.ok(reply, 'Unexpected provider call');
    return new Response(JSON.stringify(reply.body || {}), { status: reply.status });
  };
  return calls;
}
async function submit(overrides = {}) {
  const req = {
    method: 'POST',
    headers: { 'content-type': 'application/json', host: 'ridesaathi.example', origin: 'https://ridesaathi.example' },
    body: { email: ' Test@Example.com ', consent: true, website: '' },
    ...overrides,
  };
  const res = {
    headers: {},
    setHeader(key, value) { this.headers[key] = value; },
    status(code) { this.statusCode = code; return this; },
    json(body) { this.body = body; return this; },
  };
  await handler(req, res);
  return res;
}
test('new signup saves normalized email in the waitlist segment before succeeding', async () => {
  const calls = setup([{ status: 404 }, { status: 200 }]);
  const res = await submit();
  assert.equal(res.statusCode, 200);
  assert.deepEqual(JSON.parse(calls[1].body), {
    email: 'test@example.com', unsubscribed: false, segments: [{ id: 'waitlist-segment' }],
  });
  assert.equal(res.headers['Cache-Control'], 'no-store');
});
test('repeat signup adds membership without changing unsubscribe preferences', async () => {
  const calls = setup([{ status: 200, body: { unsubscribed: true } }, { status: 200 }]);
  assert.equal((await submit()).statusCode, 200);
  assert.equal(calls.length, 2);
  assert.match(calls[1].url, /contacts\/test%40example.com\/segments\/waitlist-segment$/);
  assert.equal(calls[1].body, undefined);
});
test('concurrent contact creation is verified and segment membership completed', async () => {
  setup([{ status: 404 }, { status: 409 }, { status: 200 }, { status: 200 }]);
  assert.equal((await submit()).statusCode, 200);
});
test('provider errors and network failures never report a saved signup or leak details', async () => {
  for (const replies of [
    [{ status: 401 }], [{ status: 429 }], [{ status: 404 }, { status: 500 }],
    [{ status: 200 }, { status: 500 }], [new Error('secret provider detail')],
  ]) {
    setup(replies);
    const result = await submit();
    assert.equal(result.statusCode, 503);
    assert.equal(result.body.success, undefined);
    assert.doesNotMatch(JSON.stringify(result.body), /secret|test@example/);
  }
});
test('invalid input, missing consent, bots and oversized bodies do not call Resend', async () => {
  const calls = setup();
  for (const body of [null, [], '{bad', { email: 'bad', consent: true },
    { email: 'a@example.com' }, { email: 'a@example.com', consent: true, website: 'spam' },
    { email: 'a@example.com', consent: true, extra: 'x'.repeat(2100) }]) {
    assert.equal((await submit({ body })).statusCode, 400);
  }
  assert.equal(calls.length, 0);
});
test('method, content type and cross-origin requests are rejected', async () => {
  const calls = setup();
  assert.equal((await submit({ method: 'GET' })).statusCode, 405);
  assert.equal((await submit({ headers: { 'content-type': 'text/plain' } })).statusCode, 415);
  assert.equal((await submit({ headers: { host: 'ridesaathi.example', origin: 'https://evil.example' } })).statusCode, 403);
  assert.equal(calls.length, 0);
});
test('missing deployment configuration fails closed', async () => {
  const calls = setup();
  delete process.env.RESEND_API_KEY;
  assert.equal((await submit()).statusCode, 503);
  process.env.RESEND_API_KEY = 'test-key';
  delete process.env.RESEND_WAITLIST_SEGMENT_ID;
  assert.equal((await submit()).statusCode, 503);
  assert.equal(calls.length, 0);
});
