import assert from 'node:assert/strict';
import {test} from 'node:test';
import {state} from '../frontend/js/api.js';
import {publish} from '../frontend/js/market.js';

test('a failed submission preserves the successfully saved draft for retry', async () => {
  state.user = {id: 2, campus_id: 1};
  state.meta = {categories: [{id: 1, name: '教材'}], campuses: [{id: 1, name: '本校'}], conditions: ['全新']};
  const button = {disabled: false};
  const errorLabel = {textContent: ''};
  const preview = {innerHTML: '', setAttribute() {}};
  const input = {};
  const toast = {hidden: true};
  const replaced = [];
  let description = '初次保存时的商品描述，书页完整。';
  const form = {
    isConnected: true,
    querySelector() { return {}; },
    querySelectorAll(selector) { return selector === '[data-spec-kind]' ? [] : [button]; },
  };
  globalThis.window = {addEventListener() {}, removeEventListener() {}, confirm: () => false};
  globalThis.document = {
    querySelector(selector) {
      return {'#item-images': input, '#upload-preview': preview, '#toast': toast,
        '#publish-form': form, '#publish-error': errorLabel, '#item-category': {value: '1'}}[selector];
    },
  };
  globalThis.location = {hash: '#/publish'};
  globalThis.FormData = class {
    *[Symbol.iterator]() {
      yield* Object.entries({title: '教材', description, condition: '全新', price: '30', category_id: '1',
        campus_id: '1', meetup_location: '图书馆'});
    }
  };
  const calls = [];
  const saved = new Map();
  let retry = false;
  globalThis.fetch = async (path, {method, body}) => {
    calls.push([method, path]);
    if (method === 'POST' && path === '/api/v1/items') {
      const id = saved.size + 1;
      saved.set(id, JSON.parse(body));
      return Response.json({data: {id}}, {status: 201});
    }
    if (method === 'PATCH') {
      saved.set(1, JSON.parse(body));
      return Response.json({data: {id: 1}});
    }
    if (!retry) return Response.json({error: {message: '暂时无法提交'}}, {status: 503});
    return Response.json({data: {id: 1}});
  };

  const page = await publish();
  const cleanup = page.mount({replaceHash: hash => { replaced.push(hash); }});
  await form.onsubmit({preventDefault() {}});
  assert.match(errorLabel.textContent, /暂时无法提交/);
  assert.equal(saved.size, 1);
  assert.deepEqual(replaced, ['#/publish/1']);
  description = '第一次失败后，我补充了书页的使用情况。';
  form.oninput();
  assert.equal(page.canLeave(), false);
  retry = true;
  await form.onsubmit({preventDefault() {}});
  assert.deepEqual(calls, [
    ['POST', '/api/v1/items'], ['POST', '/api/v1/items/1/submit'],
    ['PATCH', '/api/v1/items/1'], ['POST', '/api/v1/items/1/submit'],
  ]);
  assert.equal(saved.size, 1);
  assert.equal(saved.get(1).description, description);
  assert.equal(location.hash, '#/selling');
  cleanup();
  clearTimeout((await import('../frontend/js/ui.js')).toast.timer);
});
