// Real Chromium DOM interactions, with every API fulfilled by fictional data.
const fs=require('fs'),path=require('path'),assert=require('assert');
const {chromium}=require(process.env.CPA_PLAYWRIGHT_MODULE||'playwright');
const root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CPA_TEST_CHROMIUM,headless:true,args:['--disable-background-networking']});
 try {
  const context=await browser.newContext();const page=await context.newPage();
  const calls=[],errors=[];page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
  let proxies=[{id:'a',endpoint:'socks5h://192.0.2.1:1080',enabled:true,max_connections:8,active_connections:0,reference:'cpa-socks://a'}];
  proxies.push({id:'blocked',endpoint:'socks5h://192.0.2.99:1080',enabled:true,allowed_by_installation:false,max_connections:8,active_connections:0,reference:'cpa-socks://blocked'});
  let accounts=[{name:'fixture-a.json',email:'a@example.invalid',plan_type:'plus',proxy_id:'a',disabled:false,status:'active'}];
  const full=fs.readFileSync(path.join(root,'ui/index.html'),'utf8');
  const start=full.indexOf('<details class="support-section" id="codex-management"');
  const markup=full.slice(start,full.indexOf('</details>',start)+10);
  const html='<html lang="zh-CN"><meta charset="utf-8"><style>'+fs.readFileSync(path.join(root,'ui/style.css'),'utf8')+'</style><main>'+markup+'</main><script>'+fs.readFileSync(path.join(root,'ui/codex.js'),'utf8')+'</script></html>';
  await page.route('**/*',async route=>{
   const req=route.request(),url=new URL(req.url());
   if(url.origin!=='http://cpa-fixture.invalid')throw Error('unexpected external request '+url.origin);
   if(url.pathname==='/'){await route.fulfill({contentType:'text/html',body:html});return;}
   const method=req.method(),body=req.postDataJSON();calls.push({path:url.pathname,method});let result={};
   if(url.pathname==='/codex/accounts')result={enabled:true,accounts};
   else if(url.pathname==='/codex/proxies'){
    if(method==='PUT'&&body.url?.includes('192.0.2.99')){await route.fulfill({status:403,contentType:'application/json',body:JSON.stringify({error:'socks_endpoint_not_in_installation_policy'})});return;}
    if(method==='PUT') {const old=proxies.find(x=>x.id===body.id);const row={...old,...body,endpoint:body.url?body.url.replace(/\/\/.*@/,'//'):old?.endpoint,reference:'cpa-socks://'+body.id,active_connections:0};proxies=proxies.filter(x=>x.id!==body.id).concat(row);}
    if(method==='DELETE')proxies=proxies.filter(x=>x.id!==body.id);
    result={proxies};
   }else if(url.pathname==='/codex/accounts/status')accounts[0].disabled=body.disabled;
   else if(url.pathname==='/codex/accounts/binding')accounts[0].proxy_id=body.proxy_url.split('://')[1];
   else if(url.pathname==='/codex/oauth')result={url:'https://auth.openai.com/oauth/authorize?state=fictional'};
   else if(url.pathname==='/codex/callback')result={status:'ok'};
   else if(url.pathname==='/snapshot')result={projects:[{slug:'fictional-claude',identity:{email:'claude@example.invalid'}}]};
   else if(url.pathname==='/action'){assert.equal(body.action,'proxy-view');result={proxy_url:'socks5h://fixture:fixture@192.0.2.2:1080'};}
   else throw Error('unhandled fixture route '+url.pathname);
   await route.fulfill({contentType:'application/json',body:JSON.stringify(result)});
  });
  await page.goto('http://cpa-fixture.invalid/');assert.equal(calls.length,0);
  await page.getByText('Codex 与 SOCKS 管理',{exact:true}).click();
  await page.locator('[data-accounts]').getByText(/a@example.invalid/).waitFor();
  assert.equal(await page.locator('[data-binding] option[value="cpa-socks://blocked"]').count(),0);
  await page.locator('[data-proxies]').getByText(/主机策略未放行/).waitFor();
  const initial=calls.length;await page.waitForTimeout(500);assert.equal(calls.length,initial);
  await page.locator('input[name=id]').fill('b');await page.locator('input[name=url]').fill('socks5h://fixture:fixture@192.0.2.2:1080');
  await page.getByRole('button',{name:'保存代理',exact:true}).click();
  await page.locator('[data-proxies]').getByText(/b ·/).waitFor();assert.equal(await page.locator('input[name=url]').inputValue(),'');
  await page.locator('[data-accounts]').getByRole('button',{name:'停用',exact:true}).click();
  await page.locator('[data-binding]').selectOption('cpa-socks://b');
  await page.getByRole('button',{name:'绑定当前所选代理',exact:true}).click();
  await page.locator('[data-accounts]').getByText(/SOCKS b/).waitFor();
  await page.getByRole('button',{name:'开始 Codex 授权',exact:true}).click();
  await page.locator('[data-auth-link]').waitFor({state:'visible'});
  await page.locator('[data-callback]').fill('http://localhost:1455/auth/callback?code=fictional&state=fixture');
  await page.locator('[data-callback-submit]').click();
  await page.locator('[data-status]').getByText(/回调已提交/).waitFor();assert.equal(await page.locator('[data-callback]').inputValue(),'');
  await page.locator('[data-copy-claude]').click();await page.locator('[data-import-claude]').click();
  await page.locator('[data-status]').getByText(/地址已填入/).waitFor();
  assert.equal(await page.locator('input[name=url]').inputValue(),'socks5h://fixture:fixture@192.0.2.2:1080');
  await page.locator('input[name=id]').fill('denied');await page.locator('input[name=url]').fill('socks5h://192.0.2.99:1080');await page.getByRole('button',{name:'保存代理',exact:true}).click();
  await page.locator('[data-status]').getByText(/不在主机允许列表/).waitFor();
  assert.deepEqual(errors,[]);
  const out=path.join(root,'evidence/codex-ui');fs.mkdirSync(out,{recursive:true});
  await page.screenshot({path:path.join(out,'management.png'),fullPage:true});
  fs.writeFileSync(path.join(out,'result.json'),JSON.stringify({passed:['expand-only-fetch','no-background-poll','proxy-save-secret-cleared','disable-and-bind','oauth-link-callback','claude-proxy-read-only','blocked-proxy-not-selectable','policy-denial-explained'],calls,errors,real_accounts_used:false,production_changed:false},null,2));
  console.log('UI interaction passed: 8 workflows; no external service calls');
 } finally {await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
