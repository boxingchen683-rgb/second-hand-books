import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import path from 'node:path';

const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
const error=(route,status,message,code)=>route.fulfill({status,json:{error:{message,code}}});

export async function verifyExperience(browser, {base, evidence, upload, go, login, confirm}) {
  const guest=await browser.newPage({viewport:{width:1366,height:900}});
  const admin=await login(browser,'demo_admin');
  const seller=await login(browser,'demo_seller');
  const api=async(page,endpoint)=>{
    const reply=await page.request.get(new URL('/api/v1'+endpoint,base).href);
    assert.ok(reply.ok(),endpoint);
    return (await reply.json()).data;
  };
  const search=async text=>api(guest,'/items?'+new URLSearchParams({q:text}));
  for(const [original,variant] of [
    ['高数 同济','高数同济'],['WH-1000XM3','WH1000XM3'], ['K380','K380键盘'],
    ['9787040589818','978-7-04-058981-8'],
  ]){
    const [a,b]=await Promise.all([search(original),search(variant)]);
    assert.ok(a.length,original);
    assert.equal(a[0].id,b[0]?.id,variant);
  }

  const initial=await api(admin,'/admin/statistics?days=7');
  assert.equal(initial.available_items,13);
  assert.equal(initial.reference_items,6);
  const trade=await api(guest,'/items?kind=trade&page_size=30');
  const reference=await api(guest,'/items?kind=reference&page_size=30');
  assert.equal(trade.length,13);
  assert.equal(reference.length,6);
  assert.ok(reference.every(item=>item.retail_reference));
  assert.ok(trade.every(item=>!item.retail_reference));

  let recommendationFailed=false;
  await guest.route('**/api/v1/recommendations?*',async route=>{
    if(recommendationFailed)return route.continue();
    await delay(3000);
    recommendationFailed=true;
    return error(route,503,'推荐服务暂时不可用');
  });
  await go(guest,'/');
  await guest.locator('#home-latest .product-card').first().waitFor();
  assert.equal(recommendationFailed,false);
  await guest.locator('#home-recommendation').getByRole('button',{name:'重试'}).click();
  await guest.locator('#recommendation-cards .product-card').first().waitFor();
  await guest.unroute('**/api/v1/recommendations?*');

  const [book]=await search('高数同济');
  const [headphone]=await search('WH1000XM3');
  const [referenceItem]=reference;
  const bookPath='/items/'+book.id;
  const headphonePath='/items/'+headphone.id;
  await go(guest,'/items/'+referenceItem.id);
  await guest.getByRole('heading',{name:referenceItem.title,exact:true}).waitFor();
  assert.equal(await guest.locator('[data-action="order"]').count(),0);
  assert.ok(await guest.getByRole('link',{name:/维基共享资源/}).count());

  const reviewPattern='**/api/v1/users/*/reviews?*';
  await guest.route(reviewPattern,route=>error(route,503,'评价暂时无法加载'));
  await go(guest,bookPath);
  await guest.getByRole('heading',{name:book.title,exact:true}).waitFor();
  assert.ok(await guest.getByRole('button',{name:'预约购买'}).isEnabled());
  await guest.locator('#seller-reviews').getByText('评价暂时无法加载').waitFor();
  await guest.unroute(reviewPattern);
  await guest.locator('#seller-reviews').getByRole('button',{name:'重试'}).click();
  await guest.locator('#seller-reviews').getByText('尚未收到已完成交易的评价。').waitFor();
  const initialPhoto=await guest.locator('#detail-main-image').getAttribute('src');
  const thumbnail=guest.getByRole('button',{name:'查看第2张商品照片'});
  await thumbnail.focus();
  await guest.keyboard.press('Enter');
  assert.equal(await thumbnail.getAttribute('aria-pressed'),'true');
  assert.notEqual(await guest.locator('#detail-main-image').getAttribute('src'),initialPhoto);
  await guest.getByText('9787040589818、9787040588682',{exact:true}).waitFor();
  await guest.screenshot({path:path.join(evidence,'browser-specs.png')});

  const slowBook='**/api/v1/items/'+book.id;
  let startSlow;
  const started=new Promise(resolve=>{startSlow=resolve;});
  await guest.route(slowBook,async route=>{
    startSlow();
    await delay(1000);
    // Route may already have been cancelled when the browser changed pages.
    await route.continue().catch(()=>{});
  });
  await go(guest,headphonePath);
  await guest.getByRole('heading',{name:headphone.title,exact:true}).waitFor();
  await go(guest,bookPath);
  await started;
  await go(guest,headphonePath);
  await guest.getByRole('heading',{name:headphone.title,exact:true}).waitFor();
  await delay(1100);
  assert.equal(await guest.getByRole('heading',{name:book.title,exact:true}).count(),0);
  await guest.unroute(slowBook);

  const listingPath='/items?'+new URLSearchParams({kind:'trade',q:'高数同济',min_price:'20'});
  await go(guest,listingPath);
  await guest.locator('.product-title').filter({hasText:book.title}).click();
  await guest.getByRole('button',{name:'收藏',exact:true}).click();
  await guest.waitForURL('**/#/login?*');
  const destination=new URLSearchParams(guest.url().split('?')[1]).get('next');
  assert.equal(destination,'#'+bookPath);
  await guest.locator('#auth-username').fill('demo_buyer');
  await guest.locator('#auth-password').fill('DemoCampus2026!');
  await guest.locator('#auth-form button[type=submit]').click();
  await guest.waitForURL('**/#'+bookPath);
  await guest.getByRole('link',{name:'返回集市'}).click();
  await guest.locator('#filter-price-min').waitFor();
  assert.equal(await guest.locator('#filter-price-min').inputValue(),'20');

  await go(guest,'/items?kind=trade&page_size=30');
  const bottomCard=guest.locator('.product-card').last();
  const favorite=bottomCard.locator('[data-action="favorite"]');
  await favorite.scrollIntoViewIfNeeded();
  await guest.locator('.product-grid').evaluate(element=>{element.dataset.unmoved='true';});
  const scroll=await guest.evaluate(()=>window.scrollY);
  assert.ok(scroll>0);
  let favoriteRequests=0;
  const countFavorite=request=>{
    if(request.url().includes('/api/v1/favorites/') && request.method()==='PUT')favoriteRequests++;
  };
  guest.on('request',countFavorite);
  await favorite.evaluate(button=>{button.click();button.click();});
  await guest.waitForFunction(()=>document.querySelector('#toast').textContent==='已加入收藏');
  assert.equal(favoriteRequests,1);
  assert.equal(await guest.locator('.product-grid').getAttribute('data-unmoved'),'true');
  assert.equal(await guest.evaluate(()=>window.scrollY),scroll);
  guest.off('request',countFavorite);
  await guest.screenshot({path:path.join(evidence,'browser-market.png')});

  await guest.route('**/api/v1/favorites/*',route=>error(route,401,'请先登录','unauthenticated'));
  await favorite.click();
  await guest.waitForURL('**/#/login?*');
  assert.equal(new URLSearchParams(guest.url().split('?')[1]).get('next'),'#/items?kind=trade&page_size=30');

  await go(seller,'/publish');
  const title='同济高等数学 教材双册发布验收';
  await seller.locator('#item-title').fill(title);
  await seller.locator('#item-category').selectOption('1');
  await seller.locator('#item-edition').fill('第八版');
  await seller.locator('#item-isbn').fill('978-7-04-058981-8\n9787040588682');
  await seller.locator('#item-price').fill('28.00');
  await seller.locator('#item-description').fill('上下册保留少量笔记，用于核对图片和审核流程。');
  await seller.locator('#item-meetup').fill('图书馆正门');
  seller.once('dialog',dialog=>dialog.dismiss());
  await seller.getByRole('link',{name:'我的发布',exact:true}).click();
  await seller.waitForURL('**/#/publish');
  assert.equal(await seller.locator('#item-title').inputValue(),title);

  const good=await readFile(upload);
  let transient=true;
  await seller.route('**/api/v1/images',route=>{
    if(transient&&route.request().postDataBuffer()?.includes(Buffer.from('retry-cover.jpg'))){
      transient=false;
      return error(route,503,'图片上传暂时不可用');
    }
    return route.continue();
  });
  await seller.locator('#item-images').setInputFiles([
    {name:'first-cover.jpg', mimeType:'image/jpeg', buffer:good},
    {name:'invalid.png', mimeType:'image/png', buffer:Buffer.from('invalid')},
    {name:'retry-cover.jpg', mimeType:'image/jpeg', buffer:good},
  ]);
  const queue=seller.locator('#upload-preview');
  await queue.getByText('图片上传暂时不可用',{exact:true}).waitFor();
  assert.equal(await queue.locator('img').count(),1);
  await queue.getByText('图片内容无法识别',{exact:true}).waitFor();
  const firstPhoto=await queue.locator('img').first().getAttribute('src');
  await queue.getByRole('button',{name:'移除第 2 张图片'}).click();
  await queue.getByRole('button',{name:'重试',exact:true}).click();
  await queue.locator('img').nth(1).waitFor();
  const photos=await queue.locator('img').evaluateAll(rows=>rows.map(row=>row.getAttribute('src')));
  assert.equal(photos[0],firstPhoto);
  assert.notEqual(photos[1],photos[0]);
  await seller.screenshot({path:path.join(evidence,'browser-publish.png')});

  let savedWithFailure=false;
  await seller.route('**/api/v1/items/*/submit',route=>{
    if(savedWithFailure)return route.continue();
    savedWithFailure=true;
    return error(route,503,'审核服务暂时不可用');
  });
  await seller.getByRole('button',{name:'提交审核'}).click();
  await seller.getByText(/草稿已保存，审核提交未完成/).waitFor();
  await seller.waitForURL(/#\/publish\/\d+$/);
  const draftId=Number(seller.url().split('/').at(-1));
  const draft=await api(seller,'/items/'+draftId);
  assert.equal(draft.audit_status,'draft');
  assert.deepEqual(draft.images.map(image=>image.url),photos);
  assert.deepEqual(draft.specifications.isbns,['9787040589818','9787040588682']);
  assert.equal((await api(admin,'/admin/statistics')).available_items,13);
  await seller.reload();
  await seller.locator('#upload-preview img').nth(1).waitFor();
  await seller.getByRole('button',{name:'提交审核'}).click();
  await seller.waitForURL('**/#/selling');
  assert.equal((await api(seller,'/me/items?page_size=30')).filter(item=>item.title===title).length,1);

  const pending='/admin/items?audit_status=pending';
  await go(admin,pending);
  const row=admin.getByRole('row').filter({hasText:title});
  await row.getByText('第八版',{exact:true}).waitFor();
  await row.getByRole('link',{name:'审核记录'}).click();
  await admin.getByRole('heading',{name:/审核记录/}).waitFor();
  await row.getByRole('button',{name:'驳回',exact:true}).click();
  await confirm(admin,'请补充上下册的笔记范围');
  await row.waitFor({state:'hidden'});
  await seller.reload();
  const listing=seller.locator('.order-row').filter({hasText:title});
  await listing.getByText(/请补充上下册的笔记范围/).waitFor();
  assert.deepEqual(await listing.locator('.status-badge').allTextContents(),['审核驳回']);
  await listing.getByRole('link',{name:'编辑',exact:true}).click();
  await seller.locator('#item-description').fill('上册第一章有少量铅笔笔记，下册内页完整。');
  await seller.getByRole('button',{name:'提交审核'}).click();
  await seller.waitForURL('**/#/selling');
  await go(admin,pending);
  await row.getByRole('link',{name:'审核记录'}).click();
  await admin.locator('.audit-history').getByText('请补充上下册的笔记范围',{exact:true}).waitFor();
  await admin.screenshot({path:path.join(evidence,'browser-audit.png')});
  await row.getByRole('button',{name:'通过',exact:true}).click();
  await confirm(admin,'已核对双册 ISBN 和两张实拍');
  assert.equal((await api(admin,'/admin/statistics')).available_items,14);

  await go(admin,'/admin/announcements');
  await admin.getByRole('button',{name:'发布公告',exact:true}).click();
  const noticeTitle='浏览器公告预览验收';
  await admin.locator('#notice-title').fill(noticeTitle);
  await admin.locator('#notice-content').fill('测试公告预览与撤回，仅写入隔离库。');
  await admin.getByText('预览公告',{exact:true}).click();
  assert.equal(await admin.locator('#preview-notice-title').textContent(),noticeTitle);
  await confirm(admin);
  const noticeRow=admin.getByRole('row').filter({hasText:noticeTitle});
  await noticeRow.getByRole('button',{name:'撤回',exact:true}).click();
  await noticeRow.getByText('已撤回',{exact:true}).waitFor();
  assert.ok(!(await api(guest,'/announcements?page_size=30')).some(item=>item.title===noticeTitle));

  return {
    search_variants:4, latest_tradable_items:trade.length, reference_records:reference.length,
    recommendation_failure_delay_ms:3000, review_isolated_failure:true, navigation_ignores_stale_response:true,
    safe_login_return:true, favorites_scroll_before:scroll, favorites_scroll_after:scroll,
    repeated_favorite_requests:favoriteRequests, session_expiry_returns_to_filters:true,
    successful_ordered_uploads:photos.length, draft_retry_id:draftId, rejected_and_resubmitted:true,
    announcement_preview_and_withdrawal:true,
  };
}

