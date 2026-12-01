// Separate controls use the native management session; no account secrets are stored here.
(()=>{
 const panel=document.querySelector('#codex-management');if(!panel)return;
 const status=panel.querySelector('[data-status]'),proxies=panel.querySelector('[data-proxies]'),accounts=panel.querySelector('[data-accounts]'),select=panel.querySelector('[data-binding]');
 let busy=false,loaded=false;
 const element=(tag,text,parent)=>{const e=document.createElement(tag);if(text!==undefined)e.textContent=text;parent?.append(e);return e;};
 const errors={socks_endpoint_not_in_installation_policy:'此 SOCKS 地址或端口不在主机允许列表中。请先更新 Codex 桥接器的出口策略；不会放宽 Claude 的网络限制。',socks_requires_literal_ip_port_and_valid_limit:'请填写有效的 SOCKS IP 地址、端口和连接上限。',proxy_store_write_failed:'代理保存失败，请检查 Codex 服务的数据目录权限。'};
 async function request(path,method='GET',body){const r=await fetch('/codex/'+path,{method,...(body?{body:JSON.stringify(body)}:{})});const v=await r.json();if(!r.ok)throw Error(errors[v.error]||v.error||'操作失败');return v;}
 async function action(fn){if(busy)return;busy=true;status.textContent='正在处理…';try{await fn();}catch(e){status.textContent=e.message;}finally{busy=false;}}
 async function refresh(){
  const a=await request('accounts');
  if(!a.enabled){status.textContent='此版本尚未启用 Codex SOCKS 服务，Claude 保持原有运行方式。';return;}
  const p=await request('proxies');
  const prior=select.value;select.replaceChildren();proxies.replaceChildren();accounts.replaceChildren();
  for(const row of p.proxies){
   if(row.enabled&&row.allowed_by_installation!==false){const option=element('option',row.id+' · '+row.endpoint,select);option.value=row.reference;}
   const box=element('div',undefined,proxies);box.className='codex-row';
   element('span',row.id+' · '+row.endpoint+' · '+(row.allowed_by_installation===false?'主机策略未放行':row.enabled?'已启用':'已停用')+' · 连接 '+row.active_connections+'/'+row.max_connections,box);
   const edit=element('button','编辑',box);edit.type='button';edit.className='secondary';edit.onclick=()=>{const f=panel.querySelector('form');f.elements.id.value=row.id;f.elements.url.value='';f.elements.url.placeholder='留空保留已保存的地址与密码';f.elements.limit.value=row.max_connections;f.elements.enabled.checked=row.enabled;f.elements.id.focus();};
   const button=element('button',row.enabled?'停用':'启用',box);button.type='button';button.className='secondary';button.onclick=()=>{if(!window.confirm('修改会关闭使用此代理的 Codex 连接；Claude 的配置不会改变。确认继续？'))return;action(async()=>{await request('proxies','PUT',{id:row.id,enabled:!row.enabled,max_connections:row.max_connections});await refresh();});};
   const remove=element('button','删除',box);remove.type='button';remove.className='secondary';remove.onclick=()=>{if(!window.confirm('删除后，绑定此代理的 Codex 账号将无法联网。确认删除？'))return;action(async()=>{await request('proxies','DELETE',{id:row.id});await refresh();});};
  }
  if([...select.options].some(x=>x.value===prior))select.value=prior;
  for(const row of a.accounts){
   const box=element('div',undefined,accounts);box.className='codex-row';
   element('span',(row.email||row.name)+' · '+(row.plan_type||'档位未报告')+' · SOCKS '+(row.proxy_id||'未绑定')+' · '+(row.disabled?'已停用':row.status),box);
   const toggle=element('button',row.disabled?'启用':'停用',box);toggle.type='button';toggle.className='secondary';toggle.onclick=()=>action(async()=>{await request('accounts/status','PATCH',{name:row.name,disabled:!row.disabled});await refresh();});
   if(row.disabled){const bind=element('button','绑定当前所选代理',box);bind.type='button';bind.className='secondary';bind.onclick=()=>action(async()=>{if(!select.value)throw Error('请先选择 SOCKS');await request('accounts/binding','PATCH',{name:row.name,proxy_url:select.value});await refresh();});}
  }
  if(!a.accounts.length)element('p','暂无 Codex 账号',accounts);
  status.textContent='后台请求仅通过所绑定 SOCKS；此页面不会自动刷新额度或调用模型。';loaded=true;
 }
 panel.addEventListener('toggle',()=>{if(panel.open&&!loaded)action(refresh);});
 panel.querySelector('[data-refresh]').onclick=()=>action(refresh);
 panel.querySelector('form').onsubmit=event=>{event.preventDefault();const form=event.target;action(async()=>{if(!window.confirm('保存或修改代理会关闭其现有 Codex 连接；不会改动 Claude 账号代理。是否继续？'))return;await request('proxies','PUT',{id:form.elements.id.value.trim(),url:form.elements.url.value.trim(),enabled:form.elements.enabled.checked,max_connections:Number(form.elements.limit.value)});form.elements.url.value='';await refresh();});};
 panel.querySelector('[data-copy-claude]').onclick=()=>action(async()=>{
  const snapshot=await fetch('/snapshot').then(r=>{if(!r.ok)throw Error('读取 Claude 列表失败');return r.json();});
  const entries=snapshot.projects||[];const list=panel.querySelector('[data-claude-select]');list.replaceChildren();
  for(const p of entries){const option=element('option',p.identity?.email||p.label||p.slug,list);option.value=p.slug;}list.hidden=false;panel.querySelector('[data-import-claude]').hidden=false;
  status.textContent='选择一个 Claude 账号，只读取其 SOCKS 地址作为新记录，不会修改原账号。';
 });
 panel.querySelector('[data-import-claude]').onclick=()=>action(async()=>{const slug=panel.querySelector('[data-claude-select]').value;if(!slug)throw Error('请先选择账号');const r=await fetch('/action',{method:'POST',body:JSON.stringify({action:'proxy-view',slug})});const v=await r.json();if(!r.ok||!v.proxy_url)throw Error('未能读取代理');panel.querySelector('form').elements.url.value=v.proxy_url;status.textContent='地址已填入；请设置代理名称并保存。Claude 原配置不会改变。';});
 panel.querySelector('[data-authorize]').onclick=()=>action(async()=>{if(!select.value)throw Error('请先保存并选择可用 SOCKS');const v=await request('oauth','POST',{provider:'codex',proxy_url:select.value,is_webui:false});const link=panel.querySelector('[data-auth-link]');const url=new URL(v.url);if(url.protocol!=='https:'||url.hostname!=='auth.openai.com')throw Error('授权地址不符合预期');link.href=url.href;link.hidden=false;status.textContent='点击授权链接。完成后将浏览器地址栏中的回调地址粘贴到下方。浏览器网络需单独配置。';});
 panel.querySelector('[data-callback-submit]').onclick=()=>action(async()=>{const input=panel.querySelector('[data-callback]');const r=await fetch('/codex/callback',{method:'POST',body:JSON.stringify({provider:'codex',redirect_url:input.value.trim()})});const v=await r.json();if(!r.ok)throw Error(v.error||'回调未接受');input.value='';status.textContent='回调已提交。稍后点击“刷新列表”确认授权是否保存；未自动调用模型。';});
})();
