import { test, before, after } from 'node:test';
import assert from 'node:assert/strict';
import { createServer } from 'vite';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';

let server;
let MarkdownResponse;
before(async () => {
  server = await createServer({ server: { middlewareMode: true, hmr: false }, appType: 'custom' });
  ({ MarkdownResponse } = await server.ssrLoadModule('/src/components/MarkdownResponse.tsx'));
});
after(async () => { await server?.close(); });
const render = text => renderToStaticMarkup(createElement(MarkdownResponse, { text }));

test('renders Markdown headings, emphasis, lists, code fences and GFM tables', () => {
  const html = render('# Heading\n\n**Bold** and *italic* with `code`.\n\n- One\n- Two\n\n```js\nconst x = 1;\n```\n\n| Name | Value |\n| --- | --- |\n| A | B |');
  assert.match(html, /<h1>Heading<\/h1>/);
  assert.match(html, /<strong>Bold<\/strong>/);
  assert.match(html, /<em>italic<\/em>/);
  assert.match(html, /<ul>/);
  assert.match(html, /<pre><code class="language-js">/);
  assert.match(html, /<div class="ec-markdown-table"><table>/);
  assert.match(html, /<td>B<\/td>/);
});
test('never loads images or renders raw HTML or executable links', () => {
  const html = render('![private image](https://example.test/track)\n\n<script>alert(1)</script>\n\n<img src="https://example.test/raw" onerror="alert(1)">\n\n[evil](javascript:alert%281%29) [relative](/private) [safe](https://example.test/read)\n\n- [x] Done');
  assert.doesNotMatch(html, /<img|<script|onerror=|href="javascript:|href="\/private|example.test\/track|example.test\/raw/);
  assert.match(html, /Image: private image; not loaded/);
  assert.match(html, /href="https:\/\/example.test\/read"/);
  assert.match(html, /rel="noopener noreferrer"/);
  assert.match(html, /referrerPolicy="no-referrer"/i);
  assert.match(html, /<input type="checkbox" disabled="" readonly=""/i);
});

test('manual deliberation excludes deleted embedding models, failed calls, duplicate replies and disabled models', async () => {
  const { eligibleTurnParticipants } = await server.ssrLoadModule('/src/roomParticipants.ts');
  const run = (provider_id, status, output) => ({provider_id, status, output});
  const providers = [
    {provider_id: 'llama', enabled: true},
    {provider_id: 'deepseek', enabled: true},
    {provider_id: 'faulty', enabled: true},
    {provider_id: 'disabled', enabled: false},
  ];
  const prior = [
    run('all-minilm', 'error', null),
    run('llama', 'success', 'answer'),
    run('deepseek', 'ok', 'answer'),
    run('llama', 'success', 'duplicate'),
    run('faulty', 'error', null),
    run('disabled', 'success', 'past answer'),
    run('removed', 'success', 'past answer'),
  ];
  assert.deepEqual(eligibleTurnParticipants(prior, providers).map(x => x.provider_id), ['llama', 'deepseek']);
  assert.equal(prior.length, 7, 'historical data remains intact');
});

test('appearance preferences default to system theme, validate saved values, and round-trip panel sizes', async () => {
  const { parseViewPreferences } = await server.ssrLoadModule('/src/viewPreferences.ts');
  const defaults = parseViewPreferences(null, true);
  assert.deepEqual(defaults, { theme: 'dark', chatsExpanded: false, activityExpanded: false, settingsExpanded: false });
  assert.deepEqual(parseViewPreferences('bad json', true), defaults);
  assert.deepEqual(parseViewPreferences('{"theme":"invalid","chatsExpanded":"true","activityExpanded":1}', true), defaults);
  const preference = { theme: 'light', chatsExpanded: true, activityExpanded: true, settingsExpanded: true };
  assert.deepEqual(parseViewPreferences(JSON.stringify(preference), true), preference);
});
