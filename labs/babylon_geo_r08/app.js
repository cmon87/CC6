'use strict';
const VERSION='9.40.0', $=id=>document.getElementById(id), log=$('log');
let live=null,busy=false,feedbackBusy=false,pendingFeedback=null;
let action=null,started=0,viewMode=null;

let qualityMode='high',focusMode=false;
const labels={viewRegion:'7 × 7 km',viewPilot:'RADION detail',both:'Test beide backends',gpu:'WebGPU',gl:'WebGL2',top:'Boven',orbit:'Schuin',save:'Bewijs opslaan',feedbackSend:'Feedback + beeld opslaan',retryFeedback:'Drive opnieuw proberen'};
const backendName=b=>b==='webgpu'?'WebGPU':'WebGL2';
const backendId=b=>b==='webgpu'?'stateGPU':'stateGL';
function activity(state,title,detail=''){const el=$('activity');el.dataset.state=state;$('activityTitle').textContent=title;$('activityDetail').textContent=detail;if(state!=='busy')$('elapsed').textContent='';}
function backendState(b,state,detail){const el=$(backendId(b));el.dataset.state=state;el.textContent=backendName(b)+': '+detail;}
function ready(){return Boolean(live?.camera&&live.report.status==='PASS');}
function syncControls(){const locked=Boolean(action)||!window.BABYLON||BABYLON.Engine.Version!==VERSION;for(const id of ['both','gpu','gl'])$(id).disabled=locked;for(const id of ['top','orbit','save','buildings','water','quality','allLayers','zoomIn','zoomOut','focus'])$(id).disabled=locked||!ready();$('viewRegion').disabled=locked||ready()&&live.report.world==='region';$('viewPilot').disabled=locked||ready()&&live.report.world==='pilot';for(const id of ['viewRegion','viewPilot'])$(id).setAttribute('aria-pressed',String(ready()&&live.report.world===(id==='viewRegion'?'region':'pilot')));$('feedbackSend').disabled=locked||!ready()||Boolean(pendingFeedback);$('retryFeedback').disabled=locked||!pendingFeedback;for(const id of ['category','score','comment'])$(id).disabled=locked||Boolean(pendingFeedback);$('feedbackOpen').disabled=locked;$('feedbackClose').disabled=locked;updateStats();for(const id of ['gpu','gl'])$(id).setAttribute('aria-pressed',String(ready()&&live.report.backend===(id==='gpu'?'webgpu':'webgl2')));for(const id of ['top','orbit'])$(id).setAttribute('aria-pressed',String(ready()&&viewMode===id));$('viewState').textContent=ready()?backendName(live.report.backend)+' · '+(live.report.world==='region'?'7 × 7 km':'RADION detail'):action?'Wereld wordt voorbereid':'Geen gevalideerde wereld';$('worldScope').textContent=ready()&&live.report.world==='region'?'49 km² · winternacht':'RADION · voorlopige hoogtes';}
function begin(id,title,detail){if(action)return false;action=id;started=performance.now();$(id).dataset.busy='true';$(id).textContent=title+'…';$(id).setAttribute('aria-busy','true');activity('busy',title,detail);syncControls();return true;}
function finish(){const id=action;if(id){delete $(id).dataset.busy;$(id).textContent=labels[id];$(id).removeAttribute('aria-busy');}action=null;syncControls();}
function step(title,detail){activity('busy',title,detail);}
function yieldPaint(){return new Promise(resolve=>{let done=false;const finish=()=>{if(!done){done=true;clearTimeout(t);resolve();}};const t=setTimeout(finish,150);requestAnimationFrame(()=>setTimeout(finish,0));});}
setInterval(()=>{if(action)$('elapsed').textContent=Math.floor((performance.now()-started)/1000)+' s';},250);
function immediate(title,fn){if(action||!ready())return;try{fn();syncControls();activity('ok',title,'Beeld bijgewerkt.');}catch(e){activity('error','Actie mislukt',String(e));}}
function note(s){log.textContent+='\n'+s;log.scrollTop=log.scrollHeight;}
function check(ok,msg){if(!ok)throw new Error(msg);}
function stop(){if(focusMode)focusView(false);viewMode=null;if(live){live.engine.stopRenderLoop();live.scene?.dispose();live.engine.dispose();live=null;}$('view').replaceChildren();}
function layers(){if(!live)return;for(const k of ['buildings','water'])for(const m of live.layers[k]||[])m.setEnabled($(k).checked);}
function deadline(p,ms,label){let t;return Promise.race([p,new Promise((_,reject)=>t=setTimeout(()=>reject(new Error(label+' timeout')),ms))]).finally(()=>clearTimeout(t));}
// Regional work stays explicit. High means native-density preview within a bounded pixel budget.
const PIXEL_BUDGET=2500000;
function qualityScale(w,h,dpr,cap,mode){w=Math.max(1,w);h=Math.max(1,h);const requested=mode==='high'?Math.min(3,Math.max(1,dpr||1)):1;return Math.min(requested,Math.sqrt(PIXEL_BUDGET/(w*h)),cap/w,cap/h);}
function applyQuality(){if(!live?.engine||!live.canvas||!live.scene)return;const e=live.engine,c=live.canvas,cap=e.getCaps?.()||{};const w=c.clientWidth||c.width||1,h=c.clientHeight||c.height||1;const scale=qualityScale(w,h,window.devicePixelRatio||1,cap.maxTextureSize||4096,qualityMode);if(typeof e.setHardwareScalingLevel==='function'){const old=e.getHardwareScalingLevel?.();if(!Number.isFinite(old)||Math.abs(old-1/scale)>.001)e.setHardwareScalingLevel(1/scale);else e.resize();}else e.resize();const aniso=qualityMode==='high'?Math.min(16,cap.maxAnisotropy||1):1;for(const t of live.scene?.textures||[]){if('anisotropicFilteringLevel' in t)t.anisotropicFilteringLevel=aniso;}live.quality={mode:qualityMode,scale,anisotropy:aniso,antialias:true,pixel_budget:PIXEL_BUDGET};updateStats();}
function settingsRecord(){return {...(live?.quality||{mode:qualityMode}),actual_size:live?.engine?[live.engine.getRenderWidth(),live.engine.getRenderHeight()]:null,layers:{terrain:true,buildings:$('buildings').checked,water:$('water').checked}};}
function updateStats(){const e=live?.engine;if(!e||!ready()){$('qualityState').textContent=(qualityMode==='high'?'Hoog':'Licht')+' · nog niet geladen';$('liveStats').textContent='Beeld nog niet geladen';return;}const w=e.getRenderWidth(),h=e.getRenderHeight(),fps=e.getFps?.();$('qualityState').textContent=(qualityMode==='high'?'Hoog':'Licht')+' · '+w+' × '+h;$('liveStats').textContent=(Number.isFinite(fps)&&fps>0?Math.round(fps)+' fps · ':'')+'afstand '+Math.round(live.camera.radius)+' m · '+w+' × '+h;}
function resizeView(){if(live?.engine&&live.canvas)applyQuality();}
function proofState(state,detail){$('proofState').dataset.state=state;$('proofState').textContent='Bewijs: '+detail;}
function focusView(on){if(on&&(!ready()||action))return;focusMode=on;document.body.classList.toggle('focusMode',on);$('focus').setAttribute('aria-pressed',String(on));$('exitFocus').hidden=!on;requestAnimationFrame(resizeView);}
function zoom(factor){const c=live.camera;c.radius=Math.min(c.upperRadiusLimit,Math.max(c.lowerRadiusLimit,c.radius*factor));viewMode=null;}
setInterval(updateStats,1000);

// Manual rendering must complete a frame, especially on WebGPU (9.40.0 endFrame submits work).
function submittedFrame(engine,scene){engine.beginFrame();try{scene.render();}finally{engine.endFrame();}}
function pixelStats(p,w,h){check(p.length>=w*h*4,'Pixel buffer incomplete');let different=0,nonuniform=0,opaque=0,transparent=0;const ref=[p[0],p[1],p[2]];for(let i=0;i<w*h*4;i+=16){if(Math.abs(p[i]-ref[0])+Math.abs(p[i+1]-ref[1])+Math.abs(p[i+2]-ref[2])>12)different++;if(p[i]!==p[i+1]||p[i+1]!==p[i+2])nonuniform++;if(p[i+3]===255)opaque++;if(p[i+3]===0)transparent++;}return{sampled:Math.ceil(w*h/4),different,nonuniform,opaque,transparent,first:[p[0],p[1],p[2],p[3]]};}
function snapshotCanvas(canvas,includePNG=true){const copy=document.createElement('canvas');copy.width=canvas.width;copy.height=canvas.height;check(copy.width>0&&copy.height>0,'Canvas size invalid');const ctx=copy.getContext('2d',{willReadFrequently:true});check(ctx,'2D capture unavailable');ctx.drawImage(canvas,0,0);const stats=pixelStats(ctx.getImageData(0,0,copy.width,copy.height).data,copy.width,copy.height);return{stats,screenshot:includePNG?copy.toDataURL('image/png'):null};}
function visibleStats(s){return s&&s.different>1000&&s.opaque>s.sampled*.5;}
async function warmFrames(engine,scene,n=4){for(let i=0;i<n;i++){await yieldPaint();submittedFrame(engine,scene);}}
async function captureGPU(engine,scene,canvas){submittedFrame(engine,scene);const w=engine.getRenderWidth(),h=engine.getRenderHeight();const result={width:w,height:h,frame_protocol:'beginFrame/render/endFrame; capture same JS turn'};let screenshot=null;try{const snap=snapshotCanvas(canvas);result.canvas=snap.stats;screenshot=snap.screenshot;}catch(e){result.canvas_error=String(e);}try{const p=await deadline(engine.readPixels(0,0,w,h,true,false),15000,'WebGPU readback');result.readback=pixelStats(p,w,h);}catch(e){result.readback_error=String(e);}return{result,screenshot};}
async function primitiveProbe(engine,canvas){let s;try{s=new BABYLON.Scene(engine);s.clearColor=new BABYLON.Color4(.08,.10,.13,1);const c=new BABYLON.ArcRotateCamera('gpu probe',-Math.PI/2,Math.PI/3,4,BABYLON.Vector3.Zero(),s);s.activeCamera=c;const box=BABYLON.MeshBuilder.CreateBox('gpu probe',{size:1.6},s);const mat=new BABYLON.StandardMaterial('gpu probe',s);mat.disableLighting=true;mat.emissiveColor=new BABYLON.Color3(.9,.2,.1);box.material=mat;await deadline(s.whenReadyAsync(),20000,'Primitive ready');await warmFrames(engine,s);const capture=await captureGPU(engine,s,canvas);return{...capture.result,visible:visibleStats(capture.result.canvas)?'PASS':'INCONCLUSIVE',readback_status:visibleStats(capture.result.readback)?'PASS':'INCONCLUSIVE'};}catch(e){return{visible:'INCONCLUSIVE',error:String(e)};}finally{s?.dispose();}}
const VIEWS={high:[-1.57,.14,10400],reveal:[-2.1,.78,1950],low:[-1.22,1.12,560],circle:[.66,1.01,530]};
function setView(id){
 const c=live.camera,[alpha,beta,radius]=VIEWS[id];
 c.setTarget(id==='high'?new BABYLON.Vector3(-236.927,0,-163.213):BABYLON.Vector3.Zero());
 Object.assign(c,{alpha,beta,radius});live.report.world=id==='high'?'region':'pilot';
 viewMode=id==='high'?'top':'orbit';
}
function camera(top){setView(top?'high':'low');}
function post(path,data,ms=390000){
 return deadline(fetch(path,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(data)}).then(async r=>{const d=await r.json();check(r.ok,d.error);return d}),ms,path);
}
function shot(){return live.canvas.toDataURL('image/jpeg',.95);}
async function publish(reports){
 proofState('busy','lokaal opslaan');step('Bewijs bundelen','Lokale ZIP en Drive controle');
 const d=await post('/evidence',{reports});
 proofState(d.backup==='PASS'?'ok':'warn',d.backup==='PASS'?'Drive bevestigd':'lokaal bewaard');
 note(d.file+' · '+d.backup);return d;
}
async function save(report){
 const d=await publish([{...report,preview_settings:settingsRecord(),manual_view:true,frames:{manual:shot()}}]);
 if(d.backup!=='PASS'&&report.feedback){pendingFeedback=d.file;$('retryFeedback').hidden=false;}
 return d;
}
function populate(scene,data){
 const B=BABYLON,V=B.Vector3;
 // All proxy dimensions in metres. Batched geometry and static thin instances.
 function batch(base,rows,color){
  const mat=new B.StandardMaterial(base.name+'Mat',scene);
  mat.disableLighting=true;mat.emissiveColor=B.Color3.FromHexString(color);base.material=mat;
  const buf=new Float32Array(rows.length*16);
  rows.forEach(([x,y,z,sx,sy,sz,angle],n)=>B.Matrix.Compose(new V(sx,sy,sz),B.Quaternion.RotationAxis(B.Axis.Y,angle||0),new V(x,y,z)).copyToArray(buf,n*16));
  base.thinInstanceSetBuffer('matrix',buf,16,true);
  base.thinInstanceRefreshBoundingInfo(true);
 }
 const box=(name)=>B.MeshBuilder.CreateBox(name,{size:1},scene);
 const trunk=[],crown=[],mast=[],bulb=[],signal=[];
 for(const [,x,y,z,k,h] of data.trees){
  const w=h*[.44,.52,.57,.6,.27,.54][k];
  trunk.push([x,y+h*.24,z,h*.03,h*.48,h*.03]);
  crown.push([x,y+h*.667,z,w,h*.666,w*.89,x+z]);
 }
 for(const [,x,y,z,w,h] of data.clusters)crown.push([x,y+h*.55,z,w*2,h*.85,w*1.7,x-z]);
 for(const [,x,y,z,k] of data.lights){
  const h=[9,6.6,4.4,7][k];
  if(k!==3)mast.push([x,y+h/2,z,.135,h,.135]);
  bulb.push([x,y+h,z,.64,.27,.44]);
 }
 for(const [,x,y,z] of data.poles)mast.push([x,y+3.45,z,.23,6.9,.23]);
 for(const [,x,y,z] of data.signals){mast.push([x,y+1.6,z,.11,3.2,.11]);signal.push([x,y+3.2,z,.32,.72,.28]);}
 batch(box('trunks'),trunk,'#1c2028');batch(box('poles'),mast,'#272e37');
 batch(box('lamps'),bulb,'#ffdea2');batch(box('signals'),signal,'#a03827');
 // Winter proxies share one geometry buffer.
 const canopy=B.MeshBuilder.CreateIcoSphere('canopy',{radius:.5,subdivisions:1,flat:true},scene);
 const positions=canopy.getVerticesData(B.VertexBuffer.PositionKind);
 const colors=[];for(let n=1;n<positions.length;n+=3){
  const a=positions[n]>.17?2.3:.78;colors.push(a,a,a,1);
 }
 canopy.setVerticesData(B.VertexBuffer.ColorKind,colors);
 batch(canopy,crown,'#273241');
 const lines=data.lines.map(([,p])=>p.map(q=>new V(...q)));
 const wires=B.MeshBuilder.CreateLineSystem('overhead',{lines},scene);wires.color=B.Color3.FromHexString('#242a32');
}
async function inspectView(scene,engine,id,r){
 setView(id);step(backendName(r.backend),id+' · kader en beeldcontrole');await warmFrames(engine,scene,3);
 const times=[];let last=performance.now();
 for(let n=0;n<10;n++){await yieldPaint();submittedFrame(engine,scene);const t=performance.now();times.push(t-last);last=t;}
 const canvas=live.canvas;
 const snap=snapshotCanvas(canvas,false);
 r.frames[id]=shot();
 const pixels=await deadline(engine.readPixels(0,0,canvas.width,canvas.height,true,false),15000,'readPixels');
 const gpu=pixelStats(pixels,canvas.width,canvas.height);
 r.views[id]={camera:live.camera.position.asArray(),target:live.camera.target.asArray(),times_ms:times,canvas:snap.stats,readback:gpu,heap:performance.memory?.usedJSHeapSize??null};
 check(visibleStats(gpu)&&visibleStats(snap.stats),id+' onvoldoende beeldvariatie');
}
async function run(backend,diagnostic=true){
 stop();backendState(backend,'busy','bezig');step(backendName(backend),'Onafhankelijke GPU controle');await yieldPaint();
 const report={stage:'CC6 R08',backend,world:'pilot',utc:new Date().toISOString(),userAgent:navigator.userAgent,status:'INCONCLUSIVE',errors:[],views:{},frames:{},version:BABYLON.Engine.Version,secureContext:isSecureContext};
 try{
 check(report.version===VERSION,'Babylon versie');
 const canvas=document.createElement('canvas');canvas.tabIndex=0;$('view').append(canvas);
 const opts={antialias:true,preserveDrawingBuffer:true,stencil:true,adaptToDeviceRatio:false};let engine;
 if(diagnostic)report.battery=await post('/battery',{},9000).catch(()=>({status:'INCONCLUSIVE'}));
 step(backendName(backend),'GPU context initialiseren');await yieldPaint();if(backend==='webgpu'){check(navigator.gpu&&isSecureContext,'WebGPU unavailable');engine=new BABYLON.WebGPUEngine(canvas,opts);live={engine,canvas,report,layers:{}};await deadline(engine.initAsync({jsPath:'vendor/glslang.js',wasmPath:'vendor/glslang.wasm'},{jsPath:'vendor/twgsl.js',wasmPath:'vendor/twgsl.wasm'}),45000,'WebGPU init');check(engine.isWebGPU===true,'Not WebGPU');}else{engine=new BABYLON.Engine(canvas,true,opts,false);live={engine,canvas,report,layers:{}};check(engine.webGLVersion===2,'Not WebGL2');}
 report.renderer=engine.getGlInfo?.()||null;report.caps={maxTextureSize:engine.getCaps().maxTextureSize};
 report.primitive_probe=await primitiveProbe(engine,canvas);
 check(report.primitive_probe.visible==='PASS'&&report.primitive_probe.readback_status==='PASS','Minimale GPU proef mislukt');
 const scene=new BABYLON.Scene(engine);scene.useRightHandedSystem=true;live.scene=scene;
 scene.clearColor=new BABYLON.Color4(.044,.075,.132,1);
 scene.fogMode=BABYLON.Scene.FOGMODE_EXP2;scene.fogColor=new BABYLON.Color3(.081,.123,.19);scene.fogDensity=.000105;
 const c=new BABYLON.ArcRotateCamera('inspect',-1,1,550,BABYLON.Vector3.Zero(),scene);live.camera=c;
 c.minZ=.9;c.maxZ=36000;c.lowerRadiusLimit=40;c.upperRadiusLimit=22000;c.upperBetaLimit=Math.PI/2-.025;
 engine.onContextLostObservable?.add(()=>{report.status='INCONCLUSIVE';report.errors.push('context lost');activity('error','GPU context verloren','Test opnieuw starten');syncControls()});
 scene.onMeshImportedObservable?.add(m=>{if(m.material&&m.material.onError==null)m.material.onError=(_,error)=>report.errors.push(String(error));});
 step(backendName(backend),'49 km², water en gebouwen laden');const start=performance.now();
 const get=async path=>{const res=await deadline(fetch(path),30000,path);check(res.ok,path+' '+res.status);return res.json()};
 const meta=await get('/world.json');report.asset=meta.asset;
 const result=await deadline(BABYLON.SceneLoader.ImportMeshAsync('','/','world.glb',scene),90000,'wereld');
 const all=result.meshes.filter(m=>m.getTotalIndices?.()>0);
 check(all.length===7,'lagen');report.meshes={};
 for(const [name,count] of Object.entries(meta.triangles)){
  const mesh=all.find(m=>m.name===name);check(mesh?.getTotalIndices()/3===count&&mesh.material,'Laag '+name);
  report.meshes[name]=count;
 }
 live.layers={buildings:all.filter(m=>['walls','roofs','windows'].includes(m.name)),water:all.filter(m=>['water','banks'].includes(m.name))};
 $('buildings').checked=$('water').checked=true;layers();
 step(backendName(backend),'Bomen, licht en infrastructuur');await yieldPaint();
 const data=await get('/instances.json');
 for(const [name,n] of Object.entries(meta.instances))check(data[name].length===n,name);
 populate(scene,data);report.instances=meta.instances;
 for(const mat of scene.materials){
  const before=mat.onError;
  mat.onError=(effect,message)=>{report.errors.push(mat.name+' · '+String(message).slice(0,2000));before?.call(mat,effect,message);};
 }
 report.memory_estimate_bytes={glb:meta.files['world.glb'].bytes,rgba_mipmaps:Math.ceil((3500**2+2400**2)*4*4/3)};
 setView('low');applyQuality();await deadline(scene.whenReadyAsync(),60000,'Shaders');
 report.load_ms=performance.now()-start;report.preview_settings=settingsRecord();
 if(diagnostic)for(const id of Object.keys(VIEWS))await inspectView(scene,engine,id,report);
 else {await warmFrames(engine,scene);check(visibleStats(snapshotCanvas(canvas,false).stats),'Geen zichtbare preview');}
 check(report.errors.length===0,report.errors.join(' '));
 setView('low');c.attachControl(canvas,true);report.scope='load and visible frames only';report.status='PASS';backendState(backend,'ok',diagnostic?'4 beelden':'actief');
 engine.runRenderLoop(()=>scene.render());
 }catch(e){report.errors.push(String(e));backendState(backend,'error','onbeslist');note(backend+' '+e);stop();}
 report.resources=performance.getEntriesByType('resource').filter(a=>a.name.startsWith(location.origin+'/')).slice(-16).map(a=>[a.name.split('/').pop(),a.responseStatus,a.duration]);
 return report;
}
async function execute(list,id){
 if(!begin(id,'Native controle','Eén gecombineerde bewijsbundel'))return;
 busy=true;const reports=[];
 try{
  for(const name of list)reports.push(await run(name));
  const result=await publish(reports);const all=reports.every(r=>r.status==='PASS');
  activity(all&&result.backup==='PASS'?'ok':'warn',reports.map(r=>backendName(r.backend)+' '+r.status).join(' · '),result.file+(result.backup==='PASS'?' · Drive bevestigd':' · alleen lokaal'));
 }catch(e){activity('error','Bewijs onvolledig',String(e));}
 finally{for(const r of reports)r.frames={};busy=false;finish();}
}
$('viewRegion').onclick=()=>immediate('Regio',()=>setView('high'));
$('viewPilot').onclick=()=>immediate('RADION',()=>setView('low'));
$('both').onclick=()=>execute(['webgpu','webgl2'],'both');$('gpu').onclick=()=>execute(['webgpu'],'gpu');$('gl').onclick=()=>execute(['webgl2'],'gl');$('top').onclick=()=>immediate('Bovenaanzicht',()=>{camera(true);viewMode='top';});$('orbit').onclick=()=>immediate('Schuin aanzicht',()=>{camera(false);viewMode='orbit';});for(const id of ['buildings','water'])$(id).onchange=()=>immediate((id==='buildings'?'Gebouwen':'Water')+($(id).checked?' zichtbaar':' verborgen'),layers);window.addEventListener('resize',resizeView);$('quality').value='high';$('quality').onchange=()=>immediate('Beeldkwaliteit aangepast',()=>{qualityMode=$('quality').value==='light'?'light':'high';applyQuality();});$('allLayers').onclick=()=>{immediate('Alle lagen zichtbaar',()=>{$('buildings').checked=true;$('water').checked=true;layers();});};$('zoomIn').onclick=()=>immediate('Ingezoomd',()=>zoom(.8));$('zoomOut').onclick=()=>immediate('Uitgezoomd',()=>zoom(1.25));$('focus').onclick=()=>focusView(!focusMode);$('exitFocus').onclick=()=>focusView(false);$('save').onclick=async()=>{if(!ready()||!begin('save','Bewijs opslaan','Screenshot voorbereiden'))return;try{await yieldPaint();submittedFrame(live.engine,live.scene);const d=await save({...live.report,manual_view:true,utc:new Date().toISOString()},live.canvas);activity(d.backup==='PASS'?'ok':'warn',d.backup==='PASS'?'Bewijs opgeslagen':'Lokaal opgeslagen',d.backup==='PASS'?'Drive bevestigd: '+d.file:'Drive niet bevestigd: '+d.file);}catch(e){activity('error','Bewijs niet bevestigd',String(e));note('Bewijsfout '+e);proofState('warn','niet bevestigd');}finally{finish();}};

function showFeedback(open){$('feedback').hidden=!open;$('feedbackOpen').setAttribute('aria-expanded',String(open));if(open)$('feedback').scrollIntoView?.({block:'nearest'});if(open&&!pendingFeedback&&!feedbackBusy)$('feedbackStatus').textContent=ready()?'Camerastand en zichtbare lagen worden vastgelegd.':'Laad eerst een wereld.';if(!action)activity('ok',open?'Feedback geopend':'Feedback gesloten','');resizeView();}
$('feedbackOpen').onclick=()=>showFeedback($('feedback').hidden);$('feedbackClose').onclick=()=>showFeedback(false);
$('feedbackForm').onsubmit=async e=>{e.preventDefault();const status=$('feedbackStatus');if(pendingFeedback){status.textContent='Probeer eerst de bestaande Drive opslag opnieuw.';return;}if(busy||feedbackBusy||!live?.camera||live.report.status!=='PASS'){status.textContent='Laad eerst een geslaagde wereld.';return;}const comment=$('comment').value.trim(),score=$('score').value?Number($('score').value):null;if(!comment&&score===null){status.textContent='Voeg een opmerking of score toe.';return;}if(!begin('feedbackSend','Feedback opslaan','Screenshot en camerastand voorbereiden'))return;feedbackBusy=true;status.textContent='Bezig met opslaan…';try{await yieldPaint();const c=live.camera;const feedback={category:$('category').value,score,comment,camera:{alpha:c.alpha,beta:c.beta,radius:c.radius,target:c.target.asArray(),position:c.position.asArray()},layers:{buildings:$('buildings').checked,water:$('water').checked}};submittedFrame(live.engine,live.scene);const d=await save({...live.report,feedback,manual_view:true,utc:new Date().toISOString()},live.canvas);if(d.backup==='PASS'){status.textContent='Op Drive bevestigd: '+d.file;activity('ok','Feedback opgeslagen','Drive bevestigd.');$('comment').value='';$('score').value='';}else{pendingFeedback=d.file;$('retryFeedback').hidden=false;status.textContent='Lokaal bewaard: '+d.file+'; Drive niet bevestigd. Tekst blijft staan.';activity('warn','Feedback lokaal bewaard','Gebruik Drive opnieuw proberen.');}}catch(e){status.textContent='Opslag niet bevestigd: '+e;activity('error','Feedback niet bevestigd',String(e));proofState('warn','niet bevestigd');}finally{feedbackBusy=false;finish();}};

$('retryFeedback').onclick=async()=>{if(!pendingFeedback||feedbackBusy||busy)return;if(!begin('retryFeedback','Drive opnieuw proberen','Bestaand bewijs uploaden'))return;feedbackBusy=true;try{await yieldPaint();const response=await deadline(fetch('/retry',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:pendingFeedback})}),735000,'Drive herstel');const d=await response.json();check(response.ok,d.error);proofState(d.backup==='PASS'?'ok':'warn',d.backup==='PASS'?'Drive bevestigd':'lokaal bewaard');$('feedbackStatus').textContent=d.backup==='PASS'?'Op Drive bevestigd: '+d.file:'Lokaal bewaard; Drive nog niet bevestigd: '+d.backup;activity(d.backup==='PASS'?'ok':'warn',d.backup==='PASS'?'Drive bevestigd':'Drive nog niet bevestigd',d.file);if(d.backup==='PASS'){pendingFeedback=null;$('retryFeedback').hidden=true;$('comment').value='';$('score').value='';}}catch(e){$('feedbackStatus').textContent='Drive niet bevestigd: '+e;activity('error','Drive niet bevestigd',String(e));proofState('warn','niet bevestigd');}finally{feedbackBusy=false;finish();}};
async function start(){
 if(!window.BABYLON||BABYLON.Engine.Version!==VERSION){activity('error','Babylon ontbreekt','Controleer de lokale bestanden');return;}
 syncControls();
 if(location.hash==='#test'){history.replaceState(null,'','/');await execute(['webgpu','webgl2'],'both');return;}
 if(!begin('viewPilot','Winternacht laden','WebGPU heeft voorrang'))return;
 try{let r=await run('webgpu',false);if(r.status!=='PASS')r=await run('webgl2',false);
 activity(ready()?'ok':'error',ready()?'RADION · '+backendName(r.backend):'Preview mislukt',r.errors.join(' '));}finally{finish();}
}
start();
