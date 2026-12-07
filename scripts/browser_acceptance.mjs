import assert from 'node:assert/strict';
import {mkdir, writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import path from 'node:path';
import {verifyExperience} from './browser_experience.mjs';

const require = createRequire(import.meta.url);
const {chromium, firefox} = require(process.env.CAMPUS_PLAYWRIGHT || 'playwright');
const base = new URL(process.argv[2]);
const evidence = path.resolve(process.argv[3]);
const upload = path.resolve(process.argv[4]);
if (base.hostname !== '127.0.0.1') throw new Error('Use a loopback demo instance.');
await mkdir(evidence, {recursive: true});

const go = (page, route) => page.goto(new URL('/#' + route, base).href);
const demoPassword = 'DemoCampus2026!';

async function login(browser, account) {
  const context = await browser.newContext({viewport: {width: 1366, height: 900}});
  const page = await context.newPage();
  await go(page, '/login');
  await page.locator('#auth-username').fill(account);
  await page.locator('#auth-password').fill(demoPassword);
  await page.locator('#auth-form button[type=submit]').click();
  await page.waitForURL('**/#/');
  return page;
}

async function confirm(page, reason) {
  const form = page.locator('#dialog-form');
  if (reason) await form.locator('#action-reason').fill(reason);
  await form.getByRole('button', {name: '确认提交'}).click();
  await page.locator('#action-dialog[open]').waitFor({state: 'hidden'});
}

function localDatetime() {
  const future = new Date(Date.now() + 3 * 3600 * 1000);
  return new Date(future.getTime() - future.getTimezoneOffset() * 60 * 1000).toISOString().slice(0, 16);
}

async function scenario(browser, name) {
  const buyer = await login(browser, 'demo_buyer');
  const seller = await login(browser, 'demo_seller');
  const admin = await login(browser, 'demo_admin');
  const title = '同济高等数学 答辩验证 ' + name + ' ' + Date.now().toString().slice(-6);
  const overviewUrl = new URL('/api/v1/admin/statistics', base).href;
  const initialStats = (await (await admin.request.get(overviewUrl)).json()).data;
  if (name === 'edge') {
    await buyer.locator('#recommendation-cards .product-card').first().waitFor();
    await buyer.screenshot({path: path.join(evidence, 'browser-home.png')});
  }

  await go(seller, '/publish');
  await seller.locator('#item-title').fill(title);
  await seller.locator('#item-category').selectOption('1');
  await seller.locator('#item-price').fill('36.00');
  await seller.locator('#item-description').fill('构造商品，用于浏览器检查完整发布审核和交易流程。');
  await seller.locator('#item-meetup').fill('图书馆正门');
  await seller.locator('#item-images').setInputFiles(upload);
  await seller.locator('#upload-preview img').waitFor();
  await seller.getByRole('button', {name: '提交审核'}).click();
  await seller.waitForURL('**/#/selling');
  await seller.getByText(title, {exact: true}).waitFor();

  await go(admin, '/admin/items?audit_status=pending');
  const itemRow = admin.getByRole('row').filter({hasText: title});
  await itemRow.getByRole('button', {name: '通过', exact: true}).click();
  await confirm(admin, '浏览器验收用例通过审核');
  await itemRow.waitFor({state: 'hidden'});

  await go(buyer, '/items?q=' + encodeURIComponent('高数 同济'));
  await buyer.locator('.product-title').filter({hasText: title}).click();
  await buyer.getByRole('heading', {name: title, exact: true}).waitFor();
  await buyer.locator('[data-action="favorite"]').click();
  await buyer.getByRole('button', {name: '已收藏', exact: true}).waitFor();
  await buyer.locator('[data-action="report"]').click();
  const reportReason = '构造举报用于后台受理验证 ' + title;
  await confirm(buyer, reportReason);
  await buyer.locator('[data-action="order"]').click();
  await buyer.locator('#meetup-time').fill(localDatetime());
  await confirm(buyer);
  await buyer.waitForURL(/#\/orders\/\d+$/);
  const orderRoute = buyer.url().split('#')[1];
  await go(seller, orderRoute);
  await seller.getByRole('button', {name: '接受预约', exact: true}).click();
  await confirm(seller);
  await seller.locator('[data-action="order-confirm"]').click();
  await confirm(seller);
  await buyer.reload();
  await buyer.locator('[data-action="order-confirm"]').click();
  await confirm(buyer);
  await buyer.locator('[data-action="order-review"]').click();
  await buyer.locator('#review-content').fill('构造评价，用于验证交易完成后可提交评价。');
  await confirm(buyer);
  await buyer.locator('[data-action="order-review"]').waitFor({state: 'hidden'});
  if (name === 'edge') await buyer.screenshot({path: path.join(evidence, 'browser-order.png')});

  const adminSections = {
    users: '用户管理', items: '商品审核', orders: '订单管理', reports: '举报处理',
    announcements: '公告管理', statistics: '数据统计',
  };
  for (const [section, heading] of Object.entries(adminSections)) {
    await go(admin, '/admin/' + section);
    await admin.getByRole('heading', {name: heading, exact: true}).waitFor();
    if (section === 'orders') await admin.getByRole('row').filter({hasText: title}).waitFor();
    if (section === 'reports') {
      const reportRow = admin.getByRole('row').filter({hasText: reportReason});
      await reportRow.getByRole('button', {name: '处理', exact: true}).click();
      await admin.locator('#report-status').selectOption('resolved');
      await admin.locator('#report-result').fill('构造场景已核对，完成举报处理。');
      await confirm(admin);
      await reportRow.getByText('构造场景已核对，完成举报处理。', {exact: true}).waitFor();
    }
    if (section === 'statistics') {
      await admin.getByText('登记成交金额', {exact: true}).waitFor();
      const amount = await admin.locator('.stat-card').filter({hasText: '登记成交金额'}).locator('strong').innerText();
      assert.equal(Math.round(Number(amount.replace('¥', '')) * 100),
                   Math.round(Number(initialStats.completed_amount) * 100) + 3600);
      const completed = await admin.locator('.stat-card').filter({hasText: '完成交易'}).locator('strong').innerText();
      assert.equal(Number(completed), initialStats.completed_orders + 1);
      if (name === 'edge') await admin.screenshot({path: path.join(evidence, 'browser-admin.png')});
    }
  }

  const mobile = await browser.newPage({viewport: {width: 390, height: 844}});
  await go(mobile, '/');
  await mobile.getByRole('heading', {level: 1}).waitFor();
  await mobile.locator('#home-latest .product-card').first().waitFor();
  const firstCardBottom = await mobile.locator('#home-latest .product-bottom').first().evaluate(element => element.getBoundingClientRect().bottom);
  assert.ok(firstCardBottom <= 844, 'first listing price should be visible on the mobile opening screen');
  assert.ok(await mobile.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth));
  if (name === 'edge') await mobile.screenshot({path: path.join(evidence, 'browser-mobile.png')});
  await mobile.close();
  return {browser: name, version: browser.version(), order: orderRoute, admin_sections: Object.keys(adminSections),
          completed_amount_delta: '36.00', completed_orders_delta: 1, report_resolved: true,
          mobile_width_px: 390, mobile_first_price_bottom_px: Math.round(firstCardBottom)};
}

const results = [];
for (const [name, engine, settings] of [
  ['edge', chromium, {channel: 'msedge'}],
  ['chrome-for-testing', chromium, {channel: 'chromium'}],
  ['firefox', firefox, {}],
]) {
  let browser;
  try {
    browser = await engine.launch({headless: true, ...settings});
    if (name === 'edge') {
      const observations = await verifyExperience(browser, {base, evidence, upload, go, login, confirm});
      await writeFile(path.join(evidence, 'browser-experience.json'), JSON.stringify(observations, null, 2));
    }
    const report = await scenario(browser, name);
    results.push({...report, status: 'passed'});
    console.log(name, 'passed');
  } catch (error) {
    results.push({browser: name, status: 'failed', error: error.message});
    console.log(name, error.message);
  } finally {
    await browser?.close();
  }
}
await writeFile(path.join(evidence, 'browser-results.json'), JSON.stringify(results, null, 2));
if (results.some(result => result.status !== 'passed')) process.exitCode = 1;
