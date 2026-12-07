import assert from 'node:assert/strict';
import test from 'node:test';
import {home} from '../frontend/js/market.js';
import {api, state} from '../frontend/js/api.js';

test('a delayed recommendation failure leaves the latest items and announcement usable', async t => {
  const item = {
    id: 1, title: '测试教材', price: '21.00', category: '教材书籍', category_id: 1,
    condition: '轻微使用', campus: '测试校区', images: [],
  };
  const region = () => ({
    isConnected: true, innerHTML: '', button: {},
    setAttribute() {}, removeAttribute() {}, querySelector() { return this.button; },
  });
  const latest = region(), recommended = region(), notice = region();
  const nodes = {'#home-search': {}, '#home-latest': latest, '#home-recommendation': recommended, '#home-announcement': notice};
  globalThis.document = {querySelector: name => nodes[name]};
  t.after(() => { delete globalThis.document; });
  let rejectRecommendation, attempts = 0;
  t.mock.method(globalThis, 'fetch', async url => {
    if (url.includes('/recommendations?')) {
      attempts += 1;
      if (attempts > 1) return Response.json({data: [item]});
      return new Promise(resolve => {
        rejectRecommendation = () => resolve(Response.json({error: {message: '暂不可用'}}, {status: 503}));
      });
    }
    const data = url.includes('/items?') ? [item] : [{title: '测试公告', content: '面交提醒'}];
    return Response.json({data});
  });
  const page = await home();
  assert.match(page.html, /id="home-search"/);
  page.mount();
  await new Promise(resolve => setImmediate(resolve));
  assert.match(latest.innerHTML, /测试教材/);
  assert.match(notice.innerHTML, /测试公告/);
  assert.match(recommended.innerHTML, /正在加载/);
  rejectRecommendation();
  await new Promise(resolve => setImmediate(resolve));
  assert.match(recommended.innerHTML, /暂不可用/);
  await recommended.button.onclick();
  assert.match(recommended.innerHTML, /测试教材/);
});

test('a late authentication error does not clear a newer session', async t => {
  let finish;
  t.mock.method(globalThis, 'fetch', () => new Promise(resolve => { finish = resolve; }));
  t.after(() => { state.user = state.csrf = null; });
  state.user = {id: 1};
  state.csrf = 'old-test-session';
  const request = api('/favorites');
  state.user = {id: 2};
  state.csrf = 'new-test-session';
  finish(Response.json({error: {code: 'unauthenticated', message: '请先登录'}}, {status: 401}));
  await assert.rejects(request, /请先登录/);
  assert.equal(state.user.id, 2);
  assert.equal(state.csrf, 'new-test-session');
});

