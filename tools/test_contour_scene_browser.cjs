/* WebGL, controles e vídeo isolados. Somente duas faces artificiais, sem rede nem arquivos de mídia. */
const assert=require('node:assert/strict');
const {execFileSync}=require('node:child_process');
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const ui=JSON.parse(execFileSync(process.env.PYTHON||'python',['-B','-c',
  "import sys,json;sys.stdout.reconfigure(encoding='utf-8');sys.path[:0]=['tools','app','build'];"+
  "import radai_contour_scene_ui as s, radai_dicom_tools as t, radai_contour_editor_ui as e;"+
  "print(json.dumps(dict(js=t.JS+s.JS,css=e.CSS)))"],{cwd:__dirname+'/..',encoding:'utf8'}));
const flags={headless:true,executablePath:process.env.CHROME_EXECUTABLE,args:['--enable-unsafe-swiftshader']};

async function mount(page){
 await page.route('**/*',route=>route.abort());
 await page.setContent('<html lang="pt-BR"><section class="rce-dialog"><canvas tabindex="0" style="width:320px;height:240px"></canvas>'+
  '<aside class="rce-camera-panel" style="width:228px;height:280px"></aside></section></html>');
 await page.addStyleTag({content:ui.css});
 await page.addScriptTag({content:ui.js});
 await page.evaluate(()=>{
  const $=q=>document.querySelector(q);
  const canvas=$('canvas'),gl=canvas.getContext('webgl',{alpha:false,antialias:true,preserveDrawingBuffer:false});
  if(!gl)throw Error('WebGL indisponível');
  const v=RadaiContourScene.create(canvas),panel=RadaiContourScene.controls($('aside'),v,'pt-BR');
  function triangle(roi,y,color){return {roi,color,geometry_revision:1,vertices:[[-1,y,-1],[1,y,-1],[0,y,1]],faces:[[0,1,2]]};}
  const scene={session:'teste',meshes:[triangle(1,0,[255,0,0]),triangle(2,.1,[0,255,0])]};
  function uniform(name){
   const p=gl.getParameter(gl.CURRENT_PROGRAM);
   return [...gl.getUniform(p,gl.getUniformLocation(p,name))].map(n=>Math.abs(n)<1e-5?0:n);
  }
  function pixel(){
   v.draw();const c=new Uint8Array(4);gl.readPixels(canvas.width/2,canvas.height/2,1,1,gl.RGBA,gl.UNSIGNED_BYTE,c);
   if(gl.getError()!==gl.NO_ERROR)throw Error('Falha WebGL');
   return [...c];
  }
  const check=$('input[type=checkbox]'),record=$('.rce-rec');
  const calls=[],streams=[],downloads=[];
  window.fetch=async(url,options)=>{
   calls.push({url,method:options.method,data:JSON.parse(options.body)});
   if(window.delay)return new Promise(resolve=>{window.resume=()=>resolve({ok:true,json:()=>({ok:true})});});
   return {ok:true,json:()=>({ok:!window.deny})};
  };
  const capture=HTMLCanvasElement.prototype.captureStream;
  HTMLCanvasElement.prototype.captureStream=function(fps){
   const stream=capture.call(this,fps);
   streams.push({stream,node:this});return stream;
  };
  HTMLAnchorElement.prototype.click=function(){downloads.push({file:this.download,url:this.href});};
  Object.assign(window,{$,v,panel,scene,canvas,gl,uniform,pixel,check,record,calls,streams,downloads});
 });
}

async function geometry(page){
 const run=fn=>page.evaluate(fn);
 assert.equal(await run(()=>record.disabled&&check.disabled),true);
 await run(()=>{v.update(scene);v.view('ant');});
 const cameras={ant:[1,0,0,0,0,1,0,-1,0],post:[-1,0,0,0,0,1,0,1,0],
  esq:[0,1,0,0,0,1,1,0,0],dir:[0,-1,0,0,0,1,-1,0,0],
  sup:[-1,0,0,0,-1,0,0,0,1],inf:[1,0,0,0,-1,0,0,0,-1]};
 for(const [name,matrix] of Object.entries(cameras)){
  await page.locator('[data-view='+name+']').click();
  assert.deepEqual(await run(()=>[0,1,2,3,4,5,6,7,8].map(i=>uniform('uNrm')[(i%3)*3+Math.floor(i/3)])),matrix,name);
 }
 assert.equal(await run(()=>$('select').options.length),9);
 await page.locator('select').selectOption('5');
 assert.deepEqual(await run(()=>[...document.querySelectorAll('.rce-cam-angle input')].map(s=>+s.value)),[0,30]);
 await run(()=>{const s=$('.rce-cam-angle input');s.value=-45;s.dispatchEvent(new Event('input'));});
 assert.equal(await run(()=>$('.rce-cam-angle output').textContent),'RAO 45°');
 const [red,mix,green]=await run(()=>{
  v.view('ant');const red=pixel();v.opacity('1',.5);const mix=pixel();v.opacity(1,0);
  v.fit();v.update(scene);return [red,mix,pixel()];
 });
 assert.ok(red[0]>180&&red[1]<50&&green[1]>180&&green[0]<50);
 assert.ok(mix[0]>90&&mix[0]<155&&mix[1]>90&&mix[1]<155);
 assert.deepEqual(await run(()=>[v.uploads,v.triangles,gl.isEnabled(gl.BLEND),gl.getParameter(gl.DEPTH_WRITEMASK)]),[2,2,false,true]);
 await run(()=>{v.opacity(1,1);scene.meshes[0].color=[0,0,255];v.update(scene);});
 assert.ok(await run(()=>v.uploads===2&&pixel()[2]>180));
 await run(()=>{scene.meshes[0].geometry_revision++;v.update(scene);});
 assert.equal(await run(()=>v.uploads),3);
 await run(()=>{v.opacity(1,0);v.update({...scene,session:'nova'});v.view('ant');});
 assert.ok(await run(()=>pixel()[2]>180));
 const layout=await run(()=>{const p=$('.rce-camera');return [p.clientWidth,p.scrollWidth,p.clientHeight,p.scrollHeight];});
 assert.ok(layout[0]===layout[1]&&layout[2]<=280&&layout[3]>layout[2],JSON.stringify(layout));
 console.log('OK · eixos LPS, oito incidências, opacidade, cache de malhas e painel estreito');
}

async function pointer(page){
 const run=fn=>page.evaluate(fn);
 await page.locator('canvas').click({button:'right',position:{x:5,y:5}});
 const menu=page.locator('.rce-dialog > .rce-radial');
 assert.equal(await menu.count(),1);
 const bounds=await menu.boundingBox();assert.ok(bounds.x>=0&&bounds.y>=0);
 await menu.getByRole('button',{name:'aproximar'}).click();
 assert.equal(await menu.count(),0);
 assert.equal(await run(()=>$('.rce-camera output').textContent),'125%');
 await page.locator('[data-camera=pan]').click();
 const box=await page.locator('canvas').boundingBox();
 const drag=async()=>{
  await page.mouse.move(box.x+80,box.y+75);await page.mouse.down();
  await page.mouse.move(box.x+112,box.y+99);await page.mouse.up();
 };
 const before=await run(()=>uniform('uMVP').slice(12,14));
 await drag();
 const delta=async()=> (await run(()=>uniform('uMVP').slice(12,14))).map((v,i)=>Math.round((v-before[i])*100));
 assert.deepEqual(await delta(),[20,-20]);
 await run(()=>v.recenter());
 assert.deepEqual(await delta(),[0,0]);
 const joined=await run(()=>uniform('uMVP'));
 await run(()=>v.explode(1));
 assert.notDeepEqual(await run(()=>uniform('uMVP')),joined);
 await run(()=>v.explode(0));
 assert.deepEqual(await run(()=>uniform('uMVP')),joined);
 assert.equal(await run(()=>$('.rce-camera output').textContent),'125%');
 await page.locator('[data-camera=orbit]').click();await drag();
 assert.equal(await run(()=>$('.rce-cam-angle output').textContent),'RAO 14°');
 await page.locator('canvas').click({button:'right'});await page.keyboard.press('Escape');
 assert.equal(await menu.count(),0);
 assert.equal(await run(()=>v.uploads),5);
 console.log('OK · radial, zoom, recentralização, deslocamento e órbita');
}

async function video(page,format){
 const run=fn=>page.evaluate(fn),ext=format.toLowerCase();
 await page.locator('.rce-camera').getByRole('button',{name:format,exact:true}).click();
 await run(()=>{
  v.fit();v.view('ant');
  record.click();
 });
 assert.equal(await run(()=>calls.length),0);
 await run(()=>{window.deny=true;check.click();record.click();});
 await page.waitForFunction(()=>!check.checked);
 assert.ok(await run(()=>streams.length===0&&record.disabled));
 await run(()=>{window.deny=false;window.delay=true;check.click();record.click();record.click();panel.cancel();resume();});
 assert.equal(await run(()=>streams.length),0);
 assert.equal(await run(()=>calls.length),2);
 await run(()=>{window.delay=false;check.click();record.click();});
 await page.waitForFunction(()=>record.getAttribute('aria-pressed')==='true');
 assert.deepEqual(await run(()=>calls[2]),{url:'/api/recon3d/ato-de-gravacao',method:'POST',data:{formato:ext}});
 assert.ok(await run(()=>streams.length===1&&!streams[0].node.isConnected&&streams[0].stream.getAudioTracks().length===0));
 const px=await run(()=>[...streams[0].node.getContext('2d').getImageData(160,120,1,1).data]);
 assert.ok(px[2]>180,JSON.stringify(px));
 await run(()=>{canvas.style.width='400px';v.draw();});
 assert.equal(await run(()=>streams[0].node.width),320);
 await page.waitForFunction(()=>$('.rce-rec-title output').textContent==='00:01');
 await run(()=>{record.click();v.opacity(1,0);});
 await page.waitForFunction(()=>downloads.length===1);
 assert.match(await run(()=>downloads[0].file),new RegExp('^radioterapia_ai_3d_\\d{14}\\.'+ext+'$'));
 const frozen=await run(()=>[...streams[0].node.getContext('2d').getImageData(160,120,1,1).data]);
 assert.ok(frozen[2]>180,'Após Parar, a cena nova não pode entrar no vídeo.');
 assert.ok(await run(()=>!check.checked&&record.disabled&&streams[0].stream.getTracks().every(t=>t.readyState==='ended')));
 const dims=await run(async()=>{
  const vid=document.createElement('video');vid.src=downloads[0].url;
  await new Promise((resolve,reject)=>{vid.onloadeddata=resolve;vid.onerror=reject;});
  return [vid.videoWidth,vid.videoHeight];
 });
 assert.deepEqual(dims,[320,240]);
 await run(()=>{check.click();record.click();});await page.waitForFunction(()=>streams.length===2);
 await run(()=>panel.cancel());
 assert.ok(await run(()=>!check.checked&&streams[1].stream.getTracks().every(t=>t.readyState==='ended')));
 await run(()=>{check.click();record.click();});await page.waitForFunction(()=>streams.length===3);
 await run(()=>{v.dispose();panel.dispose();v.dispose();});
 assert.ok(await run(()=>!$('.rce-camera')&&downloads.length===1&&!gl.getParameter(gl.CURRENT_PROGRAM)&&
  streams[2].stream.getTracks().every(t=>t.readyState==='ended')));
 await run(()=>{
  window.MediaRecorder=undefined;
  const view=RadaiContourScene.create(canvas);
  const c=RadaiContourScene.controls($('aside'),view,'pt-BR');
  view.update(scene);
  if(!$('.rce-rec').disabled||!$('input[type=checkbox]').disabled)throw Error('Gravação sem suporte');
  c.dispose();view.dispose();
 });
 console.log('OK · declaração, registro, '+format+' real, resolução estável, cancelamento e descarte');
}

// A câmera vai de uma vista à outra girando: sai devagar, acelera, freia, e as barras acompanham.
async function turning(page){
 const run=fn=>page.evaluate(fn);
 await run(()=>{v.update(scene);v.view('ant',true);});
 assert.deepEqual(await run(()=>[...document.querySelectorAll('.rce-cam-angle input')].map(s=>+s.value)),[0,0]);
 const path=await run(()=>new Promise(done=>{
  const bar=$('.rce-cam-angle input'),seen=[],start=performance.now();
  $('[data-view=esq]').click();
  (function look(){const t=performance.now()-start;seen.push([t,+bar.value]);t<2600?requestAnimationFrame(look):done(seen);})();
 }));
 const at=ms=>path.reduce((a,b)=>Math.abs(b[0]-ms)<Math.abs(a[0]-ms)?b:a)[1],turned=path.map(p=>Math.abs(p[1]));
 assert.equal(turned.at(-1),90);
 assert.ok(turned.every((x,i)=>!i||x>=turned[i-1]-1),'o giro não volta atrás');
 assert.ok(Math.abs(at(300))<8&&Math.abs(at(1000))>25&&Math.abs(at(1000))<65&&Math.abs(at(1700))>82,JSON.stringify([at(300),at(1000),at(1700)]));
 assert.ok(new Set(turned).size>12,'poucos quadros: '+new Set(turned).size);
 // Pegar a cena no meio do giro interrompe o giro ali.
 await run(()=>{$('[data-view=dir]').click();});await page.waitForTimeout(900);
 const box=await page.locator('canvas').boundingBox();
 await page.mouse.move(box.x+80,box.y+75);await page.mouse.down();await page.mouse.up();
 const held=await run(()=>+$('.rce-cam-angle input').value);await page.waitForTimeout(700);
 assert.equal(await run(()=>+$('.rce-cam-angle input').value),held);
 assert.ok(Math.abs(held)<89,String(held));
 console.log('OK · giro com aceleração e freio, barras acompanham, arrastar interrompe');
}

(async()=>{
 const browser=await chromium.launch(flags);
 try{
  for(const format of ['WebM','MP4']){
   const page=await browser.newPage({reducedMotion:'reduce'}),errors=[];
   page.setDefaultTimeout(8000);page.on('pageerror',e=>errors.push(e.message));
   await mount(page);
   if(format==='WebM'){await geometry(page);await pointer(page);}
   else{
    await page.evaluate(()=>{scene.meshes[0].color=[0,0,255];v.update(scene);});
    if(await page.locator('.rce-camera').getByRole('button',{name:format,exact:true}).isDisabled()){
     console.log('PULADO · MP4 sem suporte neste navegador');await page.close();continue;
    }
   }
   await video(page,format);assert.deepEqual(errors,[]);await page.close();
  }
  const page=await browser.newPage({reducedMotion:'no-preference'});page.setDefaultTimeout(8000);
  await mount(page);await turning(page);await page.close();
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exitCode=1;});
