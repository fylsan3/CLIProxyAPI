(function accountConsole(session, theme, router) {
  'use strict';
  const nativeDocument = document;
  const host = nativeDocument.createElement('div');
  host.id = 'account-environments-app';
  host.dataset.uiRevision = 'accounts-ui24';
  const syncStatusTheme=()=>{host.dataset.stateTheme=nativeDocument.documentElement.dataset.theme==='dark'?'dark':'light';};
  syncStatusTheme();
  new MutationObserver(syncStatusTheme).observe(nativeDocument.documentElement,{attributes:true,attributeFilter:['data-theme']});
  const root = host.attachShadow({mode:'open'});
  nativeDocument.body.prepend(host);
  const bridgeStyle = nativeDocument.createElement('style');
  bridgeStyle.textContent = `#account-environments-app[hidden]{display:none!important}
    .main-content{position:relative}
    html[data-account-console] .main-content > :not(#account-environments-app){position:absolute!important;top:0;left:0;width:100%;visibility:hidden!important;pointer-events:none!important}
    html[data-account-console] .main-content > :not(#account-environments-app) *{visibility:hidden!important;pointer-events:none!important}
    html[data-account-console] .main-content{animation:none!important}
    html[data-account-console] .nav-item.active:not(#account-console-nav){background:transparent;box-shadow:none;border-color:transparent}
    .sidebar a[href="#/auth-files"],.sidebar a[href="#/oauth"]{display:none!important}
    #account-console-nav .nav-text{min-width:0}#account-console-nav .nav-label{white-space:normal}`;
  nativeDocument.head.append(bridgeStyle);
  let navigationSnapshot=null;
  function updateContainerNavigation(data){
    if(!data?.runtime_mode)return;
    navigationSnapshot={count:(data.projects||[]).length};
    const entry=nativeDocument.querySelector('.sidebar a[href="#/auth-files"]');
    if(!entry)return;
    const label=entry.querySelector('.nav-label'),badge=entry.querySelector('.nav-badge-sr-only');
    if(label&&label.textContent!=='账号凭证')label.textContent='账号凭证';
    const title='账号凭证：'+navigationSnapshot.count+' 个容器账号';
    if(entry.getAttribute('aria-label')!==title)entry.setAttribute('aria-label',title);
    if(entry.title!==title)entry.title=title;
    if(badge&&badge.textContent!==title)badge.textContent=title;
  }
  function mountNavigation() {
    const authenticated = session.getState().isAuthenticated;
    nativeDocument.documentElement.toggleAttribute('data-account-console', authenticated && isAccountPage());
    if (!authenticated) { navigationSnapshot=null; nativeDocument.getElementById('account-console-nav')?.remove(); return; }
    const reference = nativeDocument.querySelector('.sidebar a[href="#/auth-files"]');
    let entry = nativeDocument.getElementById('account-console-nav');
    if (reference && !entry) {
      entry = nativeDocument.createElement('a'); entry.id = 'account-console-nav'; entry.href = '/accounts.html#/';
      entry.title = '账号管理';
      entry.innerHTML = '<span class="nav-icon"><svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01M12 6.5h5M12 17.5h5"/></svg></span><span class="nav-text"><span class="nav-label">账号管理</span></span>';
      entry.addEventListener('click', e => { if(e.button||e.metaKey||e.ctrlKey||e.shiftKey||e.altKey)return; e.preventDefault();nativeDocument.querySelector('.sidebar-backdrop.visible')?.click();navigate('/accounts.html#/'); });
      reference.before(entry);
    }
    if (entry) { entry.className = 'nav-item' + (isAccountPage() ? ' active' : ''); if(isAccountPage())entry.setAttribute('aria-current','page');else entry.removeAttribute('aria-current'); }
    const container = nativeDocument.querySelector('.main-content');
    if (container && host.parentElement !== container) container.append(host);
    nativeDocument.title = isAccountPage() ? '账号管理 · CPA' : 'CPA';
    if(navigationSnapshot)updateContainerNavigation({runtime_mode:true,projects:Array(navigationSnapshot.count)});
    glassNavigation.schedule();
  }
  // One shared highlight follows the native router's selected entry.
const glassNavigation=(()=>{
 const doc=nativeDocument,reduced=matchMedia('(prefers-reduced-motion: reduce)');let sidebar,capsule,animation,resize,frame=0,lastKey='';
 const css=doc.createElement('style');css.textContent=`
 .sidebar.glass-navigation{isolation:isolate}
 .sidebar.glass-navigation .nav-item{position:relative;z-index:1}
 .sidebar.glass-navigation .nav-item.active{background:transparent!important;box-shadow:none!important;border-color:transparent!important}
 .sidebar .nav-glass-capsule{position:absolute;left:0;top:0;z-index:0;pointer-events:none;box-sizing:border-box;border-radius:999px;border:1px solid color-mix(in srgb,var(--text-primary,#333) 13%,transparent);background:color-mix(in srgb,var(--bg-tertiary,#eee) 70%,transparent);backdrop-filter:blur(18px) saturate(145%);-webkit-backdrop-filter:blur(18px) saturate(145%);box-shadow:inset 0 1px 0 #ffffffaa,inset 0 -1px 0 #ffffff28,0 3px 12px #00000008;transform-origin:center}
 @media(prefers-reduced-motion:reduce){.sidebar .nav-glass-capsule{animation:none!important}}
 `;doc.head.append(css);
 function update(){frame=0;const next=doc.querySelector('.sidebar');if(!next){resize?.disconnect();sidebar=null;capsule=null;lastKey='';return;}
  if(sidebar!==next){animation?.cancel();resize?.disconnect();sidebar=next;sidebar.classList.add('glass-navigation');capsule=doc.createElement('span');capsule.className='nav-glass-capsule';capsule.setAttribute('aria-hidden','true');sidebar.prepend(capsule);resize=new ResizeObserver(schedule);resize.observe(sidebar);lastKey='';}
  const target=doc.documentElement.hasAttribute('data-account-console')?sidebar.querySelector('#account-console-nav'):sidebar.querySelector('.nav-item.active');
  if(!target){capsule.hidden=true;lastKey='';return;}const b=target.getBoundingClientRect(),s=sidebar.getBoundingClientRect();if(!b.width||!b.height){capsule.hidden=true;lastKey='';return;}
  const x=b.left-s.left+sidebar.scrollLeft,y=b.top-s.top+sidebar.scrollTop,key=[target.getAttribute('href'),x,y,b.width,b.height].join(':');if(key===lastKey)return;
  const previous=capsule.getBoundingClientRect(),had=!!lastKey&&!capsule.hidden;animation?.cancel();capsule.hidden=false;capsule.style.width=b.width+'px';capsule.style.height=b.height+'px';const end=`translate(${x}px,${y}px)`;capsule.style.transform=end;
  if(had&&!reduced.matches){const px=previous.left-s.left+sidebar.scrollLeft,py=previous.top-s.top+sidebar.scrollTop,dx=x-px,dy=y-py,vertical=Math.abs(dy)>=Math.abs(dx),stretch=1+Math.min(.28,Math.hypot(dx,dy)/500);animation=capsule.animate([
   {transform:`translate(${px}px,${py}px) scale(${previous.width/b.width},${previous.height/b.height})`,offset:0},
   {transform:`translate(${px+dx*.6}px,${py+dy*.6}px) scale(${vertical?.97:stretch},${vertical?stretch:.97})`,offset:.46},
   {transform:`translate(${x}px,${y}px) scale(${vertical?1.02:.97},${vertical?.97:1.02})`,offset:.8},
   {transform:end,offset:1}],{duration:460,easing:'cubic-bezier(.22,.7,.2,1)'});}
  lastKey=key;
 }
 function schedule(){if(!frame)frame=requestAnimationFrame(update);}
 new MutationObserver(schedule).observe(doc.getElementById('root'),{childList:true,subtree:true,attributes:true,attributeFilter:['class','aria-current']});
 doc.addEventListener('scroll',schedule,true);window.addEventListener('resize',schedule);window.addEventListener('popstate',schedule);window.addEventListener('hashchange',schedule);reduced.addEventListener('change',()=>{animation?.cancel();schedule();});schedule();return {schedule};
})();

  const observer = new MutationObserver(mountNavigation);
  observer.observe(nativeDocument.getElementById('root'), {childList:true, subtree:true});
  nativeDocument.addEventListener('click', event => {
    if (!isAccountPage() || event.button || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
    const link = event.target.closest?.('.sidebar a[href^="#/"]');
    if (link) { event.preventDefault(); event.stopPropagation(); nativeDocument.querySelector('.sidebar-backdrop.visible')?.click(); navigate('/management.html'+link.getAttribute('href')); }
  }, true);
  let dispose = () => {}, revision = 0;
  window.addEventListener('hashchange',()=>{if(['#/auth-files','#/oauth'].includes(location.hash.split('?')[0]))navigate('/accounts.html#/');});
  const isAccountPage = () => location.pathname === '/accounts.html';
  function navigate(url) {
    const target = new URL(url, location.href);
    // Let the native router retain its history index and unsaved-form blocker.
    // Change the outer document path only after that navigation is committed.
    return router.navigate(target.hash.slice(1) || '/', {state:{accountConsolePath:target.pathname+target.search}});
  }
  function sync() {
    if(!isAccountPage()&&['#/auth-files','#/oauth'].includes(location.hash.split('?')[0])){navigate('/accounts.html#/');return;}
    revision++;
    dispose();
    dispose = () => {};
    root.replaceChildren();
    const state = session.getState();
    const app = nativeDocument.getElementById('root');
    host.hidden = !state.isAuthenticated || !isAccountPage();
    if (app) app.hidden = false;
    mountNavigation();
    if (!state.isAuthenticated || !isAccountPage()) return;
    root.innerHTML = '<style>:host{display:block;color:var(--text-primary,#2d2a26);font:14px/1.6 system-ui,-apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif;font-variant-numeric:tabular-nums;color-scheme:inherit}:host([hidden]),[hidden]{display:none!important}*{box-sizing:border-box}body{margin:0}main{max-width:1180px;margin:0 auto;padding:26px 8px 48px}h1,h2,h3,p{margin:0}h1{font-size:28px;line-height:1.3;letter-spacing:-.025em;font-weight:680}h2{font-size:17px;font-weight:650}h3{font-size:14px;font-weight:650}p{overflow-wrap:anywhere}.subtitle,.muted,.help,.summary-note{color:var(--text-secondary,#6d6760)}.subtitle{margin-top:8px}.help{font-size:13px;max-width:75ch}.page-heading,.section-heading,.list-heading,.card-heading,.form-footer{display:flex;align-items:center;justify-content:space-between;gap:20px}.heading-actions,.actions{display:flex;gap:10px;flex-wrap:wrap;align-items:center}button,.button-link{display:inline-flex;align-items:center;justify-content:center;gap:8px;min-height:40px;padding:8px 16px;border:1px solid transparent;border-radius:8px;background:var(--text-primary,#2d2a26);color:var(--bg-primary,#fff);font:600 13px/1.5 system-ui;cursor:pointer;text-decoration:none;transition:background .15s,color .15s,border-color .15s}button:hover,.button-link:hover{opacity:.85}button:active{transform:translateY(1px)}button:disabled{opacity:.5;cursor:not-allowed}.secondary{background:var(--bg-primary,#fff);color:var(--text-primary,#2d2a26);border-color:var(--border-color,#e5e5e5)}.quiet{background:transparent;color:var(--text-secondary,#6d6760);padding:6px 10px}.quiet:hover,.secondary:hover{background:var(--bg-tertiary,#f6f6f6);opacity:1}button:focus-visible,input:focus-visible,select:focus-visible,summary:focus-visible,a:focus-visible{outline:2px solid var(--text-primary,#2d2a26);outline-offset:3px}input,select{font:inherit;color:var(--text-primary,#2d2a26);background:var(--bg-primary,#fff);border:1px solid var(--border-color,#e5e5e5);border-radius:8px;min-height:42px;padding:9px 12px;width:100%;caret-color:var(--text-primary,#2d2a26)}input::placeholder{color:var(--text-secondary,#6d6760);opacity:1}label{display:block;font-size:13px;font-weight:550}label input,label select{margin-top:7px;font-weight:400}.overview{display:flex;gap:26px;align-items:center;flex-wrap:wrap;margin:28px 0 26px;padding:17px 0;border-top:1px solid var(--border-color,#e5e5e5);border-bottom:1px solid var(--border-color,#e5e5e5);color:var(--text-secondary,#6d6760);font-size:13px}.overview>span{display:flex;gap:8px;align-items:center}.overview strong{color:var(--text-primary,#2d2a26);font-size:16px;font-weight:650}.overview #status{margin-left:auto;font-size:12px}.dot{display:inline-block;width:6px;height:6px;border-radius:50%;background:var(--text-secondary,#6d6760)}.good-dot{background:var(--success-color,#249568)}.warning-dot{background:var(--warning-color,#bd8135)}.progress:empty{display:none}.progress{padding:12px 16px;margin:0 0 20px;border-radius:8px;background:var(--bg-tertiary,#f6f6f6)}.add-panel{border:1px solid var(--border-color,#e5e5e5);border-radius:12px;padding:22px;margin-bottom:28px;background:var(--bg-secondary,#fff)}.section-heading{align-items:flex-start;margin-bottom:20px}.section-heading p{color:var(--text-secondary,#6d6760);font-size:13px;margin-top:4px}.account-fields{display:grid;grid-template-columns:1fr 1fr 1fr;gap:18px}.account-fields+.help{margin-top:10px}.form-footer{justify-content:flex-start;margin-top:20px}.form-footer p{font-size:13px}.list-heading{margin-bottom:16px}.list-heading h2{font-size:16px}.list-heading h2 span{font-weight:400;margin-left:5px}.search{width:240px}.search input{min-height:38px;margin:0;font-size:13px}#accounts{display:grid;gap:16px}.account-card{border:1px solid var(--border-color,#e5e5e5);border-radius:12px;background:var(--bg-secondary,#fff);overflow:hidden}.card-main{padding:22px 24px}.card-heading{align-items:flex-start}.account-title h2{font-size:17px}.account-title .muted{font-size:12px;margin-top:3px}.badge{display:inline-flex;align-items:center;gap:6px;padding:4px 9px;border-radius:6px;white-space:nowrap;font-size:12px;font-weight:550;background:var(--bg-tertiary,#f6f6f6);color:var(--text-secondary,#6d6760)}.badge.good{background:var(--success-badge-bg,#d1fae5);color:var(--success-badge-text,#065f46)}.badge.warning{background:var(--warning-badge-bg,#fff1d6);color:var(--warning-badge-text,#80530b)}.card-facts{display:grid;grid-template-columns:1fr 1fr 1fr;gap:18px;margin:20px 0}.card-facts dt{font-size:12px;color:var(--text-secondary,#6d6760);margin-bottom:3px}.card-facts dd{margin:0;font-size:13px;overflow-wrap:anywhere}.card-notice{font-size:13px;color:var(--text-secondary,#6d6760);margin-bottom:16px}.card-notice:empty{display:none}.actions{margin-top:18px}.proxy-entry{max-width:560px;margin-top:18px}.account-detail{border-top:1px solid var(--border-color,#e5e5e5);padding:0 24px}.account-detail>summary{min-height:44px;font-size:12px;color:var(--text-secondary,#6d6760)}.detail-content{display:grid;grid-template-columns:1fr 1fr;gap:24px 36px;padding:6px 0 24px}.detail-content section{min-width:0}.detail-content h3{margin-bottom:8px}.detail-content p{font-size:13px;line-height:1.75;color:var(--text-secondary,#6d6760);margin-top:4px}.detail-actions{grid-column:1/-1;display:flex;gap:8px;flex-wrap:wrap}.empty{display:flex;flex-direction:column;align-items:center;text-align:center;padding:50px 24px 54px;border:1px dashed var(--border-color,#e5e5e5);border-radius:12px}.empty svg{width:36px;height:36px;color:var(--text-secondary,#6d6760);margin-bottom:16px}.empty h3{font-size:17px}.empty p{color:var(--text-secondary,#6d6760);max-width:46ch;margin-top:8px}.empty button{margin-top:22px}.onboarding{display:flex;align-items:center;gap:18px;margin-top:22px;font-size:12px;color:var(--text-secondary,#6d6760)}.onboarding span{display:flex;gap:7px;align-items:center}.onboarding b{border:1px solid var(--border-color,#e5e5e5);border-radius:50%;width:22px;height:22px;display:grid;place-items:center;font-size:11px;font-weight:500}.support-section{margin-top:24px;border-top:1px solid var(--border-color,#e5e5e5)}summary{cursor:pointer;padding:16px 0;font-size:14px;font-weight:550}summary::marker{color:var(--text-secondary,#6d6760)}.summary-note{font-size:12px;font-weight:400;margin-left:10px}.settings{display:flex;gap:20px;align-items:center;flex-wrap:wrap;padding:8px 0 18px}.settings>div{flex:1;min-width:220px}.settings h2{font-size:14px}.settings p{font-size:13px;color:var(--text-secondary,#6d6760);margin-top:6px;max-width:65ch}.settings>#logging-status{flex-basis:100%;margin:0}.toggle{display:flex;align-items:center;gap:10px;cursor:pointer}.toggle input{appearance:none;flex-shrink:0;width:36px;height:22px;min-height:22px;padding:0;margin:0;border-radius:20px;background:var(--bg-tertiary,#f6f6f6);position:relative}.toggle input:before{content:"";position:absolute;top:2px;left:2px;width:16px;height:16px;border-radius:50%;background:var(--text-secondary,#6d6760);transition:left .15s}.toggle input:checked{background:var(--text-primary,#2d2a26);border-color:transparent}.toggle input:checked:before{left:16px;background:var(--bg-primary,#fff)}.runtime-info{padding:14px 0;border-top:1px solid var(--border-color,#e5e5e5);font-size:12px;color:var(--text-secondary,#6d6760)}.runtime-info p+p{margin-top:6px}#requests{padding:0 0 18px;color:var(--text-secondary,#6d6760);font-size:13px}#requests article{padding:16px 0;border-top:1px solid var(--border-color,#e5e5e5)}#requests h3{margin-bottom:6px}.loading{padding:40px;color:var(--text-secondary,#6d6760);background:var(--bg-tertiary,#f6f6f6);border-radius:12px}.error{color:var(--danger-color,#b42318)}a{color:inherit;text-underline-offset:3px}::selection{background:var(--text-primary,#2d2a26);color:var(--bg-primary,#fff)}.sr-only{position:absolute;width:1px;height:1px;padding:0;margin:-1px;overflow:hidden;clip:rect(0,0,0,0);white-space:nowrap;border:0}@media(min-width:1500px){#accounts{grid-template-columns:repeat(2,minmax(0,1fr))}.empty,.loading{grid-column:1/-1}}@media(max-width:900px){main{padding:20px 0 36px}.page-heading{align-items:flex-start;flex-direction:column;gap:18px}.overview{gap:18px}.overview #status{width:100%;margin-left:0}.account-fields{grid-template-columns:1fr 1fr}.account-fields>label:last-child{grid-column:1/-1}.detail-content{grid-template-columns:1fr}.card-facts{gap:14px}.summary-note{display:none}}@media(max-width:520px){h1{font-size:24px}.heading-actions{width:100%}.heading-actions button{flex:1}.list-heading{align-items:stretch;flex-direction:column;gap:10px}.search{width:100%}.card-main{padding:18px}.card-heading{gap:10px}.card-facts{grid-template-columns:1fr 1fr}.card-facts>div:last-child{grid-column:1/-1}.account-detail{padding:0 18px}.account-fields{grid-template-columns:1fr}.account-fields>label:last-child{grid-column:auto}.add-panel{padding:18px}.form-footer{align-items:flex-start;flex-direction:column}.onboarding{gap:10px;flex-wrap:wrap;justify-content:center}.empty{padding:32px 16px}.actions button,.actions .button-link{min-height:44px}.overview{column-gap:18px;row-gap:10px}.badge{white-space:normal;flex-shrink:0;max-width:45%}}@media(prefers-reduced-motion:reduce){*{transition:none!important}}:host-context([data-theme="dark"]) .error{color:#f1a79a}.creation-progress{margin:18px 0;padding:16px 0;border-top:1px solid var(--border-color,#e5e5e5);border-bottom:1px solid var(--border-color,#e5e5e5)}.creation-heading{display:flex;gap:10px;justify-content:space-between;align-items:center}.creation-heading>span{font-size:12px}.creation-progress summary{font-size:12px;padding:12px 0;color:var(--text-secondary,#6d6760)}.creation-steps{list-style:none;margin:0;padding:0;display:grid;gap:10px}.creation-steps li{display:flex;gap:12px;align-items:center;justify-content:space-between;font-size:12px;position:relative;padding-left:18px}.creation-steps li:before{content:"";width:7px;height:7px;border-radius:50%;position:absolute;left:0;background:var(--border-color,#e5e5e5)}.creation-steps .step-completed:before{background:var(--success-color,#249568)}.creation-steps .step-running:before{background:var(--text-primary,#2d2a26)}.creation-steps .step-failed:before{background:var(--error-color,#b42318)}.step-pending{color:var(--text-secondary,#6d6760)}.step-running{font-weight:650}.step-result{display:flex;gap:10px;flex-shrink:0}.step-result time{color:var(--text-secondary,#6d6760)}.creation-error{font-size:13px;margin-top:10px;color:var(--error-color,#b42318)}.creation-progress .help{margin-top:14px}.creation-submitting{font-size:13px;margin-top:12px}:host-context([data-theme="dark"]) .creation-error{color:#f1a79a}@media(max-width:520px){.creation-heading{align-items:flex-start;flex-direction:column}.step-result{gap:5px}.step-result time{font-size:11px}}dialog{color:var(--text-primary,#2d2a26);background:var(--bg-primary,#fff);border:1px solid var(--border-color,#d8d4ce);border-radius:14px;width:min(520px,calc(100vw - 32px));padding:24px}dialog::backdrop{background:rgba(0,0,0,.4)}dialog h2{margin:0 0 16px}dialog p{line-height:1.6}.dialog-actions{display:flex;justify-content:flex-end;gap:10px;margin-top:24px;flex-wrap:wrap}.danger{background:#a83232;border-color:#a83232;color:#fff}.proxy-entry input[readonly]{font-size:14px;cursor:text}/* Semantic states: waiting, unknown data and configuration facts keep neutral text. */:host,:root{--cpa-status-ok:#17623a;--cpa-status-bad:#b42318}:host([data-state-theme="dark"]){--cpa-status-ok:#85dfab;--cpa-status-bad:#ffb4ab}.status-ok,.detail-content .status-ok,.card-facts .status-ok,.card-notice.status-ok,#requests .status-ok,.creation-steps .step-completed{color:var(--cpa-status-ok)}.status-bad,.detail-content .status-bad,.card-facts .status-bad,.card-notice.status-bad,#requests .status-bad,.creation-steps .step-failed,.creation-error,.error{color:var(--cpa-status-bad)}.badge.status-ok,.badge.status-bad{background:var(--bg-tertiary,#f6f6f6)}/* Glass surfaces and bounded pointer motion. Status text remains the accessible signal. */.account-card{position:relative;isolation:isolate;align-self:start;border-radius:16px;background:color-mix(in srgb,var(--bg-secondary,#fff) 82%,transparent);backdrop-filter:blur(18px) saturate(125%);-webkit-backdrop-filter:blur(18px) saturate(125%);box-shadow:inset 0 1px 0 #ffffff60,0 6px 24px #00000005;transform:perspective(1100px) rotateX(var(--tilt-x,0deg)) rotateY(var(--tilt-y,0deg));transition:transform .42s cubic-bezier(.2,.8,.2,1),box-shadow .25s;--light-x:50%;--light-y:50%}.account-card.pointer-lit{transition:transform .14s ease-out;box-shadow:inset 0 1px 0 #ffffff70,0 14px 32px #0000000c}.account-card::before,.account-card::after{content:"";position:absolute;inset:0;pointer-events:none;opacity:0;transition:opacity .35s;border-radius:inherit}.account-card::before{z-index:-1;background:radial-gradient(420px circle at var(--light-x) var(--light-y),color-mix(in srgb,var(--text-primary,#333) 7%,transparent),transparent 70%)}.account-card::after{z-index:3;padding:1px;background:radial-gradient(240px circle at var(--light-x) var(--light-y),#ffffffdd,color-mix(in srgb,var(--text-primary,#333) 30%,transparent) 38%,transparent 75%);mask:linear-gradient(#fff 0 0) content-box,linear-gradient(#fff 0 0);mask-composite:exclude;-webkit-mask:linear-gradient(#fff 0 0) content-box,linear-gradient(#fff 0 0);-webkit-mask-composite:xor}.account-card.pointer-lit::before,.account-card.pointer-lit::after{opacity:1}.account-detail{position:relative;overflow:hidden;padding:0 24px;border-top-color:color-mix(in srgb,var(--border-color,#ddd) 65%,transparent)}.detail-toggle{display:flex;margin:9px 0 9px auto;min-width:84px;min-height:36px;border-radius:999px;background:color-mix(in srgb,var(--bg-primary,#fff) 65%,transparent);box-shadow:inset 0 1px 0 #ffffff70}.detail-toggle:after{content:"↗";font-size:15px;font-weight:400}.detail-toggle[aria-expanded="true"]:after{content:"↙"}.detail-content{padding-top:16px}.is-expanded{box-shadow:inset 0 1px 0 #ffffff60,0 12px 38px #00000009}.detail-moving{transition:none}.border-beam{display:none;overflow:hidden;position:absolute;inset:0;z-index:4;border-radius:inherit;pointer-events:none;padding:2px;background:#d92d201c;mask:linear-gradient(#fff 0 0) content-box,linear-gradient(#fff 0 0);mask-composite:exclude;-webkit-mask:linear-gradient(#fff 0 0) content-box,linear-gradient(#fff 0 0);-webkit-mask-composite:xor}.has-issue>.border-beam{display:block}.border-beam:before{content:"";position:absolute;width:110px;height:110px;background:radial-gradient(circle,#ff6655 0%,#d92d20c0 20%,transparent 68%);offset-path:inset(1px round 15px);offset-distance:0%;offset-rotate:0deg;animation:account-border-beam 5s linear infinite;animation-play-state:paused}.motion-visible.has-issue>.border-beam:before{animation-play-state:running}.motion-paused .border-beam:before{animation-play-state:paused!important}@keyframes account-border-beam{to{offset-distance:100%}}@media(max-width:520px){.account-detail{padding:0 18px}.detail-toggle{min-height:44px}}@media(prefers-reduced-motion:reduce){.account-card{transform:none!important}.account-card::before,.account-card::after{display:none}.border-beam:before{animation:none!important;display:none}.has-issue>.border-beam{background:#d92d2070}}/* Shared card transition: the grid keeps its slot while the card enters the top layer. */.card-heading-actions{display:flex;align-items:center;gap:10px;flex-shrink:0}.card-heading-actions .detail-toggle{margin:0;min-width:72px}.account-title{min-width:0}.account-title h2{overflow-wrap:anywhere}.account-slot{align-self:start;border-radius:16px;background:color-mix(in srgb,var(--bg-secondary,#fff) 45%,transparent);border:1px solid var(--border-color,#e5e5e5)}.detail-portal{width:min(1100px,calc(100vw - 48px));max-width:none;max-height:none;padding:0;margin:auto;border:0;background:transparent;overflow:visible;box-shadow:none}.detail-portal::backdrop{background:#00000055;backdrop-filter:blur(6px);-webkit-backdrop-filter:blur(6px)}.detail-portal .account-card{display:flex;flex-direction:column;max-height:calc(100dvh - 64px);width:100%;transform:none;transform-origin:top left;transition:none;background:color-mix(in srgb,var(--bg-secondary,#fff) 96%,transparent);box-shadow:0 24px 90px #00000035}.detail-portal .account-card.detail-moving{will-change:transform}.detail-portal .card-main{flex-shrink:0;padding:22px 24px}.detail-portal .card-main>:not(.card-heading){display:none}.detail-portal .account-detail{overflow:auto;min-height:0;overscroll-behavior:contain;scrollbar-gutter:stable}.detail-portal .detail-content{padding-top:24px}.detail-portal .detail-toggle[aria-expanded="true"]:after{content:"×";font-size:18px}@media(max-width:520px){.card-heading-actions{flex-direction:column;align-items:flex-end;gap:8px}.card-heading-actions .badge{max-width:none}.detail-portal{width:calc(100vw - 24px)}.detail-portal .account-card{max-height:calc(100dvh - 32px)}.detail-portal .card-main{padding:18px}}/* Compact list cards: actions must not set the grid\'s minimum width. */#accounts{grid-template-columns:repeat(auto-fill,minmax(0,min(100%,340px)));justify-content:start;gap:14px}.account-card,.account-slot{min-width:0}.card-heading{gap:12px}.account-title{flex:1;min-width:0}.card-heading-actions{gap:6px}.card-heading-actions .detail-toggle{min-width:60px;padding:6px 10px;gap:5px}.card-heading-actions .badge{padding:4px 7px}.detail-portal{width:min(920px,calc(100vw - 48px))}@media(max-width:520px){.detail-portal{width:calc(100vw - 24px)}.card-heading-actions{gap:6px}}.subscription-badge{display:inline-block;font-size:12px;font-weight:600;padding:2px 7px;border:1px solid var(--border-color,#e5e5e5);border-radius:7px;background:var(--bg-tertiary,#f6f6f6);color:var(--text-primary,#2d2a26);margin:4px 0}.account-quota{display:grid;grid-template-columns:minmax(0,1fr);gap:14px;margin:18px 0 8px}.quota-heading{display:flex;justify-content:space-between;gap:8px;font-size:12px}.quota-heading strong{font-variant-numeric:tabular-nums}.quota-meter{height:5px;border-radius:3px;background:color-mix(in srgb,currentColor 12%,transparent);overflow:hidden;margin:8px 0 0}.quota-meter span{display:block;height:100%;border-radius:inherit;background:var(--status-ok,#16804e)}.account-quota .help{font-size:11px;margin:3px 0;line-height:1.5}.account-quota>p{grid-column:1/-1;margin:0}.account-title h2{overflow-wrap:anywhere}.account-fields{grid-template-columns:minmax(0,1fr) minmax(120px,.45fr)}.quota-heading{align-items:baseline}.quota-heading>span{min-width:0}.quota-countdown{font-size:11px;font-weight:400;line-height:1.5;margin:6px 0 0;color:var(--text-secondary,#6d6760)}.quota-heading strong{white-space:nowrap}.quota-window.quota-warning .quota-meter span{background:#b77912}.quota-window.quota-danger .quota-meter span{background:var(--status-bad,#b42318)}.quota-window.quota-stale .quota-meter span{background:#899088}.quota-window.quota-stale .quota-heading strong{color:var(--text-secondary,#657065)}.subscription-heading{display:flex;align-items:center;flex-wrap:wrap;gap:8px}.subscription-heading .subscription-badge{margin:0}.account-title .account-email{margin-top:7px;font-size:13px;overflow-wrap:anywhere}/* Compact account controls; retain the surrounding glass and detail animation. */.account-card .actions{gap:6px;margin-top:14px}.account-card button,.account-card .button-link{min-height:26px;padding:3px 8px;gap:4px;border-radius:6px;font-size:12px;line-height:18px}.account-card .card-heading-actions .detail-toggle{min-width:44px;min-height:26px;padding:3px 8px;gap:4px}.account-card .actions .usage-refresh{margin-inline-start:auto;order:1}.account-card .reset-grants{gap:4px;font-size:12px}@media(pointer:coarse){.account-card button,.account-card .button-link,.account-card .card-heading-actions .detail-toggle{min-height:36px}}/* Compact overview; full records remain inside the expanding detail view. */.card-main{padding:16px}.account-title h2{font-size:14px}.subscription-heading{gap:5px}.account-title .account-email{font-size:12px;margin-top:5px}.card-heading{gap:8px}.card-heading-actions{gap:5px}.card-heading-actions .badge{font-size:11px;padding:3px 6px}.card-facts{gap:10px;margin:14px 0}.card-facts dt{font-size:11px}.card-facts dd{font-size:12px}.card-notice{font-size:12px;line-height:1.6;margin-bottom:10px}.card-main .account-quota{gap:10px;margin:12px 0 0}.quota-meter{margin-top:6px}.account-card .actions{margin-top:12px}.detail-portal{width:min(820px,calc(100vw - 48px))}.detail-portal .card-main{padding:18px 22px}.detail-portal .account-detail{padding:0 22px 20px}.detail-portal .detail-content{display:block;padding:0}.detail-tabs{display:flex;gap:5px;padding:12px 0;position:sticky;top:0;z-index:2;background:var(--bg-secondary,#fff)}.account-card .detail-tab{border-radius:8px;padding:6px 14px;min-height:32px;background:transparent;color:var(--text-secondary,#6d6760);border:1px solid transparent}.account-card .detail-tab[aria-selected="true"]{background:var(--bg-tertiary,#f6f6f6);border-color:var(--border-color,#e5e5e5);color:var(--text-primary,#2d2a26);box-shadow:inset 0 -2px 0 currentColor;font-weight:700}.detail-panel{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}.detail-panel>section{padding:16px;border:1px solid var(--border-color,#e5e5e5);border-radius:10px;background:color-mix(in srgb,var(--bg-primary,#fff) 65%,transparent)}.detail-panel>section:only-of-type{grid-column:1/-1}.detail-panel>button{justify-self:start;grid-column:1/-1}.detail-panel p{overflow-wrap:anywhere}.detail-panel h3{font-size:13px;margin-bottom:12px}.detail-panel .account-quota{margin-top:0}.detail-panel details summary{font-size:12px}.usage-panel{grid-template-areas:\'quota total\' \'quota confirmed\';grid-template-rows:min-content 1fr}.usage-panel>section:nth-of-type(1){grid-area:quota}.usage-panel>section:nth-of-type(2){grid-area:total}.usage-panel>section:nth-of-type(3){grid-area:confirmed}@media(max-width:600px){.detail-panel{grid-template-columns:1fr}.usage-panel{grid-template-areas:\'quota\' \'total\' \'confirmed\';grid-template-rows:auto}.detail-portal{width:calc(100vw - 24px)}.detail-portal .account-detail{padding:0 14px 14px}.detail-portal .card-main{padding:14px}.detail-panel>section{padding:13px}.detail-tabs{justify-content:space-between}}@media(max-width:520px){.card-heading-actions{flex-direction:row;align-items:center}.card-facts{grid-template-columns:repeat(3,minmax(0,1fr))}.card-facts>div:last-child{grid-column:auto}}/* Approved compact overview and passive resource history. */#accounts{grid-template-columns:repeat(auto-fill,minmax(0,min(100%,320px)))}.card-main{padding:12px}.account-title h2{font-size:13px}.subscription-heading .subscription-badge{font-size:10px;padding:1px 5px}.card-heading{display:grid;grid-template-columns:minmax(0,1fr) auto;gap:6px 8px}.account-identity-row{grid-column:1/-1;display:flex;align-items:baseline;gap:12px;min-width:0}.account-identity-row .account-email{flex:1;min-width:0;font-size:11px;white-space:nowrap;text-overflow:ellipsis;overflow:hidden;margin:0}.inflight-count{flex-shrink:0;white-space:nowrap;font-size:10px;font-variant-numeric:tabular-nums;color:var(--text-secondary,#6d6760)}.card-heading-actions{gap:4px}.account-card .status-toggle{font-size:10px;padding:3px 6px;border:0;gap:4px}.status-toggle:before{content:"";width:5px;height:5px;border-radius:50%;background:currentColor}.account-card .detail-toggle{font-size:11px!important}.status-summary{position:absolute;top:46px;right:12px;width:250px;z-index:6;background:var(--bg-primary,#fff);border:1px solid var(--border-color,#e5e5e5);border-radius:10px;padding:10px 12px;box-shadow:0 8px 25px #0002}.status-summary p{display:flex;justify-content:space-between;gap:10px;font-size:11px;line-height:1.6;margin:4px 0}.status-summary strong{font-weight:550;text-align:right}.account-metrics{margin-top:12px;display:grid;gap:5px;font-size:11px;font-variant-numeric:tabular-nums}.account-metrics p{display:flex;justify-content:space-between;gap:5px;color:var(--text-secondary,#6d6760)}.account-metrics strong,.account-metrics b{color:var(--text-primary,#2d2a26);font-weight:550}.account-metrics .status-ok{color:var(--cpa-status-ok)}.account-metrics .status-bad{color:var(--cpa-status-bad)}.account-rates{display:flex;justify-content:space-between;gap:6px;border-top:1px solid var(--border-color,#e5e5e5);padding-top:6px;margin-top:2px;color:var(--text-secondary,#6d6760)}.card-main .account-quota{padding-top:10px;border-top:1px solid var(--border-color,#e5e5e5);gap:9px}.quota-inline-countdown{font-size:10px;margin-left:6px;color:var(--text-secondary,#6d6760);font-weight:400}.quota-heading{font-size:11px}.card-main .quota-meter{height:4px;margin-top:5px}.account-card .actions button{font-size:11px;padding:3px 6px}.card-notice{font-size:11px;margin:9px 0 0}.detail-portal .inflight-count{display:none}.detail-portal .account-identity-row .account-email{white-space:normal;overflow-wrap:anywhere}.overview{cursor:pointer;display:grid;grid-template-columns:minmax(0,1fr) auto minmax(0,1fr);gap:12px 20px;padding:8px 0;margin:28px 0 22px}.overview-counts{display:flex;gap:20px;align-items:center;white-space:nowrap}.overview-counts>span{display:flex;align-items:center;gap:7px}.overview-counts strong{font-size:13px}.overview-ready,.overview-ready strong{color:var(--cpa-status-ok)}.overview #overview-pending.has-pending,.overview #overview-pending.has-pending strong{color:var(--cpa-status-bad)}#overview-pending.has-pending .dot{background:var(--cpa-status-bad)}#resource-monitor{display:contents}#resource-monitor .monitor-toggle{width:100%;grid-column:2;display:flex;justify-content:center;gap:18px;align-items:center;min-height:38px;margin:0;padding:6px 8px;border:0;border-radius:6px;box-shadow:none;background:transparent;color:var(--text-primary,#2d2a26);text-align:left;cursor:pointer}#resource-monitor .monitor-toggle:hover{background:var(--bg-tertiary,#f6f6f6)}#resource-monitor .monitor-toggle:focus-visible{outline:2px solid var(--text-primary,#2d2a26);outline-offset:-3px}.monitor-title{display:flex;gap:8px;align-items:baseline;font-size:13px;font-weight:600}.monitor-freshness{font-size:10px;font-weight:400;color:var(--text-secondary,#6d6760)}.monitor-freshness.status-bad{color:var(--cpa-status-bad)}.monitor-totals{display:flex;justify-content:center;gap:20px;min-width:0;font-variant-numeric:tabular-nums}.monitor-total{display:flex;gap:7px;align-items:baseline;white-space:nowrap;font-size:12px;color:var(--text-secondary,#6d6760)}.monitor-total strong{font-size:13px;font-weight:600;color:var(--text-primary,#2d2a26)}.monitor-details{cursor:auto;grid-column:1/-1;padding:14px 0 10px;border-top:1px solid var(--border-color,#e5e5e5)}.monitor-details[hidden]{display:none}.overview .monitor-details #status{display:block;width:auto;margin:0 0 10px;font-size:11px}.monitor-heading{display:flex;justify-content:space-between;align-items:center;gap:12px}.monitor-heading h2{font-size:15px}.monitor-ranges{display:flex;gap:4px}.monitor-ranges button{font-size:11px;min-height:28px;padding:4px 9px}.monitor-ranges button[aria-pressed="true"]{background:var(--bg-tertiary,#f6f6f6);box-shadow:inset 0 -2px var(--text-primary,#2d2a26)}.monitor-status{margin-top:8px;font-size:11px}.monitor-charts{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:22px;margin-top:16px}.resource-chart{margin:0;min-width:0;position:relative}.resource-chart figcaption{display:flex;justify-content:space-between;gap:8px;color:var(--text-secondary,#6d6760);font-size:12px}.resource-chart strong{font-size:16px;font-weight:600;color:var(--text-primary,#2d2a26)}.resource-chart svg{display:block;width:100%;height:84px;border-bottom:1px solid var(--border-color,#e5e5e5);color:var(--cpa-status-ok)}.resource-chart svg:focus-visible{outline:2px solid var(--text-primary,#2d2a26);outline-offset:2px}.chart-caption{font-size:10px;min-height:16px;margin:6px 0;color:var(--text-secondary,#6d6760)}.chart-axis{display:flex;justify-content:space-between;font-size:10px;color:var(--text-secondary,#6d6760);margin-top:4px}.chart-empty{position:absolute;bottom:35px;width:100%;text-align:center;font-size:11px;color:var(--text-secondary,#6d6760)}.monitor-help{font-size:11px;color:var(--text-secondary,#6d6760);margin-top:12px;line-height:1.6}@media(max-width:1100px){.overview{grid-template-columns:1fr;gap:4px;padding:12px 0 8px}.overview-counts{gap:22px}#resource-monitor .monitor-toggle{grid-column:1;padding-inline:0;justify-content:center}.monitor-totals{gap:20px}}@media(max-width:700px){.monitor-charts{grid-template-columns:1fr;gap:18px}.monitor-heading{align-items:flex-start;flex-direction:column}.monitor-ranges button{min-height:34px}.card-heading-actions{flex-direction:row}#resource-monitor .monitor-toggle{flex-wrap:wrap;gap:8px;min-height:44px}.monitor-title{flex-basis:100%}.monitor-totals{gap:12px}.monitor-total{gap:4px;font-size:11px}.monitor-total strong{font-size:12px}.monitor-details{padding:12px 0}}.transfer-dialog {width:min(520px,calc(100vw - 40px));max-height:85vh;overflow:auto;border:1px solid var(--border,#ddd);border-radius:18px;padding:24px;background:var(--surface,#fff);color:inherit;}.transfer-dialog::backdrop {background:rgba(0,0,0,.35);backdrop-filter:blur(4px);}.transfer-dialog label {display:grid;gap:6px;margin:14px 0;}.transfer-dialog input,.transfer-dialog select {max-width:100%;padding:9px;border-radius:8px;border:1px solid var(--border,#ddd);}.transfer-job {display:flex;align-items:center;gap:10px;flex-wrap:wrap;padding:10px 0;border-bottom:1px solid var(--border,#ddd);}.transfer-job p {flex-basis:100%;margin:0;font-size:12px;}.transfer-job button {padding:5px 10px;font-size:12px;}/* Account-local capture inspection; inherits the existing console palette. */.capture-console{width:min(1160px,calc(100vw - 32px));height:min(840px,90vh);max-width:none;max-height:90vh;overflow:auto;padding:24px;border:1px solid var(--border-color,#ddd);border-radius:16px;background:var(--bg-primary,#fff);color:var(--text-primary,#2d2a26)}.capture-heading,.capture-controls{display:flex;align-items:center;gap:10px;flex-wrap:wrap}.capture-heading{justify-content:space-between}.capture-heading h2{margin:0}.capture-console p{margin:10px 0;line-height:1.6}.capture-console .help{max-width:90ch}.capture-controls select{width:auto}.capture-controls input[type=number]{width:90px}.capture-consent{display:flex;flex-direction:row;gap:8px;align-items:flex-start;margin:12px 0}.capture-consent input{width:14px;height:14px;min-height:0;padding:0;margin:3px 0 0;flex:none}.capture-console button{font-size:12px;padding:6px 10px}.capture-layout{display:grid;grid-template-columns:250px minmax(0,1fr);gap:20px;border-top:1px solid var(--border-color,#ddd);padding-top:16px}.capture-list{max-height:58vh;overflow:auto}.capture-list .sample-item{display:flex;flex-direction:column;align-items:flex-start;text-align:left;width:100%;gap:4px;margin:8px 0;overflow-wrap:anywhere}.capture-viewer{min-width:0}.capture-tabs{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}.capture-tabs [aria-selected=true]{background:var(--text-primary,#2d2a26);color:var(--bg-primary,#fff)}.capture-table{overflow:auto;max-height:50vh}.capture-table table{width:100%;border-collapse:collapse;font-size:12px}.capture-table th,.capture-table td{text-align:left;vertical-align:top;white-space:pre-wrap;overflow-wrap:anywhere;padding:10px 8px;border-bottom:1px solid var(--border-color,#ddd);min-width:130px;max-width:280px}.capture-table th{position:sticky;top:0;background:var(--bg-primary,#fff)}.capture-console pre{max-height:48vh;overflow:auto;white-space:pre-wrap;overflow-wrap:anywhere;font-size:12px;line-height:1.6;padding:12px;background:var(--bg-secondary,#f7f7f7);border-radius:8px}.capture-tab-content details{margin:12px 0}.capture-feedback{min-height:1.6em}.capture-feedback:empty{visibility:hidden}@media(max-width:700px){.capture-console{padding:16px}.capture-layout{grid-template-columns:1fr}.capture-list{max-height:200px}.capture-table th,.capture-table td{min-width:115px}.capture-heading h2{font-size:20px}}.codex-panel{padding:18px 0;display:grid;gap:12px}.codex-row{display:flex;flex-wrap:wrap;align-items:center;gap:8px;padding:8px 0}.codex-row>span{flex:1;min-width:180px}.codex-panel input:not([type=checkbox]),.codex-panel select{max-width:100%;box-sizing:border-box}.codex-panel button{font-size:12px;padding:5px 9px}.codex-panel h3{margin:8px 0}.codex-panel label{display:grid;gap:6px}</style>';
    const page = nativeDocument.createElement('section');
    page.innerHTML = "<main>\n  <dialog id=\"usage-refresh-dialog\" aria-labelledby=\"usage-refresh-title\" aria-describedby=\"usage-refresh-description\"><form method=\"dialog\"><h2 id=\"usage-refresh-title\">确定刷新用量？</h2><p>账号：<strong id=\"usage-refresh-account\"></strong></p><p id=\"usage-refresh-description\">频繁刷新会增加上游查询次数，可能触发限流或风控检查。是否确定刷新？</p><p class=\"help\">刷新此账号的用量和订阅档位。正在刷新时不能重复提交。</p><div class=\"dialog-actions\"><button value=\"cancel\" class=\"secondary\" autofocus>取消</button><button value=\"confirm\">确定刷新</button></div></form></dialog>\n  <dialog id=\"restart-dialog\" aria-labelledby=\"restart-title\"><form method=\"dialog\"><h2 id=\"restart-title\">重启这个账号的容器？</h2><p>账号：<strong id=\"restart-account\"></strong></p><p>暂时停止此账号接单并关闭容器浏览器。重新启动后检查网络、持久环境和凭据，再恢复接单。账号数据不会删除，不会自动重新授权。</p><p>有任务或授权正在进行时，系统会拒绝重启。其他账号继续运行。</p><div class=\"dialog-actions\"><button value=\"cancel\" class=\"secondary\" autofocus>暂不重启</button><button value=\"confirm\" class=\"danger\">确认重启</button></div></form></dialog>\n  <dialog id=\"cancel-auth-dialog\" aria-labelledby=\"cancel-auth-title\" aria-describedby=\"cancel-auth-description\"><form method=\"dialog\"><h2 id=\"cancel-auth-title\">取消本次授权？</h2><p>账号：<strong id=\"cancel-auth-account\"></strong></p><p id=\"cancel-auth-description\">这会终止当前等待中的登录授权并关闭容器浏览器。本次授权链接将失效；之后需要重新发起授权。账号、容器和已保存的数据不会删除。</p><p class=\"help\">如果只是暂时收起窗口，直接关闭浏览器标签页即可。</p><div class=\"dialog-actions\"><button value=\"keep\" class=\"secondary\" autofocus>继续授权</button><button value=\"confirm\" class=\"danger\">确认取消本次授权</button></div></form></dialog>\n  <header class=\"page-heading\"><div><h1>账号管理</h1><p class=\"subtitle\">管理独立账号环境，查看授权与接单状态。</p></div><div class=\"heading-actions\"><button id=\"refresh\" class=\"secondary\">刷新状态</button><button id=\"import-account\" class=\"secondary\">导入账号</button><button id=\"add-account\" aria-expanded=\"false\" aria-controls=\"account-add\">添加账号</button></div></header>\n  <section class=\"overview\" aria-label=\"账号与资源总览\"><div class=\"overview-counts\"><span>全部 <strong id=\"count-all\">—</strong></span><span class=\"overview-ready\"><i class=\"dot good-dot\" aria-hidden=\"true\"></i>可接单 <strong id=\"count-ready\">—</strong></span><span id=\"overview-pending\"><i class=\"dot\" aria-hidden=\"true\"></i>待处理 <strong id=\"count-pending\">—</strong></span></div><section id=\"resource-monitor\" aria-label=\"容器资源监控\"></section><span id=\"status\" class=\"sr-only\" role=\"status\">正在读取状态…</span></section>\n  <p id=\"progress\" class=\"progress\" role=\"status\"></p>\n  <section id=\"account-add\" class=\"add-panel\" hidden aria-labelledby=\"add-title\"><div class=\"section-heading\"><div><h2 id=\"add-title\">添加账号</h2><p>检查代理后创建独立容器，再进入浏览器完成授权。</p></div><button id=\"cancel-add\" class=\"quiet\" type=\"button\">收起</button></div><form id=\"account-form\"><div class=\"account-fields\"><label for=\"account-proxy\">账号 SOCKS 地址<input id=\"account-proxy\" name=\"proxy\" required autocomplete=\"off\" spellcheck=\"false\" placeholder=\"socks5h://用户名:密码@IP:端口\"></label><label for=\"account-provider\">通道<select id=\"account-provider\" required disabled><option value=\"\">正在读取…</option></select></label></div><p class=\"help\">授权后自动关联订阅账号，无需填写名称或编号。每个账号使用独立环境。</p><div class=\"form-footer\"><button id=\"account-submit\" type=\"submit\">校验代理并创建容器</button><p id=\"account-feedback\" role=\"status\"></p></div></form></section>\n  <div class=\"list-heading\"><h2>账号 <span id=\"list-count\" class=\"muted\"></span></h2><label class=\"search\"><span class=\"sr-only\">搜索账号</span><input id=\"account-search\" type=\"search\" placeholder=\"搜索账号邮箱\" autocomplete=\"off\"></label></div>\n  <section id=\"accounts\" aria-label=\"账号列表\"><div class=\"loading\">正在读取账号与容器状态…</div></section>\n  <details class=\"support-section\" id=\"transfer-history\" hidden><summary>账号迁移记录 <span class=\"summary-note\" id=\"transfer-summary\"></span></summary><section id=\"transfer-jobs\" aria-label=\"账号迁移任务\"></section></details>\n  <details class=\"support-section\" id=\"request-details\"><summary>请求与重试记录 <span class=\"summary-note\">查看请求经过的账号与容器</span></summary><section id=\"requests\"></section></details>\n  <details class=\"support-section\" id=\"console-settings\"><summary>运行设置与版本 <span class=\"summary-note\" id=\"logging-summary\">日志设置、版本与运行模式</span></summary><section class=\"settings\" aria-labelledby=\"logging-title\"><div><h2 id=\"logging-title\">文件日志</h2><p id=\"logging-help\">记录 CPA 运行日志，修改后自动生效。关闭不会删除已有日志，也不会开启请求正文日志。</p></div><label class=\"toggle\"><input id=\"logging-toggle\" type=\"checkbox\" role=\"switch\" aria-describedby=\"logging-help logging-status\" disabled><span>启用文件日志</span></label><p id=\"logging-status\" role=\"status\">正在读取设置…</p></section><div class=\"runtime-info\"><p id=\"version\"></p><p id=\"runtime-mode\"></p><p class=\"help\">真实订阅授权与模型调用仍需实际账号验收。环境备份、容器运行和中央接单资格分别检查。</p></div></details>\n  <details class=\"support-section\" id=\"codex-management\"><summary>Codex 与 SOCKS 管理</summary><div class=\"codex-panel\">\n  <p>Codex 复用中央 CPA，不创建账号容器。浏览器登录网络需要单独配置；这里管理后台请求的 SOCKS。</p>\n  <button type=\"button\" class=\"secondary\" data-refresh>刷新列表</button><p data-status role=\"status\">展开后读取配置</p>\n  <h3>SOCKS 代理</h3><div data-proxies></div>\n  <form class=\"account-fields\"><label>代理名称<input name=\"id\" required pattern=\"[a-z0-9-]{1,48}\" maxlength=\"48\" placeholder=\"proxy-a\"></label><label>SOCKS 地址<input name=\"url\" type=\"password\" autocomplete=\"off\" placeholder=\"socks5h://用户:密码@IP:端口\"></label><label>最多同时连接<input name=\"limit\" type=\"number\" min=\"1\" max=\"64\" value=\"8\" required></label><label><input name=\"enabled\" type=\"checkbox\" checked>启用</label><button type=\"submit\">保存代理</button></form>\n  <div class=\"codex-row\"><button type=\"button\" class=\"secondary\" data-copy-claude>读取现有 Claude 代理</button><select data-claude-select hidden aria-label=\"选择 Claude 账号\"></select><button type=\"button\" class=\"secondary\" data-import-claude hidden>填入地址</button></div>\n  <p>同一 SOCKS 地址可复用；这是独立记录，修改不会同步改写 Claude 配置。代理修改会关闭其现有 Codex 连接。</p>\n  <h3>Codex 账号</h3><div data-accounts></div><div class=\"codex-row\"><select data-binding aria-label=\"Codex 绑定代理\"></select><button type=\"button\" data-authorize>开始 Codex 授权</button><a data-auth-link hidden target=\"_blank\" rel=\"noopener noreferrer\">打开官方授权页</a></div>\n  <label>授权完成后的回调地址<input data-callback type=\"password\" autocomplete=\"off\" placeholder=\"http://localhost:1455/auth/callback?…\"></label><button type=\"button\" class=\"secondary\" data-callback-submit>提交回调</button>\n  <p>程序接入地址：当前 CPA 地址加 /codex/v1。普通 HTTP 的 GPT 模型也支持原 /v1 入口；WebSocket 使用 /codex/v1/responses。</p>\n  </div></details>\n</main>";
    root.append(page);
    nativeDocument.title = '账号管理 · CPA';
    const generation = revision, controller = new AbortController(), timers = [];
    dispose = () => { controller.abort(); timers.forEach(clearInterval); };
    const document = {
      querySelector: q => page.querySelector(q),
      querySelectorAll: q => page.querySelectorAll(q),
      createElement: (...args) => nativeDocument.createElement(...args),
      get activeElement() { return root.activeElement; },
      get hidden() { return nativeDocument.hidden; }
    };
    const setInterval = (fn, delay) => { const id = window.setInterval(fn, delay); timers.push(id); return id; };
    const sessionStorage = {getItem: () => 'native-management-session'};
    async function fetch(path, options = {}) {
      const current = session.getState();
      if (generation !== revision || !current.isAuthenticated) throw Error('管理会话已结束，请重新登录。');
      let target;
      try { target = new URL(current.apiBase); } catch { throw Error('管理服务地址无效，请返回首页重新连接。'); }
      if (target.origin !== location.origin) throw Error('请在当前 CPA 的管理地址打开账号页面。');
      const endpoint = path === '/snapshot' ? 'snapshot' : path === '/action' ? 'action' : null;
      const codexPaths=new Set(['/codex/accounts','/codex/accounts/status','/codex/accounts/binding','/codex/proxies','/codex/oauth','/codex/callback']);
      if (!endpoint&&!codexPaths.has(path)) throw Error('不支持的管理操作。');
      const address=endpoint?'/v8/management/account-environments/'+endpoint:path==='/codex/callback'?'/v8/management/oauth/callback':'/v8/management'+path;
      const response = await window.fetch(address, {
        method: options.method || 'GET', body: options.body, signal: controller.signal,
        credentials:'omit', cache:'no-store', redirect:'error',
        headers:{'Content-Type':'application/json', Authorization:'Bearer ' + current.managementKey}
      });
      if (generation !== revision) throw Error('管理会话已结束。');
      if (response.status === 401 || response.status === 403) {
        session.getState().logout();
        throw Error('管理登录已失效，请重新登录。');
      }
      if(endpoint==='snapshot'&&response.ok)updateContainerNavigation(await response.clone().json());
      return response;
    }
    /* Read-only presentation of the native CPA snapshot; no accounting or routing. */
function quotaLines(observation) {
 const entries=Object.entries(observation?.signals||{});
 if(!observation?.reported||!entries.length)return ['上游尚未上报额度信息；本次 Token 统计不代表订阅剩余额度。'];
 const headers=Object.fromEntries(entries.map(([k,v])=>[k.toLowerCase(),v]));
 const stamp=new Date(observation.observed_at);
 const lines=['最近观测：'+(Number.isFinite(stamp.getTime())?stamp.toLocaleString():'时间未知')+'；这是历史观测，并非实时余额。'];
 for(const [window,label] of [['5h','5 小时窗口'],['7d','7 天窗口']]) {
  const prefix='anthropic-ratelimit-unified-'+window+'-';
  const raw=headers[prefix+'utilization'];
  if(raw!==undefined) {
   const ratio=Number(raw);
   lines.push(label+'已用：'+(String(raw).trim()!==''&&Number.isFinite(ratio)&&ratio>=0&&ratio<=1?Number((ratio*100).toFixed(2))+'%':'未能解释（原值：'+raw+'）'));
  }
  const reset=headers[prefix+'reset'];
  if(reset!==undefined){const date=new Date(Number(reset)*1000);lines.push(label+'重置时间：'+(/^[0-9]+$/.test(reset)&&Number.isFinite(date.getTime())?date.toLocaleString():'未能解释（原值：'+reset+'）'));}
 }
 lines.push('上游原始额度字段（仅展示，不据此修改派单）：');
 for(const [name,value] of entries.sort(([a],[b])=>a.localeCompare(b)))lines.push(name+'：'+value);
 return lines;
}
if(typeof module!=='undefined')module.exports={quotaLines};


// Explicit reported subscription fields only; no inference from usage or token lifetime.
function subscriptionLabel(state){
 const p=state?.account_observation?.profile?.values||{},v={...(state?.subscription||{}),...p};
 const raw=[v.subscription_type,v.plan_type,v.rate_limit_tier,v.organization_type].filter(Boolean).join(' · ');
 // Official naming checked 2026-11-25: Max 20x migrated to Ultra; Max 5x is Max.
 // Legacy upstream tier identifiers remain valid evidence; do not alter stored data or quota windows.
 if(/\bultra\b|claude_ultra|max[_ -]?20x/i.test(raw))return 'Ultra';
 if(/\bpro\b|claude_pro/i.test(raw))return 'Pro';if(/max/i.test(raw))return 'Max';
 if(/\bfree\b|claude_free/i.test(raw))return 'Free';return raw||'档位未报告';
}
function accountQuotaWindows(state){
 const active=state?.account_observation?.usage,passive=state?.quota_observation;
 const headers=Object.fromEntries(Object.entries(passive?.signals||{}).map(([k,v])=>[k.toLowerCase(),v]));
 const definitions=[['five_hour','5h','5 小时'],['seven_day','7d','7 天']];
 for(const [key,short,label] of [['seven_day_opus','7d_opus','Opus · 7 天'],['seven_day_sonnet','7d_sonnet','Sonnet · 7 天'],['seven_day_oi','7d_oi','Fable 5 · 7 天']]) {
  if(active?.values?.[key]||headers['anthropic-ratelimit-unified-'+short+'-utilization']!==undefined)definitions.push([key,short,label]);
 }
 const limits=Array.isArray(active?.values?.limits)?active.values.limits:[];
 const fables=limits.filter(x=>x?.kind==='weekly_scoped'&&/^fable( 5)?$/i.test(x.scope?.model?.display_name||''));
 const fable=fables.find(x=>x.is_active===true)||fables[0];
 const legacy=active?.values?.iguana_necktie;
 const fableValue=fable?{utilization:fable.percent,resets_at:fable.resets_at,is_active:fable.is_active}:legacy&&!['limit_dollars','used_dollars','remaining_dollars'].some(k=>legacy[k]!==undefined)?legacy:undefined;
 if(fableValue&&!definitions.some(x=>x[0]==='seven_day_oi'))definitions.push(['seven_day_oi','7d_oi','Fable 5 · 7 天']);
 return definitions.map(([key,short,label])=>{
  const value=key==='seven_day_oi'?(fableValue||active?.values?.[key]):active?.values?.[key],prefix='anthropic-ratelimit-unified-'+short+'-';
  const ratio=headers[prefix+'utilization'],n=ratio!==undefined&&String(ratio).trim()!==''?Number(ratio):NaN;
  const valid=Number.isFinite(n)&&n>=0&&n<=1;
  const activeStamp=Date.parse(active?.observed_at||''),passiveStamp=Date.parse(passive?.observed_at||'');
  // Missing/null/invalid values are not zero usage. Do not let an incomplete
  // newer record erase a valid earlier observation.
  const activeValid=Number.isFinite(value?.utilization)&&value.utilization>=0&&value.utilization<=100;
  const activeNewer=Number.isFinite(activeStamp)&&(!Number.isFinite(passiveStamp)||activeStamp>=passiveStamp);
  if(value?.is_active===false&&(!valid||activeNewer))return {label,active:false,reset:value.resets_at,stamp:active?.observed_at,source:'资料查询'};
  if(activeValid&&(!valid||activeNewer))return {label,percent:value.utilization,reset:value.resets_at,stamp:active?.observed_at,source:'资料查询'};
  return {label,percent:valid?n*100:undefined,reset:/^[0-9]+$/.test(headers[prefix+'reset']||'')&&Number.isFinite(new Date(Number(headers[prefix+'reset'])*1000).getTime())?new Date(Number(headers[prefix+'reset'])*1000).toISOString():undefined,stamp:passive?.observed_at,source:'模型回复'};
 }).filter(item=>item.label!=='Fable 5 · 7 天'||Number.isFinite(item.percent)||item.active===false);
}
function quotaCountdown(reset,now=Date.now()){
 const end=Date.parse(reset||'');if(!Number.isFinite(end))return '重置时间未报告';
 const minutes=Math.ceil((end-now)/60000);if(minutes<=0)return '已到重置时间，待更新';
 const days=Math.floor(minutes/1440),hours=Math.floor(minutes%1440/60),mins=minutes%60;
 return days?'距重置 '+days+'天 '+hours+'小时':hours?'距重置 '+hours+'小时 '+mins+'分钟':'距重置 '+mins+'分钟';
}
function renderAccountQuota(parent,p,showDetails=false){
 const wrap=text(parent,'section','','account-quota');wrap.setAttribute('aria-label','订阅额度');
 const sources=new Map();
 for(const item of accountQuotaWindows(p.state)){
  // A reported disabled window is useful in details, not an available card quota.
  if(!showDetails&&item.label==='Fable 5 · 7 天'&&item.active===false)continue;
  const stale=Number.isFinite(Date.parse(item.reset||''))&&Date.parse(item.reset)<=Date.now();
  const valid=Number.isFinite(item.percent)&&item.percent>=0&&item.percent<=100,remaining=valid?100-item.percent:undefined;
  const tone=stale?'quota-stale':valid&&remaining<30?'quota-danger':valid&&remaining<70?'quota-warning':'';
  const row=text(wrap,'div','','quota-window '+tone),heading=text(row,'div','','quota-heading'),label=text(heading,'span','');text(label,'span',item.label);
  text(heading,'strong',item.active===false?'未启用':valid?(stale?'上次剩余 ':'剩余 ')+Number(remaining.toFixed(2))+'%':'未报告');
  if(item.reset&&Number.isFinite(Date.parse(item.reset)))row.title='上游所报重置时间：'+new Date(item.reset).toLocaleString();
  if(item.active===false)text(row,'p','上游标记此额度未启用；不作为可用额度。','help');
  else {const meter=text(row,'div','','quota-meter');if(valid){meter.setAttribute('role','progressbar');meter.setAttribute('aria-label',item.label+(stale?'上次剩余额度':'剩余额度'));meter.setAttribute('aria-valuenow',String(remaining));meter.setAttribute('aria-valuemin','0');meter.setAttribute('aria-valuemax','100');const fill=text(meter,'span','');fill.style.width=remaining+'%';}}
  if(item.active!==false)text(showDetails?row:label,'small',quotaCountdown(item.reset),showDetails?'quota-countdown':'quota-inline-countdown');
  if(item.stamp){const date=new Date(item.stamp),key=item.source+' · '+(Number.isFinite(date.getTime())?date.toLocaleString():'观测时间未知');sources.set(key,[...(sources.get(key)||[]),item.label]);}
 }
 if(showDetails)for(const [stamp,labels] of sources)text(wrap,'p',(sources.size>1?labels.join('、')+' · ':'')+stamp,'help');
 const observation=p.state?.account_observation;
 for(const [key,label] of [['profile','档位'],['usage','额度']])if(observation?.[key]?.error)text(wrap,'p',label+'查询失败；'+(observation[key].observed_at?'显示上次成功结果。':'尚无结果。'),'status-bad');
 const capture=observation?.capture;
 if(showDetails&&capture)text(wrap,'p',capture.state==='complete'?'本次完整 HTTP 样本已加密保存 · '+capture.id:'本次 HTTP 样本未完整保存，不能用于完整重放。',capture.state==='complete'?'help':'status-bad');
 if(showDetails)text(wrap,'p','上次观测结果；到重置时间后需更新确认。','help');
}

function resetGrantSummary(state,now=Date.now()){
 const observation=state?.account_observation?.usage,block=observation?.values?.cedar_ember;
 if(!block)return {reported:false,error:observation?.error};
 const grants=Array.isArray(block.grants)?block.grants:[];
 let left=0,known=true,usable=0;
 for(const g of grants){
  if(!Number.isInteger(g.resets_left)||g.resets_left<0){known=false;continue;}
  const expired=g.ends_at&&Date.parse(g.ends_at)<=now;
  if(!expired)left+=g.resets_left;
  if(!expired&&block.eligible===true&&g.usable_now===true&&g.paused===false&&g.resets_left>0&&(!g.starts_at||Date.parse(g.starts_at)<=now)&&(!block.cooldown_until||Date.parse(block.cooldown_until)<=now)&&(g.use_requires_limit===false||block.at_limit===true))usable+=g.resets_left;
 }
 return {reported:true,left:known?left:undefined,usable,grants,stamp:observation.observed_at,error:observation.error};
}
function renderResetGrants(parent,p,showDetails=false){
 const view=resetGrantSummary(p.state);
 if(!view.reported||!(view.left>0))return;
 const section=text(parent,'section','','account-quota reset-grants');
 section.setAttribute('aria-label','重置卡');text(section,'strong','重置卡');
 if(!view.reported){text(section,'p','尚未报告；点击「刷新用量」读取。','help');return;}
 text(section,'p','剩余 '+(view.left===undefined?'未报告':view.left)+' 次 · 上次报告可用 '+view.usable+' 次');
 if(!showDetails)return;
 for(const g of view.grants)if(g.ends_at)text(section,'p','有效期至 '+new Date(g.ends_at).toLocaleString(),'help');
 if(view.error)text(section,'p','本次读取失败，保留上次结果。','status-bad');
 text(section,'p','目前仅展示，消耗入口尚未开放；刷新用量不会使用重置卡。','help');
}

    /* Passive local dashboard observations; never make an account/provider request. */
function metricNumber(value){return Number.isFinite(value)?new Intl.NumberFormat('zh-CN',{notation:value>=10000?'compact':'standard',maximumFractionDigits:1}).format(value):'未统计';}
function resourceBytes(value){if(!Number.isFinite(value))return '未统计';return value>=1073741824?(value/1073741824).toFixed(2)+' GiB':Math.round(value/1048576)+' MiB';}
function relativeRequest(value){if(!Number.isFinite(value))return '暂无请求';const s=Math.max(0,Date.now()/1000-value);return s<60?'刚刚':s<3600?Math.floor(s/60)+' 分钟前':s<86400?Math.floor(s/3600)+' 小时前':Math.floor(s/86400)+' 天前';}
const statusExpanded=new Set();
function renderStatusSummary(parent,p){
 const box=text(parent,'div','','status-summary');box.hidden=!statusExpanded.has(p.slug);
 const states=[['容器',p.container?(p.reason==='container_stopped'?'已停止':p.reason==='worker_unavailable'?'执行器不可用':'已创建'):'尚未创建',!['container_stopped','worker_unavailable'].includes(p.reason)&&!!p.container],['账号网络',p.network?(p.network.healthy?'检查通过':'检查未通过'):'等待检查',p.network?.healthy],['凭据',p.state?.authorized?'已授权':'等待授权',p.state?.authorized],['调度',p.overall_ready?'允许接单':labels[p.reason]||'暂不可接单',p.overall_ready]];
 for(const [label,value,ok] of states){const row=text(box,'p','');text(row,'span',label);text(row,'strong',value,ok?'status-ok':accountTone(p));}
 return box;
}
function renderActivity(parent,p){
 const box=text(parent,'div','','account-metrics'),a=p.activity,r=p.resource_sample;
 const memory=r&&!r.error&&!r.stopped&&Date.now()/1000-r.at<=90?r:p.state?.resources;
 const row=(label,value,title)=>{const e=text(box,'p','');text(e,'span',label);const strong=text(e,'strong',value);if(title)strong.title=title;return e;};
 const current=memory?.memory_bytes??memory?.memory_current_bytes,limit=memory?.memory_limit_bytes,peak=memory?.memory_peak_bytes;
 const mem=row('内存',Number.isFinite(current)?Math.round(current/1048576)+' / '+(Number.isFinite(limit)?Math.round(limit/1048576):'—')+' MiB':'未统计');
 const peakText=text(mem,'span','峰值 '+(Number.isFinite(peak)?Math.round(peak/1048576)+' MiB':'未统计'));peakText.title='当前容器所报告的内存峰值';
 row('最近请求',relativeRequest(a?.last_request_at),a?.last_request_at?new Date(a.last_request_at*1000).toLocaleString():undefined);
 const t=p.usage?.totals,total=Number.isFinite(t?.input_tokens)&&Number.isFinite(t?.output_tokens)?t.input_tokens+t.output_tokens:null;
 row('累计用量',metricNumber(total)+(total!==null?' Token':''),'已确认输入＋输出 Token，不代表金额；缓存读取/写入在详情查看');
 const week=row('近 7 天','');week.lastElementChild.remove();const values=text(week,'span','成功 ');text(values,'b',metricNumber(a?.seven_day?.success),a?'status-ok':'');text(values,'span',' · 失败 ');text(values,'b',metricNumber(a?.seven_day?.failed),a?.seven_day?.failed>0?'status-bad':'');week.title='按账号执行次数统计，含重试；待确认 '+metricNumber(a?.seven_day?.unknown)+'，处理中 '+metricNumber(a?.seven_day?.active);
 const rates=text(box,'div','','account-rates');for(const [label,value,tip] of [['RPM',a?.rpm,'最近 60 秒执行次数'],['TPM',a?.tpm,'最近 60 秒结束的请求，已确认输入＋输出 Token；历史无完成时间不计入'],['峰值 RPM',a?.peak_rpm,'近 7 天滚动 60 秒最大执行次数']]){const e=text(rates,'span',label+' ');text(e,'b',metricNumber(value)+(label==='TPM'&&a?.tpm_incomplete?'*':''));e.title=tip;}
 if(a?.tpm_incomplete)text(box,'p','* 部分请求未报告完整 Token','help');
}
let resourceRange='1h',resourceView=null,resourceExpanded=false;
function renderResourceMonitor(value){
 resourceView=value;const host=document.querySelector('#resource-monitor');if(!host)return;
 if(!host.children.length){
  const toggle=text(host,'button','','monitor-toggle');toggle.type='button';toggle.dataset.focusId='resources:toggle';toggle.setAttribute('aria-controls','resource-monitor-details');
  const title=text(toggle,'span','','monitor-title');text(title,'small','','monitor-freshness');
  const totals=text(toggle,'span','','monitor-totals');totals.id='resource-summary-values';toggle.setAttribute('aria-describedby',totals.id);
  for(const [key,label] of [['memory_bytes','内存'],['cpu_percent','CPU'],['disk_bytes','数据盘']]){const item=text(totals,'span','','monitor-total');text(item,'span',label);const val=text(item,'strong','未统计');val.dataset.metric=key;}
  toggle.onclick=()=>{resourceExpanded=!resourceExpanded;renderResourceMonitor(resourceView);};
  host.closest('.overview').addEventListener('click',event=>{
   if(event.target.closest('.monitor-toggle,.monitor-details'))return;
   toggle.click();
  });
  const details=text(host,'div','','monitor-details');details.id='resource-monitor-details';details.hidden=true;details.append(document.querySelector('#status'));
  const heading=text(details,'div','','monitor-heading');text(heading,'h2','历史趋势');const ranges=text(heading,'div','','monitor-ranges');ranges.setAttribute('aria-label','监控时间范围');
  for(const [id,label] of [['1h','近 1 小时'],['24h','近 24 小时'],['7d','近 7 天']]){const b=text(ranges,'button',label,'secondary');b.dataset.focusId='resources:'+id;b.dataset.range=id;b.onclick=()=>{resourceRange=id;renderResourceMonitor(resourceView);};}
  text(details,'p','','monitor-status help');text(details,'div','','monitor-charts');text(details,'p','总计仅包含本 CPA 绑定账号容器。CPU 100% = 1 个核心；数据盘含环境、容器备份与网络配置，不含共享镜像和主机导出包。内存/CPU 每 30 秒采集，磁盘每 5 分钟。','monitor-help');
 }
 for(const b of host.querySelectorAll('[data-range]'))b.setAttribute('aria-pressed',String(b.dataset.range===resourceRange));
 const latest=value?.current,stale=!value||value.stale;
 const toggle=host.querySelector('.monitor-toggle');toggle.setAttribute('aria-expanded',String(resourceExpanded));host.querySelector('.monitor-details').hidden=!resourceExpanded;
 toggle.setAttribute('aria-label',resourceExpanded?'收起容器资源监控':'展开容器资源监控');toggle.title=resourceExpanded?'点击收起曲线':'点击查看曲线';
 const freshness=host.querySelector('.monitor-freshness');freshness.textContent=!value?'等待数据':stale?'数据已过期':latest?.missing_accounts?'部分数据缺失':'';host.querySelector('.monitor-title').hidden=!freshness.textContent;freshness.title='资源采样状态';freshness.classList.toggle('status-bad',!!value&&(stale||latest?.missing_accounts>0));
 const formats={memory_bytes:resourceBytes,cpu_percent:v=>Number.isFinite(v)?v.toFixed(1)+'%':'未统计',disk_bytes:resourceBytes};
 for(const item of host.querySelectorAll('[data-metric]'))item.textContent=formats[item.dataset.metric](stale?null:latest?.[item.dataset.metric]);
 if(!resourceExpanded)return;
 host.querySelector('.monitor-status').textContent=!value?'监控尚未就绪':stale?'暂未收到新资源数据，历史记录保留；当前值不作为实时状态。':'共 '+latest.accounts+' 个账号容器 · 更新于 '+new Date(latest.at*1000).toLocaleTimeString()+' · 历史从 '+new Date(value.history_since*1000).toLocaleString()+' 开始';
 const charts=host.querySelector('.monitor-charts');charts.replaceChildren();const points=value?.series?.[resourceRange]||[];
 for(const [key,label,format] of [['memory_bytes','总内存',resourceBytes],['cpu_percent','总 CPU',v=>Number.isFinite(v)?v.toFixed(1)+'%':'未统计'],['disk_bytes','账号数据盘',resourceBytes]]){
  const figure=text(charts,'figure','','resource-chart');const caption=text(figure,'figcaption','');text(caption,'span',label);text(caption,'strong',format(stale?null:latest?.[key]));
  const valid=points.filter(p=>Number.isFinite(p[key]));const note=text(figure,'p',valid.length?'区间采样峰值 '+format(Math.max(...valid.map(p=>p[key+'_peak']??p[key]))):'等待有效采样','chart-caption');
  const ns='http://www.w3.org/2000/svg',svg=figure.ownerDocument.createElementNS(ns,'svg');svg.setAttribute('viewBox','0 0 300 84');svg.setAttribute('role','img');svg.setAttribute('aria-label',label+'历史趋势');svg.setAttribute('tabindex','0');figure.append(svg);
  if(!valid.length){text(figure,'p','暂无数据','chart-empty');continue;}
  const now=value.observed_at,start=now-({'1h':3600,'24h':86400,'7d':604800}[resourceRange]),max=Math.max(1,...valid.map(p=>p[key]));const x=p=>Math.max(0,Math.min(300,(p.at-start)/(now-start)*300)),y=p=>76-p[key]/max*68;
  let d='',prior=null;const gap=({'1h':90,'24h':900,'7d':10800}[resourceRange]);
  for(const p of points){if(!Number.isFinite(p[key])){prior=null;continue;}d+=(prior&&p.at-prior.at<=gap?'L':'M')+x(p).toFixed(2)+' '+y(p).toFixed(2)+' ';prior=p;}
  const line=figure.ownerDocument.createElementNS(ns,'path');line.setAttribute('d',d);line.setAttribute('fill','none');line.setAttribute('stroke','currentColor');line.setAttribute('stroke-width','2');svg.append(line);
  const dot=figure.ownerDocument.createElementNS(ns,'circle');dot.setAttribute('r','3');dot.setAttribute('fill','currentColor');svg.append(dot);let selected=valid.length-1;
  function show(i){selected=Math.max(0,Math.min(valid.length-1,i));const p=valid[selected];dot.setAttribute('cx',x(p));dot.setAttribute('cy',y(p));note.textContent=new Date(p.at*1000).toLocaleString()+' · '+format(p[key]);}
  dot.setAttribute('cx',x(valid[selected]));dot.setAttribute('cy',y(valid[selected]));
  svg.onpointermove=e=>{const px=(e.clientX-svg.getBoundingClientRect().left)/svg.getBoundingClientRect().width*300;show(valid.reduce((best,p,i)=>Math.abs(x(p)-px)<Math.abs(x(valid[best])-px)?i:best,0));};
  svg.onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();show(selected+(e.key==='ArrowRight'?1:-1));}};
  const axis=text(figure,'div','','chart-axis');text(axis,'span',new Date(start*1000).toLocaleString());text(axis,'span','现在');
 }
}

    'use strict';
let loggingSaving=false;
function renderLogging(value){
 if(loggingSaving)return;
 const summary=document.querySelector('#logging-summary');if(summary)summary.textContent=typeof value==='boolean'?(value?'文件日志已开启':'文件日志已关闭'):'日志状态待确认';
 const control=document.querySelector('#logging-toggle');
 control.disabled=typeof value!=='boolean';
 control.indeterminate=typeof value!=='boolean';
 if(typeof value==='boolean')control.checked=value;
 document.querySelector('#logging-status').textContent=typeof value==='boolean'?(value?'已开启文件日志':'已关闭文件日志'):'暂时无法读取日志设置，请刷新重试。';
}
document.querySelector('#logging-toggle').addEventListener('change',async event=>{
 const control=event.target,wanted=control.checked,previous=!wanted;
 loggingSaving=true;control.disabled=true;
 const status=document.querySelector('#logging-status');status.textContent='正在保存日志设置…';
 try{
  const response=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json','X-Offline-View':sessionStorage.getItem('native-refresh-view')},body:JSON.stringify({action:'logging-update',value:wanted})});
  if(!response.ok)throw Error('save_failed');
  // Read the actual setting back instead of presenting an optimistic success.
  const check=await fetch('/snapshot',{headers:{'X-Offline-View':sessionStorage.getItem('native-refresh-view')}});
  if(!check.ok)throw Error('readback_failed');
  const result=await check.json();
  if(result.logging_to_file!==wanted)throw Error('readback_mismatch');
  control.checked=wanted;const summary=document.querySelector('#logging-summary');if(summary)summary.textContent=wanted?'文件日志已开启':'文件日志已关闭';status.textContent=wanted?'已开启文件日志；无需重启。':'已关闭文件日志；已有日志保留。';
 }catch(error){
  control.checked=previous;control.indeterminate=true;
  status.textContent='未能确认设置是否保存，请刷新读取实际状态后重试。';
 }finally{loggingSaving=false;control.disabled=control.indeterminate;}
});


    /* Creation events are recorded by the controller, never inferred from a timer. */
const creationErrors = {
 invalid_proxy_config:'SOCKS 地址格式不正确，请检查协议、IP、端口和用户名密码。',
 proxy_auth_method_rejected:'代理不接受当前认证方式，请确认它支持 SOCKS5 用户名密码认证。',
 proxy_auth_rejected:'SOCKS 认证被拒绝，请检查代理用户名、密码或服务端访问限制。',
 proxy_connect_rejected:'SOCKS 连接目标被拒绝，请检查代理是否允许访问出口检测服务。',
 proxy_connection_failed:'无法建立代理连接，或连接中途断开，请检查代理地址、端口与可用状态。',
 proxy_check_timeout:'代理检查超时，请检查代理是否在线；没有改为直连。',
 network_guard_setup_failed:'网络隔离规则设置失败，已停止创建，请检查容器引擎。',
 exit_tls_failed:'出口检测的 HTTPS 校验失败，已停止创建。',
 exit_timezone_unavailable:'未能获取有效的公网出口和时区，请检查代理能否访问出口检测服务。',
 probe_runtime_failed:'网络检测容器运行失败，请检查容器引擎和镜像。',
 account_card_exists_no_reinitialize:'已有环境记录，已阻止重复初始化。请先检查保留的环境，不能覆盖重建。',
 environment_inventory_failed:'运行环境信息读取失败，请检查镜像与本地容器引擎。',
 storage_prepare_failed:'账号数据盘准备失败，请检查磁盘容量与容器存储。',
 network_save_failed:'代理设置写入账号数据盘失败，已有数据保留。',
 environment_initialize_failed:'环境初始化或初始备份失败，已有数据保留。',
 container_create_failed:'账号容器创建失败，已有环境记录保留。',
 container_start_failed:'容器未能正常启动，请检查启动日志；不要重复初始化。',
 container_readiness_failed:'容器已提交启动，但网络或执行器尚未就绪，请检查运行状态。',
 creation_interrupted:'上次创建过程被服务重启或中断打断，已保留环境记录，请先检查现有状态。',
 creation_failed:'创建未完成，请查看失败步骤；已有数据不会自动删除。'
};
const creationStages = [
 ['checking_socks','检查 SOCKS 连接与认证'], ['checking_exit','检查公网出口与时区'],
 ['reading_environment','读取容器环境信息'], ['preparing_storage','准备账号数据盘'],
 ['saving_network','保存代理与时区设置'], ['initializing_environment','初始化环境与初始备份'],
 ['creating_container','创建账号容器'], ['starting_container','启动容器'],
 ['waiting_for_worker','检查网络与执行器就绪']
];
function renderCreation(parent,p) {
 const record=p.protection||{};
 if(!record.creation_steps?.length&&!['creating','creation_failed'].includes(record.phase))return;
 const block=text(parent,'section','','creation-progress');block.setAttribute('aria-label','创建进度');
 const failed=record.phase==='creation_failed',running=record.phase==='creating';
 const header=text(block,'div','','creation-heading');text(header,'h3',failed?'创建失败':running?'正在创建环境':'环境启动完成',failed?'status-bad':running?'':'status-ok');
 const steps=record.creation_steps||[],current=steps.find(s=>s.status==='running');
 text(header,'span',running?(creationStages.find(([key])=>key===current?.step)?.[1]||'正在准备…'):failed?'请查看下方原因':record.phase==='awaiting_authorization'?'等待浏览器授权':'创建记录','muted');
 if(failed)text(block,'p',creationErrors[record.creation_error]||'上次创建未完成，旧版本没有保存具体原因。再次检查后会显示失败步骤。','creation-error');
 const details=text(block,'details','');details.open=running||failed;text(details,'summary','查看创建过程');
 const list=text(details,'ol','','creation-steps');
 for(const [key,label] of creationStages){
  const event=steps.find(s=>s.step===key),state=event?.status||'pending';
  const item=text(list,'li','','step-'+state);text(item,'span',label);
  const tail=text(item,'span','','step-result');text(tail,'span',{completed:'已完成',running:'进行中',failed:'失败',pending:'等待'}[state]);
  if(event?.started_at){const date=new Date(event.started_at*1000),t=text(tail,'time',date.toLocaleTimeString());t.dateTime=date.toISOString();}
 }
 if(running)text(block,'p','过程会自动更新，可保持页面打开。','help');
}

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

    'use strict';
const tokenKey='native-refresh-view';const pending={};const proxies={};const revealedProxies={};const viewers={};let trackedAuthorization='';let working=false;let confirming=false;
const labels={authorization_url_rejected:'浏览器入口地址校验失败，请检查授权入口',browser_restore_unavailable:'窗口恢复失败，请关闭浏览器后重新打开',browser_operation_failed:'容器浏览器操作失败，请检查容器状态',account_busy:'该账号仍有任务或凭据刷新进行中，请等待结束后重启',account_maintenance:'账号正在维护或迁移，暂不接新任务',container_unavailable:'容器未运行，请先启动容器',account_ready:'可接单',invalid_account_id:"账号编号格式有误，请使用小写英文字母、数字和中划线，末尾不能为中划线",invalid_account_label:"显示名称须为 1—60 个字符，不能含首尾空格或控制字符",provider_not_available:"当前运行配置不支持该提供方，请检查配置",account_already_registered:"该编号已绑定其他账号记录，请使用新的编号",account_not_registered:"未找到账号记录，请先添加账号",browser_sandbox_unavailable:"浏览器安全隔离检查未通过，窗口已关闭；请检查容器安全规则",browser_start_failed:"容器浏览器启动失败，请检查浏览器运行环境",stop_account_before_restore:"请先停止该账号容器再恢复，当前数据不会被覆盖",backup_card_changed:"备份不属于当前账号环境，已拒绝恢复",backup_package_changed:"备份文件发生变化，已拒绝恢复",backup_credentials_older_than_local:"备份凭据比本地旧，已拒绝覆盖",backup_restore_failed:"备份校验或恢复未完成，原账号数据已保留",account_proxy_unavailable:"账号代理或出口检查失败，已停派",network_status_unknown:"网络检查状态无法确认，已停派",environment_backup_required:'环境备份未通过，暂不派单',environment_protection_unknown:'环境保护状态无法确认，暂不派单',missing:'尚未创建',container_stopped:'容器已停止',worker_unavailable:'执行器不可用',binding_check_failed:'容器或数据盘归属检查失败',credential_save_failed:'凭据保存失败',offline_ready:'离线测试可接单',authorization_pending:'正在等待授权',authorization_required:'需要授权',credential_expired:'访问凭据已到期，已停派',credential_rejected:'访问凭据被拒，已停派',account_disabled:'账号已停用',account_unavailable:'账号不可用或冷却中'};
Object.assign(labels,creationErrors);
const protectionLabels={not_created:'尚未创建',creating:'正在准备账号环境与初始备份',creation_failed:'创建未完成，需要检查环境',awaiting_authorization:'初始环境备份完成，等待授权',authorizing:'正在等待授权',exchanging_credentials:'正在保存授权凭据',authorization_failed:'授权未完成',closing_browser:'正在关闭浏览器',saving_backup:'正在保存授权后环境',verifying_backup:'正在校验完整备份',starting_protected_environment:'正在恢复执行器',ready:'环境与备份校验通过',backup_failed:'备份未完成，可重试，不需要重新授权',checking_restore:'正在检查恢复条件',recovery_check_failed:'恢复检查未通过，已停派'};
const authorizationLabels={authorization_cancelled:'已取消授权',authorization_expired:'授权等待已超时',authorization_denied:'已在授权页面取消',authorization_exchange_failed:'授权信息交换未完成'};
const renewalLabels={sign_in_required:'续期需要登录；服务状态单独判断',expired_sign_in_required:'凭据不可用，需要登录',retry_scheduled:'刷新失败，已安排重试',renewal_verified:'最近刷新成功',awaiting_first_renewal:'尚未刷新'};
const results={preparing:'正在检查执行条件',not_dispatched:'未派入容器',running:'执行中',completed:'执行已完成',result_unknown:'执行结果待确认'};
const stops={environment_backup_required:"环境备份未通过，未派入容器",environment_protection_unknown:"环境保护状态无法确认，未派入容器",client_disconnected:'客户端已断开，已请求停止',controller_stopping:'控制服务正在停止',execution_interrupted:'执行链路中断',client_delivery_incomplete:'执行已完成，客户端接收不完整'};
const status=document.querySelector('#status'),accounts=document.querySelector('#accounts');let busy=false;
function text(parent,tag,value,className){const e=document.createElement(tag);e.textContent=value;if(className)e.className=className;parent.append(e);return e;}
function detail(parent,title){const section=text(parent,'section','');text(section,'h3',title);return section;}
function fact(parent,label,value,tone=''){const group=text(parent,'div','');text(group,'dt',label);text(group,'dd',value,tone);}
const failedReasons=new Set(['container_stopped','worker_unavailable','binding_check_failed','credential_save_failed','account_proxy_unavailable','network_status_unknown','environment_backup_required','environment_protection_unknown','credential_expired','credential_rejected','account_disabled','account_unavailable']);
const failedPhases=new Set(['creation_failed','authorization_failed','backup_failed','recovery_check_failed']);
function accountTone(p){return p.overall_ready?'status-ok':failedPhases.has(p.protection?.phase)||failedReasons.has(p.reason)||p.state?.authorization_issue?'status-bad':'';}
function captureNeedsAttention(p){
 const audit=p.state?.capture_audit||{};
 return (audit.alerts||[]).some(a=>a.archive&&a.archive===audit.last_archive)||p.capture_status?.state==='issue';
}
function renderCaptureStatus(parent,p){
 const audit=p.state?.capture_audit||{},status=p.capture_status||{};
 const titles={complete:'最近请求的 HTTP 采样完整',pending:'最近请求正在等待采样核验',issue:'最近请求的采样需要检查',unconfirmed:'最近请求的完整性尚未确认'};
 text(parent,'p',titles[status.state]||'最近请求尚无采样核验结果',status.state==='complete'?'status-ok':status.state==='issue'?'status-bad':'help');
 if(status.archive_id)text(parent,'p','关联请求：'+status.archive_id,'help');
 const labels={request_capture_incomplete:'请求采样不完整',response_capture_incomplete:'响应采样结束未确认',body_decode_failed:'脱敏导出解压失败',worker_return_interrupted:'执行器回传中断'};
 for(const item of status.current_issues||[])text(parent,'p','当前样本 '+item.sample_id+'：'+item.codes.map(c=>labels[c]||c).join('、'),'status-bad');
 const history=status.historical_issues||[],legacy=status.unattributed_legacy_issue||audit.capture_issue;
 if(history.length||legacy){
  const box=text(parent,'details','');text(box,'summary','历史采样告警（不代表当前请求）');
  for(const item of history)text(box,'p','历史样本 '+item.sample_id+'：'+item.codes.map(c=>labels[c]||c).join('、'),'help');
  if(legacy)text(box,'p','旧版未关联告警：'+(labels[legacy]||legacy)+'；原记录没有请求编号，无法确定属于哪条请求。','help');
 }
 for(const alert of (audit.alerts||[]).slice(-5)){
  const current=alert.archive&&alert.archive===audit.last_archive;
  text(parent,'p',`${current?'当前':'历史'}请求头检查 · ${alert.archive||'未关联请求'} · ${alert.path}：${[...(alert.mismatched_headers||[]),...(alert.unclassified_headers||[])].join('、')||'发送失败'} · ${alert.at}`,current?'status-bad':'help');
 }
}
function attemptTone(a){return a.stop_reason||Number(a.status)>=400||a.state==='not_dispatched'?'status-bad':a.state==='completed'&&Number(a.status)>=200&&Number(a.status)<300?'status-ok':'';}

function showAdd(open=true){const panel=document.querySelector('#account-add');panel.hidden=!open;document.querySelector('#add-account').setAttribute('aria-expanded',String(open));if(open)document.querySelector('#account-proxy').focus();else document.querySelector('#add-account').focus();}
// Local presentation only: no account action or request payload is changed.
const cardMotion=(()=>{
 const reduced=matchMedia('(prefers-reduced-motion: reduce)'),fine=matchMedia('(hover: hover) and (pointer: fine)');
 const records=new Map();
 const visible=new IntersectionObserver(entries=>entries.forEach(e=>e.target.classList.toggle('motion-visible',e.isIntersecting)),{threshold:0});
 function reset(card){const r=records.get(card);if(r?.frame)cancelAnimationFrame(r.frame);if(r)r.frame=0;card.classList.remove('pointer-lit');card.style.setProperty('--tilt-x','0deg');card.style.setProperty('--tilt-y','0deg');}
 function finish(card){const r=records.get(card);if(!r?.animations)return;r.animations.forEach(a=>a.finish());r.complete?.();}
 function bind(card){const r={frame:0};records.set(card,r);visible.observe(card);
  card.addEventListener('pointermove',e=>{if(!fine.matches||reduced.matches||e.pointerType==='touch'||r.animations||r.portal)return;const x=e.clientX,y=e.clientY;if(r.frame)cancelAnimationFrame(r.frame);r.frame=requestAnimationFrame(()=>{r.frame=0;const box=card.getBoundingClientRect();const px=Math.max(0,Math.min(1,(x-box.left)/box.width)),py=Math.max(0,Math.min(1,(y-box.top)/box.height));let tx=(.5-py)*8,ty=(px-.5)*8;const scale=Math.max(1,Math.hypot(tx,ty)/4);card.style.setProperty('--light-x',px*100+'%');card.style.setProperty('--light-y',py*100+'%');card.style.setProperty('--tilt-x',tx/scale+'deg');card.style.setProperty('--tilt-y',ty/scale+'deg');card.classList.add('pointer-lit');});});
  card.addEventListener('pointerleave',()=>reset(card));card.addEventListener('pointercancel',()=>reset(card));
 }
 function expand(card,shell,content,open){finish(card);reset(card);const r=records.get(card);if(!r)return;
  if(open){
   if(r.portal)return;
   const origin=card.getBoundingClientRect(),slot=document.createElement('div');slot.className='account-slot';slot.dataset.account=card.dataset.account;slot.dataset.search=card.dataset.search;slot.style.height=origin.height+'px';slot.setAttribute('aria-hidden','true');card.before(slot);
   const portal=document.createElement('dialog');portal.className='detail-portal';portal.setAttribute('aria-label',(card.querySelector('h2')?.textContent||'账号')+' · 详情');accounts.parentElement.append(portal);r.portal=portal;r.slot=slot;
   portal.append(card);content.hidden=false;card.classList.add('is-expanded');portal.showModal();
   const close=()=>card.querySelector('.detail-toggle')?.click();portal.addEventListener('cancel',e=>{e.preventDefault();close();});portal.addEventListener('click',e=>{if(e.target===portal){const b=card.getBoundingClientRect();if(e.clientX<b.left||e.clientX>b.right||e.clientY<b.top||e.clientY>b.bottom)close();}});
   const dest=card.getBoundingClientRect();const from=`translate(${origin.left-dest.left}px,${origin.top-dest.top}px) scale(${origin.width/dest.width},${origin.height/dest.height})`;
   animate(card,r,from,'none',true,()=>{card.querySelector('.detail-toggle')?.focus({preventScroll:true});});
  }else if(r.portal){
   const current=card.getBoundingClientRect(),dest=r.slot.getBoundingClientRect();const to=`translate(${dest.left-current.left}px,${dest.top-current.top}px) scale(${dest.width/current.width},${dest.height/current.height})`;
   animate(card,r,'none',to,false,()=>{const portal=r.portal;r.slot.before(card);r.slot.remove();r.slot=null;r.portal=null;portal.close();portal.remove();content.hidden=true;shell.hidden=true;card.classList.remove('is-expanded');card.querySelector('.detail-toggle')?.focus({preventScroll:true});});
  }else{content.hidden=true;shell.hidden=true;card.classList.remove('is-expanded');}
 }
 function animate(card,r,from,to,open,done){
  const complete=()=>{if(r.complete!==complete)return;r.animations?.forEach(a=>a.cancel());r.animations=null;r.complete=null;card.classList.remove('detail-moving');done();};r.complete=complete;
  if(reduced.matches){complete();return;}card.classList.add('detail-moving');
  r.animations=[card.animate([{transform:from},{transform:to}],{duration:open?380:280,easing:'cubic-bezier(.22,.8,.2,1)',fill:'both'})];Promise.all(r.animations.map(a=>a.finished.catch(()=>{}))).then(complete);
 }
 function remove(card){finish(card);reset(card);const r=records.get(card);if(r?.portal){r.portal.close();r.portal.remove();r.slot?.remove();}visible.unobserve(card);records.delete(card);}
 const owner=accounts.ownerDocument;function visibility(){accounts.classList.toggle('motion-paused',owner.hidden);if(owner.hidden)records.forEach((_,c)=>reset(c));}
 owner.addEventListener('visibilitychange',visibility);const onReduce=()=>records.forEach((_,c)=>{reset(c);finish(c);});reduced.addEventListener('change',onReduce);window.addEventListener('blur',onReduce);
 const cleanup=()=>{records.forEach((_,c)=>remove(c));visible.disconnect();owner.removeEventListener('visibilitychange',visibility);reduced.removeEventListener('change',onReduce);window.removeEventListener('blur',onReduce);};
 if(typeof controller!=='undefined')controller.signal.addEventListener('abort',cleanup,{once:true});
 return {bind,expand,finish,remove};
})();

const expandedAccounts=new Set(),detailTabs=new Map();let currentProjects=[];
function organizeDetails(content,p){
 const groups=[['overview','概览',['环境与网络','授权与凭据']],['usage','用量',['上游额度观测','累计请求','已确认用量']],['backup','备份',['环境保护与备份']],['records','记录',['创建记录','测试采样与请求头检查','用量刷新记录','最近执行记录']]];
 const sections=[...content.children],nav=document.createElement('div');nav.className='detail-tabs';nav.setAttribute('role','tablist');nav.setAttribute('aria-label','账号详情分类');content.prepend(nav);
 const panels=[];let selected=detailTabs.get(p.slug)||'overview';
 const select=(id,focus=false)=>{selected=id;detailTabs.set(p.slug,id);for(const [key,button,panel] of panels){button.setAttribute('aria-selected',String(key===id));button.tabIndex=key===id?0:-1;panel.hidden=key!==id;if(key===id&&focus)button.focus();}};
 for(const [id,label,titles] of groups){
  const button=text(nav,'button',label,'detail-tab');button.type='button';button.dataset.focusId=p.slug+':tab:'+id;button.id='detail-tab-'+p.slug+'-'+id;button.setAttribute('role','tab');
  const panel=text(content,'div','','detail-panel');if(id==='usage')panel.classList.add('usage-panel');panel.id='detail-panel-'+p.slug+'-'+id;panel.setAttribute('role','tabpanel');panel.setAttribute('aria-labelledby',button.id);button.setAttribute('aria-controls',panel.id);
  for(const section of sections)if(titles.includes(section.querySelector('h3')?.textContent))panel.append(section);
  panels.push([id,button,panel]);button.onclick=()=>select(id);
  button.onkeydown=e=>{const index=panels.findIndex(x=>x[0]===selected);let next;if(e.key==='ArrowRight')next=(index+1)%groups.length;if(e.key==='ArrowLeft')next=(index+groups.length-1)%groups.length;if(e.key==='Home')next=0;if(e.key==='End')next=groups.length-1;if(next!==undefined){e.preventDefault();select(groups[next][0],true);}};
 }
 const actions=sections.find(s=>s.classList.contains('detail-actions'));
 for(const button of [...(actions?.children||[])]){const id=button.dataset.focusId?.endsWith(':auth-refresh')?'overview':'backup';panels.find(x=>x[0]===id)[2].append(button);}
 actions?.remove();select(selected);
}
function filterAccounts(){const q=document.querySelector('#account-search').value.trim().toLocaleLowerCase();let shown=0;for(const card of accounts.querySelectorAll('.account-card,.account-slot')){card.hidden=!card.dataset.search.includes(q);if(!card.hidden)shown++;}const empty=document.querySelector('#search-empty');if(empty)empty.hidden=!currentProjects.length||shown>0;}
document.querySelector('#add-account').onclick=()=>showAdd();document.querySelector('#cancel-add').onclick=()=>showAdd(false);document.querySelector('#account-search').addEventListener('input',filterAccounts);
function renderCard(p,data){
 let card=[...document.querySelectorAll('.account-card')].find(c=>c.dataset.account===p.slug);
 const detailScroll=card?.querySelector('.account-detail')?.scrollTop||0;
 if(!card){card=text(accounts,'article','','account-card');card.dataset.account=p.slug;cardMotion.bind(card);}else{cardMotion.finish(card);for(const child of [...card.children])if(!child.classList.contains('border-beam'))child.remove();}
 card.classList.toggle('has-issue',accountTone(p)==='status-bad'||p.network?.healthy===false||!!p.network?.timezone_warning||!!p.state?.storage_warning||!!p.portable_backup?.warning);
 const beam=card.querySelector('.border-beam')||text(card,'span','','border-beam');beam.setAttribute('aria-hidden','true');
 card.dataset.search=((p.label||'')+' '+p.slug).toLocaleLowerCase();
 const main=text(card,'div','','card-main'),heading=text(main,'div','','card-heading'),title=text(heading,'div','','account-title');
 const subscriptionHeading=text(title,'h2','Claude 订阅号','subscription-heading');text(subscriptionHeading,'span',subscriptionLabel(p.state),'subscription-badge');
 const needsAuth=['authorization_required','authorization_pending'].includes(p.reason);
 const headingActions=text(heading,'div','','card-heading-actions');
 const statusButton=text(headingActions,'button',p.routing?.disabled===true?'已停用':p.overall_ready?'可接单':p.protection?.phase==='creating'?'创建中':p.protection?.phase==='creation_failed'?'创建失败':p.reason==='missing'?'待创建环境':p.reason==='authorization_pending'?'等待授权':p.reason==='authorization_required'?'需要授权':'暂停接单','badge '+accountTone(p));
 const protection=p.protection||{phase:'not_created'},backup=p.portable_backup,central=p.central_dispatch||{reason:'unknown'};
 const centralLabels={eligible:'调度条件满足',cooldown:'中央冷却中',disabled:'中央已停用',unavailable:'中央暂不可用',unknown:'中央状态无法读取'};
 const statusPanel=renderStatusSummary(main,p);statusButton.classList.add('status-toggle');statusButton.setAttribute('aria-expanded',String(!statusPanel.hidden));statusButton.dataset.focusId=p.slug+':status';statusButton.onclick=()=>{const open=statusPanel.hidden;statusPanel.hidden=!open;statusButton.setAttribute('aria-expanded',String(open));if(open)statusExpanded.add(p.slug);else statusExpanded.delete(p.slug);};
 const identityRow=text(heading,'div','','account-identity-row');
 const email=text(identityRow,'p',p.identity?.email||p.label||'待授权账号','muted account-email');email.title=email.textContent;
 const inflight=text(identityRow,'span','在途 '+(p.state?.active_calls??'—'),'inflight-count');inflight.title='此账号当前正在处理的请求数量';

 const notice=protection.phase==='creating'?'正在准备此账号的独立运行环境，请查看下方进度。':protection.phase==='creation_failed'?'创建未完成，请查看下方失败步骤与原因。':p.reason==='missing'?'绑定 SOCKS 后创建此账号的独立运行环境。':needsAuth?'在容器浏览器内完成授权，完成后自动关闭浏览器并保存环境。':!p.overall_ready?(labels[p.reason]||centralLabels[central.reason]||'请展开详情查看原因。'):'';
 text(main,'p',notice,'card-notice '+(accountTone(p)==='status-bad'?'status-bad':''));
 if(p.network?.timezone_warning)text(main,'p',p.network.timezone_check_reason==='timezone_changed'?'出口时区与固定时区不同；继续使用 '+p.network.fixed_timezone+'。':'本次未能核对出口时区；继续使用已保存的时区。','card-notice status-bad');
 if(p.state?.authorization_issue)text(main,'p',authorizationLabels[p.state.authorization_issue]||'授权未完成，请查看详情。','error');
 if(p.state?.storage_warning)text(main,'p','凭据保存或备份异常，请检查存储；有效调用继续按 CPA 原逻辑处理。','error');
 if(p.state?.resources?.last_oom_at)text(main,'p','最近内存不足记录：'+new Date(p.state.resources.last_oom_at*1000).toLocaleString()+'，系统终止了容器内进程。请检查浏览器与内存用量。','status-bad');
 const creationActive=['creating','creation_failed'].includes(protection.phase);
 if(creationActive)renderCreation(main,p);renderActivity(main,p);
 renderAccountQuota(main,p);renderResetGrants(main,p);
 const actions=text(main,'div','','actions');
 const captureButton=text(actions,'button',p.state?.capture_audit?.capture_active?'采样中':'采样','secondary');captureButton.classList.toggle('status-ok',!!p.state?.capture_audit?.capture_active);captureButton.title='管理此账号的按数量采样与脱敏样本';captureButton.dataset.focusId=p.slug+':capture';captureButton.onclick=()=>openCaptureConsole(p);
 if(p.reason==='missing'&&['not_created','creation_failed'].includes(protection.phase)){
  const label=text(main,'label','账号 SOCKS 地址','proxy-entry'),input=document.createElement('input');input.type='text';input.spellcheck=false;input.autocomplete='off';input.placeholder='socks5h://用户名:密码@IP:端口';input.value=proxies[p.slug]||'';input.dataset.owner=p.slug;input.addEventListener('input',()=>proxies[p.slug]=input.value);label.append(input);main.append(actions);
 }
 function action(parent,operation,label,secondary=false){const b=text(parent,'button',label,secondary?'secondary':'');b.dataset.focusId=p.slug+':'+operation;b.disabled=working;b.addEventListener('click',()=>operate(p.slug,operation));return b;}
 const disabled=p.routing?.disabled===true;
 const switchAccount=action(actions,disabled?'account-enable':'account-disable',disabled?'启用':'停用',true);
 switchAccount.title=disabled?'恢复接收新任务，仍需通过账号及网络健康检查':'停止新任务，正在执行的请求继续完成；保留容器、环境与凭据';
 if(!p.routing||p.reason==='account_maintenance'){switchAccount.disabled=true;switchAccount.title='账号状态未确认或正在维护，请稍后重试';}
 if(p.reason==='missing'&&['not_created','creation_failed'].includes(protection.phase))action(actions,'create','校验代理并创建容器');
 if(p.reason==='authorization_required')action(actions,'auth-begin','打开浏览器授权');
 if(p.container){
  if(viewers[p.slug]){const link=text(actions,'a','进入容器浏览器','button-link');link.href=viewers[p.slug];link.target='_blank';link.rel='noreferrer noopener';}
  const stopped=p.reason==='container_stopped';
  if(!stopped){action(actions,'open-browser','浏览器',true);if(viewers[p.slug])action(actions,'close-browser','关闭容器浏览器',true);}
  if(p.reason==='authorization_pending')action(actions,'auth-cancel','取消本次授权',true);
  const restart=action(actions,'restart',stopped?'启动容器':'重启容器',true);
  if((p.state?.active_calls||0)>0||p.state?.refreshing||p.reason==='authorization_pending'||p.reason==='account_maintenance'){restart.disabled=true;restart.title='请等待正在执行的任务、刷新或授权完成后再重启';}
  if(p.state?.authorized){const b=action(actions,'account-update',p.state.account_updating?'正在刷新…':'刷新用量',true);b.classList.add('usage-refresh');b.disabled=working||p.state.account_updating||stopped;}
 }
 if(['backup_failed','recovery_check_failed'].includes(protection.phase)||(p.state?.authorized&&!protection.backup_verified))action(actions,'retry-backup','重试环境备份');
 if(!actions.children.length)actions.hidden=true;
 if(captureNeedsAttention(p))text(card,'p','请求采样或请求头存在异常，请立即查看详情中的测试采样记录。','status-bad');
 const details=text(card,'section','','account-detail');
 const toggle=text(headingActions,'button',expandedAccounts.has(p.slug)?'关闭详情':'详情','detail-toggle secondary');
 toggle.dataset.focusId=p.slug+':details';toggle.setAttribute('aria-expanded',String(expandedAccounts.has(p.slug)));toggle.setAttribute('aria-controls','details-'+p.slug);toggle.setAttribute('aria-label',(p.label||p.slug)+' · '+(expandedAccounts.has(p.slug)?'关闭详情':'详情'));
 details.hidden=!expandedAccounts.has(p.slug);
 const content=text(details,'div','','detail-content');content.id='details-'+p.slug;content.hidden=!expandedAccounts.has(p.slug);card.classList.toggle('is-expanded',!content.hidden);
 function showDetails(open){details.hidden=false;if(open)expandedAccounts.add(p.slug);else expandedAccounts.delete(p.slug);toggle.textContent=open?'关闭详情':'详情';toggle.setAttribute('aria-label',(p.label||p.slug)+' · '+toggle.textContent);toggle.setAttribute('aria-expanded',String(open));cardMotion.expand(card,details,content,open);}
 toggle.onclick=()=>showDetails(!expandedAccounts.has(p.slug));card.onkeydown=e=>{if(e.key==='Escape'&&expandedAccounts.has(p.slug)){e.preventDefault();showDetails(false);toggle.focus({preventScroll:true});}};
 let section=detail(content,'环境与网络');
 if(p.state?.egress_policy)text(section,'p','出站管理：Go · 请求头规则 '+p.state.egress_policy);
 const resources=p.state?.resources;if(resources?.memory_limit_bytes)text(section,'p','容器内存：'+Math.round((resources.memory_current_bytes||0)/1048576)+' MiB / '+Math.round(resources.memory_limit_bytes/1048576)+' MiB；峰值 '+Math.round((resources.memory_peak_bytes||0)/1048576)+' MiB');
 text(section,'p','容器编号：'+(p.container?p.container.slice(0,12):'未创建'));text(section,'p','中央调度：'+(centralLabels[central.reason]||'未知'),central.reason==='eligible'?'status-ok':'status-bad');
 if(p.container){
  if(revealedProxies[p.slug]){const label=text(section,'label','已绑定的 SOCKS 地址','proxy-entry'),input=document.createElement('input');input.type='text';input.readOnly=true;input.value=revealedProxies[p.slug];input.autocomplete='off';input.spellcheck=false;label.append(input);const hide=text(section,'button','收起 SOCKS 地址','secondary');hide.onclick=()=>{delete revealedProxies[p.slug];refresh(true);};}
  else action(section,'proxy-view','查看 SOCKS 地址（明文）',true);
 }
 if(central.retry_after)text(section,'p','中央预计可重试：'+new Date(central.retry_after).toLocaleString());
 const workerDispatch=p.state?.model_dispatch;
 if(workerDispatch){const blocked=Object.entries(workerDispatch).filter(([,v])=>!v.eligible);if(!blocked.length)text(section,'p','容器调度：当前模型均未被本地调度状态阻止','status-ok');else for(const [model,v] of blocked)text(section,'p','容器调度 · '+model+'：'+(v.reason==='cooldown'?'冷却中':v.reason==='disabled'?'已停用':'暂不可用')+(v.retry_after?' · 预计可重试 '+new Date(v.retry_after).toLocaleString():''),'status-bad');}
 if(p.state?.dispatch_issue==='cooldown_reset_unconfirmed')text(section,'p','冷却清除尚未确认保存，容器暂停接新任务，请重试清除。','status-bad');
 if(p.network){text(section,'p',p.network.healthy?'启动网络检查通过；不进行定时公网出口探测。':'网络检查未通过或本地监督失联，已暂停新任务。',p.network.healthy?'status-ok':'status-bad');if(p.network.fixed_timezone)text(section,'p','固定时区：'+p.network.fixed_timezone+' · 系统与浏览器语言：英语');if(p.network.observed_timezone&&p.network.timezone_warning)text(section,'p','本次出口时区：'+p.network.observed_timezone,'status-bad');if(p.network.network_checked_at)text(section,'p','启动检查：'+new Date(p.network.network_checked_at*1000).toLocaleString());if(p.network.last_success_at)text(section,'p','最近检查成功：'+new Date(p.network.last_success_at*1000).toLocaleString());if(p.network.checking)text(section,'p','正在检查代理和公网出口…');}
 if(p.exit_code!==undefined)text(section,'p','容器退出码：'+p.exit_code,p.exit_code===0?'':'status-bad');
 section=detail(content,'授权与凭据');
 const subscription=p.state?.subscription;
 text(section,'p','订阅档位：'+subscriptionLabel(p.state));
 if(p.state?.account_email_masked)text(section,'p','账号邮箱：'+p.state.account_email_masked);
 if(!p.state?.last_refresh)text(section,'p','最近成功刷新：尚无保存记录');
 if(!p.state?.next_refresh)text(section,'p','下次刷新：沿用 CPA 到期检查与失败重试机制，尚无固定时间');
 if(p.state){text(section,'p','凭据修订：'+p.state.revision);text(section,'p','刷新：'+(p.state.refreshing?'正在刷新，有效凭据继续服务':renewalLabels[p.state.renewal_state]||'空闲'),['sign_in_required','expired_sign_in_required','retry_scheduled'].includes(p.state.renewal_state)?'status-bad':p.state.refreshing?'':p.state.authorized?'status-ok':'');for(const [key,label] of [['expires','访问令牌到期（不是订阅到期）'],['last_refresh','最近刷新'],['next_refresh','最早下次检查']])if(p.state[key])text(section,'p',label+'：'+new Date(p.state[key]).toLocaleString(),key==='expires'&&Number.isFinite(Date.parse(p.state[key]))&&Date.parse(p.state[key])<=Date.now()?'status-bad':'');}else text(section,'p','尚无授权信息。');
 if(p.container)text(section,'p','打开浏览器会进入此账号原有环境，不会自动发起新的授权。关闭网页标签只是收起窗口；“关闭容器浏览器”才会停止浏览器。');
 if(p.last_success_at)text(section,'p','最近成功调用：'+new Date(p.last_success_at*1000).toLocaleString(),'status-ok');else text(section,'p','尚无成功调用记录；可接单表示本地条件通过。');
 section=detail(content,'环境保护与备份');text(section,'p',protectionLabels[protection.phase]||'环境保护状态未知',protection.phase==='ready'?'status-ok':failedPhases.has(protection.phase)?'status-bad':'');if(protection.environment_id)text(section,'p','环境编号：'+protection.environment_id.slice(0,12));if(protection.initial_backup)text(section,'p','初始环境备份：已完成','status-ok');if(protection.verified_at)text(section,'p','完整备份校验：'+new Date(protection.verified_at*1000).toLocaleString(),'status-ok');
 if(backup){text(section,'p',backup.state==='exported'?'加密备份已保存 · 凭据版本 '+backup.revision+' · '+new Date(backup.exported_at*1000).toLocaleString():backup.state==='not_created'?'创建环境后自动备份':backup.state==='not_exported'?'等待保存加密备份包':'备份位置暂不可用',backup.state==='exported'?'status-ok':['not_created','not_exported'].includes(backup.state)?'':'status-bad');if(backup.stale)text(section,'p','加密包为旧凭据版本，当前版本 '+backup.current_revision+'；正在等待自动导出更新。','status-bad');if(backup.environment_outdated)text(section,'p','加密包尚未更新到当前运行环境；已保留旧包，等待导出完成。','status-bad');if(backup.warning&&!backup.stale&&!backup.environment_outdated)text(section,'p',backup.state==='exported'?'最近一次加密导出未完成，上一份加密包保留，可重试。':'加密备份包尚未生成；容器内完整备份仍保留，请重试导出。','status-bad');if(backup.error_code)text(section,'p',({backup_too_large:'压缩后的加密包超过大小上限',backup_expanded_too_large:'备份内容超过解压大小上限',checkpoint_changed_retry_export:'备份期间凭据更新，请重新导出',backup_export_failed:'导出未完成，请检查存储空间与备份记录'})[backup.error_code]||'导出错误待检查','status-bad');}text(section,'p','本地备份不能覆盖整台主机丢失；异机副本尚未验证。');
 section=detail(content,'测试采样与请求头检查');const audit=p.state?.capture_audit||{};text(section,'p',audit.capture_active?'测试采样已开启：记录 Go 账号请求；不含浏览器和网络探测':'测试窗口未开启；刷新用量仍按既有规则留样');text(section,'p',`已观察请求：${audit.observed_requests||0}`);renderCaptureStatus(section,p);
 for(const [id,review] of Object.entries(p.response_reviews||{})){text(section,'p','最近样本：'+id);text(section,'p','HTTP 原始样本：'+(review.http_response==='complete'?'完整':'结束未确认'),review.http_response==='complete'?'status-ok':'help');text(section,'p','模型回复：'+({complete:'已观察到完整结束',end_unconfirmed:'未确认完整结束',upstream_error:'上游返回错误',not_observed:'该样本未判断模型回复'}[review.model_response]||'未判断'),review.model_response==='complete'?'status-ok':review.model_response==='upstream_error'?'status-bad':'help');text(section,'p','客户端是否完整接收：当前采样边界无法确认','help');}
 if(!creationActive&&protection.creation_steps?.length){section=detail(content,'创建记录');renderCreation(section,p);}
 section=detail(content,'用量刷新记录');
 const update=p.last_account_update;
 if(update){text(section,'p','操作记录：'+update.operation_id);const stages={controller_received:'中央管理已收到确认请求',worker_dispatch:'正在交给账号执行器',worker_response:'已收到执行器回执',controller_response:'管理结果已生成',controller_failed:'管理操作中断'};for(const event of update.events||[])text(section,'p',new Date(event.at*1000).toLocaleString()+' · '+(stages[event.stage]||event.stage)+(event.status?' · HTTP '+event.status:'')+(event.stage==='controller_response'?(event.ok?' · 更新成功':event.partial?' · 部分成功':' · 未更新'):''),event.stage==='controller_failed'||event.status>=400?'status-bad':'');}
 else text(section,'p','尚无操作回执；历史访问日志无法确认是否点过“确定刷新”。','help');
 section=detail(content,'上游额度观测');renderAccountQuota(section,p,true);renderResetGrants(section,p,true);if(p.state?.quota_observation?.reported)for(const line of quotaLines(p.state.quota_observation))text(section,'p',line);
 section=detail(content,'累计请求');if(p.statistics)text(section,'p','请求 '+p.statistics.requests+' · 执行尝试 '+p.statistics.attempts+' · 成功 '+p.statistics.successful_attempts+' · 失败 '+p.statistics.failed_attempts);
 section=detail(content,'已确认用量');if(p.usage){const u=p.usage;text(section,'p','输入：'+(u.totals.input_tokens??'未报告')+' · 输出：'+(u.totals.output_tokens??'未报告'));const counts=text(section,'p','');for(const [key,label] of [['confirmed','完整'],['partial','部分'],['unreported','未报告'],['invalid','异常']]){if(counts.childNodes.length)text(counts,'span',' · ');const n=u.attempt_counts[key];text(counts,'span',label+' '+n,n>0?(key==='confirmed'?'status-ok':key==='invalid'?'status-bad':''):'');}text(section,'p','模型报告值，不是账单；部分记录不计入合计。');}else text(section,'p','暂无用量记录。');
 section=detail(content,'最近执行记录');if(!p.attempts?.length)text(section,'p','暂无执行记录。');for(const a of p.attempts||[])text(section,'p',(results[a.state]||a.state)+' · '+a.id.slice(0,10)+(a.status?' · HTTP '+a.status:'')+(a.stop_reason?' · '+(stops[a.stop_reason]||a.stop_reason):''),attemptTone(a));
 const more=text(content,'div','','detail-actions');const exportButton=text(more,'button','导出账号','secondary');exportButton.dataset.focusId=p.slug+':account-export';exportButton.addEventListener('click',()=>transferDialog('export',p));if(p.state?.authorized&&!p.state.refreshing)action(more,'auth-refresh','立即刷新凭据',true);if(protection.backup_verified)action(more,'backup-export','更新加密备份',true);if(['container_stopped','worker_unavailable','network_status_unknown','binding_check_failed'].includes(p.reason)&&backup?.state==='exported')action(more,'backup-restore','从加密备份恢复',true);organizeDetails(content,p);details.scrollTop=detailScroll;
}

async function refresh(force=false){if(busy||(!force&&['INPUT','SELECT'].includes(document.activeElement?.tagName)))return;busy=true;const focusKey=document.activeElement?.dataset?.focusId;try{
 const token=sessionStorage.getItem(tokenKey);if(!token)throw Error('请返回管理首页登录。');
 const r=await fetch('/snapshot',{headers:{'X-Offline-View':token},cache:'no-store'});if(!r.ok)throw Error(r.status===401?'管理登录失效，请重新登录。':'状态读取失败；旧状态不能作为派单依据。');
 const data=await r.json();
 const providerSelect=document.querySelector('#account-provider');const oldProvider=providerSelect.value;providerSelect.replaceChildren();
 for(const [value,info] of Object.entries(data.providers||{})){const option=text(providerSelect,'option',info.label);option.value=value;}
 if([...providerSelect.options].some(o=>o.value===oldProvider))providerSelect.value=oldProvider;providerSelect.disabled=providerSelect.options.length===0;
 document.querySelector('#runtime-mode').textContent=data.runtime_mode==='managed'?'运行模式：账号独立容器 · 真实订阅通道待验收':data.runtime_mode==='closed_tls_test'?'闭网 HTTPS 测试 · 官方域名由本地测试服务响应 · 没有真实账号':'闭网模拟测试 · 没有真实账号';
 if(trackedAuthorization&&!working){const current=data.projects.find(p=>p.slug===trackedAuthorization);if(current){const phase=current.protection?.phase;const progress=document.querySelector('#progress');if(phase==='ready'){progress.textContent='授权已保存，浏览器已关闭，环境备份校验通过。实际接单资格请看账号卡片。';delete viewers[trackedAuthorization];trackedAuthorization='';}else if(phase==='authorizing'){progress.textContent='正在等待容器浏览器内的授权操作；完成后自动关闭浏览器并备份。';}else if(phase){progress.textContent=protectionLabels[phase]||'正在检查授权后的环境状态。';}}}
 renderLogging(data.logging_to_file);renderResourceMonitor(data.resource_monitor);renderTransfers(data.transfers||[]);
 for(const card of document.querySelectorAll('.account-card'))if(!data.projects.some(p=>p.slug===card.dataset.account)){cardMotion.remove(card);card.remove();}
 for(const child of [...accounts.children])if(!child.matches('.account-card,.account-slot'))child.remove();
 document.querySelector('#version').textContent='运行版本：'+data.release.candidate+' · 自动刷新并发：'+(data.refresh_workers??'未知');
 currentProjects=data.projects;
 document.querySelector('#count-all').textContent=data.projects.length;
 document.querySelector('#count-ready').textContent=data.projects.filter(p=>p.overall_ready).length;
 const pendingCount=data.projects.filter(p=>!p.overall_ready).length;document.querySelector('#count-pending').textContent=pendingCount;document.querySelector('#overview-pending').classList.toggle('has-pending',pendingCount>0);
 document.querySelector('#list-count').textContent=data.projects.length?String(data.projects.length):'';
 if(!data.projects.length){
  const empty=text(accounts,'div','','empty');
  empty.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><rect x="3" y="3" width="18" height="7" rx="2"/><rect x="3" y="14" width="18" height="7" rx="2"/><path d="M7 6.5h.01M7 17.5h.01M12 6.5h5M12 17.5h5"/></svg>';
  text(empty,'h3','添加你的第一个账号');text(empty,'p','每个账号拥有独立容器。绑定代理并完成浏览器授权后，在这里查看接单状态。');
  const steps=text(empty,'div','','onboarding');for(const [index,label] of ['绑定代理','浏览器授权','环境就绪'].entries()){const step=text(steps,'span','');text(step,'b',index+1);text(step,'span',label);}
  const button=text(empty,'button','添加账号');button.onclick=()=>showAdd();
 }
 for(const p of data.projects)renderCard(p,data);
 const noMatch=text(accounts,'p','没有匹配的账号，请尝试其他邮箱。','empty');noMatch.id='search-empty';noMatch.hidden=true;filterAccounts();
 const requestList=document.querySelector('#requests');requestList.replaceChildren();
 if(!data.requests.length)text(requestList,'p','尚无请求记录。账号开始接单后，可在这里核对每次请求的执行路径。');
 for(const group of data.requests){const block=text(requestList,'article','');text(block,'h3','请求 '+group.run);
 group.attempts.forEach((a,i)=>{text(block,'p','第 '+(i+1)+' 次 · 账号 '+a.owner+' · '+(results[a.state]||a.state)+(a.status?' · HTTP '+a.status:'')+' · 容器 '+(a.container?a.container.slice(0,12):'未派入'),attemptTone(a));
 if(a.response)text(block,'p','回复摘要：'+a.response.slice(0,16)+'…');});
 if(group.truncated)text(block,'p','记录超过页面上限，需查询完整本地记录。');}
 status.className='';status.textContent='更新于 '+new Date().toLocaleTimeString();
 }catch(e){renderLogging(null);renderResourceMonitor(null);status.textContent=e.message;status.className='error';document.querySelector('#overview-pending').classList.remove('has-pending');for(const id of ['count-all','count-ready','count-pending'])document.querySelector('#'+id).textContent='—';document.querySelectorAll('.account-card').forEach(cardMotion.remove);accounts.replaceChildren();const failure=text(accounts,'div','','empty');text(failure,'h3','暂时无法读取账号状态');text(failure,'p','请检查管理服务连接后重试。当前页面不显示过期的接单状态。');const retry=text(failure,'button','重新读取');retry.onclick=()=>refresh(true);document.querySelector('#requests').replaceChildren();}finally{busy=false;if(focusKey){[...document.querySelectorAll('[data-focus-id]')].find(el=>el.dataset.focusId===focusKey)?.focus({preventScroll:true});}}}
const selectedAccount=new URLSearchParams(location.search).get('account');if(selectedAccount)document.querySelector('#account-search').value=selectedAccount;
document.querySelector('#refresh').addEventListener('click',()=>refresh(true));refresh();setInterval(()=>{if(!document.hidden)refresh();},5000);

async function operate(slug,action){
 if(working||confirming)return;
 if(action==='account-disable'){
  confirming=true;let accepted=false;
  try{accepted=confirm('确定停用 '+(currentProjects.find(p=>p.slug===slug)?.label||slug)+'？\n将停止接收新任务，已经开始的请求继续完成。容器、账号环境与凭据保留，不退出登录。');}finally{confirming=false;}
  if(!accepted)return;
 }
 if(action==='account-update'){
  confirming=true;const dialog=document.querySelector('#usage-refresh-dialog');document.querySelector('#usage-refresh-account').textContent=currentProjects.find(p=>p.slug===slug)?.label||slug;dialog.returnValue='';
  let accepted=false;try{accepted=await new Promise(resolve=>{dialog.addEventListener('close',()=>resolve(dialog.returnValue==='confirm'),{once:true});dialog.showModal();});}finally{confirming=false;}
  if(!accepted){document.querySelector('#progress').textContent='已取消刷新用量，没有发送账号查询。';return;}
 }
 if(action==='restart'){
  confirming=true;const dialog=document.querySelector('#restart-dialog');document.querySelector('#restart-account').textContent=currentProjects.find(p=>p.slug===slug)?.label||slug;dialog.returnValue='';
  const accepted=await new Promise(resolve=>{dialog.addEventListener('close',()=>resolve(dialog.returnValue==='confirm'),{once:true});dialog.showModal();});confirming=false;if(!accepted)return;
 }
 if(action==='auth-cancel'){
  confirming=true;const dialog=document.querySelector('#cancel-auth-dialog');document.querySelector('#cancel-auth-account').textContent=currentProjects.find(p=>p.slug===slug)?.label||slug;dialog.returnValue='';
  const accepted=await new Promise(resolve=>{dialog.addEventListener('close',()=>resolve(dialog.returnValue==='confirm'),{once:true});dialog.showModal();});confirming=false;
  if(!accepted)return;
 }
 working=true;const progress=document.querySelector('#progress');
 const messages={'account-update':'正在通过此账号容器查询订阅档位和额度…','backup-export':'已请求更新加密备份，执行器继续运行…','backup-restore':'正在验证备份并恢复到新数据卷，保留原数据…','retry-backup':'正在使用已保存的授权重新备份和校验，不重新登录…',create:'正在校验代理配置、准备容器并检查网络…','auth-begin':'正在启动容器浏览器和授权回调…','open-browser':'正在恢复窗口并连接原来的容器浏览器…','close-browser':'正在关闭容器浏览器…','auth-complete':'正在保存凭据、关闭浏览器并校验完整环境备份…','auth-cancel':'正在取消授权…','auth-refresh':'正在立即刷新凭据；有效访问凭据仍可接单…',restart:'正在重启并核对持久状态…'};
 messages['account-disable']='正在停用此账号的新任务派发…';messages['account-enable']='正在恢复此账号的新任务派发…';
 progress.textContent=action==='proxy-view'?'正在读取此账号已绑定的 SOCKS 地址…':messages[action];document.querySelectorAll('article button').forEach(b=>b.disabled=true);
 if(action==='create'){const card=[...accounts.querySelectorAll('.account-card')].find(c=>c.dataset.account===slug);if(card)text(card.querySelector('.card-main'),'p','正在提交创建请求…','creation-submitting').setAttribute('role','status');}
 try{const body={slug,action};if(action==='create')body.proxy_url=proxies[slug];if(action==='auth-complete')body.state=pending[slug];
 const r=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json','X-Offline-View':sessionStorage.getItem(tokenKey)},body:JSON.stringify(body)});const data=await r.json();
 if(!r.ok){const code=data.error?.message||data.error;throw Error((labels[code]||'刷新或操作未完成，请查看账号的服务状态与刷新状态。')+(data.operation_id?' 操作记录：'+data.operation_id:''));}
 if(data.viewer_url){viewers[slug]=data.viewer_url;if(action==='auth-begin')trackedAuthorization=slug;}
 if(action==='close-browser'||action==='restart')delete viewers[slug];
 if(action==='proxy-view')revealedProxies[slug]=data.proxy_url;
 if(action==='create')delete proxies[slug];
 if(action==='auth-complete'||action==='auth-cancel')delete pending[slug];
 if(action==='auth-cancel'){delete viewers[slug];if(trackedAuthorization===slug)trackedAuthorization='';}
 progress.textContent=action==='account-update'?(data.ok?'账号档位与额度已更新。':data.partial?'部分资料更新成功；失败项目保留旧值，请查看卡片提示。':'本次查询未成功，已有资料保留；请查看卡片提示。'):action==='proxy-view'?'已显示此账号绑定的 SOCKS 地址。':action==='auth-cancel'?'已取消本次授权并关闭浏览器，账号与容器保留。':data.queued?'加密备份已排队，稍后自动更新结果；不额外停止调用。':data.viewer_url?(action==='auth-begin'?'浏览器已启动，请点击「进入容器浏览器」完成授权；完成后自动关闭并备份。':'原账号容器浏览器已打开，请点击「进入容器浏览器」。未重新发起授权。'):'操作已完成，账号状态已更新。';
 if(action==='account-update'&&data.operation_id)progress.textContent+=' 操作记录：'+data.operation_id;
 if(action==='account-disable')progress.textContent='账号已停用，不再接收新任务；已开始的请求继续完成，容器与凭据保留。';
 if(action==='account-enable')progress.textContent='账号已启用；健康检查和中央调度条件满足后恢复接单。';
 }catch(e){progress.textContent=e.message;}finally{working=false;await refresh(true);}
}

const accountForm=document.querySelector('#account-form');
accountForm.addEventListener('submit',async event=>{
 event.preventDefault();if(working)return;working=true;
 const feedback=document.querySelector('#account-feedback'),submit=document.querySelector('#account-submit');submit.disabled=true;feedback.className='';feedback.textContent='正在保存账号记录…';
 try{
  const proxy=document.querySelector('#account-proxy').value.trim();
  let parsed;try{parsed=new URL(proxy);}catch{throw Error('请填写有效的 SOCKS 地址。');}if(!['socks5:','socks5h:'].includes(parsed.protocol)||!parsed.hostname||!parsed.port)throw Error('请填写完整的 SOCKS5 地址和端口。');
  const body={action:'register-auto',provider:document.querySelector('#account-provider').value};
  const response=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json','X-Offline-View':sessionStorage.getItem(tokenKey)},body:JSON.stringify(body)});
  const value=await response.json();if(!response.ok)throw Error(labels[value.error?.message||value.error]||'账号未保存，请检查配置后重试。');
  proxies[value.slug]=proxy;accountForm.reset();trackedAuthorization='';showAdd(false);working=false;await refresh(true);await operate(value.slug,'create');
 }catch(error){feedback.className='error';feedback.textContent=error.message;}
 finally{working=false;submit.disabled=false;await refresh(true);}
});

// Account transfer: uses the same authenticated management bridge as account actions.
const transferPhases={discarding:'正在清理本次未启用的导入资源',discarded:'临时导入资源已清理，加密包保留',created:'已创建',uploading:'等待上传完成',draining:'暂停新派单，等待在途任务结束',exporting:'账号已停止，正在加密导出',complete:'导出完成',inspecting:'正在解密校验与检查兼容性',preview:'校验完成，等待确认导入',restoring:'正在恢复到新数据卷',imported_stopped:'导入完成，账号保持停用',activating:'正在启动并检查网络与环境',activated:'账号已启用',failed:'操作失败，原数据保留',interrupted:'操作中断，需要检查后继续'};
const transferErrors={transfer_container_readiness_failed:'启动检查未通过，账号已停止且保留数据；请检查 SOCKS 和网络后重新启用',transfer_container_start_failed:'容器启动失败，账号仍保持停用，可检查后重新启用',transfer_activation_failed:'启用未完成，账号已停止且保留数据，可检查后重试',transfer_activation_cleanup_failed:'启用失败且停止状态待核实，请勿重复启用，联系管理员检查',transfer_password_length:'迁移口令至少 12 字节，不能超过 1024 字节',transfer_password_or_archive_invalid:'口令错误或迁移包不完整，请检查后重新上传',transfer_duplicate_account:'此账号已经存在，不能重复导入',transfer_duplicate_environment:'此环境已经存在，不能重复导入',transfer_locale_change_rejected:'时区或语言不兼容，已阻止导入',transfer_provider_mode_mismatch:'迁移包的账号类型与当前服务模式不匹配',transfer_disk_space:'可用磁盘空间不足',transfer_account_already_held:'账号已有迁移或维护操作',transfer_authorization_pending:'请先完成或取消正在进行的授权',transfer_failed_review_required:'操作未完成；账号保持原数据，请检查任务后再恢复接单',transfer_interrupted_review_required:'控制器曾中断；不会自动重启账号或重放任务'};
async function transferRequest(action,body={}){
 const response=await fetch('/action',{method:'POST',headers:{'Content-Type':'application/json','X-Offline-View':sessionStorage.getItem(tokenKey)},body:JSON.stringify({action,...body})});
 const result=await response.json();if(!response.ok)throw Error(transferErrors[result.error]||result.error||'迁移操作失败');return result;
}
function transferDialog(kind,account){
 const d=document.createElement('dialog');d.className='transfer-dialog';d.setAttribute('aria-label',kind==='export'?'导出账号':'导入账号');
 const form=text(d,'form','');text(form,'h2',kind==='export'?'导出完整账号':'导入完整账号');
 text(form,'p',kind==='export'?'将暂停此账号的新任务，等待在途任务结束并关闭浏览器，保存凭据、浏览器资料、网络设置和原始采样。':'选择旧服务器导出的 .cpat 文件。校验后先展示兼容性结果，导入成功也不会立即启用账号。');
 if(account)text(form,'p','账号：'+account.label);
 let file,mode;
 if(kind==='import'){const label=text(form,'label','迁移包');file=text(label,'input','');file.type='file';file.accept='.cpat';file.required=true;}
 else{const label=text(form,'label','导出方式');mode=text(label,'select','');for(const [value,title] of [['migration','迁移：导出后原账号保持停止'],['backup','备份：导出后恢复原账号运行']]){const o=text(mode,'option',title);o.value=value;}}
 const label=text(form,'label',kind==='export'?'设置迁移包口令':'迁移包口令');const password=text(label,'input','');password.type='password';password.autocomplete=kind==='export'?'new-password':'off';password.required=true;password.minLength=12;
 text(form,'p','口令不会写入迁移包或日志，请自行保存。','help');
 const feedback=text(form,'p','','help');feedback.setAttribute('role','status');const actions=text(form,'div','','dialog-actions');const cancel=text(actions,'button','关闭','secondary');cancel.type='button';cancel.onclick=()=>d.close();const submit=text(actions,'button',kind==='export'?'开始导出':'上传并检查');submit.type='submit';
 form.onsubmit=async e=>{e.preventDefault();submit.disabled=true;cancel.disabled=true;try{
  if(kind==='export'){const job=await transferRequest('transfer-export',{slug:account.slug,mode:mode.value,password:password.value});password.value='';feedback.textContent='任务已创建：'+job.id+'。可关闭窗口，在账号列表上方查看进度。';}
  else{const selected=file.files[0];if(!selected)throw Error('请选择迁移包');let job=await transferRequest('transfer-upload',{bytes:selected.size});
   for(let offset=0;offset<selected.size;offset+=262144){const bytes=new Uint8Array(await selected.slice(offset,offset+262144).arrayBuffer());let binary='';for(let i=0;i<bytes.length;i+=8192)binary+=String.fromCharCode(...bytes.subarray(i,i+8192));await transferRequest('transfer-upload-chunk',{id:job.id,offset,data:btoa(binary)});feedback.textContent='正在上传 '+Math.round(Math.min(offset+262144,selected.size)/selected.size*100)+'%';}
   await transferRequest('transfer-inspect',{id:job.id,password:password.value});password.value='';feedback.textContent='上传完成，后台正在验证。可关闭窗口查看进度。';
  }
  await refresh(true);
 }catch(error){feedback.textContent=error.message;submit.disabled=false;}finally{cancel.disabled=false;}};
 document.querySelector('main').append(d);d.addEventListener('close',()=>d.remove(),{once:true});d.showModal();password.focus();
}
async function downloadTransfer(job,button){
 button.disabled=true;let writable;const parts=[];
 try{
  if(window.showSaveFilePicker){const handle=await window.showSaveFilePicker({suggestedName:job.slug+'-'+job.id.slice(0,8)+'.cpat'});writable=await handle.createWritable();}
  else if(job.bytes>512*1024*1024)throw Error('此浏览器不支持大文件流式保存，请用支持文件保存接口的 Chromium 浏览器下载。');
  let offset=0;while(offset<job.bytes){const part=await transferRequest('transfer-download',{id:job.id,offset});const bytes=Uint8Array.from(atob(part.data),c=>c.charCodeAt(0));if(!bytes.length||part.offset!==offset)throw Error('下载中断，服务器上的加密包仍然保留');if(writable)await writable.write(bytes);else parts.push(bytes);offset+=bytes.length;button.textContent='下载 '+Math.round(offset/job.bytes*100)+'%';}
  if(writable)await writable.close();else{const url=URL.createObjectURL(new Blob(parts,{type:'application/octet-stream'}));const a=document.createElement('a');a.href=url;a.download=job.slug+'-'+job.id.slice(0,8)+'.cpat';a.click();setTimeout(()=>URL.revokeObjectURL(url),60000);}
 }catch(error){if(writable)await writable.abort().catch(()=>{});document.querySelector('#progress').textContent=error.message;}finally{button.textContent='下载加密包';button.disabled=false;}
}
let transferAttentionKey='';
function renderTransfers(jobs){
 const root=document.querySelector('#transfer-jobs');if(!root)return;if(root.querySelector('button:disabled'))return;
 const history=document.querySelector('#transfer-history');
 const pending=jobs.filter(job=>!['activated','discarded'].includes(job.phase)&&(job.phase!=='complete'||job.held));
 const attentionKey=pending.map(job=>job.id+':'+job.phase).join('|');
 if(history){history.hidden=!jobs.length;if(attentionKey&&attentionKey!==transferAttentionKey)history.open=true;}
 transferAttentionKey=attentionKey;
 const summary=document.querySelector('#transfer-summary');if(summary)summary.textContent=pending.length?pending.length+' 项待处理':jobs.length+' 条记录';
 root.replaceChildren();root.hidden=!jobs.length;
 if(!jobs.length)return;
 for(const job of jobs){const row=text(root,'div','','transfer-job');text(row,'strong',(job.slug||'待识别账号')+' · '+(transferPhases[job.phase]||job.phase));text(row,'small','任务 '+job.id.slice(0,8),'help');
  if(job.error)text(row,'p',transferErrors[job.error]||job.error,'status-bad');
  if(job.preview){text(row,'p',job.preview.account+' · '+job.preview.source_arch+' → '+job.preview.target_arch);if(Object.keys(job.runtime_changes||{}).length)text(row,'p','运行环境存在变化：'+Object.keys(job.runtime_changes).join('、')+'。保留原始记录，凭据内容不改写。','help');}
  if(job.kind==='export'&&job.phase==='complete'){const b=text(row,'button','下载加密包','secondary');b.onclick=()=>downloadTransfer(job,b);}
  if(job.kind==='import'&&['uploading','preview','failed','interrupted'].includes(job.phase)){const b=text(row,'button','清理本次导入','secondary');b.onclick=async()=>{if(!confirm('只清理本次导入尚未启用的临时资源，加密包仍保留。是否继续？'))return;b.disabled=true;try{await transferRequest('transfer-discard',{id:job.id});}catch(e){document.querySelector('#progress').textContent=e.message;}finally{b.disabled=false;await refresh(true);}};}
  if(job.phase==='preview'){const b=text(row,'button','确认导入','secondary');b.onclick=async()=>{if(!confirm('已阅读架构差异。恢复到新数据卷，导入后保持停用，是否继续？'))return;b.disabled=true;try{await transferRequest('transfer-restore',{id:job.id,confirm_runtime_changes:true});}catch(e){document.querySelector('#progress').textContent=e.message;}finally{b.disabled=false;await refresh(true);}};}
  if(job.phase==='imported_stopped'||(job.kind==='export'&&job.held&&['complete','failed','interrupted'].includes(job.phase))){const b=text(row,'button',job.kind==='import'?'启用导入账号':'恢复原账号接单','secondary');b.onclick=async()=>{if(!confirm('请确认另一台机器上的同一账号已经停止运行。两端不能同时刷新凭据。是否启用此端？'))return;b.disabled=true;try{await transferRequest('transfer-activate',{id:job.id,other_host_stopped:true});}catch(e){document.querySelector('#progress').textContent=e.message;}finally{b.disabled=false;await refresh(true);}};}
 }
}
document.querySelector('#import-account')?.addEventListener('click',()=>transferDialog('import'));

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

  }
  session.subscribe((next, before) => {
    if (next.isAuthenticated !== before.isAuthenticated || next.apiBase !== before.apiBase || next.managementKey !== before.managementKey) sync();
  });
  let accountLocation = isAccountPage() ? location.pathname + location.search : '';
  addEventListener('popstate', () => {
    const now = isAccountPage() ? location.pathname + location.search : '';
    if (accountLocation !== now) { accountLocation = now; sync(); }
  });
  sync();
  // All container management views share the account snapshot. No provider credentials are copied.
(()=>{
 const names={'/':'仪表盘','/quota':'配额管理','/system':'模型信息'};
 const contextual={'/logs':'容器请求与回执','/config':'容器配置同步','/recommended-config':'容器运行配置','/ai-providers':'Claude 订阅账号'};
 const box=nativeDocument.createElement('div');box.id='container-management-linked';box.hidden=true;const view=box.attachShadow({mode:'open'});
 const css=nativeDocument.createElement('style');css.textContent='html[data-container-page] .main-content > :not(#container-management-linked){position:absolute!important;top:0;left:0;width:100%;visibility:hidden!important;pointer-events:none!important}html[data-container-page] .main-content > :not(#container-management-linked) *{visibility:hidden!important;pointer-events:none!important}#container-management-linked{min-width:0}#container-management-linked[hidden]{display:none!important}';nativeDocument.head.append(css);
 let last='',abort=null,timer=null,known=false,busy=false,requestAccount='';
 const route=()=>location.hash.replace(/^#/,'').split('?')[0]||'/';
 const el=(parent,tag,value,cls)=>{const e=nativeDocument.createElement(tag);if(value!==undefined)e.textContent=String(value);if(cls)e.className=cls;parent.append(e);return e;};
 const text=el;
 /* Read-only presentation of the native CPA snapshot; no accounting or routing. */
function quotaLines(observation) {
 const entries=Object.entries(observation?.signals||{});
 if(!observation?.reported||!entries.length)return ['上游尚未上报额度信息；本次 Token 统计不代表订阅剩余额度。'];
 const headers=Object.fromEntries(entries.map(([k,v])=>[k.toLowerCase(),v]));
 const stamp=new Date(observation.observed_at);
 const lines=['最近观测：'+(Number.isFinite(stamp.getTime())?stamp.toLocaleString():'时间未知')+'；这是历史观测，并非实时余额。'];
 for(const [window,label] of [['5h','5 小时窗口'],['7d','7 天窗口']]) {
  const prefix='anthropic-ratelimit-unified-'+window+'-';
  const raw=headers[prefix+'utilization'];
  if(raw!==undefined) {
   const ratio=Number(raw);
   lines.push(label+'已用：'+(String(raw).trim()!==''&&Number.isFinite(ratio)&&ratio>=0&&ratio<=1?Number((ratio*100).toFixed(2))+'%':'未能解释（原值：'+raw+'）'));
  }
  const reset=headers[prefix+'reset'];
  if(reset!==undefined){const date=new Date(Number(reset)*1000);lines.push(label+'重置时间：'+(/^[0-9]+$/.test(reset)&&Number.isFinite(date.getTime())?date.toLocaleString():'未能解释（原值：'+reset+'）'));}
 }
 lines.push('上游原始额度字段（仅展示，不据此修改派单）：');
 for(const [name,value] of entries.sort(([a],[b])=>a.localeCompare(b)))lines.push(name+'：'+value);
 return lines;
}
if(typeof module!=='undefined')module.exports={quotaLines};


// Explicit reported subscription fields only; no inference from usage or token lifetime.
function subscriptionLabel(state){
 const p=state?.account_observation?.profile?.values||{},v={...(state?.subscription||{}),...p};
 const raw=[v.subscription_type,v.plan_type,v.rate_limit_tier,v.organization_type].filter(Boolean).join(' · ');
 // Official naming checked 2026-11-25: Max 20x migrated to Ultra; Max 5x is Max.
 // Legacy upstream tier identifiers remain valid evidence; do not alter stored data or quota windows.
 if(/\bultra\b|claude_ultra|max[_ -]?20x/i.test(raw))return 'Ultra';
 if(/\bpro\b|claude_pro/i.test(raw))return 'Pro';if(/max/i.test(raw))return 'Max';
 if(/\bfree\b|claude_free/i.test(raw))return 'Free';return raw||'档位未报告';
}
function accountQuotaWindows(state){
 const active=state?.account_observation?.usage,passive=state?.quota_observation;
 const headers=Object.fromEntries(Object.entries(passive?.signals||{}).map(([k,v])=>[k.toLowerCase(),v]));
 const definitions=[['five_hour','5h','5 小时'],['seven_day','7d','7 天']];
 for(const [key,short,label] of [['seven_day_opus','7d_opus','Opus · 7 天'],['seven_day_sonnet','7d_sonnet','Sonnet · 7 天'],['seven_day_oi','7d_oi','Fable 5 · 7 天']]) {
  if(active?.values?.[key]||headers['anthropic-ratelimit-unified-'+short+'-utilization']!==undefined)definitions.push([key,short,label]);
 }
 const limits=Array.isArray(active?.values?.limits)?active.values.limits:[];
 const fables=limits.filter(x=>x?.kind==='weekly_scoped'&&/^fable( 5)?$/i.test(x.scope?.model?.display_name||''));
 const fable=fables.find(x=>x.is_active===true)||fables[0];
 const legacy=active?.values?.iguana_necktie;
 const fableValue=fable?{utilization:fable.percent,resets_at:fable.resets_at,is_active:fable.is_active}:legacy&&!['limit_dollars','used_dollars','remaining_dollars'].some(k=>legacy[k]!==undefined)?legacy:undefined;
 if(fableValue&&!definitions.some(x=>x[0]==='seven_day_oi'))definitions.push(['seven_day_oi','7d_oi','Fable 5 · 7 天']);
 return definitions.map(([key,short,label])=>{
  const value=key==='seven_day_oi'?(fableValue||active?.values?.[key]):active?.values?.[key],prefix='anthropic-ratelimit-unified-'+short+'-';
  const ratio=headers[prefix+'utilization'],n=ratio!==undefined&&String(ratio).trim()!==''?Number(ratio):NaN;
  const valid=Number.isFinite(n)&&n>=0&&n<=1;
  const activeStamp=Date.parse(active?.observed_at||''),passiveStamp=Date.parse(passive?.observed_at||'');
  // Missing/null/invalid values are not zero usage. Do not let an incomplete
  // newer record erase a valid earlier observation.
  const activeValid=Number.isFinite(value?.utilization)&&value.utilization>=0&&value.utilization<=100;
  const activeNewer=Number.isFinite(activeStamp)&&(!Number.isFinite(passiveStamp)||activeStamp>=passiveStamp);
  if(value?.is_active===false&&(!valid||activeNewer))return {label,active:false,reset:value.resets_at,stamp:active?.observed_at,source:'资料查询'};
  if(activeValid&&(!valid||activeNewer))return {label,percent:value.utilization,reset:value.resets_at,stamp:active?.observed_at,source:'资料查询'};
  return {label,percent:valid?n*100:undefined,reset:/^[0-9]+$/.test(headers[prefix+'reset']||'')&&Number.isFinite(new Date(Number(headers[prefix+'reset'])*1000).getTime())?new Date(Number(headers[prefix+'reset'])*1000).toISOString():undefined,stamp:passive?.observed_at,source:'模型回复'};
 }).filter(item=>item.label!=='Fable 5 · 7 天'||Number.isFinite(item.percent)||item.active===false);
}
function quotaCountdown(reset,now=Date.now()){
 const end=Date.parse(reset||'');if(!Number.isFinite(end))return '重置时间未报告';
 const minutes=Math.ceil((end-now)/60000);if(minutes<=0)return '已到重置时间，待更新';
 const days=Math.floor(minutes/1440),hours=Math.floor(minutes%1440/60),mins=minutes%60;
 return days?'距重置 '+days+'天 '+hours+'小时':hours?'距重置 '+hours+'小时 '+mins+'分钟':'距重置 '+mins+'分钟';
}
function renderAccountQuota(parent,p,showDetails=false){
 const wrap=text(parent,'section','','account-quota');wrap.setAttribute('aria-label','订阅额度');
 const sources=new Map();
 for(const item of accountQuotaWindows(p.state)){
  // A reported disabled window is useful in details, not an available card quota.
  if(!showDetails&&item.label==='Fable 5 · 7 天'&&item.active===false)continue;
  const stale=Number.isFinite(Date.parse(item.reset||''))&&Date.parse(item.reset)<=Date.now();
  const valid=Number.isFinite(item.percent)&&item.percent>=0&&item.percent<=100,remaining=valid?100-item.percent:undefined;
  const tone=stale?'quota-stale':valid&&remaining<30?'quota-danger':valid&&remaining<70?'quota-warning':'';
  const row=text(wrap,'div','','quota-window '+tone),heading=text(row,'div','','quota-heading'),label=text(heading,'span','');text(label,'span',item.label);
  text(heading,'strong',item.active===false?'未启用':valid?(stale?'上次剩余 ':'剩余 ')+Number(remaining.toFixed(2))+'%':'未报告');
  if(item.reset&&Number.isFinite(Date.parse(item.reset)))row.title='上游所报重置时间：'+new Date(item.reset).toLocaleString();
  if(item.active===false)text(row,'p','上游标记此额度未启用；不作为可用额度。','help');
  else {const meter=text(row,'div','','quota-meter');if(valid){meter.setAttribute('role','progressbar');meter.setAttribute('aria-label',item.label+(stale?'上次剩余额度':'剩余额度'));meter.setAttribute('aria-valuenow',String(remaining));meter.setAttribute('aria-valuemin','0');meter.setAttribute('aria-valuemax','100');const fill=text(meter,'span','');fill.style.width=remaining+'%';}}
  if(item.active!==false)text(showDetails?row:label,'small',quotaCountdown(item.reset),showDetails?'quota-countdown':'quota-inline-countdown');
  if(item.stamp){const date=new Date(item.stamp),key=item.source+' · '+(Number.isFinite(date.getTime())?date.toLocaleString():'观测时间未知');sources.set(key,[...(sources.get(key)||[]),item.label]);}
 }
 if(showDetails)for(const [stamp,labels] of sources)text(wrap,'p',(sources.size>1?labels.join('、')+' · ':'')+stamp,'help');
 const observation=p.state?.account_observation;
 for(const [key,label] of [['profile','档位'],['usage','额度']])if(observation?.[key]?.error)text(wrap,'p',label+'查询失败；'+(observation[key].observed_at?'显示上次成功结果。':'尚无结果。'),'status-bad');
 const capture=observation?.capture;
 if(showDetails&&capture)text(wrap,'p',capture.state==='complete'?'本次完整 HTTP 样本已加密保存 · '+capture.id:'本次 HTTP 样本未完整保存，不能用于完整重放。',capture.state==='complete'?'help':'status-bad');
 if(showDetails)text(wrap,'p','上次观测结果；到重置时间后需更新确认。','help');
}

function resetGrantSummary(state,now=Date.now()){
 const observation=state?.account_observation?.usage,block=observation?.values?.cedar_ember;
 if(!block)return {reported:false,error:observation?.error};
 const grants=Array.isArray(block.grants)?block.grants:[];
 let left=0,known=true,usable=0;
 for(const g of grants){
  if(!Number.isInteger(g.resets_left)||g.resets_left<0){known=false;continue;}
  const expired=g.ends_at&&Date.parse(g.ends_at)<=now;
  if(!expired)left+=g.resets_left;
  if(!expired&&block.eligible===true&&g.usable_now===true&&g.paused===false&&g.resets_left>0&&(!g.starts_at||Date.parse(g.starts_at)<=now)&&(!block.cooldown_until||Date.parse(block.cooldown_until)<=now)&&(g.use_requires_limit===false||block.at_limit===true))usable+=g.resets_left;
 }
 return {reported:true,left:known?left:undefined,usable,grants,stamp:observation.observed_at,error:observation.error};
}
function renderResetGrants(parent,p,showDetails=false){
 const view=resetGrantSummary(p.state);
 if(!view.reported||!(view.left>0))return;
 const section=text(parent,'section','','account-quota reset-grants');
 section.setAttribute('aria-label','重置卡');text(section,'strong','重置卡');
 if(!view.reported){text(section,'p','尚未报告；点击「刷新用量」读取。','help');return;}
 text(section,'p','剩余 '+(view.left===undefined?'未报告':view.left)+' 次 · 上次报告可用 '+view.usable+' 次');
 if(!showDetails)return;
 for(const g of view.grants)if(g.ends_at)text(section,'p','有效期至 '+new Date(g.ends_at).toLocaleString(),'help');
 if(view.error)text(section,'p','本次读取失败，保留上次结果。','status-bad');
 text(section,'p','目前仅展示，消耗入口尚未开放；刷新用量不会使用重置卡。','help');
}

 function link(parent,label,slug){const a=el(parent,'a',label,'button-link secondary');a.href='/accounts.html'+(slug?'?account='+encodeURIComponent(slug):'')+'#/';a.onclick=e=>{if(e.button||e.metaKey||e.ctrlKey||e.shiftKey)return;e.preventDefault();navigate(a.href);};return a;}
 function status(p){if(p.overall_ready)return '可接单';if(p.container_ready&&p.central_dispatch?.eligible!==true)return ({cooldown:'调度冷却中',disabled:'调度已停用',unavailable:'调度暂不可用',unknown:'调度状态未知'})[p.central_dispatch?.reason]||'调度暂不可用';return ({account_maintenance:'重启检查中',account_proxy_unavailable:'账号代理或出口检查失败',proxy_unavailable:'代理不可用',proxy_check_failed:'代理检查失败',container_stopped:'容器已停止',worker_unavailable:'执行器不可用',network_status_unknown:'网络状态未知',binding_check_failed:'环境绑定检查失败'})[p.reason]||(p.state?.authorized?'暂不可接单':'需要处理授权');}
 function section(parent,title){const s=el(parent,'section',undefined,'linked-section');el(s,'h2',title);return s;}
 function table(parent,headers,rows){const wrap=el(parent,'div',undefined,'linked-table-wrap'),t=el(wrap,'table'),head=el(t,'thead'),tr=el(head,'tr');headers.forEach(h=>el(tr,'th',h));const body=el(t,'tbody');for(const row of rows){const tr=el(body,'tr');row.forEach(v=>{const td=el(tr,'td');if(typeof v==='function')v(td);else td.textContent=v??'未报告';});}if(!rows.length)el(parent,'p','暂无记录。','help');}
 function render(data,path){
  updateContainerNavigation(data);
  const openDetails=new Set([...view.querySelectorAll('details[open][data-detail-key]')].map(e=>e.dataset.detailKey));
  const expanded=view.querySelector('details')?.open,focused=view.activeElement?.getAttribute('data-focus-key');
  view.replaceChildren();const style=el(view,'style');style.textContent=`:host{display:block;color:var(--text-primary,#222);font:14px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",sans-serif}:host([hidden]){display:none!important}*{box-sizing:border-box}main{max-width:1200px;margin:0 auto;padding:10px 0 28px}h1{font-size:28px;margin:0 0 8px}h2{font-size:18px;margin:0 0 12px}p{margin:8px 0;max-width:75ch}.help{color:var(--text-secondary,#555)}.linked-section{margin-top:28px}.linked-summary{display:flex;flex-wrap:wrap;gap:12px 28px;padding:18px 0;border-bottom:1px solid var(--border-color,#ddd)}.linked-summary strong{font-size:24px;font-variant-numeric:tabular-nums;margin-left:10px}.linked-table-wrap{max-width:100%;overflow:auto}table{border-collapse:collapse;width:100%;text-align:left}th,td{padding:12px 14px;border-bottom:1px solid var(--border-color,#ddd);vertical-align:top;overflow-wrap:anywhere;max-width:420px}th{font-weight:600;color:var(--text-secondary,#555)}a,button{color:var(--text-primary,#222);border:1px solid var(--border-color,#bbb);border-radius:8px;padding:9px 13px;display:inline-block;background:var(--bg-secondary,#fff);text-decoration:none;font:inherit;cursor:pointer}a:hover,button:hover{background:var(--bg-tertiary,#eee)}a:focus-visible,button:focus-visible,summary:focus-visible,select:focus-visible{outline:2px solid var(--text-primary,#222);outline-offset:3px}.ok{color:var(--success-color,#177044)}.bad,.status-bad{color:var(--error-color,#b42318)}.linked-actions{display:flex;gap:10px;flex-wrap:wrap;margin:16px 0}.linked-notice{padding:14px 0;border-bottom:1px solid var(--border-color,#ddd)}details{border-top:1px solid var(--border-color,#ddd);margin:24px 0;padding-top:16px}summary{cursor:pointer;font-weight:600}.account-quota{display:grid;gap:16px;max-width:560px;margin:16px 0}.quota-heading{display:flex;justify-content:space-between;gap:12px}.quota-heading strong{white-space:nowrap}.quota-countdown{font-size:12px;line-height:1.5;margin:6px 0 0;color:var(--text-secondary,#555)}.quota-meter{height:6px;border-radius:3px;background:var(--bg-tertiary,#ddd);overflow:hidden;margin-top:8px}.quota-meter span{display:block;height:100%;border-radius:inherit;background:var(--success-color,#177044)}.quota-stale .quota-meter span{background:var(--text-secondary,#777)}.quota-warning .quota-meter span{background:#b77912}.quota-danger .quota-meter span{background:var(--error-color,#b42318)}.quota-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,340px),460px));gap:20px;margin-top:24px}.quota-card{border:1px solid var(--border-color,#ddd);border-radius:16px;padding:20px;background:var(--bg-secondary,#fff);min-width:0}.quota-card h2{overflow-wrap:anywhere}.quota-card details{margin:20px 0}.quota-card a{padding:5px 10px;font-size:12px}.quota-card p{overflow-wrap:anywhere}@media(max-width:600px){h1{font-size:24px}th,td{padding:10px 8px;min-width:85px}.linked-summary{gap:10px 18px}}`;
  const shell=el(view,names[path]?'main':'details'),main=names[path]?shell:el(shell,'div'),projects=data.projects||[],summary=data.summary||{},config=data.scheduler_config||{};
  if(names[path])el(main,'h1',names[path]);else{shell.open=!!expanded;const caption=nativeDocument.createElement('summary');caption.textContent=contextual[path];caption.dataset.focusKey='context';shell.prepend(caption);}
  el(main,'p','账号独立容器 · 与「账号管理」使用同一份状态','help');
  const actions=el(main,'div',undefined,'linked-actions');link(actions,'管理账号与容器');const reload=el(actions,'button',path==='/quota'?'更新本地显示':'刷新状态');reload.dataset.focusKey='refresh';reload.onclick=()=>poll(path);
  const stats=el(main,'div',undefined,'linked-summary');for(const [name,value] of [['账号',projects.length],['可接单',projects.filter(p=>p.overall_ready).length],['在途请求',data.scheduler_in_flight??'未知']]){const item=el(stats,'span',name);el(item,'strong',value);}
  if(data.central_status_available===false)el(main,'p','中央调度状态暂时无法确认；当前不显示旧配置，也不把未知的在途请求当作零。','bad');
  const accountRows=()=>projects.map(p=>[p.label||p.slug,p.slug,td=>el(td,'span',status(p),p.overall_ready?'ok':'bad'),p.container?.slice(0,12)||'未创建',p.last_success_at?new Date(p.last_success_at*1000).toLocaleString():'尚无成功调用',td=>link(td,'查看账号',p.slug)]);
  if(['/', '/auth-files','/routing','/oauth'].includes(path)){
   const s=section(main,path==='/routing'?'实际容器调度账号':'容器账号');table(s,['名称','编号','状态','容器','最近成功调用','操作'],accountRows());
   if(path==='/auth-files')el(s,'p','凭据保存在各自容器的数据盘中。刷新、浏览器和环境操作请进入对应账号；这里不提供凭据文件下载。','help');
   if(path==='/oauth')el(s,'p','新增授权从账号卡片打开容器浏览器。已授权账号可进入原浏览器，不会自动退出或重新授权。','help');
  }
  if(['/', '/routing','/config','/recommended-config'].includes(path)){
   const s=section(main,'正在使用的调度设置');table(s,['策略','请求重试','最多重试账号','会话绑定'],[[config.strategy||'未知',config.request_retry??'未知',config.max_retry_credentials===0?'原版默认':config.max_retry_credentials??'未知',config.session_affinity===true?'开启':config.session_affinity===false?'关闭':'未知']]);
   el(s,'p','路由策略和重试设置保存后，在下一次请求或状态检查时同步；沿用 CPA 原有选择和冷却逻辑。','help');
   if(config.refresh_workers_running!==config.refresh_workers_configured)el(s,'p','自动刷新并发配置与正在运行的并发不同，需要在维护时重启中央服务后生效。','bad');
   if(path==='/routing'){const a=el(s,'a','打开配置面板');a.href='/management.html#/config';a.onclick=e=>{e.preventDefault();navigate(a.href);};}
  }
  if(path==='/'||path==='/logs'){
   const live=section(main,'各账号执行状态');table(live,['账号','容器内活动请求','当前状态'],projects.map(p=>[td=>link(td,p.label||p.slug,p.slug),p.state?.active_calls??'未知',td=>el(td,'span',status(p),p.overall_ready?'ok':'bad')]));el(live,'p','在途请求由中央调度器统计；容器活动请求为执行器当前值，等待派发或重试时两者可能短暂不同。','help');
   const s=section(main,'请求与容器回执');el(s,'p',`累计请求 ${summary.requests??'未报告'} · 执行尝试 ${summary.attempts??'未报告'} · 成功尝试 ${summary.successful_attempts??'未报告'} · 失败尝试 ${summary.failed_attempts??'未报告'}`);
   const filter=el(s,'label','按账号查看：'),select=el(filter,'select');select.setAttribute('aria-label','按账号筛选请求');select.dataset.focusKey='account-filter';el(select,'option','全部账号').value='';for(const p of projects)el(select,'option',p.label||p.slug).value=p.slug;
   if(!projects.some(p=>p.slug===requestAccount))requestAccount='';select.value=requestAccount;select.onchange=()=>{requestAccount=select.value;render(data,path);};
   const rows=[];for(const r of data.requests||[])for(const a of r.attempts||[]){const slug=a.owner?.toLowerCase();if(requestAccount&&slug!==requestAccount)continue;const p=projects.find(p=>p.slug===slug);rows.push([r.run,a.id,td=>p?link(td,p.label||p.slug,p.slug):el(td,'span',a.owner),a.container?.slice(0,12)||'未派入',a.state,a.status??'—',a.response?.slice(0,16)||'未收到完整回执']);}
   table(s,['请求编号','尝试编号','账号','容器','状态','HTTP','回复摘要'],rows);el(s,'p','在最近 20 个请求中筛选；同一请求的重试保留各次尝试编号，点击账号可查看其用量和运行状态。失败与未完成回复不计入已确认用量。'+(path==='/logs'?'下方原生日志仍是中央运行日志。':''),'help');
  }
  if(path==='/'){
   const s=section(main,'用量与上游额度');table(s,['账号','已确认输入 Token','已确认输出 Token','成功完整记录','上游额度'],projects.map(p=>[td=>link(td,p.label||p.slug,p.slug),p.usage?.totals?.input_tokens??'未报告',p.usage?.totals?.output_tokens??'未报告',p.usage?.attempt_counts?.confirmed??0,(p.state?.quota_observation?.reported||p.state?.account_observation?.usage?.observed_at)?'已收到历史观测':'未报告']));
   el(s,'p','Token 统计来自完整模型回复，不代表订阅剩余额度。不主动查询上游。','help');
  }
  if(path==='/quota'){
   el(main,'p','显示最近收到的额度；自动读取本地记录，不主动查询上游。需要重新查询额度，请进入账号管理使用「刷新用量」。','help');
   const grid=el(main,'div',undefined,'quota-grid');
   if(!projects.length)el(grid,'p','暂无订阅账号。','help');
   for(const p of projects){
    const q=el(grid,'section',undefined,'quota-card');el(q,'p','Claude 订阅号 · '+subscriptionLabel(p.state),'help');el(q,'h2',p.label||p.slug);el(q,'span',status(p),p.overall_ready?'ok':'bad');
    renderAccountQuota(q,p);renderResetGrants(q,p);
    const detail=el(q,'details');detail.dataset.detailKey=p.slug;detail.open=openDetails.has(p.slug);el(detail,'summary','观测来源与 Token 统计');
    for(const item of accountQuotaWindows(p.state)){const stamp=new Date(item.stamp);el(detail,'p',item.label+' · '+item.source+' · '+(Number.isFinite(stamp.getTime())?stamp.toLocaleString():'尚无观测时间'),'help');}
    el(detail,'p','已确认输入 Token：'+(p.usage?.totals?.input_tokens??'未报告')+' · 输出：'+(p.usage?.totals?.output_tokens??'未报告')+' · 完整记录：'+(p.usage?.attempt_counts?.confirmed??0));
    el(detail,'p','Token 统计不代表订阅剩余额度；到重置时间后需等待新观测确认。','help');
    const capture=p.state?.account_observation?.capture;if(capture)el(detail,'p',capture.state==='complete'?'完整 HTTP 样本已加密保存 · '+capture.id:'HTTP 样本未完整保存，不能用于完整重放。',capture.state==='complete'?'help':'bad');
    link(q,'查看账号',p.slug);
   }
  }
  if(path==='/system'){
   const s=section(main,'模型与账号绑定');const models=new Map();for(const p of projects)for(const m of p.models||[]){if(!models.has(m))models.set(m,[]);models.get(m).push(p);}
   table(s,['模型','绑定账号','本地可接单账号数'],[...models].map(([m,ps])=>[m,ps.map(p=>p.label||p.slug).join('、'),ps.filter(p=>p.overall_ready).length]));el(s,'p','模型来自本地注册清单，不代表账号已经验证可调用。此页只读取已保存的状态，不主动探测上游。','help');
  }
  if(path==='/ai-providers')el(main,'p','订阅账号由独立容器管理，不计入下方原生供应商 API Key 数量。');
  el(main,'p','运行版本：'+(data.release?.candidate||'未知')+' · 管理界面 accounts-ui17 · 更新于 '+new Date().toLocaleTimeString(),'help');
  if(focused)[...view.querySelectorAll('[data-focus-key]')].find(e=>e.dataset.focusKey===focused)?.focus({preventScroll:true});
 }
 function reconcile(){const state=session.getState(),path=route(),key=state.isAuthenticated&&!isAccountPage()&&(names[path]||contextual[path])?path:'';const parent=nativeDocument.querySelector('.main-content');if(parent&&box.parentElement!==parent)parent.append(box);if(last===key)return;last=key;abort?.abort();clearInterval(timer);busy=false;box.hidden=true;view.replaceChildren();nativeDocument.documentElement.removeAttribute('data-container-page');if(!state.isAuthenticated)known=false;if(!key)return;abort=new AbortController();poll(key);timer=window.setInterval(()=>{if(!nativeDocument.hidden&&!view.activeElement?.matches('input,select,textarea'))poll(key);},5000);}
 async function poll(path){if(busy||path!==last)return;busy=true;const signal=abort.signal;try{const s=session.getState();if(new URL(s.apiBase).origin!==location.origin)return;const r=await window.fetch('/v8/management/account-environments/snapshot',{headers:{Authorization:'Bearer '+s.managementKey},credentials:'omit',cache:'no-store',redirect:'error',signal});if(r.status===401||r.status===403){session.getState().logout();return;}if(!r.ok)throw Error('容器状态读取失败，请稍后刷新。');const d=await r.json();if(signal.aborted||path!==last)return;if(!d.runtime_mode){known=false;box.hidden=true;view.replaceChildren();nativeDocument.documentElement.removeAttribute('data-container-page');return;}known=true;box.hidden=false;nativeDocument.documentElement.toggleAttribute('data-container-page',!!names[path]);render(d,path);}catch(e){if(signal.aborted||path!==last)return;box.hidden=false;view.replaceChildren();const p=el(view,'p','无法读取容器状态，请重试；未显示过期的账号数据。');p.setAttribute('role','alert');const retry=el(view,'button','重试读取状态');retry.onclick=()=>poll(path);nativeDocument.documentElement.toggleAttribute('data-container-page',known&&!!names[path]);}finally{if(!signal.aborted)busy=false;}}
 new MutationObserver(reconcile).observe(nativeDocument.getElementById('root'),{childList:true,subtree:true});window.addEventListener('hashchange',reconcile);window.addEventListener('popstate',reconcile);window.addEventListener('cpa:navigation',reconcile);session.subscribe(()=>{last='';reconcile();});reconcile();
})();

  let committedLocation = router.state.location.key;
  router.subscribe(state => {
    if(state.navigation.state!=='idle'||state.location.key===committedLocation)return;
    committedLocation=state.location.key;
    const outer=state.location.state?.accountConsolePath;
    if(typeof outer==='string'&&/^\/(accounts|management)\.html(?:\?[^#]*)?$/.test(outer))history.replaceState(history.state,'',outer+location.hash);
    const now=isAccountPage()?location.pathname+location.search:'';
    if(now!==accountLocation){accountLocation=now;sync();}else mountNavigation();
    dispatchEvent(new Event('cpa:navigation'));
  });
})(dh, Zc, Fde);
