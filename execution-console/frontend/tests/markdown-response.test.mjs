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

test('appearance preferences preserve custom panel widths and migrate old expansion settings', async () => {
  const { parseViewPreferences } = await server.ssrLoadModule('/src/viewPreferences.ts');
  const defaults = parseViewPreferences(null, true);
  assert.deepEqual(defaults, { theme: 'dark', chatsWidth: 244, activityWidth: 286, settingsWidth: 420 });
  assert.deepEqual(parseViewPreferences('bad json', true), defaults);
  assert.deepEqual(parseViewPreferences('{"theme":"invalid","chatsExpanded":"true","activityExpanded":1}', true), defaults);
  const preference = { theme: 'light', chatsWidth: 321, activityWidth: 512, settingsWidth: 684 };
  assert.deepEqual(parseViewPreferences(JSON.stringify(preference), true), preference);
  assert.deepEqual(parseViewPreferences('{"theme":"dark","chatsExpanded":true,"activityExpanded":true,"settingsExpanded":true}'), { theme: 'dark', chatsWidth:400, activityWidth:480, settingsWidth:760 });
  assert.equal(parseViewPreferences('{"chatsWidth":9999}').chatsWidth,760);
});
test('drag math respects panel edge, cursor deltas, viewport limits and keyboard-sized widths', async () => {
  const { widthAfterPointerMove, availablePanelWidth, clampPanelWidth, fittedPanelWidths } = await server.ssrLoadModule('/src/viewPreferences.ts');
  assert.equal(widthAfterPointerMove('chats',244,120,600),364);
  assert.equal(widthAfterPointerMove('activity',286,-100,700),386);
  assert.equal(widthAfterPointerMove('settings',420,80,900),340);
  assert.equal(widthAfterPointerMove('chats',244,-999,600),220);
  assert.equal(widthAfterPointerMove('activity',286,-999,450),450);
  assert.equal(availablePanelWidth('chats',1280,400),504);
  assert.equal(availablePanelWidth('activity',1280,300),604);
  assert.equal(availablePanelWidth('activity',800),776);
  assert.equal(clampPanelWidth('settings',NaN),420);
  const preferred={theme:'light',chatsWidth:700,activityWidth:800,settingsWidth:420};
  const fitted=fittedPanelWidths(preferred,1120,true,true);
  assert.ok(fitted.chatsWidth + fitted.activityWidth + 376 <= 1120);
  assert.equal(preferred.chatsWidth,700);
  assert.equal(fittedPanelWidths(preferred,2200,true,true).activityWidth,800);
});
test('resizing handle exposes accessible separator and cursor instructions', async () => {
  const { PanelResizeHandle } = await server.ssrLoadModule('/src/components/PanelResizeHandle.tsx');
  const html=renderToStaticMarkup(createElement(PanelResizeHandle,{panel:'chats', panelId:'chat-history-panel',width:244,onResize:()=>{}}));
  assert.match(html,/role="separator"/);
  assert.match(html,/aria-controls="chat-history-panel"/);
  assert.match(html,/aria-valuenow="244"/);
  assert.match(html,/Drag to resize Chats/);
});

test('chat selection uses root conversation IDs and removes only absent selected conversations', async () => {
  const { conversationRoots, conversationKey, retainExistingSelections } = await server.ssrLoadModule('/src/chatOperations.ts');
  const rows = [
    {id:'followup', conversation_id:'root', parent_run_id:'root'},
    {id:'other', conversation_id:'other'},
    {id:'root', conversation_id:'root'},
    {id:'legacy', conversation_id:null},
  ];
  assert.deepEqual(conversationRoots(rows).map(r=>r.id), ['root','other','legacy']);
  assert.deepEqual(conversationRoots(rows).map(conversationKey), ['root','other','legacy']);
  assert.deepEqual(retainExistingSelections(['root','removed','legacy'], rows), ['root','legacy']);
});

test('live placeholders reflect latest request events and never duplicate completed replies', async () => {
  const { liveMessageEvents, completedTimeline } = await server.ssrLoadModule('/src/chatOperations.ts');
  const e = (id, provider_id, phase, round_index, stage, run_id='r') => ({id,provider_id,phase,round_index,stage,run_id});
  const events = [
    e(1,'a','answer',0,'queued'), e(2,'a','answer',0,'running'), e(3,'a','answer',0,'succeeded'),
    e(4,'b','answer',0,'queued'), e(5,'b','answer',0,'running'),
    e(6,'a','peer_review',1,'queued'), e(7,'a','peer_review',1,'running'),
    e(8,'a','peer_review',2,'queued'), e(9,'a','peer_review',2,'running'),
    e(10,'c','peer_review',1,'queued','other'), e(11,null,'peer_review',0,'discussion_started'),
  ];
  const answers = [{provider_id:'a',created_at:'2026-12-26T21:00:00Z'}];
  const messages = [{provider_id:'a',phase:'peer_review',round_index:1,created_at:'2026-12-26T21:00:01Z'}];
  assert.deepEqual(liveMessageEvents(events,'r',answers,messages).map(x=>x.id), [5,9]);
  assert.deepEqual(completedTimeline([...answers,{provider_id:'b',created_at:'2026-12-26T21:00:03Z'}],messages).map(x=>x.data.provider_id), ['a','a','b']);
});
