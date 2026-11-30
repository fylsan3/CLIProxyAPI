// Offline regression: no production access, credentials, or account actions.
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const {chromium}=require(process.env.CPA_PLAYWRIGHT_MODULE||'playwright');
const root=path.resolve(__dirname,'..');
const project={slug:'fictional-a',label:'Fictional A',container:'fixture-container',state:{authorized:true,refreshing:false},protection:{phase:'ready',backup_verified:true},overall_ready:true,attempts:[]};
const data={providers:{claude:{label:'Claude'}},runtime_mode:'managed',release:{candidate:'fixture'},projects:[project],requests:[],transfers:[{id:'fictional-transfer',kind:'import',slug:'fictional-a',phase:'activated',preview:{account:'Fictional A',source_arch:'aarch64',target_arch:'x86_64'},runtime_changes:{architecture:true}}]};
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CPA_TEST_CHROME||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1400,height:1000},reducedMotion:'reduce'}),errors=[],writes=[];
  page.on('pageerror',e=>errors.push(e.message));
  await page.route('**/*',route=>{
   const req=route.request(),u=new URL(req.url());
   if(req.method()!=='GET'){writes.push(req.method());return route.abort();}
   if(u.origin!=='http://cpa-fixture.test')return route.abort();
   const name=u.pathname.slice(1)||'index.html';
   if(name==='snapshot')return route.fulfill({json:data});
   if(!/^[a-z_]+\.(js|css|html)$/.test(name)||!fs.existsSync(path.join(root,'ui',name)))return route.abort();
   return route.fulfill({body:fs.readFileSync(path.join(root,'ui',name)),contentType:name.endsWith('.js')?'text/javascript':name.endsWith('.css')?'text/css':'text/html'});
  });
  await page.goto('http://cpa-fixture.test/#fixture');
  const card=page.locator('.account-card');await card.waitFor();
  assert.equal(await page.locator('#count-all').innerText(),'1');
  assert.equal(await page.locator('#count-ready').innerText(),'1');
  const history=page.locator('#transfer-history');
  assert.equal(await history.getAttribute('open'),null);
  assert(await page.locator('#accounts').evaluate(e=>e.nextElementSibling.id==='transfer-history'));
  await history.locator('summary').click();
  assert((await page.locator('#transfer-jobs').innerText()).includes('账号已启用'));
  await history.locator('summary').click();
  assert((await card.boundingBox()).width<=321);
  if(process.env.CPA_UI_SCREENSHOT)await page.screenshot({path:process.env.CPA_UI_SCREENSHOT,fullPage:true});
  await card.locator('.detail-toggle').click();
  assert(await card.getByRole('button',{name:'立即刷新凭据',exact:true}).isVisible());
  await card.getByRole('tab',{name:'备份',exact:true}).click();
  const exp=card.getByRole('button',{name:'导出账号',exact:true});assert(await exp.isVisible());
  assert.equal(await exp.getAttribute('data-focus-id'),'fictional-a:account-export');
  assert(await card.getByRole('button',{name:'更新加密备份',exact:true}).isVisible());
  // Future plain action buttons without a focus marker must not blank the card.
  await page.evaluate(()=>{
   const content=document.createElement('div'),actions=document.createElement('div');actions.className='detail-actions';
   actions.append(document.createElement('button'));content.append(actions);organizeDetails(content,{slug:'plain-action'});
   if(!content.querySelector('#detail-panel-plain-action-backup button'))throw Error('Unmarked action lost');
  });
  await card.locator('.detail-toggle').click();
  project.state.authorized=false;project.overall_ready=false;project.reason='authorization_required';
  await page.locator('#refresh').click();await page.waitForFunction(()=>document.querySelector('#count-ready').textContent==='0');
  assert.equal(await card.count(),1);
  data.transfers[0].phase='imported_stopped';await page.locator('#refresh').click();
  await page.waitForFunction(()=>document.querySelector('#transfer-history').open);
  assert(await page.getByRole('button',{name:'启用导入账号',exact:true}).isVisible());
  await history.locator('summary').click();await page.locator('#refresh').click();
  await page.waitForFunction(()=>!busy);assert.equal(await history.getAttribute('open'),null);
  await page.setViewportSize({width:390,height:844});
  assert(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth));
  assert.deepEqual(errors,[]);assert.deepEqual(writes,[]);
  console.log(JSON.stringify({passed:true,cases:['activated-card','detail-action-routing','unmarked-action','unauthorized-card'],account_actions:0,upstream_requests:0}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
