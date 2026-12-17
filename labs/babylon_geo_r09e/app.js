'use strict';
const VERSION='9.40.0', $=id=>document.getElementById(id), log=$('log');
let live=null,busy=false,feedbackBusy=false,pendingFeedback=null;
let action=null,started=0,viewMode=null;

let qualityMode='high',focusMode=false;
const labels={viewRegion:'7 × 7 km',viewPilot:'RADION detail',gpu:'WebGPU',top:'Boven',orbit:'Schuin',save:'Bewijs opslaan',feedbackSend:'Feedback + beeld opslaan',retryFeedback:'Drive opnieuw proberen'};
const backendName=()=> 'WebGPU';
const backendId=()=> 'stateGPU';
function activity(state,title,detail=''){const el=$('activity');el.dataset.state=state;$('activityTitle').textContent=title;$('activityDetail').textContent=detail;if(state!=='busy')$('elapsed').textContent='';}
function backendState(b,state,detail){const el=$(backendId(b));el.dataset.state=state;el.textContent=backendName(b)+': '+detail;}
function ready(){return Boolean(live?.camera&&live.report.status==='PASS');}
function syncControls(){const locked=Boolean(action)||!window.BABYLON||BABYLON.Engine.Version!==VERSION;for(const id of ['gpu'])$(id).disabled=locked;for(const id of ['louwes','groen','spots','top','orbit','save','buildings','water','quality','allLayers','zoomIn','zoomOut','focus'])$(id).disabled=locked||!ready();$('viewRegion').disabled=locked||ready()&&live.report.world==='region';$('viewPilot').disabled=locked||ready()&&live.report.world==='pilot'&&live.view==='low';for(const id of ['viewRegion','viewPilot'])$(id).setAttribute('aria-pressed',String(ready()&&live.report.world===(id==='viewRegion'?'region':'pilot')));$('feedbackSend').disabled=locked||!ready()||Boolean(pendingFeedback);$('retryFeedback').disabled=locked||!pendingFeedback;for(const id of ['category','score','comment'])$(id).disabled=locked||Boolean(pendingFeedback);$('feedbackOpen').disabled=locked;$('feedbackClose').disabled=locked;updateStats();for(const id of ['gpu'])$(id).setAttribute('aria-pressed',String(ready()&&live.report.backend==='webgpu'));for(const id of ['top','orbit'])$(id).setAttribute('aria-pressed',String(ready()&&viewMode===id));$('viewState').textContent=ready()?backendName(live.report.backend)+' · '+(live.report.world==='region'?'7 × 7 km':({louwes:'Louwesweg',groen:'Bossages',spots:'Grondspots'}[live.view]||'RADION detail')):action?'Wereld wordt voorbereid':'Geen gevalideerde wereld';$('worldScope').textContent=ready()&&live.report.world==='region'?'49 km² · winternacht':'RADION · voorlopige hoogtes';}
function begin(id,title,detail){if(action)return false;action=id;started=performance.now();$(id).dataset.busy='true';$(id).textContent=title+'…';$(id).setAttribute('aria-busy','true');activity('busy',title,detail);syncControls();return true;}
function finish(){const id=action;if(id){delete $(id).dataset.busy;$(id).textContent=labels[id];$(id).removeAttribute('aria-busy');}action=null;syncControls();}
function step(title,detail){activity('busy',title,detail);}
function yieldPaint(){return new Promise(resolve=>{let done=false;const finish=()=>{if(!done){done=true;clearTimeout(t);resolve();}};const t=setTimeout(finish,150);requestAnimationFrame(()=>setTimeout(finish,0));});}
setInterval(()=>{if(action)$('elapsed').textContent=Math.floor((performance.now()-started)/1000)+' s';},250);
function immediate(title,fn){if(action||!ready())return;try{fn();syncControls();activity('ok',title,'Beeld bijgewerkt.');}catch(e){activity('error','Actie mislukt',String(e));}}
function note(s){log.textContent+='\n'+s;log.scrollTop=log.scrollHeight;}
function check(ok,msg){if(!ok)throw new Error(msg);}
function stop(){$('identity').hidden=true;if(focusMode)focusView(false);viewMode=null;if(live){live.engine.stopRenderLoop();live.scene?.dispose();live.engine.dispose();live=null;}$('view').replaceChildren();}
function layers(){$('identity').hidden=true;if(!live)return;for(const k of ['buildings','water'])for(const m of live.layers[k]||[])m.setEnabled($(k).checked);}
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
const TEST_VIEWS=['low','circle','louwes','groen','zone500'];
const VIEWS={zone500:[-1.57,1.3,490],high:[-1.57,.14,10400],reveal:[-2.1,.78,1950],low:[-1.22,1.12,560],circle:[.66,1.01,530],louwes:[3.05,1.42,72],groen:[.5,1.24,43],spots:[-.65,.62,41]};
function setView(id){
 const c=live.camera,[alpha,beta,radius]=VIEWS[id];
 live.view=id;$('identity').hidden=true;
 c.setTarget(id==='spots'?new BABYLON.Vector3(748.479,-.6,-2051.807):id==='louwes'?new BABYLON.Vector3(-10,3,-127):id==='groen'?new BABYLON.Vector3(-470,0,327):id==='high'?new BABYLON.Vector3(-236.927,0,-163.213):BABYLON.Vector3.Zero());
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
// RD pilot centre relative to the existing RD origin. Zone membership uses anchors.
function worldZone(x,z){const d=Math.max(Math.abs(x-.073),Math.abs(z+.213));return d<=250?'A':d<=750?'B':'outer';}
function forestProfile(x,z,type,h){const zone=worldZone(x,z),ab=zone!=='outer',scrub=type===2;
 return {zone,ab,radius:zone==='A'&&type===0?500:scrub?22:Math.min(110,44+h*3),width:(scrub?Math.max(1.9,h*1.35):h)*(ab&&scrub?1.65:1),height:h*(ab&&scrub?1.25:1)};}
function detailedTree(r,p){const d=(r.x-p.x)**2+(r.z-p.z)**2+(r.y+r.h*.5-p.y)**2;return r.zone==='A'&&r.type===0?d<=r.radius**2+1e-7:d<r.radius**2;}
function snowPixels(p){for(let i=0;i<p.length;i+=4){if(!p[i+3])continue;const l=.2126*p[i]+.7152*p[i+1]+.0722*p[i+2],w=Math.max(0,Math.min(1,(l-32)/125)),white=Math.min(250,l*(1.15+.48*w)+16*w);for(let c=0;c<3;c++)p[i+c]=Math.min(255,Math.round(p[i+c]*(1-.65*w)+white*.65*w+12*w));}return p;}
function localLightField(data){const bins=new Map(),cell=20,offset={main:10.2,local:6.1,path:4.2,mast:6.1,Grondspot:.1,lichtpunt:.1,Schijnwerper:7.92,Onderbouw:3.36,Opbouw:5};let count=0;
 for(const [,k,x,g,z,dx,dz,,wire] of data.lights){if(worldZone(x,z)!=='A')continue;const h=k==='Overspanning'?wire-.55-g:offset[k];if(!Number.isFinite(h))continue;const px=x+(dx||0),pz=z+(dz||0),r=Math.max(5,Math.min(23,5+h*1.3));const lamp={x:px,z:pz,y:g+h,r};const key=Math.floor(px/cell)+','+Math.floor(pz/cell);if(!bins.has(key))bins.set(key,[]);bins.get(key).push(lamp);count++;}
 function sample(x,y,z){if(worldZone(x,z)!=='A')return 0;let sum=0;const cx=Math.floor(x/cell),cz=Math.floor(z/cell);for(let a=-2;a<=2;a++)for(let b=-2;b<=2;b++)for(const p of bins.get((cx+a)+','+(cz+b))||[]){const d=Math.hypot(x-p.x,z-p.z)/p.r;if(d<1)sum+=(1-d*d)**2*Math.exp(-Math.abs(y-p.y)/7);}
 const edge=Math.max(0,250-Math.max(Math.abs(x-.073),Math.abs(z+.213)));return Math.min(.6,sum*.65)*Math.min(1,edge/10);}
 return {sample,count};}
function addLocalLight(meshes,data){const B=BABYLON,field=localLightField(data),counts={};for(const m of meshes){if(!['central','walls','roofs'].includes(m.name))continue;const pos=m.getVerticesData('position'),old=m.getVerticesData('color'),colors=new Float32Array(pos.length/3*4),world=m.computeWorldMatrix(true);let n=0;
 for(let i=0;i<pos.length;i+=3){const p=B.Vector3.TransformCoordinates(B.Vector3.FromArray(pos,i),world),v=field.sample(p.x,p.y,p.z),j=i/3*4;if(v>0)n++;for(let c=0;c<3;c++)colors[j+c]=(old?old[j+c]:1)*(1+v*[1,.72,.42][c]);colors[j+3]=old?old[j+3]:1;}
 m.setVerticesData('color',colors);counts[m.name]=n;}return {lamps:field.count,vertices:counts,method:'warm vertex modulation, not measured photometry'};}
function forest(scene,base,data,bytes,texture,snowTexture,material){
 const B=BABYLON,V=B.Vector3;
 const groups=new Map();
 const forestRows=base.trees.map(([,x,y,z,,h],i)=>[...data.trees[i],x,y,z,h,0]);
 for(const [x,y,z,h,low] of data.extra){
  const n=forestRows.length;
  forestRows.push([low?5:3+n%3,n*2.39996,x,y,z,h,low?2:1]);
 }
 const leaves=material('winter','#52617b');
 texture.hasAlpha=true;texture.wrapU=texture.wrapV=B.Texture.CLAMP_ADDRESSMODE;
 leaves.diffuseTexture=texture;leaves.useAlphaFromDiffuseTexture=true;
 leaves.transparencyMode=B.Material.MATERIAL_ALPHATEST;leaves.alphaCutOff=.14;
 leaves.backFaceCulling=false;
 const snowLeaves=material('winterAB','#d8dfeb');snowTexture.hasAlpha=true;snowTexture.wrapU=snowTexture.wrapV=B.Texture.CLAMP_ADDRESSMODE;snowLeaves.diffuseTexture=snowTexture;snowLeaves.emissiveTexture=snowTexture;snowLeaves.diffuseColor=B.Color3.Black();snowLeaves.useAlphaFromDiffuseTexture=true;snowLeaves.transparencyMode=B.Material.MATERIAL_ALPHATEST;snowLeaves.alphaCutOff=.14;snowLeaves.backFaceCulling=false;
 for(const key of new Set(forestRows.map(r=>r[0]+':'+(worldZone(r[2],r[4])!=='outer'?'ab':'outer')))){
  const [id,scope]=key.split(':');
  const m=data.models[id],n=m.nv;
  const near=new B.Mesh(m.naam,scene),far=new B.Mesh('atlas_'+key,scene);
  const pos=new Float32Array(bytes,m.o,n*3),normal=new Int8Array(bytes,m.o+12*n,n*3);
  const kind=new Uint8Array(bytes,m.o+15*n,n),clr=new Float32Array(n*4);
  const palette=[[.17,.155,.16],[.65,.76,.9],[.135,.22,.21]];
  for(let i=0;i<n;i++){
   const lit=.47+.47*Math.max(0,(normal[3*i+1]-.25*normal[3*i])/127);
   for(let c=0;c<3;c++)clr[i*4+c]=palette[kind[i]][c]*lit;
   clr[i*4+3]=1;
  }
  near.setVerticesData('position',pos);near.setVerticesData('color',clr);
  near.setIndices(new Uint16Array(bytes,m.oi,m.ni));
  near.material=material(m.naam,'#bdc9df');near.material.backFaceCulling=false;
  // Crop transparent padding vertically, keep square pixel proportions and pivot on soil.
  const xyz=[],uv=[];
  m.views.forEach(([x,top,end],i)=>{
   const w=127/(end-top),u=(x+1)/2048,v=(x+255)/2048,a=(top+.5)/768,b=(end-.5)/768;
   xyz.push(...(i?[0,0,-w,0,0,w,.085,1,w,.085,1,-w]:[-w,0,0,w,0,0,w,1,.085,-w,1,.085]));
   uv.push(u,b,v,b,v,a,u,a);
  });
  far.setVerticesData('position',xyz);far.setVerticesData('uv',uv);far.setIndices([0,1,2,0,2,3,4,5,6,4,6,7]);
  far.material=scope==='ab'?snowLeaves:leaves;
  for(const mesh of [near,far]){mesh.isPickable=false;mesh.setEnabled(false);}
  groups.set(key,{near,far,m,rows:[]});
 }
 for(const [id,yaw,x,y,z,h,type] of forestRows){
  const profile=forestProfile(x,z,type,h),g=groups.get(id+':'+(profile.ab?'ab':'outer')),rot=B.Quaternion.RotationAxis(B.Axis.Y,yaw),p=new V(x,y,z);
  const {width,height}=profile;
  const mat=B.Matrix.Compose(new V(width,height,width),rot,p);
  const mesh=B.Matrix.Compose(new V(width/g.m.h,height/g.m.h,width/g.m.h),rot,p);
  g.rows.push({x,y,z,h,type,mat,mesh,...profile});
 }
 let last=null;
 function update(){
  const p=live.camera.position;
  if(last&&V.DistanceSquared(last,p)<1)return;
  last=p.clone();
  const stats={near:0,far:0,scrub:0,canopy:0,registered:0,triangles:0,zoneA_registered:0,zoneA_near:0,zoneA_eligible:0};
  for(const g of groups.values()){
   const close=[],distant=[];let changed=!g.initialized;
   for(const r of g.rows){
    const useMesh=detailedTree(r,p);if(r.selected!==useMesh){changed=true;r.selected=useMesh;}
    if(r.zone==='A'&&r.type===0){stats.zoneA_registered++;if(useMesh)stats.zoneA_near++;if(Math.hypot(r.x-p.x,r.y+r.h*.5-p.y,r.z-p.z)<=500+1e-9)stats.zoneA_eligible++;}
    (useMesh?close:distant).push(useMesh?r.mesh:r.mat);
    stats[['registered','canopy','scrub'][r.type]]++;
   }
   for(const [mesh,rows,kind] of [[g.near,close,'near'],[g.far,distant,'far']]){
    if(changed){mesh.setEnabled(rows.length>0);if(rows.length){const buf=new Float32Array(rows.length*16);for(let i=0;i<rows.length;i++)rows[i].copyToArray(buf,i*16);mesh.thinInstanceSetBuffer('matrix',buf,16,true);mesh.thinInstanceRefreshBoundingInfo(true);}}
    if(!rows.length)continue;
    stats[kind]+=mesh.thinInstanceCount;
    stats.triangles+=mesh.getTotalIndices()/3*mesh.thinInstanceCount;
   }
   g.initialized=true;
  }
  check(stats.near+stats.far===forestRows.length,'Bomen ontbreken');
  live.forest=stats;
 }
 live.refreshForest=()=>{last=null;update();};update();scene.onBeforeRenderObservable.add(update);
}

// Derived from pinned PDOK deck polygons and existing R08A rail proxies; not surveyed heights.
const BRIDGE_DECKS=[{"id":"G0363.7c4a403c6c644e4884b127abacd46ca3","positions":[[-332.709,-1.651138,-100.686],[-332.813,-1.732475,-110.712],[-332.822,-1.731022,-111.02],[-342.75,-1.642709,-110.906],[-342.764,-1.638628,-110.639],[-342.731,-1.307274,-108.798],[-342.639,-1.788112,-99.446],[-342.644,-2.050585,-99.145],[-332.698,-1.489548,-99.23],[-342.652,-1.847,-101.929],[-332.773,-1.837,-102.485],[-334.749,-1.839,-102.374],[-336.725,-1.841,-102.263],[-338.7,-1.843,-102.151],[-340.676,-1.845,-102.04],[-342.69,-1.424,-105.778],[-340.703,-1.512,-105.893],[-338.716,-1.6,-106.009],[-336.73,-1.689,-106.124],[-334.743,-1.777,-106.24]],"top_indices":[0,7,8,0,6,7,0,9,6,6,9,5,5,12,0,0,14,9,13,14,0,9,14,12,12,14,13,12,13,0,9,15,5,5,16,12,12,16,15,15,16,5,12,15,9,0,11,5,5,17,4,4,17,11,11,17,5,4,11,0,0,3,4,0,10,3,3,18,2,2,19,10,10,19,18,18,19,2,10,18,3,2,10,0,2,0,1],"boundary_count":9,"thickness_m":0.25},{"id":"G0363.9dd27ba4e7d6499c8349e74c359f90f9","positions":[[144.394,-0.644355,-162.333],[144.357,-0.645057,-165.332],[104.716,-0.638494,-164.658],[104.737,-0.638202,-161.66],[125.616,-0.642,-165.013],[125.348,-0.606,-162.01],[125.507,-0.624,-163.216],[129.564,-0.694,-165.08],[129.407,-0.614,-162.079],[129.534,-0.667,-164.079],[129.503,-0.641,-163.079]],"top_indices":[0,5,3,3,5,2,2,10,0,0,10,6,6,10,2,0,8,5,5,8,6,6,8,0,5,6,2,2,4,1,1,7,0,0,7,4,4,7,1,0,9,2,2,9,4,4,9,0],"boundary_count":4,"thickness_m":0.25},{"id":"G0363.c0d3e8ea246e42d78b79d1a7574f2e63","positions":[[541.766,-0.464144,-664.001],[541.726,-0.561152,-666.856],[537.687,-0.553961,-666.813],[538.136,-0.612808,-633.204],[542.198,-0.61472,-633.246],[542.123,-0.621488,-638.511],[540.638,-0.801,-649.026],[539.287,-0.683,-649.011],[537.937,-0.564,-648.997],[537.9,-0.496,-651.762],[539.25,-0.518,-651.777],[540.599,-0.541,-651.792]],"top_indices":[5,3,4,0,6,5,5,6,3,3,11,0,0,11,6,6,11,3,0,7,3,3,8,2,2,9,7,7,9,8,8,9,2,7,8,3,2,10,0,0,10,7,7,10,2,2,0,1],"boundary_count":6,"thickness_m":0.25},{"id":"G0363.e872e932e84b4d4298c1da8561a8eea1","positions":[[628.656,-0.441913,-636.809],[628.338,-0.57246,-667.747],[624.347,-0.548588,-667.708],[624.735,-0.439821,-634.133],[628.684,-0.440826,-634.181],[624.533,-0.386,-652.701],[626.519,-0.427,-652.723],[624.565,-0.412,-649.934],[626.549,-0.517,-649.956]],"top_indices":[0,3,4,0,7,3,3,7,5,5,7,0,3,5,2,2,8,0,0,8,5,5,8,2,2,6,1,1,6,0,0,6,2],"boundary_count":5,"thickness_m":0.25}];
const ABRI_HEIGHT={"G0363.2e54596028c4495d91f6a217b736c6a1":{"old":-0.317,"new":-0.609}};
function infrastructureAnchor(id,x,y,z){const a=ABRI_HEIGHT[id];if(!a)return y;check(worldZone(x,z)==='B'&&Math.abs(y-a.old)<.00001,'Abri source mismatch');return a.new;}
function bridgeGeometry(scene,material){const B=BABYLON,out={decks:0,triangles:0};
 const top=material('bridgeDeckTop','#687384'),side=material('bridgeDeckSide','#394453');top.backFaceCulling=side.backFaceCulling=false;
 for(const d of BRIDGE_DECKS){const n=d.boundary_count,topMesh=new B.Mesh('bridgeDeck_'+d.id,scene),sideMesh=new B.Mesh('bridgeEdge_'+d.id,scene);topMesh.setVerticesData('position',d.positions.flat());topMesh.setIndices(d.top_indices);topMesh.material=top;topMesh.isPickable=false;
  const pos=[],idx=[];for(let i=0;i<n;i++){const a=d.positions[i],b=d.positions[(i+1)%n],j=pos.length/3;pos.push(...a,...b,b[0],b[1]-d.thickness_m,b[2],a[0],a[1]-d.thickness_m,a[2]);idx.push(j,j+1,j+2,j,j+2,j+3);}sideMesh.setVerticesData('position',pos);sideMesh.setIndices(idx);sideMesh.material=side;sideMesh.isPickable=false;out.decks++;out.triangles+=(topMesh.getTotalIndices()+sideMesh.getTotalIndices())/3;
 }return out;}
function streetGeometry(scene,base,data,material){
 const B=BABYLON,V=B.Vector3,parts=new Map(),lines=[],rails=[];
 const palette={post:'#485363',fixture:'#242f42',lamp:'#ffe2ae',spot:'#fff2d6',stop:'#f34b2c',snow:'#939fb5',ad:'#98cbd9',glass:'#273948',sign:'#d1a459'};
 function part(key,x,y,z,w,h,d,yaw=0,tilt=0){
  if(!parts.has(key))parts.set(key,[]);
  parts.get(key).push([x,y,z,w,h,d,yaw,tilt]);
 }
 const post=(x,y,z,h,d=.13)=>part('post',x,y+h/2,z,d,h,d);
 const lines3=path=>path.map(p=>new V(...p));
 // Preserve other catenary paths, omit obsolete parallel R08 light spans.
 for(const [id,path] of base.lines)if(id.startsWith('wire:'))lines.push(lines3(path));
 for(const [,x,y,z] of base.poles)post(x,y,z,6.9,.23);
 for(const [,track] of data.rails){
  const sides=[[],[]],contact=[];
  for(let i=0;i<track.length;i++){
   const [x,y,z]=track[i],p=track[Math.max(0,i-1)],q=track[Math.min(i+1,track.length-1)];
   const a=Math.atan2(q[2]-p[2],q[0]-p[0]);
   for(const s of [-1,1])sides[(s+1)/2].push(new V(x+s*.7175*Math.sin(a),y+.08,z-s*.7175*Math.cos(a)));
   contact.push(new V(x,y+6,z));
  }
  rails.push(...sides);lines.push(contact);
 }
 const extensions=new Map();
 for(const [ids,y,a,b,source] of data.cables){
  const endY=y+(source?0:.45);
  for(const [x,g,z,i] of [a,b]){
   if(i<0){post(x,g,z,endY-g,.12);continue;}
   extensions.set(i,Math.max(endY,extensions.get(i)??-Infinity));
   const [,,px,,pz]=data.lights[i];
   lines.push([new V(x,endY,z),new V(px,endY,pz)]);
  }
  const path=source?source[2].map(([x,z])=>new V(x,y,z)):[new V(a[0],endY,a[2])];
  for(const i of ids){
   const [,,x,,z]=data.lights[i];
   if(!source)path.push(new V(x,y,z));
   else {
    let best=Infinity,anchor;
    for(let n=1;n<path.length;n++){
     const a=path[n-1],b=path[n],dx=b.x-a.x,dz=b.z-a.z;
     const t=Math.max(0,Math.min(1,((x-a.x)*dx+(z-a.z)*dz)/(dx*dx+dz*dz||1)));
     const q=new V(a.x+t*dx,y,a.z+t*dz),d=Math.hypot(q.x-x,q.z-z);
     if(d<best){best=d;anchor=q;}
    }
    check(best<.253,'Ophangpunt buiten tolerantie');
    if(best>.001)lines.push([anchor,new V(x,y,z)]);
   }
   lines.push([new V(x,y,z),new V(x,y-.55,z)]);
  }
  if(!source)path.push(new V(b[0],endY,b[2]));
  lines.push(path);
 }
 const placed={};
 for(const [index,[,k,x,g,z,dx,dz,,wire]] of data.lights.entries()){
  placed[k]=(placed[k]||0)+1;
  const h={main:10.2,local:6.1,path:4.2,mast:6.1}[k];
  if(h){
   const span=Math.hypot(dx,dz),yaw=Math.atan2(-dz,dx),r=k==='main'?.18:.12;
   post(x,g,z,Math.max(h,(extensions.get(index)??g)-g),r);
   if(span>.05)part('fixture',x+dx/2,g+h,z+dz/2,span,.09,.09,yaw);
   const w=k==='main'?.94:k==='path'?.37:.64;
   part('fixture',x+dx,g+h+.055,z+dz,w,.16,.34,yaw);
   part('lamp',x+dx,g+h-.075,z+dz,w*.94,k==='path'?.25:.12,.32,yaw);
  }else if(k==='Overspanning'){
   part('fixture',x,wire-.4,z,.72,.18,.5);
   part('lamp',x,wire-.55,z,.62,.15,.44);
  }else if(k==='Grondspot'||k==='lichtpunt'){
   part('fixture',x,g+.04,z,.36,.08,.36);
   part('spot',x,g+.1,z,.25,.055,.25);
  }else if(k==='Schijnwerper'){
   post(x,g,z,8,.2);
   part('fixture',x,g+8,z,1.1,.64,.26,0,.54);
   part('spot',x,g+7.92,z+.15,.98,.53,.08,0,.54);
  }else{
   check(k==='Opbouw'||k==='Onderbouw','Onbekend lichttype');
   const under=k==='Onderbouw',y=g+(under?3.5:5);
   part('fixture',x,y,z,under?1.12:.45,.23,.27);
   part('lamp',x,y-(under?.14:0),z+(under?0:.15),under?1:.37,under?.085:.19,under?.21:.045);
  }
 }
 for(const [,x,y,z] of base.signals){
  post(x,y,z,3.15);part('fixture',x,y+3.15,z,.42,1.04,.34);
  part('stop',x,y+3.47,z,.23,.22,.37);
  for(const dy of [0,-.32])part('glass',x,y+3.15+dy,z,.23,.22,.37);
 }
 for(const [ident,k,x,sourceY,z,a] of data.items){
  const y=infrastructureAnchor(ident,x,sourceY,z);
  const local=(kind,u,v,t,w,h,d)=>part(kind,x+u*Math.cos(a)+t*Math.sin(a),y+v,z-u*Math.sin(a)+t*Math.cos(a),w,h,d,a);
  if(k==='abri'){
   local('snow',0,2.52,0,4.2,.15,1.86);
   local('lamp',0,2.405,0,3.84,.08,.16);
   for(const u of [-1.94,1.94])for(const v of [-.75,.75])local('post',u,1.23,v,.08,2.46,.08);
   local('glass',0,1.3,.77,3.89,2.2,.055);
   local('ad',1.89,1.27,0,.09,1.87,1.26);
   local('post',0,.52,.33,2.1,.13,.45);
  }else if(k==='reclamezuil'){
   local('fixture',0,1.6,0,1.6,3.2,.28);local('ad',0,1.65,0,1.38,2.52,.31);
  }else{
   post(x,y,z,3);
   if(k==='haltepaal')local('sign',0,2.76,0,.63,.54,.11);
  }
 }
 const counts={};
 for(const [key,rows] of parts){
  const mesh=key==='post'?B.MeshBuilder.CreateCylinder(key,{height:1,diameter:1,tessellation:7},scene):B.MeshBuilder.CreateBox(key,{size:1},scene);
  mesh.material=material(key,palette[key]);mesh.isPickable=false;
  const buf=new Float32Array(rows.length*16);
  rows.forEach(([x,y,z,w,h,d,yaw,tilt],i)=>{
   const q=B.Quaternion.RotationYawPitchRoll(yaw,tilt,0);
   B.Matrix.Compose(new V(w,h,d),q,new V(x,y,z)).copyToArray(buf,i*16);
  });
  check(buf.every(Number.isFinite),key+' transformatie');
  mesh.thinInstanceSetBuffer('matrix',buf,16,true);mesh.thinInstanceRefreshBoundingInfo(true);
  counts[key]=mesh.thinInstanceCount;check(counts[key]===rows.length,key);
 }
 for(const [name,paths,color] of [['overhead',lines,'#556071'],['rails',rails,'#a8b7cb']]){
  const mesh=B.MeshBuilder.CreateLineSystem(name,{lines:paths},scene);
  mesh.isPickable=false;mesh.color=B.Color3.FromHexString(color);counts[name]=paths.length;
 }
 for(const [k,n] of Object.entries(data.stats.infra.shapes))check(placed[k]===n,k);
 check(counts.lamp+counts.spot===data.lights.length+data.stats.infra.props.abri,'Lichtbronnen');
 return {counts,placed};
}

function roofIndex(roofs,id){
 return roofs.findIndex(([,start,n])=>id>=start&&id<start+n);
}
async function populate(scene,base,data,report){
 const B=BABYLON;
 const material=(name,color)=>{
  const mat=new B.StandardMaterial(name+'Mat',scene);
  mat.disableLighting=true;mat.emissiveColor=B.Color3.FromHexString(color);
  return mat;
 };
 const res=await deadline(fetch('/near.bin'),20000,'Wintermodellen');check(res.ok,'Wintermodellen');
 const bytes=await res.arrayBuffer();
 const atlasRes=await deadline(fetch('/atlas.png'),20000,'Winteratlas');check(atlasRes.ok,'Winteratlas');const atlasBlob=await atlasRes.blob();const atlasURL=URL.createObjectURL(atlasBlob);let tex;
 try{tex=await deadline(new Promise((resolve,reject)=>{const t=new B.Texture(atlasURL,scene,false,false,B.Texture.TRILINEAR_SAMPLINGMODE,()=>resolve(t),()=>reject(Error('Winteratlas')));}),20000,'Winteratlas');}finally{URL.revokeObjectURL(atlasURL);}
 check(tex.getSize().width===2048&&tex.getSize().height===768,'Atlasformaat');
 check(data.roofs.length===base.buildings.length&&data.trees.length===base.trees.length,'Laagkoppeling');
 const bitmap=await createImageBitmap(atlasBlob);
 const snowTex=new B.DynamicTexture('winterAB',{width:2048,height:768},scene,true,B.Texture.TRILINEAR_SAMPLINGMODE);const ctx=snowTex.getContext();ctx.drawImage(bitmap,0,0);bitmap.close();const pixels=ctx.getImageData(0,0,2048,768);snowPixels(pixels.data);ctx.putImageData(pixels,0,0);snowTex.update(false);
 forest(scene,base,data,bytes,tex,snowTex,material);
 report.local_light=addLocalLight(scene.meshes,data);
 report.overlay_geometry=streetGeometry(scene,base,data,material);
 report.bridge_geometry=bridgeGeometry(scene,material);check(report.bridge_geometry.decks===4,'Brugdekken');
 live.lightRows=data.lights;
 report.overlay_geometry.atlas=tex.getSize().width;
 report.overlay_geometry.model_bytes=bytes.byteLength;
 scene.skipPointerMovePicking=true;
 scene.onPointerObservable.add(()=>{
  if(!ready()||action||!$('buildings').checked)return;
  const pick=scene.pick(scene.pointerX,scene.pointerY,m=>m.name==='roofs');
  const i=pick?.hit?roofIndex(data.roofs,pick.faceId):-1;
  if(i<0){$('identity').hidden=true;return;}
  const [bgt,bag]=base.buildings[i];
  $('identity').textContent=data.roofs[i][0]+' · BAG '+bag+' · '+bgt;
  $('identity').hidden=false;
 },B.PointerEventTypes.POINTERTAP);
}
async function inspectView(scene,engine,id,r){
 setView(id);live.camera.getViewMatrix(true);live.refreshForest();step(backendName(r.backend),id+' · kader en beeldcontrole');await warmFrames(engine,scene,3);
 await deadline(scene.whenReadyAsync(),45000,'Materiaal '+id);
 const times=[];let last=performance.now();
 for(let n=0;n<10;n++){await yieldPaint();submittedFrame(engine,scene);const t=performance.now();times.push(t-last);last=t;}
 const canvas=live.canvas;
 const snap=snapshotCanvas(canvas,false);
 r.frames[id]=shot();
 const pixels=await deadline(engine.readPixels(0,0,canvas.width,canvas.height,true,false),15000,'readPixels');
 const gpu=pixelStats(pixels,canvas.width,canvas.height);
 check(live.forest.registered===8551&&live.forest.scrub>0&&live.forest.canopy>0,'Vegetatie');
 check(live.forest.zoneA_registered===599&&live.forest.zoneA_near===live.forest.zoneA_eligible,'Zone A LOD');
 if(id==='zone500')check(live.forest.zoneA_near>0,'Zone A 500m');
 if(id==='groen')check(live.forest.near>0,'Wintermodellen dichtbij');
 // Camera inclusion is not an occlusion test. Store it separately from the JPG and readback.
 const planes=BABYLON.Frustum.GetPlanes(scene.getTransformMatrix()),inFrame={};
 for(const [,kind,x,y,z,dx,dz,,wire] of live.lightRows){
  const level=wire!==undefined?wire-.55:y+({main:10.2,local:6.1,path:4.2,mast:6.1,Grondspot:.1,lichtpunt:.1,Schijnwerper:8,Onderbouw:3.5,Opbouw:5}[kind]);
  const p=new BABYLON.Vector3(x+dx,level,z+dz);
  if(planes.every(a=>a.dotCoordinate(p)>=0))inFrame[kind]=(inFrame[kind]||0)+1;
 }
 const active=scene.getActiveMeshes(),batches={};
 for(let i=0;i<active.length;i++){
  const m=active.data[i];if(m.thinInstanceCount)batches[m.name]=m.thinInstanceCount;
 }
 if(id==='louwes')check(inFrame.Overspanning>0&&batches.lamp>0,'Overspanning buiten beeld');
 if(id==='spots')check(inFrame.Grondspot>0&&batches.spot>0,'Grondspots buiten beeld');
 r.views[id]={inFrame,batches,vegetation:{...live.forest},camera:live.camera.position.asArray(),target:live.camera.target.asArray(),times_ms:times,canvas:snap.stats,readback:gpu,heap:performance.memory?.usedJSHeapSize??null};
 check(visibleStats(gpu)&&visibleStats(snap.stats),id+' onvoldoende beeldvariatie');
}
async function run(backend,diagnostic=true){
 stop();backendState(backend,'busy','bezig');step(backendName(backend),'Onafhankelijke GPU controle');await yieldPaint();
 const report={stage:'CC6 R09E',backend,world:'pilot',utc:new Date().toISOString(),userAgent:navigator.userAgent,status:'INCONCLUSIVE',errors:[],views:{},frames:{},version:BABYLON.Engine.Version,secureContext:isSecureContext};
 try{
 check(report.version===VERSION,'Babylon versie');
 const canvas=document.createElement('canvas');canvas.tabIndex=0;$('view').append(canvas);
 const opts={antialias:true,preserveDrawingBuffer:true,stencil:true,adaptToDeviceRatio:false};let engine;
 if(diagnostic)report.battery=await post('/battery',{},9000).catch(()=>({status:'INCONCLUSIVE'}));
 step(backendName(backend),'GPU context initialiseren');await yieldPaint();{check(backend==='webgpu','Only WebGPU');check(navigator.gpu&&isSecureContext,'WebGPU unavailable');engine=new BABYLON.WebGPUEngine(canvas,opts);live={engine,canvas,report,layers:{}};await deadline(engine.initAsync({jsPath:'vendor/glslang.js',wasmPath:'vendor/glslang.wasm'},{jsPath:'vendor/twgsl.js',wasmPath:'vendor/twgsl.wasm'}),45000,'WebGPU init');check(engine.isWebGPU===true,'Not WebGPU');}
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
 const overlay=await get('/layers.json');
 report.overlay=meta.overlay;report.base_instances=meta.instances;
 await populate(scene,data,overlay,report);
 for(const mat of scene.materials){
  const before=mat.onError;
  mat.onError=(effect,message)=>{report.errors.push(mat.name+' · '+String(message).slice(0,2000));before?.call(mat,effect,message);};
 }
 report.memory_estimate_bytes={glb:meta.files['world.glb'].bytes,overlay_zip:5758407,models:report.overlay_geometry.model_bytes,atlas_mips:16777216,rgba_mipmaps:Math.ceil((3500**2+2400**2)*4*4/3)};
 setView('low');applyQuality();await deadline(scene.whenReadyAsync(),60000,'Shaders');
 report.load_ms=performance.now()-start;report.preview_settings=settingsRecord();
 if(diagnostic)for(const id of TEST_VIEWS)await inspectView(scene,engine,id,report);
 else {await warmFrames(engine,scene);check(visibleStats(snapshotCanvas(canvas,false).stats),'Geen zichtbare preview');}
 check(report.errors.length===0,report.errors.join(' '));
 setView('low');c.attachControl(canvas,true);report.scope='load and visible frames only';report.status='PASS';backendState(backend,'ok',diagnostic?'5 beelden':'actief');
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
$('louwes').onclick=()=>immediate('Louwesweg',()=>setView('louwes'));
$('spots').onclick=()=>immediate('Grondspots',()=>setView('spots'));
$('groen').onclick=()=>immediate('Bossages',()=>setView('groen'));
$('viewPilot').onclick=()=>immediate('RADION',()=>setView('low'));
$('gpu').onclick=()=>execute(['webgpu'],'gpu');$('top').onclick=()=>immediate('Bovenaanzicht',()=>{camera(true);viewMode='top';});$('orbit').onclick=()=>immediate('Schuin aanzicht',()=>{camera(false);viewMode='orbit';});for(const id of ['buildings','water'])$(id).onchange=()=>immediate((id==='buildings'?'Gebouwen':'Water')+($(id).checked?' zichtbaar':' verborgen'),layers);window.addEventListener('resize',resizeView);$('quality').value='high';$('quality').onchange=()=>immediate('Beeldkwaliteit aangepast',()=>{qualityMode=$('quality').value==='light'?'light':'high';applyQuality();});$('allLayers').onclick=()=>{immediate('Alle lagen zichtbaar',()=>{$('buildings').checked=true;$('water').checked=true;layers();});};$('zoomIn').onclick=()=>immediate('Ingezoomd',()=>zoom(.8));$('zoomOut').onclick=()=>immediate('Uitgezoomd',()=>zoom(1.25));$('focus').onclick=()=>focusView(!focusMode);$('exitFocus').onclick=()=>focusView(false);$('save').onclick=async()=>{if(!ready()||!begin('save','Bewijs opslaan','Screenshot voorbereiden'))return;try{await yieldPaint();submittedFrame(live.engine,live.scene);const d=await save({...live.report,manual_view:true,utc:new Date().toISOString()},live.canvas);activity(d.backup==='PASS'?'ok':'warn',d.backup==='PASS'?'Bewijs opgeslagen':'Lokaal opgeslagen',d.backup==='PASS'?'Drive bevestigd: '+d.file:'Drive niet bevestigd: '+d.file);}catch(e){activity('error','Bewijs niet bevestigd',String(e));note('Bewijsfout '+e);proofState('warn','niet bevestigd');}finally{finish();}};

function showFeedback(open){$('feedback').hidden=!open;$('feedbackOpen').setAttribute('aria-expanded',String(open));if(open)$('feedback').scrollIntoView?.({block:'nearest'});if(open&&!pendingFeedback&&!feedbackBusy)$('feedbackStatus').textContent=ready()?'Camerastand en zichtbare lagen worden vastgelegd.':'Laad eerst een wereld.';if(!action)activity('ok',open?'Feedback geopend':'Feedback gesloten','');resizeView();}
$('feedbackOpen').onclick=()=>showFeedback($('feedback').hidden);$('feedbackClose').onclick=()=>showFeedback(false);
$('feedbackForm').onsubmit=async e=>{e.preventDefault();const status=$('feedbackStatus');if(pendingFeedback){status.textContent='Probeer eerst de bestaande Drive opslag opnieuw.';return;}if(busy||feedbackBusy||!live?.camera||live.report.status!=='PASS'){status.textContent='Laad eerst een geslaagde wereld.';return;}const comment=$('comment').value.trim(),score=$('score').value?Number($('score').value):null;if(!comment&&score===null){status.textContent='Voeg een opmerking of score toe.';return;}if(!begin('feedbackSend','Feedback opslaan','Screenshot en camerastand voorbereiden'))return;feedbackBusy=true;status.textContent='Bezig met opslaan…';try{await yieldPaint();const c=live.camera;const feedback={category:$('category').value,score,comment,camera:{alpha:c.alpha,beta:c.beta,radius:c.radius,target:c.target.asArray(),position:c.position.asArray()},layers:{buildings:$('buildings').checked,water:$('water').checked}};submittedFrame(live.engine,live.scene);const d=await save({...live.report,feedback,manual_view:true,utc:new Date().toISOString()},live.canvas);if(d.backup==='PASS'){status.textContent='Op Drive bevestigd: '+d.file;activity('ok','Feedback opgeslagen','Drive bevestigd.');$('comment').value='';$('score').value='';}else{pendingFeedback=d.file;$('retryFeedback').hidden=false;status.textContent='Lokaal bewaard: '+d.file+'; Drive niet bevestigd. Tekst blijft staan.';activity('warn','Feedback lokaal bewaard','Gebruik Drive opnieuw proberen.');}}catch(e){status.textContent='Opslag niet bevestigd: '+e;activity('error','Feedback niet bevestigd',String(e));proofState('warn','niet bevestigd');}finally{feedbackBusy=false;finish();}};

$('retryFeedback').onclick=async()=>{if(!pendingFeedback||feedbackBusy||busy)return;if(!begin('retryFeedback','Drive opnieuw proberen','Bestaand bewijs uploaden'))return;feedbackBusy=true;try{await yieldPaint();const response=await deadline(fetch('/retry',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({file:pendingFeedback})}),735000,'Drive herstel');const d=await response.json();check(response.ok,d.error);proofState(d.backup==='PASS'?'ok':'warn',d.backup==='PASS'?'Drive bevestigd':'lokaal bewaard');$('feedbackStatus').textContent=d.backup==='PASS'?'Op Drive bevestigd: '+d.file:'Lokaal bewaard; Drive nog niet bevestigd: '+d.backup;activity(d.backup==='PASS'?'ok':'warn',d.backup==='PASS'?'Drive bevestigd':'Drive nog niet bevestigd',d.file);if(d.backup==='PASS'){pendingFeedback=null;$('retryFeedback').hidden=true;$('comment').value='';$('score').value='';}}catch(e){$('feedbackStatus').textContent='Drive niet bevestigd: '+e;activity('error','Drive niet bevestigd',String(e));proofState('warn','niet bevestigd');}finally{feedbackBusy=false;finish();}};
async function start(){
 if(!window.BABYLON||BABYLON.Engine.Version!==VERSION){activity('error','Babylon ontbreekt','Controleer de lokale bestanden');return;}
 syncControls();
 if(location.hash==='#test'){history.replaceState(null,'','/');await execute(['webgpu'],'gpu');return;}
 if(!begin('viewPilot','Winternacht laden','Uitsluitend WebGPU'))return;
 try{const r=await run('webgpu',false);
 activity(ready()?'ok':'error',ready()?'RADION · '+backendName(r.backend):'Preview mislukt',r.errors.join(' '));}finally{finish();}
}
start();
