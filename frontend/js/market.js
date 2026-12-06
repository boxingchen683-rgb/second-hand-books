import { api, state, needLogin } from './api.js';
import { h, heading, card, empty, pager, options, badge, illustration, icons, formHandler, toast } from './ui.js';

const symbols=['▤','⌘','⌂','◉','♫','✧'];
const english=['BOOKS & NOTES','DIGITAL LIFE','DAILY ESSENTIALS','SPORTS & OUTDOOR','HOBBIES','MORE GOOD FINDS'];

export async function home() {
  const [recommended, latest, announcements]=await Promise.all([
    api('/recommendations?limit=8'),api('/items?page_size=4'),api('/announcements?page_size=1')]);
  return { html:`<div class="page-container">
    ${state.meta.demo?'<div class="demo-note">本地演示环境 · 标价、成色和交易为测试样例，参考照片来源见商品详情。</div>':''}
    <section class="hero"><div class="hero-copy"><div class="eyebrow">PASS IT ON, MAKE IT COUNT.</div>
      <h1>闲置有新去处，<br>校园有<span>更多</span><em>可能。</em></h1><p>一本读过的书，一份刚好的需要。<br>让校园里的每件好物，遇见下一位同学。</p>
      <a class="hero-cta" href="#/items">发现校园好物 ${icons.arrow}</a></div><div class="hero-art" role="img" aria-label="书籍、台灯和校园好物插画"></div><span class="hero-caption">LESS WASTE. MORE POSSIBILITIES.</span></section>
    <form class="home-search" id="home-search"><div class="search-input-wrap">${icons.search}<input name="q" aria-label="搜索校园闲置" placeholder="搜一搜，你需要的好物也许就在身边"></div><button class="btn btn-primary">搜索好物</button><span class="search-hint">试试：教材 · 耳机 · 羽毛球</span></form>
    <section class="categories" aria-label="商品分类">${state.meta.categories.slice(0,6).map((x,i)=>`<a class="category-tile" href="#/items?category_id=${x.id}"><span class="category-symbol">${symbols[i]}</span><span><strong>${h(x.name)}</strong><small>${english[i]}</small></span></a>`).join('')}</section>
    <div class="section-title"><h2>为你发现 <small>让每次相遇，都更合心意</small></h2><a href="#/items">逛逛全部好物 ↗</a></div>
    ${recommended.data.length?`<div class="product-grid">${recommended.data.map(card).join('')}</div>`:empty('好物正在路上','发布第一件闲置，让校园里的资源开始流转。','#/publish','发布我的闲置')}
    <div class="section-title"><h2>刚刚上架 <small>新的闲置，新的可能</small></h2><a href="#/items?sort=newest">查看最新 ↗</a></div>
    ${latest.data.length?`<div class="product-grid">${latest.data.map(card).join('')}</div>`:''}
    <div class="notice-strip"><strong>校园公告</strong><span>${h(announcements.data[0]?.title||'面交小提醒')} · ${h(announcements.data[0]?.content||'请选择校内公共地点面交，当面检查物品后，再由双方确认完成交易。')}</span></div>
  </div>`, mount(){document.querySelector('#home-search').onsubmit=e=>{e.preventDefault();location.hash='#/items?q='+encodeURIComponent(new FormData(e.target).get('q'));};} };
}

export async function listing(params) {
  const result=await api('/items?'+params);
  return {html:`<div class="page-container">${heading('CAMPUS MARKET','闲置集市','好物不必全新，刚好适合你就好。')}
    <form class="panel filter-panel" id="filter-form"><div class="filter-field wide"><label for="search-q">想找些什么</label><input id="search-q" class="form-control" name="q" value="${h(params.get('q'))}" placeholder="输入商品名称或关键词"></div>
    <div class="filter-field"><label for="filter-category">分类</label><select id="filter-category" class="form-select" name="category_id">${options(state.meta.categories,params.get('category_id'),'全部分类')}</select></div>
    <div class="filter-field"><label for="filter-campus">校区</label><select id="filter-campus" class="form-select" name="campus_id">${options(state.meta.campuses,params.get('campus_id'),'全部校区')}</select></div>
    <div class="filter-field"><label for="filter-price">最高价格</label><input id="filter-price" class="form-control" type="number" min="0.01" step="0.01" name="max_price" placeholder="不限" value="${h(params.get('max_price'))}"></div>
    <div class="filter-field"><label for="filter-sort">排序</label><select id="filter-sort" name="sort" class="form-select">${[{id:'newest',name:'最新发布'},{id:'price_asc',name:'价格从低到高'},{id:'price_desc',name:'价格从高到低'},{id:'relevance',name:'关键词相关性'}].map(x=>`<option value="${x.id}" ${params.get('sort')===x.id?'selected':''}>${x.name}</option>`).join('')}</select></div><button class="btn btn-primary">筛选</button><a class="text-button" href="#/items">重置</a></form>
    ${result.data.length?`<div class="product-grid">${result.data.map(card).join('')}</div>`:empty('暂时没有找到合适的商品','试着换一个关键词，或放宽分类和价格条件。','#/items','重置筛选')}${pager(result.pagination,'#/items?'+params)}</div>`,
    mount(){document.querySelector('#filter-form').onsubmit=e=>{e.preventDefault();const p=new URLSearchParams();for(const [k,v] of new FormData(e.target)) if(v) p.set(k,v);location.hash='#/items?'+p;};} };
}

export async function detail(identifier) {
  const item=(await api('/items/'+identifier)).data;
  const reviews=(await api('/users/'+item.seller.id+'/reviews?page_size=5')).data;
  const own=state.user?.id===item.seller.id;
  return {html:`<div class="page-container"><div class="breadcrumb-line"><a href="#/items">闲置集市</a> / ${h(item.category)} / 商品详情</div>
    <div class="detail-layout"><div><img id="detail-main-image" class="detail-image" src="${h(item.images[0]?.url||illustration(item.category_id))}" alt="${h(item.title)}">
    ${item.images.length>1?`<div class="detail-thumbs">${item.images.map(x=>`<button data-action="image" data-src="${h(x.url)}"><img src="${h(x.url)}" alt="查看商品图片"></button>`).join('')}</div>`:''}</div>
    <div class="detail-info"><div class="status-row">${badge(item.trade_status)}<span class="count-tag">${h(item.category)} · ${h(item.condition)}</span></div><h1>${h(item.title)}</h1><div class="price"><small>¥</small>${h(item.price)}</div>
    <dl class="detail-meta"><dt>所在校区</dt><dd>${h(item.campus)}</dd><dt>面交地点</dt><dd>${h(item.meetup_location)}</dd><dt>交易方式</dt><dd>校内面交付款 · 双方确认完成</dd></dl>
    <div class="seller-panel"><div><strong>${h(item.seller.nickname)}</strong><small>${item.seller.review_count?`${h(item.seller.rating)}分 · ${item.seller.review_count}条交易评价`:'暂无交易评价'}</small></div><span class="user-avatar">${h(item.seller.nickname.slice(0,1))}</span></div>
    <div class="detail-actions">${own?`<a class="btn btn-primary" href="#/publish/${item.id}">编辑商品</a><a class="btn btn-light" href="#/selling">管理我的发布</a>`:`<button class="btn btn-primary" data-action="order" data-id="${item.id}" data-location="${h(item.meetup_location)}" ${item.trade_status!=='available'?'disabled':''}>预约购买</button><button class="btn btn-light" data-action="conversation" data-id="${item.id}">联系卖家</button><button class="btn btn-outline-secondary" data-action="favorite" data-id="${item.id}" data-saved="${item.is_favorite}">${item.is_favorite?'已收藏':'收藏'}</button>`}</div>
    <p class="form-help">请当面检查物品，实际完成交接后再确认。平台不收取或托管交易款项。</p>${!own?`<button class="text-button" data-action="report" data-id="${item.id}">举报此商品</button>`:''}</div></div>
    <section class="panel mt-4"><h2 class="h5 mb-3">物品详情</h2><div class="description">${h(item.description)}</div>${!item.images.length?'<p class="form-help">当前展示分类示意插画，商品尚未上传实物照片。</p>':''}</section>
    <section class="panel"><h2 class="h5">卖家的交易评价</h2>${reviews.length?reviews.map(r=>`<div class="review-row"><strong>${h(r.reviewer)}</strong><span class="stars">${'★'.repeat(r.rating)}${'☆'.repeat(5-r.rating)}</span><p>${h(r.content)}</p></div>`).join(''):'<p class="form-help">尚未收到已完成交易的评价。</p>'}</section></div>`,
    mount(){if(state.user&&!own) api('/events',{method:'POST',data:{item_id:item.id,event_type:'view'}}).catch(()=>{});} };
}

export async function publish(identifier) {
  if(!needLogin()) return {html:''};
  const item=identifier?(await api('/items/'+identifier)).data:null;
  if(item&&item.seller.id!==state.user.id) throw new Error('只能编辑自己发布的商品。');
  let images=[...(item?.images||[])];
  let draftId=item?.id, lastSavedPayload;
  return {html:`<div class="page-container"><div class="form-page">${heading('PASS IT ON',item?'编辑闲置物品':'发布一件闲置','真实描述物品状况，让下一位同学放心选择。')}
    <form class="panel" id="publish-form"><div class="form-grid">
    <div class="span-two"><label class="form-label" for="item-title">物品名称</label><input id="item-title" name="title" class="form-control" required minlength="2" maxlength="100" value="${h(item?.title)}" placeholder="例如：Python程序设计教材，有少量笔记"></div>
    <div><label class="form-label" for="item-category">物品分类</label><select id="item-category" name="category_id" class="form-select" required>${options(state.meta.categories,item?.category_id)}</select></div>
    <div><label class="form-label" for="item-campus">所在校区</label><select id="item-campus" name="campus_id" class="form-select" required>${options(state.meta.campuses,item?.campus_id||state.user.campus_id)}</select></div>
    <div><label class="form-label" for="item-price">转让价格</label><input id="item-price" name="price" class="form-control" required type="number" min="0.01" max="99999999" step="0.01" value="${h(item?.price)}" placeholder="¥ 0.00"></div>
    <div><label class="form-label" for="item-condition">使用成色</label><select id="item-condition" name="condition" class="form-select" required>${state.meta.conditions.map(x=>`<option ${item?.condition===x?'selected':''}>${h(x)}</option>`).join('')}</select></div>
    <div class="span-two"><label class="form-label" for="item-description">详细描述</label><textarea id="item-description" name="description" class="form-control" rows="5" required minlength="10" maxlength="3000" placeholder="说明规格、使用时间、配件和已知缺陷，至少10个字。">${h(item?.description)}</textarea></div>
    <div class="span-two"><label class="form-label" for="item-images">实物照片</label><input id="item-images" class="form-control" type="file" accept="image/jpeg,image/png,image/webp" multiple><p class="form-help">最多6张，每张不超过5MB。请上传自己拍摄、清晰展示物品的图片。</p><div class="upload-preview" id="upload-preview"></div><p class="form-error" id="upload-error"></p></div>
    <div class="span-two"><label class="form-label" for="item-meetup">建议面交地点</label><input id="item-meetup" name="meetup_location" class="form-control" required minlength="2" maxlength="120" value="${h(item?.meetup_location)}" placeholder="例如：图书馆正门，请勿填写精确宿舍住址"></div>
    <div class="span-two"><label><input type="checkbox" name="submit_now" checked> 保存后提交管理员审核</label><p class="form-help">取消勾选可保存为草稿。修改已经公开的商品后，需要重新审核。</p></div></div><p class="form-error" role="alert"></p><div class="dialog-actions"><a class="btn btn-light" href="#/selling">返回我的发布</a><button class="btn btn-primary" type="submit">保存商品</button></div></form></div></div>`,
    mount(){
      const draw=()=>{document.querySelector('#upload-preview').innerHTML=images.map(x=>`<figure><img src="${h(x.url)}" alt="待发布图片"><button type="button" data-remove-image="${x.id}" aria-label="移除图片">×</button></figure>`).join('');};draw();
      document.querySelector('#upload-preview').onclick=e=>{const b=e.target.closest('[data-remove-image]');if(b){images=images.filter(x=>x.id!==Number(b.dataset.removeImage));draw();}};
      document.querySelector('#item-images').onchange=async e=>{
        const button=document.querySelector('#publish-form [type=submit]');button.disabled=true;
        try {if(images.length+e.target.files.length>6) throw new Error('每件商品最多6张图片');
          for(const file of e.target.files){const form=new FormData();form.append('file',file);images.push((await api('/images',{method:'POST',file:form})).data);}draw();document.querySelector('#upload-error').textContent='';
        }catch(err){document.querySelector('#upload-error').textContent=err.message;}finally{button.disabled=false;e.target.value='';}
      };
      formHandler('publish-form',async data=>{
        const {submit_now, ...fields}=data;
        const payload={...fields,category_id:Number(fields.category_id),campus_id:Number(fields.campus_id),image_ids:images.map(x=>x.id)};
        const serialized=JSON.stringify(payload);
        if(serialized!==lastSavedPayload){
          const saved=await api(draftId?'/items/'+draftId:'/items',{method:draftId?'PATCH':'POST',data:payload});
          draftId=saved.data.id;
          lastSavedPayload=serialized;
        }
        if(submit_now){
          try{await api(`/items/${draftId}/submit`,{method:'POST'});}
          catch(error){throw new Error(`商品已保存，提交审核未完成。你可以重试。${error.message}`);}
        }
        toast(submit_now?'商品已提交审核':'草稿已保存');location.hash='#/selling';
      });
    } };
}

export async function selling(params) {
  if(!needLogin()) return {html:''};
  const result=await api('/me/items?'+params);
  return {html:`<div class="page-container">${heading('MY LISTINGS','我的发布','查看审核进度，管理正在流转的好物。','<a class="btn btn-primary" href="#/publish">＋ 发布闲置</a>')}
    ${result.data.length?result.data.map(x=>`<article class="order-row"><div><div class="status-row">${badge(x.audit_status)}${badge(x.trade_status)}</div><h3>${h(x.title)}</h3><p>${h(x.category)} · ${h(x.campus)}${x.audit_reason?' · 审核说明：'+h(x.audit_reason):''}</p></div><div class="order-side"><span class="price"><small>¥</small>${h(x.price)}</span><div class="status-row"><a class="text-button" href="#/items/${x.id}">详情</a>${!['reserved','sold'].includes(x.trade_status)&&x.audit_status!=='blocked'?`<a class="text-button" href="#/publish/${x.id}">编辑</a><button class="text-button" data-action="off-shelf" data-id="${x.id}">下架</button>`:''}</div></div></article>`).join(''):empty('还没有发布闲置','从一件不再使用的物品开始。','#/publish','发布第一件闲置')}${pager(result.pagination,'#/selling')}</div>`};
}

export async function favorites(params) {
  if(!needLogin()) return {html:''};
  const result=await api('/favorites?'+params);
  return {html:`<div class="page-container">${heading('SAVED FOR LATER','我的收藏','把心动的好物收好，合适的时候再来看看。')}${result.data.length?`<div class="product-grid">${result.data.map(card).join('')}</div>`:empty('还没有收藏的好物')}${pager(result.pagination,'#/favorites')}</div>`};
}
