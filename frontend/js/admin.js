import {api, state, needLogin} from './api.js';
import {h, heading, badge, date, pager, empty, options, labels, listingBadge, specificationRows} from './ui.js';

export const records=new Map();
const sections=[['overview','工作台'],['items','商品审核'],['users','用户管理'],['orders','订单管理'],['reports','举报处理'],['announcements','公告管理'],['statistics','数据统计'],['logs','操作记录']];
const actionLabels={user_status:'修改账号状态',item_review:'审核商品',order_resolve:'处理争议',report_handle:'处理举报',announcement_create:'创建公告',announcement_update:'修改公告'};
const table=(heads,rows)=>`<div class="table-responsive"><table class="table"><thead><tr>${heads.map(column=>`<th scope="col">${h(column)}</th>`).join('')}</tr></thead><tbody>${rows.join('')}</tbody></table></div>`;
const action=(name,id,label,extra='')=>`<button class="btn btn-light" type="button" data-action="${name}" data-id="${id}" ${extra}>${label}</button>`;
const stats=values=>`<div class="stat-grid">${values.map(([name,value])=>`<div class="stat-card"><span>${h(name)}</span><strong>${h(value)}</strong></div>`).join('')}</div>`;

function overview(data) {
  const queues=[
    ['待审核商品',data.pending_items,'#/admin/items?audit_status=pending'],
    ['待处理举报',data.open_reports,'#/admin/reports?status=unresolved'],
    ['争议订单',data.disputed_orders,'#/admin/orders?status=disputed'],
  ];
  return `<section class="panel"><h2 class="h5">待办队列</h2><div class="queue-grid">${queues.map(([label,number,url])=>
    `<a href="${url}"><span>${label}</span><strong>${number}</strong><span class="text-button" aria-hidden="true">查看 ↗</span></a>`).join('')}</div></section>
    ${stats([['当前在售',data.available_items],['零售参考',data.reference_items],['完成交易',data.completed_orders],['登记成交金额','¥'+data.completed_amount]])}
    <a class="text-button" href="#/admin/statistics">查看成交趋势和分类分布 ↗</a>`;
}

function statistics(data) {
  const {period,trend}=data;
  const range=[7,30].map(days=>`<a class="${period.days===days?'active':''}" ${period.days===days?'aria-current="page"':''} href="#/admin/statistics?days=${days}">近 ${days} 天</a>`).join('');
  const largest=Math.max(1,...trend.map(row=>row.count));
  const series=trend.map(row=>`<tr><th scope="row">${h(row.date)}</th><td><div class="trend-value"><progress aria-label="${h(row.date)} 完成订单 ${row.count} 笔" value="${row.count}" max="${largest}">${row.count}</progress><span>${row.count}</span></div></td><td>¥${h(row.amount)}</td></tr>`);
  const categories=data.available_categories.map(category=>`<div class="category-metric"><div><span>${h(category.name)}</span><strong>${category.count} 件</strong></div><progress aria-label="${h(category.name)}在售 ${category.count} 件" max="${Math.max(1,data.available_items)}" value="${category.count}">${category.count}</progress></div>`);
  return `${stats([['学生账号',data.users],['当前在售',data.available_items],['零售参考',data.reference_items],['完成交易',data.completed_orders],['登记成交金额','¥'+data.completed_amount]])}
    <div class="stats-layout"><section class="panel"><h2 class="h5">在售商品分类</h2><p class="form-help">审核通过、可预约且卖家状态正常。</p>${categories.join('')}</section>
    <section class="panel"><h2 class="h5">完成交易趋势</h2><nav class="tabs" aria-label="统计时段">${range}</nav><p class="form-help">${h(period.start)} 至 ${h(period.end)} · 北京时间</p><p>完成 <strong>${period.count}</strong> 笔 · 登记金额 <strong>¥${h(period.amount)}</strong></p>
    ${series.length?table(['日期','完成订单','登记金额'],series):'<p class="form-help">这个时间范围内没有完成交易。</p>'}<p class="form-help">${h(data.amount_note)}。</p></section></div>`;
}

const auditStates=['draft','pending','approved','rejected','blocked'];
const orderStates=['pending','meetup','disputed','completed','cancelled','expired'];
const reportStates=['unresolved','open','processing','resolved','dismissed'];

function filters(section,params) {
  const queries={items:'搜索商品标题',users:'搜索账号或昵称',orders:'精确查找订单编号'};
  const statusGroups={items:['audit_status',auditStates],users:['status',['active','disabled']],orders:['status',orderStates],reports:['status',reportStates]};
  if(!statusGroups[section])return '';
  const [statusKey,values]=statusGroups[section];
  const statusOptions=values.map(id=>({id,name:id==='unresolved'?'未结案':id==='pending'?(section==='items'?'待审核':'待卖家接受'):labels[id]}));
  const searchKey=section==='orders'?'number':'q';
  const query=queries[section]?`<label>${queries[section]}<input class="form-control" name="${searchKey}" type="${searchKey==='number'?'number':'search'}" ${searchKey==='number'?'min="1" step="1"':'maxlength="100"'} value="${h(params.get(searchKey))}"></label>`:'';
  return `<form class="admin-filters" id="admin-filter">${query}
    <label>状态<select class="form-select" name="${statusKey}">${options(statusOptions,params.get(statusKey),'全部状态')}</select></label>
    <button class="btn btn-primary">筛选</button><a class="text-button" href="#/admin/${section}">重置</a></form>`;
}

function itemRows(rows,params) {
  return table(['商品','状态','操作'],rows.map(row=>{
    const history=new URLSearchParams(params);
    history.set('history',row.id);
    history.delete('history_page');
    const specs=specificationRows(row.specifications);
    return `<tr><td><div class="admin-product">${row.images[0]?`<a href="#/items/${row.id}"><img class="admin-thumb" src="${h(row.images[0].url)}" alt="查看商品详情"></a>`:'<span class="admin-thumb no-photo">暂无实拍</span>'}
      <div><a href="#/items/${row.id}">${h(row.title)}</a><span class="cell-note">¥${h(row.price)} · ${h(row.condition)} · ${h(row.campus)}</span><span class="cell-note">${h(row.seller.nickname)} · ${h(row.meetup_location)}</span>${specs?`<dl class="detail-meta audit-specs">${specs}</dl>`:''}</div></div></td>
      <td>${listingBadge(row)}${row.audit_reason?`<span class="cell-note">${h(row.audit_reason)}</span>`:''}</td><td><div class="status-row">
      ${row.audit_status==='pending'?action('admin-review',row.id,'通过','data-decision="approved"')+action('admin-review',row.id,'驳回','data-decision="rejected"'):''}
      ${row.audit_status!=='blocked'?action('admin-review',row.id,'违规屏蔽','data-decision="blocked"'):''}
      <a class="text-button" href="${h('#/admin/items?'+history)}">审核记录</a></div></td></tr>`;
  }));
}

function auditHistory(result,params) {
  const clean=new URLSearchParams(params), path='#/admin/items?';
  clean.delete('history');
  clean.delete('history_page');
  const link=page=>{
    const query=new URLSearchParams(params);
    query.set('history_page',page);
    return h(path+query);
  };
  const {page,has_more:more}=result.pagination;
  return `<section class="panel audit-history"><div class="order-controls"><h2 class="h5">商品 #${Number(params.get('history'))} 审核记录</h2><a class="text-button" href="${h(path+clean)}">收起记录</a></div>
    ${result.data.length?table(['时间','状态','说明'],result.data.map(row=>`<tr><td>${date(row.created_at)}</td><td>${listingBadge(row)}</td><td class="cell-note">${h(row.reason)}</td></tr>`)):'<p class="form-help">暂无审核记录。</p>'}
    ${page>1?`<a class="btn btn-light" href="${link(page-1)}">记录上一页</a>`:''} ${more?`<a class="btn btn-light" href="${link(page+1)}">记录下一页</a>`:''}</section>`;
}

function recordsTable(section,rows,params) {
  if(section==='items')return itemRows(rows,params);
  if(section==='users')return table(['名称','账号','角色','状态','操作'],rows.map(row=>`<tr><td>${h(row.nickname)}</td><td>${h(row.username)}</td><td>${h({admin:'管理员',student:'学生',reference:'资料账号'}[row.role])}</td><td>${badge(row.status)}</td><td>${row.role!=='admin'?action('admin-user',row.id,row.status==='active'?'停用':'启用',`data-status="${row.status==='active'?'disabled':'active'}"`):'—'}</td></tr>`));
  if(section==='orders') {
    const next=new URLSearchParams({next:'#/admin/orders?'+params});
    return table(['订单','交易双方','状态','登记金额','操作'],rows.map(row=>`<tr><td>#${row.id}<small class="cell-note">${h(row.title_snapshot)}</small></td><td>${h(row.buyer_name)} → ${h(row.seller_name)}</td><td>${row.status==='pending'?'<span class="status-badge status-pending">待卖家接受</span>':badge(row.status)}</td><td>¥${h(row.amount)}</td><td><div class="status-row"><a class="text-button" href="#/orders/${row.id}?${h(next)}">详情</a>${row.status==='disputed'?action('admin-resolve',row.id,'处理争议'):''}</div></td></tr>`));
  }
  if(section==='reports')return table(['举报对象','原因','状态','处理结果','操作'],rows.map(row=>{
    const targets={item:'items',user:'users',order:'orders'};
    const path='#/admin/'+targets[row.target_type]+'?number='+row.target_id;
    return `<tr><td><a href="${h(path)}">${h(row.target_summary||'查看被举报对象')}</a><small class="cell-note">${h({item:'商品',user:'用户',order:'订单'}[row.target_type])} #${row.target_id}</small></td>
      <td class="cell-note">${h(row.reason)}</td><td>${badge(row.status)}</td><td class="cell-note">${h(row.result||'尚未处理')}</td>
      <td><div class="status-row">${action('admin-report',row.id,'处理')}${row.result?`<a class="text-button" href="#/admin/logs?action=report_handle&amp;target_id=${row.id}">处理记录</a>`:''}</div></td></tr>`;
  }));
  if(section==='announcements')return table(['公告','状态','操作'],rows.map(row=>`<tr><td><details><summary>${h(row.title)}</summary><p class="cell-note description">${h(row.content)}</p></details></td><td>${row.published?'已发布':'已撤回'}</td><td><div class="status-row">${action('admin-announcement',row.id,'编辑')}${action('admin-announcement-toggle',row.id,row.published?'撤回':'发布',`data-published="${!row.published}"`)}</div></td></tr>`));
  return table(['时间','操作','对象编号','原因'],rows.map(row=>`<tr><td>${date(row.created_at)}</td><td>${h(actionLabels[row.action]||row.action)}</td><td>#${row.target_id}</td><td class="cell-note">${h(row.reason)}</td></tr>`));
}

export async function admin(section='overview',params=new URLSearchParams(),signal) {
  if(!needLogin())return {html:''};
  if(state.user.role!=='admin')throw new Error('需要管理员权限。');
  if(!sections.some(([key])=>key===section))throw new Error('管理页面不存在。');
  const fetch=path=>api(path,{signal});
  let content,rows=[];
  if(section==='overview'||section==='statistics'){
    const days=section==='statistics'&&params.get('days')==='7'?7:30;
    const {data}=await fetch('/admin/statistics?days='+days);
    content=section==='overview'?overview(data):statistics(data);
  }else{
    const results=await fetch('/admin/'+section+'?'+params);
    rows=results.data;
    const showHistory=section==='items'&&/^[1-9]\d*$/.test(params.get('history')||'');
    const history=showHistory?(await fetch(`/admin/items/${params.get('history')}/history?${new URLSearchParams({page:params.get('history_page')||'1'})}`)):null;
    const toolbar=section==='announcements'?action('admin-announcement',0,'发布公告'):filters(section,params);
    content=(history?auditHistory(history,params):'')+`<section class="panel">${toolbar}
      ${rows.length?recordsTable(section,rows,params):empty('暂无相关记录','可以调整筛选条件。',null)}
      ${pager(results.pagination,'#/admin/'+section+'?'+params)}</section>`;
  }
  const title=sections.find(([key])=>key===section)[1];
  return {html:`<div class="page-container">${heading('管理后台',title)}<div class="admin-layout"><nav class="side-nav" aria-label="后台导航">${sections.map(([key,name])=>`<a class="${key===section?'active':''}" ${key===section?'aria-current="page"':''} href="#/admin/${key}">${name}</a>`).join('')}</nav><div class="admin-content">${content}</div></div></div>`,mount(){
    records.clear();
    for(const row of rows)records.set(row.id,row);
    const form=document.querySelector('#admin-filter');
    if(form)form.onsubmit=event=>{
      event.preventDefault();
      const filter=new URLSearchParams([...new FormData(form)].filter(([,value])=>value.trim()));
      location.hash='#/admin/'+section+(filter.size?'?'+filter:'');
    };
  }};
}

