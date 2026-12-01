// Account-scoped management UI; only reads sanitized exports, never replays requests.
function openCaptureConsole(account){
 const dialog=document.createElement('dialog');dialog.className='capture-console';dialog.setAttribute('aria-label','请求采样 · '+(account.label||account.slug));
 const host=document.querySelector('#accounts').parentElement;host.append(dialog);
 const heading=text(dialog,'div','','capture-heading');text(heading,'h2','请求采样');const close=text(heading,'button','关闭','secondary');close.type='button';
 text(dialog,'p',account.label||account.slug,'help');
 text(dialog,'p','只记录此账号 Go 执行器的 HTTP 请求与返回，不含浏览器、TLS 握手和网络探测。页面预览脱敏；下载保留原始请求与返回。原始加密样本留在账号容器内。','help');
 const controls=text(dialog,'div','','capture-controls');const label=text(controls,'label','采集请求数量 ');const duration=text(label,'input','');duration.type='number';duration.min='1';duration.max='1000';duration.step='1';duration.value='1';duration.setAttribute('aria-label','采集请求数量');
 const consentLabel=text(dialog,'label','','capture-consent');const consent=document.createElement('input');consent.type='checkbox';consentLabel.append(consent);text(consentLabel,'span','确认保存指定数量的此账号请求与返回，原始内容可能包含业务文本。');
 const start=text(controls,'button','开始采样'),stop=text(controls,'button','停止采样','secondary'),reload=text(controls,'button','刷新列表','secondary'),prune=text(controls,'button','清理样本','secondary');
 prune.title='清理本页 HTTP 样本及导出缓存，只保留最新一条；请先停止采样并等待在途请求结束。';
 const state=text(dialog,'p','正在读取采样状态…','capture-state');state.setAttribute('role','status');
 text(dialog,'p','达到数量或手动停止后不再接收新样本，已开始的回复继续保存。一条模型请求或一次用量刷新操作计一组，组内重试和流式分片不重复计数。用量刷新原有留样独立保留。关闭页面不会停止采样。','help');
 const feedback=text(dialog,'p','','capture-feedback');feedback.setAttribute('role','status');
 const layout=text(dialog,'div','','capture-layout'),list=text(layout,'section','','capture-list'),viewer=text(layout,'section','','capture-viewer');list.setAttribute('aria-label','样本列表');viewer.setAttribute('aria-label','脱敏样本详情');
 text(viewer,'p','选择一条样本查看请求头、请求体、返回及阶段差异。','help');
 let busy=false,windowState=null,clockOffset=0,next=null,lastSample=null,closed=false,pollTimer=null,pollPromise=null,pollEpoch=0;
 const rows=new Map();text(list,'h3','已记录样本');
 const empty=text(list,'p','暂无样本。开启后等待你的正常请求；此页面不会自动调用账号。','help');
 const more=text(list,'button','加载更多','capture-more secondary');more.hidden=true;
 const historyLimit=text(list,'p','只列出最近一部分归档；较早原始记录未删除。','capture-history-limit help');historyLimit.hidden=true;
 more.onclick=()=>run(async()=>listing(await api('capture-list',{offset:next}),true));
 function active(){return !!windowState&&(windowState.mode==='count'?windowState.enabled&&windowState.claimed<windowState.request_limit:windowState.enabled&&windowState.expires>Date.now()/1000+clockOffset);}
 function setText(node,value){if(node.textContent!==value)node.textContent=value;}
 function setHidden(node,value){if(node.hidden!==value)node.hidden=value;}
 const errors={capture_cleanup_active:'请先停止采样，再清理历史样本。',capture_cleanup_busy:'此账号仍有请求、刷新或授权进行中，请结束后再清理。',account_busy:'此账号仍有操作进行中，请稍后再清理。',capture_cleanup_state_unknown:'无法确认账号空闲，未清理样本。',capture_cleanup_unsafe:'样本目录校验未通过，未开始清理。',capture_cleanup_too_large:'历史样本过多，需要分批维护，未开始清理。',capture_download_busy:'同时准备下载的文件较多，请稍后重试。',capture_download_expired:'原始下载准备已过期，请重新点击下载。',capture_count_upgrade_required:'账号执行器尚未支持按数量采样，需要先更新；此次没有开启采样。',capture_busy:'此账号正在处理另一个采样操作，请稍后重试。',capture_container_unavailable:'账号容器不可用，无法确认采样开关。',capture_not_ready_or_unreadable:'样本尚未完成归档或无法通过校验，请稍后刷新；未显示旧样本冒充本次结果。',capture_export_too_large:'样本超出此页面 16 MiB 的导出上限，原始加密记录未删除。',capture_sample_changed:'下载期间样本已更新，请重新打开样本。',capture_sample_not_exported:'请先重新打开样本生成脱敏导出。',account_maintenance:'账号正在维护，请完成后重试。',capture_write_unconfirmed:'采样设置未能确认，请刷新读取实际状态。'};
 function tick(){
  if(!windowState){state.textContent='采样状态未确认';start.disabled=true;stop.disabled=busy;prune.disabled=true;return;}
  const enabled=active();
  const progress=windowState.mode==='count'?'已纳入 '+windowState.claimed+' / '+windowState.request_limit+' 组请求':'';
  setText(state,enabled?(windowState.mode==='count'?'采样中 · '+progress:'旧版限时采样仍开启，请先停止'):windowState.stop_reason==='count_reached'?'已达到数量，自动停止 · '+progress:windowState.stop_reason==='manual'?'已手动停止 · '+progress:'采样已关闭');
  state.className='capture-state '+(enabled?'status-ok':'help');start.disabled=busy||!consent.checked||enabled;stop.disabled=busy||!enabled;duration.disabled=busy||enabled;reload.disabled=busy;prune.disabled=busy||enabled;

 }
 function observe(data){windowState=data.window;clockOffset=(data.observed_at||Date.now()/1000)-Date.now()/1000;tick();}
 async function api(action,params={}){
  const r=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json','X-Offline-View':sessionStorage.getItem('native-refresh-view')},body:JSON.stringify({action,slug:account.slug,...params})});
  let data;try{data=await r.json();}catch{throw Error('服务返回异常，请重新读取状态。');}
  if(!r.ok)throw Error(errors[data.error]||'采样操作未完成，请重试；不会发起上游请求。');return data;
 }
 function pausePolling(){clearTimeout(pollTimer);pollTimer=null;pollEpoch++;}
 function schedulePoll(){
  clearTimeout(pollTimer);pollTimer=null;
  if(closed||busy||pollPromise||!active())return;
  pollTimer=setTimeout(()=>{
   pollTimer=null;if(closed||busy||!active()){tick();return;}
   const epoch=pollEpoch;
   pollPromise=(async()=>{try{const data=await api('capture-list',{offset:0});if(!closed&&epoch===pollEpoch){listing(data,false,true);if(feedback.dataset.pollError){feedback.textContent='';delete feedback.dataset.pollError;}}}catch(e){if(!closed&&epoch===pollEpoch){setText(feedback,'自动检查失败，可点击刷新列表重试。');feedback.className='capture-feedback status-bad';feedback.dataset.pollError='1';}}})().finally(()=>{pollPromise=null;schedulePoll();});
  },3000);
 }
 async function run(fn){if(busy||closed)return;busy=true;pausePolling();tick();feedback.textContent='正在处理…';delete feedback.dataset.pollError;try{if(pollPromise)await pollPromise;if(closed)return;const message=await fn();if(!closed)feedback.textContent=typeof message==='string'?message:'';}catch(e){if(!closed){feedback.textContent=e.message;feedback.className='capture-feedback status-bad';if(!lastSample){viewer.replaceChildren();text(viewer,'p',e.message,'status-bad');}}}finally{busy=false;if(!closed){tick();schedulePoll();}}}
 function listing(data,append=false,background=false){
  if(closed)return;observe(data);
  const scroll=list.scrollTop,dialogScroll=dialog.scrollTop,anchor=[...rows.values()].map(x=>x.node).find(n=>n.getBoundingClientRect().bottom>list.getBoundingClientRect().top);
  const anchorTop=anchor?.getBoundingClientRect().top;let added=false;
  if(!append&&!background){const ids=new Set((data.samples||[]).map(x=>x.sample_id));for(const [id,row] of rows)if(!ids.has(id)){row.node.remove();rows.delete(id);}}
  for(const item of data.samples||[]){
   let entry=rows.get(item.sample_id);
   if(!entry){const row=document.createElement('button');row.className='sample-item secondary';row.type='button';row.dataset.sampleId=item.sample_id;
    text(row,'strong',item.sample_id.slice(0,8)+' · '+item.sample_id.slice(-4));const date=text(row,'span','','help'),path=text(row,'span','','sample-path'),status=text(row,'small','','sample-state');
    row.onclick=()=>run(()=>loadSample(item.sample_id));entry={node:row,date,path,status};rows.set(item.sample_id,entry);added=true;}
   entry.item=item;setText(entry.date,new Date(item.created_at*1000).toLocaleString());
   const fingerprint=JSON.stringify([item.review||null,item.sealed_files_present]);
   if(entry.fingerprint!==fingerprint){setText(entry.path,item.review?.path||'点击生成脱敏详情');const c=item.review?.complete;setText(entry.status,c?(c.request&&c.response?'HTTP 归档完整':'HTTP 归档不完整'):item.sealed_files_present?'待校验':'归档文件尚未齐备');entry.status.className='sample-state '+(c?.request&&c?.response?'status-ok':'help');entry.fingerprint=fingerprint;}
  }
  const ordered=[...rows.values()].sort((a,b)=>b.item.created_at-a.item.created_at||b.item.sample_id.localeCompare(a.item.sample_id));
  let before=empty;for(const row of ordered){if(before.nextElementSibling!==row.node)list.insertBefore(row.node,before.nextElementSibling);before=row.node;}
  setHidden(empty,rows.size>0);if(!background||added)next=data.next_offset;
  setHidden(more,next===null||next===undefined);setHidden(historyLimit,!data.history_limited);
  list.scrollTop=scroll;dialog.scrollTop=dialogScroll;
  if(scroll>0&&anchor?.isConnected)list.scrollTop+=anchor.getBoundingClientRect().top-anchorTop;
 }
 async function loadSample(id){
  lastSample=null;viewer.replaceChildren();text(viewer,'p','正在校验并生成脱敏样本…','help');
  const result=await readExport(id,'capture-prepare','capture-read');if(!result)return;const {blob,raw}=result;
  const sample=JSON.parse(raw);if(sample.sample_id!==id||sample.source!=='captured_then_sanitized')throw Error('样本关联校验失败。');
  lastSample={sample,blob};const row=[...list.querySelectorAll('.sample-item')].find(e=>e.dataset.sampleId===id);if(row){row.querySelector('.sample-path').textContent=sample.request?.path||'未知端点';const state=row.querySelector('.sample-state'),ok=sample.completeness?.request&&sample.completeness?.response;state.textContent=ok?'HTTP 归档完整':'HTTP 归档不完整';state.className='sample-state '+(ok?'status-ok':'help');}renderSample(sample);
 }
 async function readExport(id,prepareAction,readAction){
  const prepared=await api(prepareAction,{sample_id:id}),parts=[];let offset=0;
  if(!Number.isInteger(prepared.bytes)||prepared.bytes<0||prepared.bytes>16*1024*1024)throw Error('导出大小异常。');
  do{
   if(closed)return;
   const chunk=await api(readAction,{sample_id:id,offset,sha256:prepared.sha256});
   if(chunk.offset!==offset||chunk.total!==prepared.bytes||chunk.sha256!==prepared.sha256)throw Error('下载校验失败，请重新读取。');
   const bytes=Uint8Array.from(atob(chunk.data),c=>c.charCodeAt(0));parts.push(bytes);const end=offset+bytes.length;
   if(end>prepared.bytes||chunk.next_offset!==null&&(chunk.next_offset!==end||end<=offset))throw Error('下载分块异常。');
   if(chunk.next_offset===null&&end!==prepared.bytes)throw Error('下载尚未完整结束。');offset=chunk.next_offset;
   feedback.textContent='读取样本 '+Math.min(end,prepared.bytes)+' / '+prepared.bytes+' 字节';
  }while(offset!==null);
  if(closed)return;
  const blob=new Blob(parts,{type:'application/json'}),raw=await blob.text();
  // HTTP pages may lack SubtleCrypto; each chunk is still tied to one server digest.
  if(globalThis.crypto?.subtle){const hash=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await blob.arrayBuffer())),b=>b.toString(16).padStart(2,'0')).join('');if(hash!==prepared.sha256)throw Error('样本摘要校验失败。');}
  return {blob,raw};
 }
 function code(parent,value){const raw=JSON.stringify(value??null,null,2),pre=text(parent,'pre',raw.length>120000?raw.slice(0,120000)+'\n…预览已截断，可下载完整原始 JSON（不脱敏）。':raw);pre.tabIndex=0;}
 function table(parent,heads,rows){const wrap=text(parent,'div','','capture-table'),t=text(wrap,'table',''),tr=text(text(t,'thead',''),'tr','');heads.forEach(h=>text(tr,'th',h));const body=text(t,'tbody','');for(const row of rows){const tr=text(body,'tr','');row.forEach(v=>text(tr,'td',v));}}
 function renderSample(s){
  viewer.replaceChildren();text(viewer,'h3',(s.request?.method||'')+' '+(s.request?.path||'未知端点'));
  const complete=s.completeness?.request&&s.completeness?.response;
  text(viewer,'p','HTTP '+(s.response?.status??'未记录')+' · '+(complete?'请求与返回归档完整':'归档不完整或结束未确认'),complete?'status-ok':'status-bad');
  text(viewer,'p','默认显示脱敏预览；请求体和返回页签可点击查看原始正文。HTTP 归档完整也不代表客户端已完整收到。','help');
  text(viewer,'p','下载不脱敏，可能包含访问令牌、Cookie、账号标识及业务内容，请妥善保存。','help');
  const download=text(viewer,'button','下载完整原始 JSON','secondary');download.onclick=()=>run(async()=>{
   const result=await readExport(s.sample_id,'capture-raw-prepare','capture-raw-read');if(!result||closed)return;
   const original=JSON.parse(result.raw);if(original.source!=='captured_original'||original.redacted!==false||original.sample_id!==s.sample_id)throw Error('原始样本关联校验失败。');
   const url=URL.createObjectURL(result.blob),a=document.createElement('a');a.href=url;a.download='cpa-original-'+s.sample_id+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
  });
  const nav=text(viewer,'div','','capture-tabs');nav.setAttribute('role','tablist');const content=text(viewer,'div','','capture-tab-content');content.setAttribute('role','tabpanel');
  const tabs=[['headers','请求头'],['request','请求体'],['response','返回'],['provenance','阶段对比'],['integrity','完整性']];
  function bodyView(parent,side){
   const toggle=text(parent,'button','查看原始正文','secondary'),box=text(parent,'div','','capture-body');let revealed=false;
   toggle.title='只读取已采集的正文，不发送模型请求。正文不脱敏，可能含业务或账号信息。';
   function sanitized(){revealed=false;toggle.textContent='查看原始正文';box.replaceChildren();code(box,s[side]?.body);}
   sanitized();
   toggle.onclick=()=>{if(busy)return;if(revealed){sanitized();return;}run(async()=>{
    const result=await readExport(s.sample_id,'capture-body-prepare','capture-body-read');
    if(!result||closed||!box.isConnected||lastSample?.sample.sample_id!==s.sample_id)return;
    const data=JSON.parse(result.raw);if(data.source!=='captured_original_bodies'||data.redacted!==false||data.sample_id!==s.sample_id)throw Error('原始正文关联校验失败。');
    const body=data[side];box.replaceChildren();revealed=true;toggle.textContent='切回脱敏预览';
    if(!body?.available){const reasons={body_preview_too_large:'解码后正文超过 4 MiB 页面预览上限',decoded_body_too_large:'解码后正文超过 4 MiB 页面预览上限',body_not_utf8:'正文是二进制或非 UTF-8 文本',body_encoding_unavailable:'当前环境缺少此压缩格式的解码器',body_encoding_unsupported:'尚不支持此压缩格式',body_decode_failed:'正文解码失败，可能是压缩数据不完整'};text(box,'p',(reasons[body?.reason]||'原始正文暂时无法显示')+'。可下载完整原始 JSON 查看已保存的字节。','status-bad');return;}
    text(box,'p','原始正文 · '+body.decoded_bytes+' 字节'+(body.content_encoding!=='identity'?' · 已解压 '+body.content_encoding:'')+' · 不脱敏','help');
    if(!body.complete)text(box,'p','此正文采样未确认完整，下面仅显示已保存的内容。','status-bad');
    if(!body.text){text(box,'p','这条 HTTP 记录的正文为空；GET 查询通常没有请求正文。','help');return;}
    const limit=120000,pre=text(box,'pre',body.text.length>limit?body.text.slice(0,limit)+'\n…正文较长，点击下方按钮显示全部。':body.text);pre.tabIndex=0;
    if(body.text.length>limit){const all=text(box,'button','显示全部正文（'+body.text.length+' 字符）','secondary');all.onclick=()=>{pre.textContent=body.text;all.remove();};}
   });};
  }
  function select(key){
   for(const b of nav.children){b.setAttribute('aria-selected',String(b.dataset.key===key));b.tabIndex=b.dataset.key===key?0:-1;}
   content.setAttribute('aria-labelledby','capture-tab-'+key);content.replaceChildren();
   if(key==='headers'){
    const h=s.header_comparison||{};
    text(content,'p','覆盖前指执行器最终请求头规则应用之前，不代表原始客户端或 NewAPI 入口。','help');
    if(!h.available)text(content,'p','历史样本未记录覆盖前后快照；只显示实际留存的最终发送头。','help');
    const maps=[h.before_headers,h.after_policy_headers,s.request?.headers].map(rows=>{const out={};for(const r of rows||[])(out[r.name.toLowerCase()]??=[]).push(...r.values);return out;});
    const names=[...new Set(maps.flatMap(x=>Object.keys(x)))].sort();
    table(content,['请求头','覆盖前','覆盖后','最终发送'],names.map(n=>[n,...maps.map((m,i)=>!h.available&&i<2?'未记录':m[n]?.join('\n')??'未发送')]));
   }else if(key==='request'){
    text(content,'p','最终发出的请求体','help');bodyView(content,'request');
   }else if(key==='response'){
    text(content,'h4','返回请求头');code(content,s.response?.headers);text(content,'h4','返回内容');bodyView(content,'response');if(s.response?.trailers?.length){text(content,'h4','尾部字段');code(content,s.response.trailers);}
   }else if(key==='provenance'){
    const p=s.field_provenance||{};
    text(content,'p','观察边界：容器入口 → 原生 CPA 处理后 → 最终发送。没有独立采集客户端或 NewAPI 的入口，不能据此认定字段最初由谁添加。','help');
    if(!p.available)text(content,'p','此样本没有完整的阶段快照：'+(p.reason||'未记录'),'help');
    for(const [name,value] of [['容器入口',p.stages?.worker_ingress],['原生 CPA 处理后',p.stages?.native_prepared],['入口 → 原生处理变化',p.worker_to_native],['原生处理 → 最终发送变化',p.native_to_wire],['回传记录',p.worker_return]]){const box=text(content,'details','');text(box,'summary',name);code(box,value??{status:'未记录'});}
   }else{code(content,{completeness:s.completeness,response_review:s.response_review,http_end_reason:s.http_end_reason,capture_policy:s.capture_policy,export_policy:s.export_policy});}
  }
  for(const [key,title] of tabs){const b=text(nav,'button',title,'secondary');b.id='capture-tab-'+key;b.dataset.key=key;b.setAttribute('role','tab');b.onclick=()=>select(key);b.onkeydown=e=>{const i=tabs.findIndex(x=>x[0]===key);let n;if(e.key==='ArrowRight')n=(i+1)%tabs.length;if(e.key==='ArrowLeft')n=(i+tabs.length-1)%tabs.length;if(n!==undefined){e.preventDefault();select(tabs[n][0]);nav.children[n].focus();}};}select('headers');
 }
 prune.onclick=()=>{if(busy||closed)return;if(!confirm('清理此账号的历史 HTTP 样本及其导出缓存，只保留列表中最新的一条。删除后无法恢复，请先下载需要的样本。不会清理账号凭据、环境或备份。确定清理吗？'))return;run(async()=>{
  const result=await api('capture-prune',{confirm:true,keep_latest:1});lastSample=null;viewer.replaceChildren();text(viewer,'p','历史样本已清理，请选择保留的样本查看。','help');
  for(const [id,row] of rows)if(id!==result.kept_sample_id){row.node.remove();rows.delete(id);}
  listing(await api('capture-list',{offset:0}));return '已清理 '+result.deleted+' 条样本，'+(result.retained?'保留最新 1 条。':'当前没有样本。');
 });};
 consent.onchange=tick;
 start.onclick=()=>run(async()=>{if(!consent.checked)return;const count=Number(duration.value);if(!Number.isInteger(count)||count<1||count>1000)throw Error('请输入 1 到 1000 之间的整数。');try{observe(await api('capture-set',{enabled:true,request_limit:Number(duration.value)||1}));consent.checked=false;}catch(e){windowState=null;throw e;}});
 stop.onclick=()=>run(async()=>{try{observe(await api('capture-set',{enabled:false,request_limit:windowState?.request_limit||1}));}catch(e){windowState=null;throw e;}});
 reload.onclick=()=>run(async()=>listing(await api('capture-list',{offset:0})));
 const finish=()=>{if(closed)return;closed=true;pausePolling();lastSample=null;dialog.close();dialog.remove();[...document.querySelectorAll('[data-focus-id]')].find(e=>e.dataset.focusId===account.slug+':capture')?.focus();};
 close.onclick=finish;dialog.addEventListener('cancel',e=>{e.preventDefault();finish();});if(typeof controller!=='undefined')controller.signal.addEventListener('abort',finish,{once:true});
 dialog.showModal();run(async()=>listing(await api('capture-list',{offset:0})));
}
