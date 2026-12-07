import {api,state,session,needLogin} from './api.js';
import {h,header,toast,openDialog,empty} from './ui.js';
import * as market from './market.js';
import * as account from './account.js';
import {admin,records} from './admin.js';

let generation=0;
let disposePage;
let activeHash;
let blockLeaving;
let pageRequests;
const savedScroll = new Map();
async function render(){
  const hash = location.hash || '#/';
  if (hash !== activeHash && blockLeaving && !blockLeaving()) {
    history.replaceState(null, '', activeHash);
    return;
  }
  if (activeHash) savedScroll.set(activeHash, window.scrollY);
  const current=++generation;
  pageRequests?.abort();
  pageRequests = new AbortController();
  const {signal} = pageRequests;
  disposePage?.();
  disposePage=undefined;
  blockLeaving=undefined;
  activeHash=hash;
  document.querySelector('#app').innerHTML='<div class="loading-state">正在加载…</div>';
  const [path,query='']=(location.hash.slice(1)||'/').split('?');
  const parts=path.split('/').filter(Boolean),params=new URLSearchParams(query);
  try{
    let result;
    if(!parts.length)result=await market.home(signal);
    else if(parts[0]==='items')result=parts[1]?await market.detail(parts[1],signal):await market.listing(params,signal);
    else if(parts[0]==='publish')result=await market.publish(parts[1],signal);
    else if(parts[0]==='selling')result=await market.selling(params,signal);
    else if(parts[0]==='favorites')result=await market.favorites(params,signal);
    else if(parts[0]==='login'||parts[0]==='register')result=await account.login(parts[0]==='register',params);
    else if(parts[0]==='profile')result=await account.profile();
    else if(parts[0]==='orders')result=parts[1]?await account.orderDetail(parts[1],params,signal):await account.orders(params,signal);
    else if(parts[0]==='messages')result=await account.messages(parts[1],params,signal);
    else if(parts[0]==='notifications')result=await account.notifications(params,signal);
    else if(parts[0]==='admin')result=await admin(parts[1],params,signal);
    else result={html:empty('页面不存在','试着从首页重新出发。','#/','返回首页')};
    if(current!==generation || (location.hash || '#/') !== hash)return;
    document.querySelector('#app').innerHTML=result.html;
    const cleanup=result.mount?.({replaceHash(next){
      if (current!==generation || location.hash!==activeHash) return;
      history.replaceState(null,'',next);
      activeHash=next;
    }});
    disposePage=typeof cleanup==='function'?cleanup:undefined;
    blockLeaving=result.canLeave;
    header();
    const returning = state.returnView?.destination === hash ? state.returnView : null;
    if (returning) state.returnView = null;
    window.scrollTo(0, returning?.scroll ?? savedScroll.get(hash) ?? 0);
  }catch(error){
    if(current!==generation)return;
    document.querySelector('#app').innerHTML=`<div class="page-container">${empty('暂时无法打开这个页面',error.message,null)}<div class="text-center mb-5"><button class="btn btn-primary" data-action="refresh">重新加载</button> <a class="btn btn-light" href="#/">返回首页</a></div></div>`;
  }
}

const reasonField=label=>`<label class="form-label" for="action-reason">${h(label)}</label><textarea id="action-reason" name="reason" class="form-control" required minlength="3" maxlength="500" rows="3"></textarea>`;
function favoriteButtons(id) {
  return [...document.querySelectorAll('[data-action="favorite"]')].filter(button => button.dataset.id === id);
}

async function toggleFavorite(button, id) {
  if (button.disabled) return;
  const save = button.dataset.saved !== 'true';
  const focused = favoriteButtons(id);
  focused.forEach(control => { control.disabled = true; });
  try {
    await api('/favorites/'+id,{method:save?'PUT':'DELETE'});
    for (const control of favoriteButtons(id)) {
      control.dataset.saved = String(save);
      control.setAttribute('aria-pressed', save);
      if (control.classList.contains('favorite-button')) {
        control.setAttribute('aria-label', save ? '取消收藏' : '收藏商品');
        control.classList.toggle('saved', save);
      }
      else if (control.hasAttribute('data-favorite-label')) control.textContent = save ? '已收藏' : '收藏';
    }
    toast(save?'已加入收藏':'已取消收藏');
    if (!save && location.hash.startsWith('#/favorites')) await render();
  } finally {
    focused.forEach(control => { control.disabled = false; });
  }
}

function simpleOrderAction(id,action,title,description){
  openDialog(title,description,async data=>{const result=await api(`/orders/${id}/${action}`,{method:'POST',data});toast(result.message||'订单状态已更新');await render();});
}

document.addEventListener('click',async event=>{
  const button=event.target.closest('[data-action]');if(!button)return;
  const {action,id}=button.dataset;
  try{
    if(action==='refresh'){await session();state.meta=(await api('/meta')).data;await render();return;}
    if(action==='image'){
      document.querySelector('#detail-main-image').src=button.dataset.src;
      for (const thumbnail of button.parentElement.querySelectorAll('button')) {
        thumbnail.setAttribute('aria-pressed', thumbnail === button);
      }
      return;
    }
    if(!needLogin())return;
    if(action==='favorite'){
      await toggleFavorite(button,id);
    }else if(action==='conversation'){
      const r=await api('/conversations',{method:'POST',data:{item_id:Number(id)}});location.hash='#/messages/'+r.data.id;
    }else if(action==='order'){
      const key=crypto.randomUUID();
      openDialog('预约校内面交',`<p class="form-help">提交后为你预留该物品，等待卖家接受。此操作不会发起在线付款。</p><label for="meetup-time" class="form-label">约定面交时间</label><input id="meetup-time" type="datetime-local" name="meetup_at" class="form-control mb-3" required><label for="meetup-place" class="form-label">校内公共地点</label><input id="meetup-place" name="meetup_location" class="form-control" minlength="2" maxlength="120" value="${h(button.dataset.location)}" required>`,async data=>{
        data.meetup_at=new Date(data.meetup_at).toISOString();data.item_id=Number(id);
        try {
          const r=await api('/orders',{method:'POST',data,headers:{'Idempotency-Key':key}});
          location.hash='#/orders/'+r.data.id;
          toast('预约已提交，等待卖家接受');
        } catch (error) {
          if (error.status !== 409) throw error;
          document.querySelector('#action-dialog').close();
          await render();
          toast(error.message);
        }
      });
    }else if(action==='report'){
      openDialog('举报商品',reasonField('请具体说明问题，便于管理员核实'),async data=>{await api('/reports',{method:'POST',data:{target_type:'item',target_id:Number(id),reason:data.reason}});toast('举报已提交');});
    }else if(action==='off-shelf'){
      openDialog('下架商品','<p>下架后商品不会出现在公开集市和推荐中。再次发布需编辑并提交审核。</p>',async()=>{await api(`/items/${id}/off-shelf`,{method:'POST'});await render();toast('商品已下架');});
    }else if(action==='logout'){
      await api('/auth/logout',{method:'POST'});state.user=null;state.csrf=null;header();location.hash='#/login';
    }else if(action==='password'){
      openDialog('修改密码','<label class="form-label" for="old-password">原密码</label><input id="old-password" name="current_password" type="password" autocomplete="current-password" class="form-control mb-3" required><label class="form-label" for="new-password">新密码</label><input id="new-password" name="new_password" type="password" autocomplete="new-password" class="form-control" minlength="10" maxlength="128" required><p class="form-help">至少10位，包含字母和数字。修改后需要重新登录。</p>',async data=>{await api('/me/password',{method:'POST',data});state.user=null;state.csrf=null;header();location.hash='#/login';toast('密码已更新');});
    }else if(action==='order-accept'){
      simpleOrderAction(id,'accept','接受面交预约','<p>请确认订单中的时间、地点和金额适合你。接受后，取消预约需要双方同意。</p>');
    }else if(action==='order-confirm'){
      simpleOrderAction(id,'confirm','确认已完成交接','<p>请确认已经当面检查物品、完成付款和交接。双方确认后，订单将完成并可以评价。</p>');
    }else if(action==='order-cancel'){
      simpleOrderAction(id,'cancel','取消面交预约',reasonField('取消原因')+'<p class="form-help">卖家已接受的订单需要双方同意取消；一方已经确认交接时，请提交争议。</p>');
    }else if(action==='order-dispute'){
      simpleOrderAction(id,'dispute','提交交易争议',reasonField('请说明需要处理的问题'));
    }else if(action==='order-review'){
      openDialog('评价本次交易','<label class="form-label" for="review-rating">评分</label><select id="review-rating" name="rating" class="form-select mb-3"><option value="5">5分 · 很满意</option><option value="4">4分 · 满意</option><option value="3">3分 · 一般</option><option value="2">2分 · 不太满意</option><option value="1">1分 · 很不满意</option></select><label class="form-label" for="review-content">评价内容</label><textarea id="review-content" name="content" class="form-control" required minlength="2" maxlength="500" rows="3"></textarea>',async data=>{data.rating=Number(data.rating);await api(`/orders/${id}/reviews`,{method:'POST',data});toast('感谢你的真实评价');await render();});
    }else if(action==='notification'){
      await api(`/notifications/${id}/read`,{method:'POST'});const target=button.dataset.link;if(target?.startsWith('#/')){if(location.hash===target)await render();else location.hash=target;}else await render();
    }else if(action==='admin-review'){
      const decision=button.dataset.decision;
      openDialog({approved:'通过商品审核',rejected:'驳回商品',blocked:'屏蔽违规商品'}[decision],reasonField('审核说明'),async data=>{await api(`/admin/items/${id}/review`,{method:'POST',data:{...data,decision}});toast('审核结果已保存');await render();});
    }else if(action==='admin-user'){
      const status=button.dataset.status;
      openDialog(status==='active'?'启用账号':'停用账号',reasonField('处理原因'),async data=>{await api('/admin/users/'+id,{method:'PATCH',data:{...data,status}});toast('账号状态已更新');await render();});
    }else if(action==='admin-report'){
      openDialog('处理举报','<label class="form-label" for="report-status">处理状态</label><select id="report-status" name="status" class="form-select mb-3"><option value="processing">受理中</option><option value="resolved">已解决</option><option value="dismissed">不予支持</option></select><label class="form-label" for="report-result">处理结果</label><textarea id="report-result" class="form-control" name="result" required minlength="5" maxlength="1000" rows="4"></textarea><p class="form-help">如需屏蔽商品或停用账号，请在对应管理页面核实后操作。</p>',async data=>{await api('/admin/reports/'+id,{method:'PATCH',data});await render();toast('举报处理已保存');});
    }else if(action==='admin-resolve'){
      openDialog('处理订单争议','<label class="form-label" for="resolve-decision">处理方式</label><select id="resolve-decision" name="decision" class="form-select mb-3"><option value="resume">恢复双方确认</option><option value="cancelled">取消订单</option></select>'+reasonField('核实过程与处理依据')+'<label class="form-label mt-3" for="resolve-time">重新约定的面交时间</label><input id="resolve-time" name="meetup_at" type="datetime-local" class="form-control"><p class="form-help">原面交时间已过时，恢复订单须填写新的未来面交时间。交接确认截止为新时间后 2 小时。</p><label class="form-help mt-3"><input name="handover_resolved" type="checkbox"> 我已核实物品没有交接，或已退还卖家（取消订单必选）</label>',async data=>{data.handover_resolved=!!data.handover_resolved;if(data.meetup_at)data.meetup_at=new Date(data.meetup_at).toISOString();await api(`/admin/orders/${id}/resolve`,{method:'POST',data});await render();toast('争议处理已记录');});
    }else if(action==='admin-announcement'){
      const row=records.get(Number(id));
      openDialog(row?'编辑公告':'发布公告',`<label class="form-label" for="notice-title">标题</label><input id="notice-title" name="title" class="form-control mb-3" value="${h(row?.title)}" required minlength="2" maxlength="100">
        <label class="form-label" for="notice-content">公告内容</label><textarea id="notice-content" name="content" class="form-control" rows="5" required minlength="5" maxlength="5000">${h(row?.content)}</textarea>
        <details class="announcement-preview"><summary>预览公告</summary><strong id="preview-notice-title"></strong><div id="preview-notice-content" class="description"></div></details>`,
        async data=>{await api('/admin/announcements'+(row?'/'+id:''),{method:row?'PATCH':'POST',data});await render();toast('公告已保存');});
      const preview=()=>{
        document.querySelector('#preview-notice-title').textContent=document.querySelector('#notice-title').value;
        document.querySelector('#preview-notice-content').textContent=document.querySelector('#notice-content').value;
      };
      document.querySelector('#dialog-form').addEventListener('input',preview);
      preview();
    }else if(action==='admin-announcement-toggle'){
      await api('/admin/announcements/'+id,{method:'PATCH',data:{published:button.dataset.published==='true'}});await render();toast('公告状态已更新');
    }
  }catch(error){toast(error.message);}
});

window.addEventListener('hashchange',render);
window.addEventListener('campus-refresh',render);
async function boot(){
  header();
  try{await session();state.meta=(await api('/meta')).data;header();await render();}
  catch(error){document.querySelector('#app').innerHTML=`<div class="page-container">${empty('先连接你的校园集市',error.message,null)}<div class="text-center mb-5"><button class="btn btn-primary" data-action="refresh">连接完成后重试</button></div></div>`;}
}
boot();
