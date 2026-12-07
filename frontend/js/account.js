import { api, state, session, needLogin, siteDestination } from './api.js';
import { h, heading, empty, pager, options, badge, labels, date, formHandler, toast, header } from './ui.js';

export async function login(register=false, params=new URLSearchParams()) {
  const destination = siteDestination(params.get('next'));
  const next = destination === '#/' ? '' : '?' + new URLSearchParams({next: destination});
  return {html:`<div class="page-container"><div class="auth-layout"><aside class="auth-art"><div class="eyebrow">GOOD THINGS GO AROUND</div><h2>你的闲置，<br>也许是别人的刚需。</h2><p>校园里的每一次流转，<br>都让好物多一段故事。</p></aside><section class="auth-form"><h1>${register?'加入校园闲置':'欢迎回来'}</h1><p>${register?'创建账号，开始发现与分享校园好物。':'登录账号，继续你的校园好物流转。'}</p>
    <form id="auth-form"><label class="form-label" for="auth-username">账号</label><input id="auth-username" name="username" class="form-control" required minlength="3" maxlength="40" pattern="[a-z0-9_]+" autocomplete="username" placeholder="英文字母、数字或下划线">
    ${register?`<label class="form-label" for="auth-nickname">昵称</label><input id="auth-nickname" name="nickname" class="form-control" required maxlength="40" placeholder="同学怎么称呼你"><label class="form-label" for="auth-campus">所在校区</label><select id="auth-campus" class="form-select" name="campus_id" required>${options(state.meta.campuses,null)}</select>`:''}
    <label class="form-label" for="auth-password">密码</label><input id="auth-password" name="password" class="form-control" type="password" required ${register?'minlength="10"':''} maxlength="128" autocomplete="${register?'new-password':'current-password'}" placeholder="${register?'至少10位，同时包含字母和数字':'请输入密码'}">
    <p class="form-error" role="alert"></p><button class="btn btn-primary" type="submit">${register?'创建账号':'登录'}</button></form>
    <a class="auth-switch" href="${register?'#/login':'#/register'}${h(next)}">${register?'已有账号？返回登录':'还没有账号？注册加入'}</a><p class="form-help mt-4">请如实描述商品，并在公共地点面交。</p></section></div></div>`,mount(){formHandler('auth-form',async data=>{if(register)data.campus_id=Number(data.campus_id);const r=await api(register?'/auth/register':'/auth/login',{method:'POST',data});state.user=r.data.user;state.csrf=r.data.csrf_token;header();location.hash=destination;toast(register?'注册成功，欢迎加入':'登录成功');});}};
}

export async function profile() {
  if(!needLogin()) return {html:''};
  const user=state.user;
  return {html:`<div class="page-container"><div class="form-page">${heading('MY CAMPUS','个人中心','管理你的资料，告诉我们你感兴趣的好物。','<button class="btn btn-outline-secondary" data-action="logout">退出登录</button>')}
    <div class="tabs"><a href="#/profile" class="active" aria-current="page">个人资料</a><a href="#/selling">我的发布</a><a href="#/orders">我的订单</a><a href="#/favorites">我的收藏</a><a href="#/notifications">我的通知</a></div>
    <form class="panel" id="profile-form"><div class="form-grid"><div><label class="form-label" for="profile-name">昵称</label><input id="profile-name" name="nickname" class="form-control" required maxlength="40" value="${h(user.nickname)}"></div><div><label class="form-label" for="profile-campus">所在校区</label><select id="profile-campus" name="campus_id" class="form-select" required>${options(state.meta.campuses,user.campus_id)}</select></div>
    <div class="span-two"><label class="form-label" for="profile-bio">个人简介</label><textarea id="profile-bio" name="bio" class="form-control" rows="3" maxlength="300">${h(user.bio)}</textarea></div>
    <div class="span-two"><span class="form-label d-block">兴趣分类</span><div class="interest-options">${state.meta.categories.map(x=>`<label><input type="checkbox" name="interest" value="${x.id}" ${user.interests.includes(x.id)?'checked':''}>${h(x.name)}</label>`).join('')}</div><p class="form-help">用于改善刚加入时的推荐，你可以随时修改。</p></div></div><p class="form-error"></p><button class="btn btn-primary" type="submit">保存资料</button></form>
    <section class="panel"><h2 class="h5">账号安全</h2><p class="form-help">账号：${h(user.username)}。修改密码后所有已登录会话失效。</p><button class="btn btn-outline-secondary" data-action="password">修改密码</button></section></div></div>`,mount(){formHandler('profile-form',async(data,form)=>{const r=await api('/me',{method:'PATCH',data:{nickname:data.nickname,campus_id:Number(data.campus_id),bio:data.bio,interests:new FormData(form).getAll('interest').map(Number)}});state.user=r.data;header();toast('资料已更新');});}};
}

const orderStatuses=['pending','meetup','disputed','completed','cancelled','expired'];
function nextOrderStep(order,seller) {
  if(order.status==='pending')return seller?'请在截止时间前接受或拒绝预约。':'等待卖家接受预约，接受前可自行取消。';
  if(order.status==='meetup'){
    if(order.cancel_requested_by)return order.cancel_requested_by===state.user.id?'取消申请已提交，等待对方同意。':'对方已申请取消，请核对后处理。';
    if(seller?order.seller_confirmed_at:order.buyer_confirmed_at)return '你已确认交接，等待对方确认。';
    return '核对约定地点与时间，交接完成后确认。';
  }
  if(order.status==='disputed')return '等待管理员处理争议，可查看时间线了解进展。';
  if(order.status==='completed')return order.reviewed?'你已评价本次交易。':'这笔交易已完成，可以评价对方。';
  return '';
}

export async function orders(params,signal) {
  if(!needLogin()) return {html:''};
  const role=params.get('role')||'buyer';params.set('role',role);
  const result=await api('/orders?'+params,{signal});
  const returnPath='#/orders?'+params;
  const contextQuery='?'+new URLSearchParams({next:returnPath});
  const tabs=[['buyer','我买的'],['seller','我卖的']].map(([id,label])=>
    `<a class="${role===id?'active':''}" ${role===id?'aria-current="page"':''} href="#/orders?role=${id}">${label}</a>`).join('');
  return {html:`<div class="page-container">${heading('','我的订单')}
    <div class="order-controls"><nav class="tabs" aria-label="交易角色">${tabs}</nav><form id="order-filter"><label for="order-status">订单状态</label><select class="form-select" id="order-status" name="status">${options(orderStatuses.map(id=>({id,name:id==='pending'?'待卖家接受':labels[id]})),params.get('status'),'全部状态')}</select><button class="btn btn-light">筛选</button></form></div>
    ${result.data.length?result.data.map(x=>`<article class="order-row"><div><div class="status-row">${x.status==='pending'?'<span class="status-badge status-pending">待卖家接受</span>':badge(x.status)}<span class="count-tag">订单 #${x.id}</span></div><h3>${h(x.title_snapshot)}</h3><p>${h(role==='buyer'?x.seller_name:x.buyer_name)} · ${h(x.meetup_location)} · ${date(x.meetup_at)}</p></div><div class="order-side"><span class="price"><small>¥</small>${h(x.amount)}</span><a class="btn btn-light" href="#/orders/${x.id}${h(contextQuery)}">查看进展</a></div></article>`).join(''):empty('没有符合条件的订单','可以切换状态查看其它订单。',null)}${pager(result.pagination,returnPath)}</div>`,mount(){
      document.querySelector('#order-filter').onsubmit=event=>{
        event.preventDefault();
        const filter=new URLSearchParams({role});
        const status=new FormData(event.target).get('status');
        if(status)filter.set('status',status);
        location.hash='#/orders?'+filter;
      };
    }};
}

export async function orderDetail(identifier,params,signal) {
  if(!needLogin()) return {html:''};
  const order=(await api('/orders/'+identifier,{signal})).data;
  const seller=order.seller_id===state.user.id, participant=seller||order.buyer_id===state.user.id;
  const destination=siteDestination(params.get('next'));
  const returnPath=destination.startsWith('#/orders?') || state.user.role==='admin'&&destination.startsWith('#/admin/orders')
    ?destination:'#/orders?role='+(seller?'seller':'buyer');
  const step=participant?nextOrderStep(order,seller):'';
  let actions='';
  const button=(action,title,primary=false)=>`<button class="btn ${primary?'btn-primary':'btn-outline-secondary'}" data-action="order-${action}" data-id="${order.id}">${title}</button>`;
  if(participant){
    if(order.status==='pending'){if(seller)actions+=button('accept','接受预约',true);actions+=button('cancel',seller?'拒绝预约':'取消预约');}
    if(order.status==='meetup'){
      if(!order.cancel_requested_by&&!(seller?order.seller_confirmed_at:order.buyer_confirmed_at))actions+=button('confirm','确认已完成交接',true);
      if(!order.buyer_confirmed_at&&!order.seller_confirmed_at)actions+=button('cancel',order.cancel_requested_by&&order.cancel_requested_by!==state.user.id?'同意取消':'申请取消');
      actions+=button('dispute','提交争议');
    }
    if(order.status==='completed'&&!order.reviewed)actions+=button('review','评价本次交易',true);
  }
  return {html:`<div class="page-container"><div class="form-page">${heading('','订单详情','订单 #'+order.id,`<a class="text-button" href="${h(returnPath)}">返回订单列表</a>`)}
    <section class="panel"><div class="status-row">${order.status==='pending'?'<span class="status-badge status-pending">待卖家接受</span>':badge(order.status)}</div><h2 class="h4 mt-3">${h(order.title_snapshot)}</h2><div class="price"><small>¥</small>${h(order.amount)}</div>${step?`<p class="next-order-step">${h(step)}</p>`:''}<dl class="detail-meta"><dt>买家</dt><dd>${h(order.buyer_name)}</dd><dt>卖家</dt><dd>${h(order.seller_name)}</dd><dt>约定面交</dt><dd>${date(order.meetup_at)} · ${h(order.meetup_location)}</dd>${order.status==='pending'?`<dt>卖家接受截止</dt><dd>${date(order.expires_at)}</dd>`:''}${order.status==='meetup'?`<dt>交接确认截止</dt><dd>${date(order.confirmation_deadline)}</dd>`:''}<dt>买家确认</dt><dd>${order.buyer_confirmed_at?date(order.buyer_confirmed_at):'尚未确认'}</dd><dt>卖家确认</dt><dd>${order.seller_confirmed_at?date(order.seller_confirmed_at):'尚未确认'}</dd></dl>
    <div class="detail-actions">${actions}</div><p class="form-help">面交付款与物品检查由双方当面完成。请在实际完成交接后确认；双方都确认后订单才会完成。</p></section>
    <section class="panel"><h2 class="h5">订单时间线</h2><ol class="timeline">${order.logs.map(x=>`<li><time>${date(x.created_at)}</time><p>${h(x.reason||x.action)}</p>${badge(x.status)}</li>`).join('')}</ol></section></div></div>`};
}

export async function messages(identifier,params=new URLSearchParams(),signal) {
  if(!needLogin())return {html:''};
  const list=await api('/conversations?page_size=50',{signal});
  const cid=identifier||list.data[0]?.id;
  const result=cid?await api(`/conversations/${cid}/messages?`+params,{signal}):null;
  return {html:`<div class="page-container">${heading('STAY IN TOUCH','站内留言','沟通物品细节，约好方便的时间与地点。')}<div class="message-layout"><aside class="panel conversation-list p-0">${list.data.length?list.data.map(x=>`<a class="conversation-link ${Number(cid)===x.id?'active':''}" href="#/messages/${x.id}"><strong>${h(x.title)}</strong><small>与 ${h(x.other_name)} 的留言</small></a>`).join(''):'<p class="p-3 form-help">暂无会话，可在商品详情中联系卖家。</p>'}</aside>
    <section class="panel">${cid?`<div class="d-flex justify-content-between align-items-center"><h2 class="h6 mb-0">商品留言</h2><button class="text-button" data-action="refresh">刷新留言</button></div><div class="message-history" id="message-history">${result.data.length?result.data.map(x=>`<div class="message-bubble ${x.sender_id===state.user.id?'mine':''}">${h(x.content)}<small>${date(x.created_at)}</small></div>`).join(''):'<p class="form-help">还没有留言，向对方打个招呼吧。</p>'}</div>${pager(result.pagination,'#/messages/'+cid)}<form id="message-form" class="message-form"><textarea aria-label="留言内容" name="content" class="form-control" rows="2" required maxlength="2000" placeholder="输入留言，询问物品情况或约定面交"></textarea><button class="btn btn-primary" type="submit">发送</button></form><p class="form-help">站内留言需主动刷新查看新内容。</p>`:empty('开始一段好物交流','进入商品详情，点击联系卖家即可留言。')}</section></div></div>`,mount(){if(cid){document.querySelector('#message-history').scrollTop=99999;formHandler('message-form',async data=>{await api(`/conversations/${cid}/messages`,{method:'POST',data});toast('留言已发送');window.dispatchEvent(new Event('campus-refresh'));});}}};
}

export async function notifications(params,signal) {
  if(!needLogin())return {html:''};
  const result=await api('/notifications?'+params,{signal});
  return {html:`<div class="page-container"><div class="form-page">${heading('UPDATES FOR YOU','我的通知','审核结果、订单进展和举报反馈。')}<section class="panel">${result.data.length?result.data.map(x=>`<div class="notice-row"><div><p>${!x.read?'● ':''}${h(x.content)}</p><time>${date(x.created_at)}</time></div><button class="text-button" data-action="notification" data-id="${x.id}" data-link="${h(x.link)}">${x.read?'查看':'标记已读并查看'}</button></div>`).join(''):empty('暂时没有新通知','有新的交易进展时，会在这里通知你。',null)}${pager(result.pagination,'#/notifications')}</section></div></div>`};
}
