import {api,state,needLogin} from './api.js';
import {h,heading,badge,date,pager,empty} from './ui.js';
export const records=new Map();
const sections=[['overview','工作台'],['items','商品审核'],['users','用户管理'],['orders','订单管理'],['reports','举报处理'],['announcements','公告管理'],['statistics','数据统计'],['logs','操作记录']];
const table=(heads,rows)=>`<div class="table-responsive"><table class="table"><thead><tr>${heads.map(x=>`<th>${h(x)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
const action=(name,id,label,extra='')=>`<button class="btn btn-light" data-action="${name}" data-id="${id}" ${extra}>${label}</button>`;

export async function admin(section='overview',params=new URLSearchParams()) {
  if(!needLogin())return {html:''};
  if(state.user.role!=='admin')throw new Error('需要管理员权限。');
  if(!sections.some(x=>x[0]===section))throw new Error('管理页面不存在。');
  let content='',info=null;
  if(['overview','statistics'].includes(section)){
    const data=(await api('/admin/statistics')).data;
    content=`<div class="stat-grid">${[['注册同学',data.users],['发布物品',data.items],['完成交易',data.completed_orders],['登记成交金额','¥'+data.completed_amount]].map(([name,value])=>`<div class="stat-card"><span>${h(name)}</span><strong>${h(value)}</strong></div>`).join('')}</div>
      <section class="panel"><h2 class="h5">需要关注</h2><div class="status-row mt-3"><a class="btn btn-light" href="#/admin/items?audit_status=pending">待审核商品 ${data.pending_items}</a><a class="btn btn-light" href="#/admin/reports">待处理举报 ${data.open_reports}</a><a class="btn btn-light" href="#/admin/orders?status=disputed">争议订单 ${data.disputed_orders}</a></div><p class="form-help mt-3">${h(data.amount_note)}。用户数不包含管理员，订单总数为${data.orders}。</p></section>
      <div class="row"><section class="col-lg-6"><div class="panel"><h2 class="h5 mb-3">物品分类分布</h2>${data.categories.map(x=>`<div class="mb-3"><div class="d-flex justify-content-between mb-2"><span>${h(x.name)}</span><span class="count-tag">${x.count}件</span></div><progress class="w-100" max="${Math.max(1,data.items)}" value="${x.count}">${x.count}</progress></div>`).join('')}</div></section><section class="col-lg-6"><div class="panel"><h2 class="h5 mb-3">近30天完成交易</h2>${data.trend.length?table(['日期','订单数','登记金额'],data.trend.map(x=>`<tr><td>${h(x.date)}</td><td>${x.count}</td><td>¥${h(x.amount)}</td></tr>`)):'<p class="form-help">这个时间范围内还没有完成交易的记录。</p>'}</div></section></div>`;
  }else{
    const result=await api('/admin/'+section+'?'+params);info=result.pagination;records.clear();for(const row of result.data)records.set(row.id,row);
    if(section==='items') content=`<div class="tabs"><a href="#/admin/items?audit_status=pending" class="${params.get('audit_status')==='pending'?'active':''}">待审核</a><a href="#/admin/items" class="${!params.get('audit_status')?'active':''}">全部物品</a></div>`+table(['物品','卖家','状态','操作'],result.data.map(x=>`<tr><td><a href="#/items/${x.id}">${h(x.title)}</a><small class="cell-note">¥${h(x.price)} · ${h(x.description).slice(0,200)}</small></td><td>${h(x.seller.nickname)}</td><td>${badge(x.audit_status)} ${badge(x.trade_status)}</td><td><div class="status-row">${x.audit_status==='pending'?action('admin-review',x.id,'通过','data-decision="approved"')+action('admin-review',x.id,'驳回','data-decision="rejected"'):''}${x.audit_status!=='blocked'?action('admin-review',x.id,'违规屏蔽','data-decision="blocked"'):''}</div></td></tr>`));
    if(section==='users')content=table(['同学','账号','角色','状态','操作'],result.data.map(x=>`<tr><td>${h(x.nickname)}</td><td>${h(x.username)}</td><td>${x.role==='admin'?'管理员':'学生'}</td><td>${badge(x.status)}</td><td>${x.role!=='admin'?action('admin-user',x.id,x.status==='active'?'停用':'启用',`data-status="${x.status==='active'?'disabled':'active'}"`):'—'}</td></tr>`));
    if(section==='orders')content=table(['订单','交易双方','状态','登记金额','操作'],result.data.map(x=>`<tr><td>#${x.id}<small class="cell-note">${h(x.title_snapshot)}</small></td><td>${h(x.buyer_name)} → ${h(x.seller_name)}</td><td>${badge(x.status)}</td><td>¥${h(x.amount)}</td><td><a class="text-button" href="#/orders/${x.id}">详情</a>${x.status==='disputed'?action('admin-resolve',x.id,'处理争议'):''}</td></tr>`));
    if(section==='reports')content=table(['举报对象','原因','状态','处理结果','操作'],result.data.map(x=>`<tr><td>${h({item:'商品',user:'用户',order:'订单'}[x.target_type])} #${x.target_id}</td><td><span class="cell-note">${h(x.reason)}</span></td><td>${badge(x.status)}</td><td><span class="cell-note">${h(x.result||'尚未处理')}</span></td><td>${action('admin-report',x.id,'处理')}</td></tr>`));
    if(section==='announcements')content=`<button class="btn btn-primary mb-3" data-action="admin-announcement" data-id="0">＋ 发布公告</button>`+table(['公告','状态','操作'],result.data.map(x=>`<tr><td>${h(x.title)}<small class="cell-note">${h(x.content)}</small></td><td>${x.published?'已发布':'已撤回'}</td><td><div class="status-row">${action('admin-announcement',x.id,'编辑')}${action('admin-announcement-toggle',x.id,x.published?'撤回':'发布',`data-published="${!x.published}"`)}</div></td></tr>`));
    if(section==='logs')content=table(['时间','操作','对象编号','原因'],result.data.map(x=>`<tr><td>${date(x.created_at)}</td><td>${h({user_status:'修改账号状态',item_review:'审核商品',order_resolve:'处理争议',report_handle:'处理举报',announcement_create:'创建公告',announcement_update:'修改公告'}[x.action]||x.action)}</td><td>#${x.target_id}</td><td><span class="cell-note">${h(x.reason)}</span></td></tr>`));
    if(!result.data.length&&section!=='announcements')content=empty('暂无相关记录','新的业务记录会显示在这里。',null);
    content=`<section class="panel">${content}${pager(info,'#/admin/'+section+'?'+params)}</section>`;
  }
  return {html:`<div class="page-container">${heading('CAMPUS OPERATIONS','管理后台','审核、处理与记录，共同维护可靠的校园交易环境。')}<div class="admin-layout"><nav class="side-nav" aria-label="后台导航">${sections.map(([id,name])=>`<a class="${id===section?'active':''}" href="#/admin/${id}">${name}</a>`).join('')}</nav><div>${content}</div></div></div>`};
}
