import { api, state, needLogin } from './api.js';
import { h, heading, card, empty, pager, options, listingBadge, illustration, icons, specificationRows } from './ui.js';
export { publish } from './publish.js';

const symbols=['▤','⌘','⌂','◉','♫','✧'];

function loadRegion(selector, request, paint, signal) {
  const region=document.querySelector(selector);
  let cleanup;
  const load=async()=>{
    if(signal?.aborted || !region.isConnected)return;
    region.setAttribute('aria-busy','true');
    region.innerHTML='<p class="region-status" role="status">正在加载…</p>';
    try {
      const result=await request();
      if(!signal?.aborted && region.isConnected)cleanup=paint(region,result);
    } catch(error) {
      if(signal?.aborted || !region.isConnected)return;
      region.innerHTML=`<div class="region-status" role="status"><span>${h(error.message || '暂时无法加载，请稍后再试。')}</span> <button type="button" class="text-button">重试</button></div>`;
      region.querySelector('button').onclick=load;
    } finally {
      region.removeAttribute('aria-busy');
    }
  };
  load();
  return ()=>cleanup?.();
}

function trackRecommendations(region, {data,meta}) {
  if(!state.user || !meta?.exposure_enabled || !('IntersectionObserver' in window))return;
  const cards=region.querySelectorAll('.product-card');
  const ids=new Map(Array.from(cards,(element,index)=>[element,data[index].id]));
  const observer=new IntersectionObserver(entries=>{
    const visible=entries.filter(entry=>entry.target.isConnected && entry.intersectionRatio>=0.5);
    if(!visible.length)return;
    for(const entry of visible)observer.unobserve(entry.target);
    api('/recommendations/'+meta.request_id+'/exposures',{
      method:'POST', data:{item_ids:visible.map(entry=>ids.get(entry.target))},
    }).catch(()=>{});
  },{threshold:0.5});
  for(const element of cards)observer.observe(element);
  return ()=>observer.disconnect();
}

export async function home(signal) {
  const latest=`<section aria-labelledby="latest-title"><div class="section-title"><h2 id="latest-title">刚刚上架</h2><a href="#/items?kind=trade&amp;sort=newest">全部可预约 ↗</a></div>
    <div id="home-latest"></div></section>`;
  const recommendations=`<section aria-labelledby="recommendation-title"><div class="section-title"><h2 id="recommendation-title">为你发现</h2>${state.user?'<a href="#/profile">设置兴趣 ↗</a>':''}</div>
    <div id="home-recommendation"></div></section>`;
  return {html:`<div class="page-container">
    <section class="market-intro"><div class="intro-content"><h1>校园闲置，好物继续流转</h1><form class="home-search" id="home-search"><div class="search-input-wrap">${icons.search}<input name="q" aria-label="搜索校园闲置" placeholder="搜索物品、品牌、型号或 ISBN" maxlength="200"></div><button class="btn btn-primary">搜索</button></form></div></section>
    <section class="home-categories" aria-label="商品分类">${state.meta.categories.slice(0,6).map((x,i)=>`<a class="category-tile" href="#/items?category_id=${x.id}"><span class="category-symbol" aria-hidden="true">${symbols[i]}</span><strong>${h(x.name)}</strong></a>`).join('')}</section>
    ${state.user?recommendations+latest:latest+recommendations}
    <section class="notice-strip"><strong>校园公告</strong><div id="home-announcement"></div></section>
    ${state.meta.demo?'<p class="demo-note">本地演示 · 商品资料和图片可查阅出处。校内面交、成色和标价为流程演示数据。</p>':''}
  </div>`,mount(){
    document.querySelector('#home-search').onsubmit=e=>{
      e.preventDefault();
      const q=new FormData(e.target).get('q').trim();
      location.hash='#/items'+(q?'?'+new URLSearchParams({q}):'');
    };
    loadRegion('#home-latest',()=>api('/items?kind=trade&page_size=4&sort=newest',{signal}),(region,{data})=>{
      region.innerHTML=data.length?`<div class="product-grid">${data.map(card).join('')}</div>`:empty('暂时没有可预约的商品','可以看看其它公开商品，或发布闲置。');
    },signal);
    const stopRecommendations=loadRegion('#home-recommendation',()=>api('/recommendations?limit=8',{signal}),(region,result)=>{
      region.innerHTML=result.data.length?`<div class="product-grid" id="recommendation-cards">${result.data.map(card).join('')}</div>`:empty('暂时没有推荐商品','逛逛集市，看看大家发布的闲置。');
      return trackRecommendations(region,result);
    },signal);
    loadRegion('#home-announcement',()=>api('/announcements?page_size=1',{signal}),(region,{data})=>{
      const [notice]=data;
      region.innerHTML=notice?`<strong>${h(notice.title)}</strong><p>${h(notice.content)}</p>`:'<span>请选择校内公共地点面交，并在交接完成后确认。</span>';
    },signal);
    return stopRecommendations;
  }};
}

const listingKinds=[['all','全部'],['trade','可预约'],['reference','零售参考']];
export async function listing(params,signal) {
  const result=await api('/items?'+params,{signal});
  const kind=params.get('kind')||'all';
  const tabs=listingKinds.map(([value,label])=>{
    const filter=new URLSearchParams(params);
    filter.delete('page');
    if(value==='all')filter.delete('kind');else filter.set('kind',value);
    return `<a class="${kind===value?'active':''}" ${kind===value?'aria-current="page"':''} href="${h('#/items'+(filter.size?'?'+filter:''))}">${label}</a>`;
  }).join('');
  const selection=[
    state.meta.categories.find(x=>String(x.id)===params.get('category_id'))?.name,
    state.meta.campuses.find(x=>String(x.id)===params.get('campus_id'))?.name,
    params.get('condition'),
    params.has('min_price')?`¥${params.get('min_price')}起`:null,
    params.has('max_price')?`¥${params.get('max_price')}以内`:null,
  ].filter(Boolean);
  const orderOptions=[{id:'relevance',name:'相关性'},{id:'newest',name:'最新发布'},{id:'price_asc',name:'价格从低到高'},{id:'price_desc',name:'价格从高到低'}];
  const selectedSort=params.get('sort')||'relevance';
  return {html:`<div class="page-container">${heading('','闲置集市')}
    <form class="panel market-filters" id="filter-form">
      <input type="hidden" name="kind" value="${h(kind==='all'?'':kind)}">
      <div class="market-search"><input id="search-q" class="form-control" name="q" aria-label="搜索关键词" value="${h(params.get('q'))}" maxlength="200" placeholder="商品名称、型号或 ISBN"><button class="btn btn-primary">搜索</button></div>
      <details class="more-filters" ${selection.length?'open':''}><summary>筛选与排序${selection.length?` <span>${h(selection.join(' · '))}</span>`:''}</summary>
      <div class="filter-grid">
      <div class="filter-field"><label for="filter-category">分类</label><select id="filter-category" class="form-select" name="category_id">${options(state.meta.categories,params.get('category_id'),'全部分类')}</select></div>
      <div class="filter-field"><label for="filter-campus">校区</label><select id="filter-campus" class="form-select" name="campus_id">${options(state.meta.campuses,params.get('campus_id'),'全部校区')}</select></div>
      <div class="filter-field"><label for="filter-condition">成色</label><select id="filter-condition" class="form-select" name="condition">${options((state.meta.conditions||[]).map(value=>({id:value,name:value})),params.get('condition'),'全部成色')}</select></div>
      <div class="filter-field"><label for="filter-price-min">最低价格</label><input id="filter-price-min" class="form-control" type="number" min="0.01" max="99999999" step="0.01" name="min_price" placeholder="不限" value="${h(params.get('min_price'))}"></div>
      <div class="filter-field"><label for="filter-price">最高价格</label><input id="filter-price" class="form-control" type="number" min="0.01" max="99999999" step="0.01" name="max_price" placeholder="不限" value="${h(params.get('max_price'))}"></div>
      <div class="filter-field"><label for="filter-sort">排序</label><select id="filter-sort" class="form-select" name="sort">${orderOptions.map(x=>`<option value="${x.id}" ${selectedSort===x.id?'selected':''}>${x.name}</option>`).join('')}</select></div>
      </div><div class="status-row mt-3"><button class="btn btn-light" type="submit">应用筛选</button><a class="text-button" href="#/items">重置</a></div></details>
    </form><div class="tabs market-tabs" aria-label="商品类型">${tabs}</div>
    ${result.data.length?`<div class="product-grid">${result.data.map(card).join('')}</div>`:empty('未找到符合条件的商品','试着换一个关键词，或调整分类和价格。','#/items','重置筛选')}${pager(result.pagination,'#/items?'+params)}</div>`,
    mount(){state.marketRoute='#/items'+(params.size?'?'+params:'');
      const form=document.querySelector('#filter-form');
      const maximum=form.elements.max_price;
      form.addEventListener('input',()=>maximum.setCustomValidity(''));
      form.onsubmit=e=>{
      e.preventDefault();
      const minimum=form.elements.min_price;
      if(minimum.value && maximum.value && minimum.valueAsNumber>maximum.valueAsNumber){
        maximum.setCustomValidity('最高价格须大于或等于最低价格。');
        maximum.reportValidity();
        return;
      }
      const filter=new URLSearchParams();
      for(const [key,value] of new FormData(e.target)){
        if(value.trim() && !(key==='sort'&&value==='relevance'))filter.set(key,value.trim());
      }
      location.hash='#/items'+(filter.size?'?'+filter:'');
    };}};
}


const sourceLink = (url, label) => `<a href="${h(url)}" target="_blank" rel="noopener noreferrer">${h(label)} ↗</a>`;

export async function detail(identifier,signal) {
  const item = (await api('/items/'+identifier,{signal})).data;
  const reference = item.retail_reference;
  const demo = item.demo_source;
  const firstImage = item.images[0];
  const photoClass = reference ? ' retail-photo' : firstImage?.credit ? ' demo-photo' : '';
  const demoPriceLabel = reference ? '参考价 ¥' : demo ? '演示价 ¥' : '¥';
  const own = state.user?.id === item.seller.id;
  const favorite = `<button class="btn btn-outline-secondary" data-action="favorite" data-favorite-label data-id="${item.id}" data-saved="${!!item.is_favorite}" aria-pressed="${!!item.is_favorite}">${item.is_favorite?'已收藏':'收藏'}</button>`;
  const referenceInfo = reference ? `<dl class="detail-meta retail-sources">
    <dt>价格口径</dt><dd>${h(reference.price_label)}${reference.price_url?` · ${sourceLink(reference.price_url,'价格出处')}`:''}</dd>
    <dt>商品来源</dt><dd>${sourceLink(reference.source_url,reference.source_name)}</dd>
    <dt>照片来源</dt><dd>${sourceLink(reference.photo.source_url,'维基共享资源')} · ${h(reference.photo.author)} · ${sourceLink(reference.photo.license_url,reference.photo.license)}</dd>
    <dt>核对日期</dt><dd>${h(reference.checked_on)}</dd>
    </dl>
    <p class="form-help">${h(reference.photo.note)}</p>
    <div class="detail-actions">${favorite}</div>
    <p class="form-help">公开商品资料，仅供浏览和收藏。</p>` : '';
  const tradeInfo = reference ? '' : `
    ${demo?'<p class="form-help">卖家、成色、标价和面交信息用于校园交易演示。</p>':''}
    <dl class="detail-meta"><dt>所在校区</dt><dd>${h(item.campus)}</dd><dt>面交地点</dt><dd>${h(item.meetup_location)}</dd><dt>交易方式</dt><dd>校内面交付款 · 双方确认完成</dd></dl>
    <div class="seller-panel"><div><strong>${h(item.seller.nickname)}</strong><small>${item.seller.review_count?`${h(item.seller.rating)}分 · ${item.seller.review_count}条交易评价`:'暂无交易评价'}</small></div><span class="user-avatar">${h(item.seller.nickname.slice(0,1))}</span></div>
    <div class="detail-actions">${own?`${!['reserved','sold'].includes(item.trade_status)&&item.audit_status!=='blocked'?`<a class="btn btn-primary" href="#/publish/${item.id}">编辑商品</a>`:''}<a class="btn btn-light" href="#/selling">管理我的发布</a>`:`<button class="btn btn-primary" data-action="order" data-id="${item.id}" data-location="${h(item.meetup_location)}" ${item.trade_status!=='available'||item.audit_status!=='approved'?'disabled':''}>预约购买</button><button class="btn btn-light" data-action="conversation" data-id="${item.id}">联系卖家</button>${favorite}`}</div>
    <p class="form-help">请当面检查物品，实际完成交接后再确认。平台不收取或托管交易款项。</p>${!own?`<button class="text-button" data-action="report" data-id="${item.id}">举报此商品</button>`:''}`;
  const reviewPanel = reference ? '' : '<section class="panel"><h2 class="h5">卖家的交易评价</h2><div id="seller-reviews"></div></section>';
  const credits = item.images.filter(image => image.credit).map(({credit}) =>
    `${sourceLink(credit.url,credit.name)}${credit.author?` · ${h(credit.author)}`:''}${credit.license_url?` · ${sourceLink(credit.license_url,credit.license)}`:''}${credit.note?` · ${h(credit.note)}`:''}`);
  const sourcePanel = demo || credits.length ? `<dl class="detail-meta retail-sources">
    ${demo?`<dt>商品来源</dt><dd>${sourceLink(demo.url,demo.name)}</dd>
    ${demo.price_note?`<dt>公开价格</dt><dd>${h(demo.price_note)}${demo.price_url?` · ${sourceLink(demo.price_url,'价格出处')}`:''}</dd>`:''}`:''}
    ${credits.map(credit=>`<dt>图片来源</dt><dd>${credit}</dd>`).join('')}
    </dl>` : '';
  const specs=specificationRows(item.specifications);
  return {html:`<div class="page-container"><div class="breadcrumb-line"><a href="${h(state.marketRoute||'#/items')}">返回集市</a> / ${h(item.category)} / 商品详情</div>
    <div class="detail-layout"><div><img id="detail-main-image" class="detail-image${photoClass}" src="${h(firstImage?.url||illustration(item.category_id))}" alt="${h(item.title)}">
    ${item.images.length>1?`<div class="detail-thumbs" aria-label="商品照片">${item.images.map((x,index)=>`<button type="button" data-action="image" data-src="${h(x.url)}" aria-label="查看第${index+1}张商品照片" aria-pressed="${index===0}"><img src="${h(x.url)}" alt=""></button>`).join('')}</div>`:''}</div>
    <div class="detail-info"><div class="status-row">${listingBadge(item)}<span class="count-tag">${h(item.category)}${reference?'':` · ${demo?'演示成色 ':''}${h(item.condition)}`}</span></div><h1>${h(item.title)}</h1><div class="price"><small>${demoPriceLabel}</small>${h(item.price)}</div>
    ${specs?`<dl class="detail-meta">${specs}</dl>`:''}
    ${referenceInfo}${tradeInfo}</div></div>
    <section class="panel mt-4"><h2 class="h5 mb-3">物品详情</h2><div class="description">${h(item.description)}</div>${sourcePanel}${!item.images.length?'<p class="form-help">当前展示分类示意插画，商品尚未上传实物照片。</p>':''}</section>
    ${reviewPanel}</div>`,
    mount(){
      if(reference)return;
      if(state.user&&!own) api('/events',{method:'POST',data:{item_id:item.id,event_type:'view'}}).catch(()=>{});
      return loadRegion('#seller-reviews',()=>api('/users/'+item.seller.id+'/reviews?page_size=5',{signal}),(region,{data})=>{
        region.innerHTML=data.length?data.map(review=>`<div class="review-row"><strong>${h(review.reviewer)}</strong><span class="stars" aria-label="${review.rating}星">${'★'.repeat(review.rating)}${'☆'.repeat(5-review.rating)}</span><p>${h(review.content)}</p></div>`).join(''):'<p class="form-help">尚未收到已完成交易的评价。</p>';
      },signal);
    }};
}

export async function selling(params,signal) {
  if(!needLogin()) return {html:''};
  const result=await api('/me/items?'+params,{signal});
  return {html:`<div class="page-container">${heading('','我的发布','','<a class="btn btn-primary" href="#/publish">发布闲置</a>')}
    ${result.data.length?result.data.map(x=>{
      const editable=!['reserved','sold'].includes(x.trade_status)&&x.audit_status!=='blocked';
      return `<article class="order-row"><div><div class="status-row">${listingBadge(x)}</div><h3>${h(x.title)}</h3><p>${h(x.category)} · ${h(x.campus)}</p>${x.audit_reason?`<p class="form-help">审核说明 · ${h(x.audit_reason)}</p>`:''}</div><div class="order-side"><span class="price"><small>¥</small>${h(x.price)}</span><div class="status-row">
        <a class="text-button" href="#/items/${x.id}">详情</a>${editable?`<a class="text-button" href="#/publish/${x.id}">编辑</a>`:''}${x.audit_status==='approved'&&x.trade_status==='available'?`<button class="text-button" data-action="off-shelf" data-id="${x.id}">下架</button>`:''}
      </div></div></article>`;
    }).join(''):empty('还没有发布闲置','发布商品后可以在这里查看审核进度。','#/publish','发布闲置')}${pager(result.pagination,'#/selling?'+params)}</div>`};
}

export async function favorites(params,signal) {
  if(!needLogin()) return {html:''};
  const result=await api('/favorites?'+params,{signal});
  return {html:`<div class="page-container">${heading('SAVED FOR LATER','我的收藏','把心动的好物收好，合适的时候再来看看。')}${result.data.length?`<div class="product-grid">${result.data.map(card).join('')}</div>`:empty('还没有收藏的好物')}${pager(result.pagination,'#/favorites')}</div>`};
}
