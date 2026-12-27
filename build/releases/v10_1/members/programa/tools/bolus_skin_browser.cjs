const fs=require('fs'),assert=require('assert');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'C:/Users/henri/.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules/playwright');
(async()=>{
 const html=fs.readFileSync(process.argv[2],'utf8').replace(/\n\}\)\(\);\s*<\/script>/,'\nwindow.__skinTest={state:BO,skin:SKIN,open:boAbrir};\n})();</script>');
 const browser=await chromium.launch({executablePath:'C:/Program Files/Google/Chrome/Application/chrome.exe',headless:true});
 try{
 const page=await browser.newPage({viewport:{width:1440,height:1100}}),errors=[],requests=[];
 page.on('pageerror',e=>errors.push(e.message));
 const shape=[65,65,65],body=Buffer.alloc(65**3);
 for(let z=0;z<65;z++)for(let y=0;y<65;y++)for(let x=0;x<65;x++)if(Math.hypot(x-32,y-32,z-32)<22)body[(z*65+y)*65+x]=255;
 const meta={forma:shape,esp:[2,2,2],extensao:[128,128,128],caixa:{x0:35,x1:95,y0:5,y1:45,z0:35,z1:95},previa:{forma:shape,sp:2,off:[0,0,0]},sem_mesa:true};
 await page.route('http://bolus.test/**',async route=>{
  const req=route.request(),u=new URL(req.url());
  if(u.pathname==='/')return route.fulfill({contentType:'text/html',body:html});
  if(u.pathname==='/api/bolus/abrir')return route.fulfill({json:meta});
  if(u.pathname==='/api/bolus/volume')return route.fulfill({contentType:'application/octet-stream',body});
  if(u.pathname==='/api/bolus/gerar'||u.pathname==='/api/bolus/aplicador/gerar'){requests.push(req.postDataJSON());return route.fulfill({json:{erro:'TEST_GENERATION_CAPTURED'}})}
  return route.fulfill({status:200,contentType:'image/png',body:Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=','base64')});
 });
 await page.addInitScript(()=>{window.uiTabelaDaPasta=()=>{}});
 await page.goto('http://bolus.test/');
 await page.evaluate(()=>window.__skinTest.open('phantom-A'));
 await page.waitForFunction(()=>window.__skinTest?.skin.hit?.series==='phantom-A');
 const canvas=page.locator('#bo-c3d');await canvas.scrollIntoViewIfNeeded();
 const rect=await canvas.boundingBox();assert(rect);
 await page.locator('[data-skin-tool="paint"]').click();
 await page.mouse.move(rect.x+rect.width*.5,rect.y+rect.height*.5);await page.mouse.down();
 await page.mouse.move(rect.x+rect.width*.54,rect.y+rect.height*.5,{steps:6});await page.mouse.up();
 await page.waitForFunction(()=>window.__skinTest.skin.points.size>10);
 const painted=await page.evaluate(()=>window.__skinTest.skin.points.size);assert(painted>10);
 const beforeRotation=await page.evaluate(()=>Array.from(window.__skinTest.skin.points.values()));
 await page.locator('[data-vista="dir"]').click();
 await page.waitForFunction(()=>window.__skinTest.skin.hit && window.__skinTest.state.cam.yaw===90);
 assert.deepEqual(await page.evaluate(()=>Array.from(window.__skinTest.skin.points.values())),beforeRotation,'rotation preserves physical paint coordinates');
 await page.locator('[data-vista="ant"]').click();await page.waitForFunction(()=>window.__skinTest.skin.hit && window.__skinTest.state.cam.yaw===0);
 await page.locator('[data-skin-tool="erase"]').click();await page.locator('#bo-skin-diameter').fill('80');
 await canvas.click({position:{x:rect.width*.52,y:rect.height*.5}});
 assert.equal(await page.evaluate(()=>window.__skinTest.skin.points.size),0,'eraser removes physical marks');
 await page.locator('[data-skin-tool="paint"]').click();await page.locator('#bo-skin-diameter').fill('20');
 await page.locator('[data-vista="dir"]').click();await page.waitForFunction(()=>window.__skinTest.skin.hit && window.__skinTest.state.cam.yaw===90);
 await canvas.click({position:{x:rect.width*.5,y:rect.height*.5}});
 await page.waitForFunction(()=>window.__skinTest.skin.points.size>10);
 const xyz=await page.evaluate(()=>Array.from(window.__skinTest.skin.points.values()));
 assert(Math.min(...xyz.map(p=>p[0]))<30,'painting after rotation hits the new physical skin surface');
 await page.locator('#bo-skin-generate').click();await page.waitForFunction(()=>document.getElementById('bo-estado').textContent.includes('TEST_GENERATION_CAPTURED'));
 assert.equal(requests.length,1);assert.equal(requests[0].b,'phantom-A');
 xyz.forEach(p=>['x','y','z'].forEach((k,a)=>{assert(requests[0].caixa[k+'0']<=p[a]);assert(requests[0].caixa[k+'1']>=p[a])}));
 await page.locator('input[name=bo-peca][value=aplicador]').check();
 await page.locator('#bo-skin-generate').click();await page.waitForFunction(()=>document.getElementById('bo-estado').textContent.includes('TEST_GENERATION_CAPTURED'));
 assert.equal(requests.length,2,'one request per click');assert('cateter' in requests[1],'painting with the applicator selected generates the applicator');
 assert.deepEqual(requests[1].caixa,requests[0].caixa);
 assert.equal(await page.getByText('TEST_GENERATION_CAPTURED').count(),1,'the refusal shows once');
 await page.locator('input[name=bo-peca][value=bolus]').check();
 for(const language of ['pt-BR','en','es','fr','de','it','pl','ar','bn','ko','zh-CN','ja']){
  await page.evaluate(lang=>document.documentElement.lang=lang,language);
  await page.waitForTimeout(10);
  assert((await page.locator('[data-skin-tool="paint"]').getAttribute('aria-label')).length>2);
 }
 await page.evaluate(()=>window.__skinTest.open('phantom-B'));
 await page.waitForFunction(()=>window.__skinTest?.skin.hit?.series==='phantom-B');
 assert.equal(await page.evaluate(()=>window.__skinTest.skin.points.size),0,'series change clears skin paint');
 assert.deepEqual(errors,[]);
 console.log(JSON.stringify({paintedPoints:painted,brush:true,eraser:true,physicalBox:true,seriesReset:true,languages:12,jsErrors:errors}));
 }finally{await browser.close()}
})().catch(e=>{console.error(e);process.exitCode=1});
