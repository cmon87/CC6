'use strict';
const B=window.BABYLON,$=id=>document.getElementById(id);
const VERSION='9.40.0', W=960,H=720;
const VIEWS={high:[-1060,620,-220],oblique:[-760,220,165],low:[-790,55,-200]};
const TARGET=[-1111.927,3,-38.213];
const check=(v,m)=>{if(!v)throw Error(m)};
const deadline=(p,ms,name)=>new Promise((resolve,reject)=>{const t=setTimeout(()=>reject(Error(name+' timeout')),ms);Promise.resolve(p).then(v=>{clearTimeout(t);resolve(v)},e=>{clearTimeout(t);reject(e)})});
const paint=()=>new Promise(r=>requestAnimationFrame(r));
function status(m){$('status').textContent=m}
function frame(e,s){e.beginFrame();try{s.render()}finally{e.endFrame()}}
async function warm(e,s,n=3){for(let i=0;i<n;i++){await paint();frame(e,s)}}
function pixels(p,w,h){check(p.length>=w*h*4,'pixel buffer');let different=0,opaque=0;for(let i=0;i<w*h*4;i+=16){if(Math.abs(p[i]-p[0])+Math.abs(p[i+1]-p[1])+Math.abs(p[i+2]-p[2])>12)different++;if(p[i+3]===255)opaque++}return{sampled:Math.ceil(w*h/4),different,opaque}}
function visible(s){return s&&s.different>1000&&s.opaque>s.sampled/2}
async function capture(e,s,c){
 frame(e,s);const copy=document.createElement('canvas');copy.width=W;copy.height=H;
 const ctx=copy.getContext('2d',{willReadFrequently:true});ctx.drawImage(c,0,0);
 const png=copy.toDataURL('image/png'),stats=pixels(ctx.getImageData(0,0,W,H).data,W,H);
 const readback=pixels(await deadline(e.readPixels(0,0,W,H,true,false),15000,'GPU readback'),W,H);
 check(visible(stats)&&visible(readback),'beeld/readback niet aantoonbaar');
 const pal=document.createElement('canvas');pal.width=720;pal.height=540;pal.getContext('2d').drawImage(copy,0,0,720,540);
 return{png,stats,readback,pal:pal.toDataURL('image/png')};
}
async function probe(e,c){
 const s=new B.Scene(e);
 try{const cam=new B.FreeCamera('probe',new B.Vector3(0,0,-4),s);cam.setTarget(B.Vector3.Zero());s.activeCamera=cam;
 const box=B.MeshBuilder.CreateBox('probe',{size:1.6},s),m=new B.StandardMaterial('probe',s);m.disableLighting=true;m.emissiveColor=new B.Color3(.9,.2,.1);box.material=m;
 await deadline(s.whenReadyAsync(),20000,'probe shaders');await warm(e,s);const r=await capture(e,s,c);return{status:'PASS',canvas:r.stats,readback:r.readback}
 }finally{s.dispose()}
}
function ground(s,grid){
 const p=[],indices=[],map=[],n=grid.rows.length;let valid=0;
 for(let y=0;y<n;y++)for(let x=0;x<n;x++){const h=grid.rows[y][x];if(h===null){map.push(-1);continue}map.push(valid++);p.push(grid.first_center_rd[0]+x*grid.step_m-grid.origin_rd[0],h,grid.origin_rd[1]-(grid.first_center_rd[1]-y*grid.step_m))}
 for(let y=0;y<n-1;y++)for(let x=0;x<n-1;x++){const a=y*n+x,b=a+1,c=a+n,d=c+1;for(const t of [[a,c,b],[b,c,d]])if(t.every(i=>map[i]>=0))indices.push(...t.map(i=>map[i]))}
 const mesh=new B.Mesh('DTM diagnostic',s),v=new B.VertexData(),norm=[];v.positions=p;v.indices=indices;B.VertexData.ComputeNormals(p,indices,norm,{useRightHandedSystem:true});v.normals=norm;v.applyToMesh(mesh);
 const m=new B.StandardMaterial('neutral terrain',s);m.diffuseColor=new B.Color3(.43,.48,.54);m.specularColor=B.Color3.Black();m.backFaceCulling=false;mesh.material=m;return{valid,missing:n*n-valid,triangles:indices.length/3};
}
async function variant(e,c,key,grid,r,frames,previews){
 const s=new B.Scene(e);s.useRightHandedSystem=true;s.clearColor=new B.Color4(.044,.075,.132,1);s.fogMode=B.Scene.FOGMODE_EXP2;s.fogColor=new B.Color3(.081,.123,.19);s.fogDensity=.000105;
 const hemi=new B.HemisphericLight('sky',new B.Vector3(0,1,0),s);hemi.intensity=.22;hemi.diffuse=new B.Color3(.56,.68,.9);hemi.groundColor=new B.Color3(.16,.18,.22);
 const moon=new B.DirectionalLight('moon',new B.Vector3(-.4,-1,.3),s);moon.intensity=.32;moon.diffuse=new B.Color3(.65,.75,1);
 const cam=new B.FreeCamera('fixed',B.Vector3.FromArray(VIEWS.high),s);cam.setTarget(B.Vector3.FromArray(TARGET));cam.fov=.872664626;cam.minZ=.5;cam.maxZ=4000;s.activeCamera=cam;
 const v=r.variants[key]={views:{},status:'INCONCLUSIVE',terrain:ground(s,grid)};
 try{
 status(key+' · GLB laden');const start=performance.now();
 const imported=await deadline(B.SceneLoader.ImportMeshAsync('','/',key.toLowerCase()+'.glb',s),60000,'GLB');
 const meshes=imported.meshes.filter(m=>m.getTotalIndices?.()>0||m.getTotalVertices?.()>0);
 v.meshes=meshes.length;v.triangles=meshes.reduce((n,m)=>n+(m.getTotalIndices()||m.getTotalVertices())/3,0);
 check(v.triangles===22556,'driehoeken '+v.triangles);
 for(const m of s.materials)m.onError=(_,msg)=>r.errors.push(String(msg).slice(0,1000));
 await deadline(s.whenReadyAsync(),45000,'shaders');v.load_ms=performance.now()-start;
 v.textures=s.textures.map(t=>({name:t.name,width:t.getSize().width,height:t.getSize().height}));
 for(const [name,pos] of Object.entries(VIEWS)){
  status(key+' · '+name);cam.position.copyFromFloats(...pos);cam.setTarget(B.Vector3.FromArray(TARGET));
  await warm(e,s);const shot=await capture(e,s,c);frames[key+'_'+name]=shot.png;previews[key+'_'+name]=shot.pal;
  const times=[];let last=performance.now();for(let i=0;i<12;i++){await paint();frame(e,s);const now=performance.now();times.push(now-last);last=now}
  v.views[name]={position:pos,target:TARGET,stats:shot.stats,readback:shot.readback,frame_intervals_ms:times};
 }
 status(key+' · beweging');const path=[];for(let i=0;i<12;i++){const t=i/11;cam.position.copyFromFloats(-790-80*t,55+25*t,-200+220*t);cam.setTarget(B.Vector3.FromArray(TARGET));await paint();const start=performance.now();frame(e,s);path.push(performance.now()-start)}
 v.motion_cpu_submit_ms=path;v.js_heap=performance.memory?.usedJSHeapSize??null;v.status='PASS';
 }finally{s.dispose()}
}
function display(previews){const root=$('results');root.replaceChildren();for(const name of Object.keys(VIEWS)){const div=document.createElement('div');div.className='pair';const label=document.createElement('div');label.className='viewtitle';label.textContent=name+' · 720 × 540 voorvertoning';div.append(label);for(const k of ['A','B']){if(!previews[k+'_'+name])continue;const col=document.createElement('div'),p=document.createElement('p'),img=document.createElement('img');p.textContent=k==='A'?'A · basis':'B · materiaal';img.src=previews[k+'_'+name];img.alt=p.textContent+' '+name;col.append(p,img);div.append(col)}root.append(div)}}
let running=false;
async function execute(){
 if(running)return;running=true;$('run').disabled=true;const c=$('view'),frames={},previews={},r={revision:'R09F_C_AB_R01',backend:'webgpu',utc:new Date().toISOString(),userAgent:navigator.userAgent,secureContext:isSecureContext,version:B?.Engine?.Version,dimensions:[W,H],pal_review_square_pixels:[720,540],views:VIEWS,target:TARGET,variants:{},errors:[],status:'INCONCLUSIVE'};
 let engine,phase='environment';
 try{status('WebGPU omgeving controleren');check(B?.Engine.Version===VERSION,'Babylon versie');check(navigator.gpu&&isSecureContext,'WebGPU niet beschikbaar');
 r.before=await deadline(fetch('/battery').then(x=>x.json()),10000,'battery').catch(e=>({status:'INCONCLUSIVE',error:String(e)}));
 engine=new B.WebGPUEngine(c,{antialias:true,preserveDrawingBuffer:true,stencil:true,adaptToDeviceRatio:false});
 await deadline(engine.initAsync({jsPath:'/vendor/glslang.js',wasmPath:'/vendor/glslang.wasm'},{jsPath:'/vendor/twgsl.js',wasmPath:'/vendor/twgsl.wasm'}),45000,'WebGPU init');
 check(engine.isWebGPU===true,'backend');engine.setHardwareScalingLevel(1);engine.setSize(W,H);check(engine.getRenderWidth()===W&&engine.getRenderHeight()===H,'frame dimensions');
 r.renderer=engine.getGlInfo?.()??null;engine.onContextLostObservable?.add(()=>r.errors.push('context lost'));
 r.probe=await probe(engine,c);phase='fixture';const response=await fetch('/terrain.json');check(response.ok,'terrain');const grid=await response.json();
 await variant(engine,c,'A',grid,r,frames,previews);await variant(engine,c,'B',grid,r,frames,previews);check(!r.errors.length,r.errors.join('; '));r.status='PASS';
 }catch(e){r.errors.push(String(e));r.status='INCONCLUSIVE';r.failed_phase=phase}
 finally{engine?.dispose();display(previews);status('Bewijs opslaan · '+r.status);try{const res=await deadline(fetch('/record',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({report:r,frames})}),180000,'bewijs');const result=await res.json();check(res.ok,result.error);status(r.status+' · '+result.file+' · '+result.backup)}catch(e){status('Bewijs lokaal niet bevestigd: '+String(e))}running=false;$('run').disabled=false}
}
$('run').onclick=execute;
