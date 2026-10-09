import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const source = readFileSync(new URL('../script.js', import.meta.url), 'utf8');
function page(fetch) {
  let onSubmit;
  const button = { disabled: false, textContent: 'Join the waitlist' };
  const status = { dataset: {}, textContent: '' };
  const email = { value: 'person@example.com' };
  const form = {
    elements: { website: { value: '' } },
    querySelector: () => button,
    reportValidity: () => true,
    addEventListener: (_, callback) => { onSubmit = callback; },
    setAttribute() {}, removeAttribute() {},
    reset() { email.value = ''; },
  };
  const elements = { '#year': {}, '#waitlist-form': form, '#waitlist-status': status, '#waitlist-email': email };
  vm.runInNewContext(source, { document: { querySelector: (selector) => elements[selector] }, fetch, AbortSignal, TypeError, SyntaxError });
  return { submit: () => onSubmit({ preventDefault() {} }), button, status, email };
}
test('form reports saved signup only after successful API response and clears email', async () => {
  const ui = page(async (url, options) => {
    assert.equal(url, '/api/waitlist');
    assert.equal(options.method, 'POST');
    assert.equal(JSON.parse(options.body).email, 'person@example.com');
    return { ok: true, json: async () => ({ success: true }) };
  });
  await ui.submit();
  assert.equal(ui.status.dataset.state, 'success');
  assert.equal(ui.email.value, '');
  assert.equal(ui.button.disabled, false);
});
test('failed save keeps email and re-enables retry', async () => {
  const ui = page(async () => ({ ok: false, json: async () => ({ error: 'Please try again.' }) }));
  await ui.submit();
  assert.equal(ui.status.dataset.state, 'error');
  assert.equal(ui.email.value, 'person@example.com');
  assert.equal(ui.button.disabled, false);
  assert.equal(ui.status.textContent, 'Please try again.');
});
test('double submission while pending sends only one request', async () => {
  let resolve;
  let calls = 0;
  const ui = page(() => { calls++; return new Promise((r) => { resolve = r; }); });
  const pending = ui.submit();
  await ui.submit();
  assert.equal(calls, 1);
  resolve({ ok: true, json: async () => ({ success: true }) });
  await pending;
});
test('network failure leaves form usable', async () => {
  const ui = page(async () => { throw new TypeError('Failed to fetch'); });
  await ui.submit();
  assert.equal(ui.button.disabled, false);
  assert.equal(ui.status.dataset.state, 'error');
  assert.match(ui.status.textContent, /try again/);
});
