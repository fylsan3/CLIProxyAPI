const assert=require('node:assert/strict');
const {chromium}=require(process.env.CPA_PLAYWRIGHT_MODULE||'playwright');
(async()=>{
 const browser=await chromium.launch({executablePath:'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
 try{
  const page=await browser.newPage({viewport:{width:1360,height:1000},reducedMotion:'reduce'}),actions=[],errors=[];
  const base=new URL(process.env.CPA_SWITCH_FIXTURE_URL);
  await page.route('**/*',r=>new URL(r.request().url()).origin===base.origin?r.continue():r.abort());
  page.on('pageerror',e=>errors.push(e.message));
  page.on('request',r=>{if(r.method()==='POST')actions.push(JSON.parse(r.postData()));});
  await page.goto(base.href);
  const a=page.locator('.account-card[data-account="a"]'),b=page.locator('.account-card[data-account="b"]');
  await a.getByRole('button',{name:'停用',exact:true}).waitFor();
  page.once('dialog',d=>d.dismiss());await a.getByRole('button',{name:'停用',exact:true}).click();
  assert.equal(actions.length,0);
  page.once('dialog',d=>{assert(d.message().includes('已经开始的请求继续完成'));d.accept();});
  await a.getByRole('button',{name:'停用',exact:true}).click();
  await a.getByRole('button',{name:'启用',exact:true}).waitFor();
  assert.equal(await a.getByRole('button',{name:'已停用',exact:true}).count(),1);
  assert.equal(await b.getByRole('button',{name:'停用',exact:true}).count(),1);
  assert((await a.innerText()).includes('在途 1'));
  await page.reload();await a.getByRole('button',{name:'启用',exact:true}).waitFor();
  await a.getByRole('button',{name:'启用',exact:true}).click();
  await a.getByRole('button',{name:'可接单',exact:true}).waitFor();
  assert.deepEqual(actions,[{slug:'a',action:'account-disable'},{slug:'a',action:'account-enable'}]);
  assert.deepEqual(errors,[]);
  console.log(JSON.stringify({passed:true,cases:['cancel-no-action','single-account-disable','inflight-preserved','reload-persists','enable','B-unchanged'],provider_calls:0}));
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
