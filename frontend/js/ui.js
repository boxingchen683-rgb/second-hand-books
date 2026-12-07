import { state } from './api.js';
export const h = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const date = value => value ? new Date(value).toLocaleString('zh-CN', { month:'2-digit', day:'2-digit', hour:'2-digit', minute:'2-digit', hour12:false }) : '—';
export const labels = {draft:'草稿',pending:'待处理',approved:'审核通过',rejected:'审核驳回',blocked:'违规屏蔽',
  available:'在售',reserved:'已预留',sold:'已售出',off_shelf:'已下架',meetup:'待面交确认',disputed:'争议处理中',
  completed:'交易完成',cancelled:'已取消',expired:'已超时',active:'正常',disabled:'已停用',open:'待受理',processing:'处理中',resolved:'已解决',dismissed:'已驳回',
  reference:'零售参考'};
export const badge = status => `<span class="status-badge status-${h(status)}">${h(labels[status] || status)}</span>`;
export function listingStatus(item) {
  if (item.audit_status === 'pending') return ['pending', '待审核'];
  if (item.audit_status && item.audit_status !== 'approved') {
    return [item.audit_status, labels[item.audit_status] || item.audit_status];
  }
  return [item.trade_status, labels[item.trade_status] || item.trade_status || '待更新'];
}
export function listingBadge(item) {
  const [status, label] = listingStatus(item);
  return `<span class="status-badge status-${h(status)}">${h(label)}</span>`;
}
export function specificationRows(specs) {
  return [
    ['版次', specs?.edition], ['ISBN', specs?.isbns?.join('、')], ['型号', specs?.model],
  ].filter(([, value]) => value).map(([name, value]) => `<dt>${name}</dt><dd>${h(value)}</dd>`).join('');
}
export const icons = {
  search:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><circle cx="10.5" cy="10.5" r="6.5"/><path d="m16 16 5 5"/></svg>',
  arrow:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.7"><path d="M4 12h15m-6-6 6 6-6 6"/></svg>',
  heart:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.6"><path d="M20 5c-3-3-7-1-8 1-1-2-5-4-8-1-4 4 1 9 8 14 7-5 12-10 8-14Z"/></svg>',
  plus:'<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 5v14M5 12h14"/></svg>'
};
export function header() {
  const user = state.user;
  document.querySelector('#site-header').innerHTML = `<div class="header-inner">
    <a class="brand" href="#/"><img src="/assets/mark.svg" alt="">校园闲置<span>CAMPUS CYCLE</span></a>
    <nav aria-label="主导航"><a href="#/">发现好物</a><a href="#/items">闲置集市</a>${user?'<a href="#/orders">我的订单</a><a href="#/messages">消息</a>':''}${user?.role==='admin'?'<a href="#/admin">管理后台</a>':''}</nav>
    <div class="header-actions"><a class="publish-button" href="#/publish">${icons.plus}<span>发布闲置</span></a>${user?`<a class="user-avatar" href="#/profile" title="个人中心">${h(user.nickname.slice(0,1))}</a>`:'<a class="login-link" href="#/login">登录 / 注册</a>'}</div></div>`;
}
export function toast(message) {
  const node = document.querySelector('#toast'); node.textContent = message; node.hidden = false;
  clearTimeout(toast.timer); toast.timer = setTimeout(() => { node.hidden = true; }, 4000);
}
export const empty = (title='这里还没有内容', description='去闲置集市看看，发现属于你的校园好物。', href='#/items', action='逛逛集市') =>
  `<div class="empty-state"><span class="empty-mark">↗</span><h3>${h(title)}</h3><p>${h(description)}</p>${href?`<a class="btn btn-primary" href="${h(href)}">${h(action)}</a>`:''}</div>`;
export const heading = (eyebrow, title, subtitle='', actions='') => `<div class="page-heading"><div><div class="eyebrow">${h(eyebrow)}</div><h1>${h(title)}</h1>${subtitle?`<p>${h(subtitle)}</p>`:''}</div>${actions}</div>`;
export const options = (rows, selected, placeholder='请选择') => `<option value="">${h(placeholder)}</option>`+rows.map(x=>`<option value="${h(x.id)}" ${String(x.id)===String(selected)?'selected':''}>${h(x.name)}</option>`).join('');
export function illustration(category) { return `/assets/product-${((Number(category)||1)-1)%6+1}.svg`; }
export function card(item) {
  if (item.unavailable) return `<article class="product-card"><div class="product-visual unavailable-visual">已失效</div><div class="product-body"><h3>该商品已失效</h3><button class="text-button" data-action="favorite" data-id="${item.id}" data-saved="true">取消收藏</button></div></article>`;
  const reference = item.retail_reference;
  const demo = Boolean(item.demo_source);
  const image = item.images?.[0]?.url || illustration(item.category_id);
  const photoClass = reference ? ' retail-photo' : item.images?.[0]?.credit ? ' demo-photo' : '';
  const condition = demo ? `演示 · ${item.condition}` : item.condition;
  const priceLabel = reference ? '参考 ¥' : demo ? '演示 ¥' : '¥';
  return `<article class="product-card"><a class="product-visual category-${item.category_id}${photoClass}" href="#/items/${item.id}"><img src="${h(image)}" alt="${h(item.title)}" loading="lazy"><span class="condition-label">${h(condition)}</span></a>
    <button class="favorite-button ${item.is_favorite?'saved':''}" data-action="favorite" data-id="${item.id}" data-saved="${!!item.is_favorite}" aria-pressed="${!!item.is_favorite}" aria-label="${item.is_favorite?'取消收藏':'收藏商品'}">${icons.heart}</button>
    <div class="product-body"><div class="product-meta">${h(item.category)}<span>${h(reference?.source_name || item.campus)}</span></div><a class="product-title" title="${h(item.title)}" href="#/items/${item.id}">${h(item.title)}</a>
    <div class="product-bottom"><span class="price"><small>${priceLabel}</small>${h(item.price)}</span>${item.trade_status?`<span class="seller-mini">${h(listingStatus(item)[1])}</span>`:''}</div>
    ${item.reason?`<div class="recommendation-reason">✧ ${h(item.reason)}</div>`:''}</div></article>`;
}
export function pager(info, hash) {
  if (!info || (info.page===1 && !info.has_more)) return '';
  const url = page => { const [base, query=''] = hash.split('?'); const p=new URLSearchParams(query); p.set('page',page);return base+'?'+p; };
  return `<div class="pagination-bar">${info.page>1?`<a class="btn btn-outline-secondary" href="${h(url(info.page-1))}">上一页</a>`:''}<span>第 ${info.page} 页</span>${info.has_more?`<a class="btn btn-outline-secondary" href="${h(url(info.page+1))}">下一页</a>`:''}</div>`;
}
export function openDialog(title, markup, submit) {
  const dialog = document.querySelector('#action-dialog');
  document.querySelector('#dialog-content').innerHTML=`<h2>${h(title)}</h2><form id="dialog-form">${markup}<p class="form-error" role="alert"></p><div class="dialog-actions"><button type="button" class="btn btn-light" id="dialog-cancel">取消</button><button class="btn btn-primary" type="submit">确认提交</button></div></form>`;
  document.querySelector('#dialog-close').onclick=()=>dialog.close();
  document.querySelector('#dialog-cancel').onclick=()=>dialog.close();
  document.querySelector('#dialog-form').onsubmit=async e=>{
    e.preventDefault();const button=e.target.querySelector('[type=submit]');button.disabled=true;
    try { await submit(Object.fromEntries(new FormData(e.target)), e.target); dialog.close(); }
    catch(err) { e.target.querySelector('.form-error').textContent=err.message; }
    finally {button.disabled=false;}
  };
  dialog.showModal();
}
export function formHandler(id, submit) {
  const form=document.getElementById(id);
  form.addEventListener('submit',async e=>{
    e.preventDefault();const button=form.querySelector('[type=submit]');button.disabled=true;
    const error=form.querySelector('.form-error'); if(error) error.textContent='';
    try {await submit(Object.fromEntries(new FormData(form)),form,e.submitter);}
    catch(err) {if(error) error.textContent=err.message; else toast(err.message);}
    finally {button.disabled=false;}
  });
}
