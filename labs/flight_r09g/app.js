'use strict';
const VERSION='9.40.0',$=id=>document.getElementById(id);
let live=null,action=false,playing=false,seconds=0,last=0,frameTimes=[],pending=null;
const check=(v,m)=>{if(!v)throw Error(m)};
const ready=()=>!!live?.camera;
function deadline(p,ms,label){let t;return Promise.race([p,new Promise((_,r)=>t=setTimeout(()=>r(Error(label+' timeout')),ms))]).finally(()=>clearTimeout(t))}
async function get(path){const r=await deadline(fetch(path),60000,path);check(r.ok,path+' '+r.status);return r.json()}
async function post(path,data,ms=390000){const r=await deadline(fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}),ms,path);const j=await r.json();check(r.ok,j.error);return j}
function step(s){$('status').textContent=s;$('log').textContent+=s+'\n';post('/progress',{step:s},5000).catch(()=>{})}
function yieldPaint(){return new Promise(r=>setTimeout(r,30))}
function setFrame(t){
 const f=routeAt(t),B=BABYLON,c=live.camera;
 c.position.copyFrom(B.Vector3.FromArray(f.pos));c.setTarget(B.Vector3.FromArray(f.target));seconds=f.t;
 $('timeline').value=seconds;$('time').textContent=seconds.toFixed(1)+' / 117.5 s';$('phase').textContent=f.phase;$('height').textContent=Math.round(f.altitude)+' m';
 return f;
}
function control(on){for(const id of ['play','restart','timeline','full'])$(id).disabled=!on}
function play(on){playing=on;last=performance.now();$('play').textContent=on?'Pauzeren':'Afspelen'}
function tick(){
 const now=performance.now(),delta=now-last;last=now;
 if(playing){if(delta>0&&delta<2000)frameTimes.push(delta);setFrame(Math.min(ROUTE_DURATION,seconds+Math.min(delta,.5*1000)/1000));if(seconds>=ROUTE_DURATION)play(false)}
 live.scene.render();
}
async function loadMesh(name){const start=performance.now();step('Laden '+name);await yieldPaint();const r=await deadline(BABYLON.SceneLoader.ImportMeshAsync('','/',name,live.scene),180000,name);
 const meshes=r.meshes.filter(m=>m.getTotalIndices?.()>0);check(meshes.length>0,name+' leeg');
 return {meshes,triangles:meshes.reduce((n,m)=>n+m.getTotalIndices()/3,0),ms:performance.now()-start};
}
async function publish(report){const d=await post('/record',report);pending=d.backup==='PASS'?null:d.file;$('proof').textContent=d.backup==='PASS'?'Drive bevestigd · '+d.file:'Lokaal opgeslagen · '+d.file+' · '+d.backup;$('retry').hidden=!pending}
async function start(){
 let report={revision:'R09G',backend:'webgpu',version:VERSION,utc:new Date().toISOString(),userAgent:navigator.userAgent,secureContext:isSecureContext,status:'INCONCLUSIVE',errors:[],views:{},frames:{},assets:{}};
 try{
  step('WebGPU initialiseren');check(window.BABYLON&&BABYLON.Engine.Version===VERSION,'Babylon versie');check(navigator.gpu&&isSecureContext,'WebGPU niet beschikbaar');
  const B=BABYLON,canvas=document.createElement('canvas');canvas.width=960;canvas.height=720;$('view').replaceChildren(canvas);
  const engine=new B.WebGPUEngine(canvas,{antialias:true,preserveDrawingBuffer:true,stencil:true,adaptToDeviceRatio:false});live={engine,canvas,report,layers:{}};
  await deadline(engine.initAsync({jsPath:'vendor/glslang.js',wasmPath:'vendor/glslang.wasm'},{jsPath:'vendor/twgsl.js',wasmPath:'vendor/twgsl.wasm'}),45000,'WebGPU initialisatie');check(engine.isWebGPU===true,'Geen WebGPU');
  engine.setHardwareScalingLevel(1);engine.setSize(960,720,true);
  report.renderer=engine.getGlInfo?.()||null;report.battery_before=await post('/battery',{},9000).catch(()=>({status:'INCONCLUSIVE'}));
  report.primitive_probe=await primitiveProbe(engine,canvas);check(report.primitive_probe.visible==='PASS'&&report.primitive_probe.readback_status==='PASS','GPU proef onbeslist');
  const scene=new B.Scene(engine);scene.useRightHandedSystem=true;live.scene=scene;scene.clearColor=new B.Color4(.044,.075,.132,1);scene.fogMode=B.Scene.FOGMODE_EXP2;scene.fogColor=new B.Color3(.081,.123,.19);scene.fogDensity=.000105;
  const c=new B.FreeCamera('Vluchtcamera',B.Vector3.Zero(),scene);live.camera=c;scene.activeCamera=c;c.minZ=1;c.maxZ=64000;c.fov=.92;setFrame(0);
  engine.onContextLostObservable?.add(()=>{playing=false;report.errors.push('GPU context verloren');report.status='INCONCLUSIVE';step('GPU context verloren');control(false);post('/progress',{step:'GPU context verloren'}).catch(()=>{})});
  const hemi=new B.HemisphericLight('Sky',new B.Vector3(0,1,0),scene);hemi.intensity=.35;hemi.diffuse=new B.Color3(.7,.78,.95);hemi.groundColor=new B.Color3(.2,.22,.26);
  const moon=new B.DirectionalLight('Moon',new B.Vector3(-.4,-1,.3),scene);moon.intensity=.52;moon.diffuse=new B.Color3(.74,.82,1);
  const meta=await get('/world.json'), flight=await get('/flight.json');report.asset=meta.asset;report.overlay=meta.overlay;report.bundle=flight.bundle;
  const base=await loadMesh('world.glb');for(const [name,n] of Object.entries(meta.triangles))check(base.meshes.find(m=>m.name===name)?.getTotalIndices()/3===n,name);report.assets['world.glb']={triangles:base.triangles,ms:base.ms};live.layers.buildings=base.meshes.filter(m=>['walls','roofs','windows'].includes(m.name));
  const instances=await get('/instances.json'),overlay=await get('/layers.json');for(const [name,n] of Object.entries(meta.instances))check(instances[name].length===n,name);
  step('Winterbomen, sneeuw, straatlicht en infrastructuur');await yieldPaint();await populate(scene,instances,overlay,report);
  let atlas=null;for(const name of ['F.glb','gap.glb','city.glb','C.glb','D.glb','E.glb']){
   const a=await loadMesh(name);check(a.triangles===flight.files[name].triangles,name+' driehoeken');report.assets[name]={triangles:a.triangles,ms:a.ms};
   if(name==='F.glb')atlas=a.meshes[0].material;
   if(name==='gap.glb'){check(atlas,'F atlas');for(const m of a.meshes)m.material=atlas;}
  }
  for(const mat of scene.materials){const before=mat.onError;mat.onError=(effect,message)=>{report.errors.push(mat.name+' '+String(message).slice(0,2000));before?.call(mat,effect,message)}}
  const cap=engine.getCaps();for(const t of scene.textures)if('anisotropicFilteringLevel' in t)t.anisotropicFilteringLevel=Math.min(16,cap.maxAnisotropy||1);
  step('Shaders samenstellen');await deadline(scene.whenReadyAsync(),180000,'Shaders');report.quality={mode:'high',width:engine.getRenderWidth(),height:engine.getRenderHeight(),antialias:true,aniso:Math.min(16,cap.maxAnisotropy||1)};
  check(report.quality.width===960&&report.quality.height===720,'4:3 resolutie');action=true;
  const times=[0,52.15,70,90,110];for(let i=0;i<times.length;i++){
   const k='frame'+(i+1),f=setFrame(times[i]);step('Beeldcontrole '+(i+1)+' / '+times.length+' · '+f.phase);live.refreshForest?.();const warmStart=performance.now();await warmFrames(engine,scene,3);const warm_ms=performance.now()-warmStart;const captureStart=performance.now();
   const p=await captureGPU(engine,scene,canvas);report.views[k]={...f,...p.result,vegetation:live.forest,warm_three_frames_wall_ms:warm_ms,capture_wall_ms:performance.now()-captureStart,js_heap_bytes:performance.memory?.usedJSHeapSize??null};
   if(p.screenshot)report.frames[k]=p.screenshot;
   check(p.screenshot&&visibleStats(p.result.canvas)&&visibleStats(p.result.readback),k+' zichtbaarheidscontrole');
  }
  check(!report.errors.length,report.errors.join(' '));report.status='PASS';report.scope='native GPU scene loading and five nonuniform frames; not visual approval';report.battery_after=await post('/battery',{},9000).catch(()=>({status:'INCONCLUSIVE'}));
  setFrame(0);action=false;control(true);play(true);engine.runRenderLoop(tick);step('Vlucht actief · bewijs wordt naar Drive gestuurd');
 }catch(e){report.errors.push(String(e));report.status='INCONCLUSIVE';step('Controle onbeslist: '+e.message);action=false;if(live?.scene&&live.camera&&Object.keys(report.assets).length===7){control(true);setFrame(0);live.engine.runRenderLoop(tick)}}
 try{await publish(report)}catch(e){$('proof').textContent='Exportfout: '+e.message}
}
$('play').onclick=()=>{if(seconds>=ROUTE_DURATION)setFrame(0);play(!playing)};
$('restart').onclick=()=>{setFrame(0);play(true)};
$('timeline').oninput=e=>{play(false);setFrame(Number(e.target.value))};
$('full').onclick=()=>document.fullscreenElement?document.exitFullscreen():$('view').requestFullscreen?.();
$('retry').onclick=async()=>{if(!pending)return;try{const d=await post('/retry',{file:pending});$('proof').textContent=d.backup+' · '+d.file;if(d.backup==='PASS'){pending=null;$('retry').hidden=true}}catch(e){$('proof').textContent=String(e)}};
setInterval(()=>{if(!live?.engine)return;$('fps').textContent=Math.round(live.engine.getFps())+' fps';if(frameTimes.length>20){const a=frameTimes.splice(0);post('/progress',{step:'Vlucht '+seconds.toFixed(1)+' s; '+Math.round(a.reduce((x,y)=>x+y,0)/a.length)+' ms/frame; '+Math.round(live.camera.position.y)+' m'}).catch(()=>{})}},5000);
start();
