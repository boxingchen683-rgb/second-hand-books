import {api, state, needLogin} from './api.js';
import {h, heading, options, toast} from './ui.js';

const IMAGE_LIMIT=6;

export async function publish(identifier,signal) {
  if(!needLogin())return {html:''};
  const item=identifier?(await api('/items/'+identifier,{signal})).data:null;
  if(item && item.seller.id!==state.user.id)throw new Error('只能编辑自己发布的商品。');
  const specs=item?.specifications||{};
  let draftId=item?.id, auditState=item?.audit_status;
  let busy=false, uploading=false, dirty=false;
  const uploads=(item?.images||[]).map(image=>({image}));
  const html=`<div class="page-container"><div class="form-page">${heading('',item?'编辑闲置物品':'发布闲置')}
    ${item?.audit_reason?`<p class="audit-note">审核说明 · ${h(item.audit_reason)}</p>`:''}
    <form class="panel" id="publish-form"><div class="form-grid">
    <div class="span-two"><label class="form-label" for="item-title">物品名称</label><input id="item-title" name="title" class="form-control" required minlength="2" maxlength="100" value="${h(item?.title)}" placeholder="如：同济《高等数学》第八版上下册"></div>
    <div><label class="form-label" for="item-category">物品分类</label><select id="item-category" name="category_id" class="form-select" required>${options(state.meta.categories,item?.category_id)}</select></div>
    <div><label class="form-label" for="item-campus">所在校区</label><select id="item-campus" name="campus_id" class="form-select" required>${options(state.meta.campuses,item?.campus_id||state.user.campus_id)}</select></div>
    <fieldset class="span-two form-grid" data-spec-kind="book" hidden disabled>
      <div><label class="form-label" for="item-edition">教材版次 <small>选填</small></label><input id="item-edition" class="form-control" maxlength="40" value="${h(specs.edition)}" placeholder="如：第八版"></div>
      <div><label class="form-label" for="item-isbn">ISBN <small>选填</small></label><textarea id="item-isbn" class="form-control" rows="2" maxlength="180" aria-describedby="isbn-help">${h(specs.isbns?.join('\n'))}</textarea><p id="isbn-help" class="form-help">多册书号可换行填写，也可用逗号分隔。</p></div>
    </fieldset>
    <fieldset class="span-two" data-spec-kind="electronics" hidden disabled><label class="form-label" for="item-model">数码型号 <small>选填</small></label><input id="item-model" class="form-control" maxlength="60" value="${h(specs.model)}" placeholder="如：WH-1000XM3"></fieldset>
    <div><label class="form-label" for="item-price">转让价格（元）</label><input id="item-price" name="price" class="form-control" required type="number" min="0.01" max="99999999" step="0.01" value="${h(item?.price)}"></div>
    <div><label class="form-label" for="item-condition">使用成色</label><select id="item-condition" name="condition" class="form-select" required>${state.meta.conditions.map(x=>`<option ${item?.condition===x?'selected':''}>${h(x)}</option>`).join('')}</select></div>
    <div class="span-two"><label class="form-label" for="item-description">详细描述</label><textarea id="item-description" name="description" class="form-control" rows="5" required minlength="10" maxlength="3000" placeholder="填写使用情况、配件及已知缺陷，至少 10 字。">${h(item?.description)}</textarea></div>
    <div class="span-two"><label class="form-label" for="item-images">实物照片</label><input id="item-images" class="form-control" type="file" accept="image/jpeg,image/png,image/webp" multiple aria-describedby="photo-help"><p class="form-help" id="photo-help">最多 6 张，每张 5 MB 以内。按所选顺序显示，第一张作为封面。</p><ul class="upload-preview photo-queue" id="upload-preview" aria-live="polite"></ul><p class="form-error" id="upload-error" role="alert"></p></div>
    <div class="span-two"><label class="form-label" for="item-meetup">建议面交地点</label><input id="item-meetup" name="meetup_location" class="form-control" required minlength="2" maxlength="120" value="${h(item?.meetup_location)}" placeholder="如：图书馆正门"></div>
    </div><p class="form-help">修改已经公开的商品后，需要重新审核。</p><p class="form-error" id="publish-error" role="alert"></p>
    <div class="dialog-actions publish-actions"><a class="text-button" href="#/selling">我的发布</a><button class="btn btn-light" type="submit" value="draft">保存草稿</button><button class="btn btn-primary" type="submit" value="submit">提交审核</button></div></form></div></div>`;
  return {html,canLeave:()=>!(dirty||busy||uploading)||window.confirm('表单有尚未完成的修改或操作，确定离开吗？'),mount({replaceHash}={}) {
    const form=document.querySelector('#publish-form');
    const preview=document.querySelector('#upload-preview');
    const picker=document.querySelector('#item-images');
    const errorLabel=document.querySelector('#publish-error');
    const uploadError=document.querySelector('#upload-error');
    const controls=form.querySelectorAll('button[type=submit]');
    const fields=form.querySelector('.form-grid');
    const specFields=[...form.querySelectorAll('[data-spec-kind]')];
    const category=document.querySelector('#item-category');
    const edition=document.querySelector('#item-edition');
    const isbn=document.querySelector('#item-isbn');
    const model=document.querySelector('#item-model');
    const specKind=()=>state.meta.categories.find(row=>String(row.id)===category.value)?.spec_kind;
    function showSpecFields(){
      for(const group of specFields)group.hidden=group.disabled=group.dataset.specKind!==specKind();
    }
    const payload=()=>{
      const fields=Object.fromEntries(new FormData(form));
      const kind=specKind();
      const specifications=kind==='book'?{
        edition:edition.value.trim(),
        isbns:isbn.value.split(/[\n,，;；]+/).map(value=>value.trim()).filter(Boolean),
      }:kind==='electronics'?{model:model.value.trim()}:null;
      return {...fields,category_id:Number(fields.category_id),campus_id:Number(fields.campus_id),
        specifications,image_ids:uploads.flatMap(row=>row.image?[row.image.id]:[])};
    };
    let saved=JSON.stringify(payload());
    const markDirty=()=>{dirty=JSON.stringify(payload())!==saved || uploads.some(row=>!row.image);};
    const updateControls=()=>{
      for(const control of controls)control.disabled=busy||uploading;
      picker.disabled=busy||uploading;
      fields.inert=busy;
      preview.setAttribute('aria-busy',String(uploading));
    };
    function draw(){
      preview.innerHTML=uploads.map((row,index)=>`<li>${row.image?`<img src="${h(row.image.url)}" alt="第 ${index+1} 张商品照片">`:
        `<span class="upload-name">${h(row.file.name)}</span><span class="upload-state">${h(row.error||'正在上传…')}</span>`}
        <div class="photo-controls">${row.error?`<button class="text-button" type="button" data-retry-image="${index}">重试</button>`:''}
        <button class="text-button" type="button" data-remove-image="${index}" aria-label="移除第 ${index+1} 张图片" ${uploading||busy?'disabled':''}>移除</button></div></li>`).join('');
      updateControls();
    }
    async function send(row,signal){
      row.error='';
      draw();
      try {
        const file=new FormData();
        file.append('file',row.file);
        row.image=(await api('/images',{method:'POST',file,signal})).data;
      } catch(error) {
        row.error=error.message;
      }
      if(form.isConnected)draw();
    }
    async function sendRows(rows){
      uploading=true;
      try {
        for(const row of rows){
          if(signal?.aborted)break;
          await send(row,signal);
        }
      } finally {
        uploading=false;
        if(form.isConnected){draw();markDirty();}
      }
    }
    picker.onchange=()=>{
      const files=[...picker.files].map(file=>({file}));
      picker.value='';
      if(busy||uploading||!files.length)return;
      if(uploads.length+files.length>IMAGE_LIMIT){
        uploadError.textContent='每件商品最多 6 张图片。请减少所选图片。';
        return;
      }
      uploadError.textContent='';
      uploads.push(...files);
      markDirty();
      sendRows(files);
    };
    preview.onclick=event=>{
      if(busy||uploading)return;
      const remove=event.target.closest('[data-remove-image]');
      const retry=event.target.closest('[data-retry-image]');
      if(remove){uploads.splice(Number(remove.dataset.removeImage),1);draw();markDirty();}
      if(retry)sendRows([uploads[Number(retry.dataset.retryImage)]]);
    };
    // Retain the first successful save and its URL even if a subsequent submit fails.
    form.onsubmit=async event=>{
      event.preventDefault();
      if(busy||uploading)return;
      const submit=event.submitter?.value!=='draft';
      if(uploads.some(row=>!row.image)){
        errorLabel.textContent='请重试或移除失败的图片，再保存。';
        return;
      }
      const data=payload(), current=JSON.stringify(data);
      busy=true;
      draw();
      errorLabel.textContent='';
      try {
        if(!draftId || current!==saved || auditState==='approved' || (!submit && auditState!=='draft')){
          const {data:item}=await api(draftId?'/items/'+draftId:'/items',{method:draftId?'PATCH':'POST',data,signal});
          if(!form.isConnected)return;
          draftId=item.id;
          auditState='draft';
          saved=current;
          markDirty();
          replaceHash?.('#/publish/'+draftId);
        }
        if(submit)await api(`/items/${draftId}/submit`,{method:'POST',signal});
        if(!form.isConnected)return;
        busy=false;
        toast(submit?'商品已提交审核':'草稿已保存');
        location.hash='#/selling';
      } catch(error) {
        if(form.isConnected)errorLabel.textContent=submit&&draftId&&current===saved
          ?'草稿已保存，审核提交未完成。可直接重试。'+error.message:error.message;
      } finally {
        busy=false;
        if(form.isConnected)draw();
      }
    };
    form.oninput=markDirty;
    category.onchange=()=>{showSpecFields();markDirty();};
    showSpecFields();
    draw();
    const beforeUnload=event=>{
      if(dirty||busy||uploading){event.preventDefault();event.returnValue='';}
    };
    window.addEventListener('beforeunload',beforeUnload);
    return ()=>window.removeEventListener('beforeunload',beforeUnload);
  }};
}

