'use strict';
// C app supplies proven GPU probe, deadlines, pixels, warmup and frame helpers.
// Its C click handler is replaced here; it does not execute.
const DE_REV='R09F_DE_AB_R01', DE_KEYS=['DA','DB','EA','EB'];
const DE_TRI={DA:28376,DB:28376,EA:7888,EB:3670};
const DE_TARGET={D:[-2236.927,3,-163.213],E:[-3636.927,3,-163.213]};
const DE_QUALITY={preset:'HOOG',width:960,height:720,samples:4,shadowMap:2048,fxaa:true,bloom:true,fog:true};
function deGround(s,g){
 const p=[],indices=[],map=[],ny=g.rows.length,nx=g.rows[0].length;let valid=0;
 for(let y=0;y<ny;y++)for(let x=0;x<nx;x++){const h=g.rows[y][x];if(h===null){map.push(-1);continue}map.push(valid++);p.push(g.first_center_rd[0]+x*g.step_m-g.origin_rd[0],h,g.origin_rd[1]-(g.first_center_rd[1]-y*g.step_m))}
 for(let y=0;y<ny-1;y++)for(let x=0;x<nx-1;x++){const a=y*nx+x,b=a+1,c=a+nx,d=c+1;for(const t of [[a,c,b],[b,c,d]])if(t.every(i=>map[i]>=0))indices.push(...t.map(i=>map[i]))}
 const mesh=new B.Mesh('DTM diagnostic',s),v=new B.VertexData(),norm=[];v.positions=p;v.indices=indices;B.VertexData.ComputeNormals(p,indices,norm,{useRightHandedSystem:true});v.normals=norm;v.applyToMesh(mesh);
 const m=new B.StandardMaterial('snow ground',s);m.diffuseColor=new B.Color3(.54,.59,.65);m.specularColor=B.Color3.Black();m.backFaceCulling=false;mesh.material=m;mesh.receiveShadows=true;return{valid,missing:nx*ny-valid,triangles:indices.length/3};
}
async function deCapture(e,s,c,low){
 frame(e,s);const copy=document.createElement('canvas');copy.width=W;copy.height=H;
 const ctx=copy.getContext('2d',{willReadFrequently:true});ctx.drawImage(c,0,0);
 const stats=pixels(ctx.getImageData(0,0,W,H).data,W,H),readback=pixels(await deadline(e.readPixels(0,0,W,H,true,false),15000,'GPU readback'),W,H);
 const threshold=low?20:1000;check([stats,readback].every(v=>v.different>threshold&&v.opaque>v.sampled/2),'nonempty beeld');
 return{png:copy.toDataURL('image/png'),stats,readback};
}
async function deVariant(e,c,k,grid,r,frames){
 const zone=k[0],t=DE_TARGET[zone],views={high:[t[0]+120,900,t[2]-150],oblique:[t[0]+540,310,t[2]+330],low:[0,120,0]};
 const s=new B.Scene(e);s.useRightHandedSystem=true;s.clearColor=new B.Color4(.044,.075,.132,1);s.fogMode=B.Scene.FOGMODE_EXP2;s.fogColor=new B.Color3(.081,.123,.19);s.fogDensity=.000105;
 const hemi=new B.HemisphericLight('sky',new B.Vector3(0,1,0),s);hemi.intensity=.35;hemi.diffuse=new B.Color3(.7,.78,.95);hemi.groundColor=new B.Color3(.2,.22,.26);
 const moon=new B.DirectionalLight('moon',new B.Vector3(-.4,-1,.3),s);moon.intensity=.52;moon.diffuse=new B.Color3(.74,.82,1);moon.position=B.Vector3.FromArray([t[0]+200,600,t[2]-100]);
 const cam=new B.FreeCamera('fixed',B.Vector3.FromArray(views.high),s);cam.setTarget(B.Vector3.FromArray(t));cam.fov=.872664626;cam.minZ=.5;cam.maxZ=10000;s.activeCamera=cam;
 const v=r.variants[k]={views:{},status:'INCONCLUSIVE',terrain:deGround(s,grid),quality:{}};
 try{
 status(k+' · GLB laden');const start=performance.now();const imported=await deadline(B.SceneLoader.ImportMeshAsync('','/',k.toLowerCase()+'.glb',s),60000,'GLB');
 const meshes=imported.meshes.filter(m=>m.getTotalIndices?.()>0||m.getTotalVertices?.()>0);v.meshes=meshes.length;v.triangles=meshes.reduce((n,m)=>n+(m.getTotalIndices()||m.getTotalVertices())/3,0);check(v.triangles===DE_TRI[k],'triangles '+k);
 const shadow=new B.ShadowGenerator(DE_QUALITY.shadowMap,moon);shadow.usePercentageCloserFiltering=true;shadow.bias=.001;shadow.normalBias=.02;
 for(const m of meshes){m.receiveShadows=true;shadow.addShadowCaster(m,false)}
 const pp=new B.DefaultRenderingPipeline('high',true,s,[cam]);pp.samples=4;pp.fxaaEnabled=true;pp.bloomEnabled=true;pp.bloomThreshold=.75;pp.bloomWeight=.18;pp.bloomKernel=32;
 v.quality={samples:pp.samples,fxaa:pp.fxaaEnabled,bloom:pp.bloomEnabled,shadowMap:shadow.getShadowMap()?.getSize().width,pcf:shadow.usePercentageCloserFiltering,fog:s.fogMode===B.Scene.FOGMODE_EXP2};check(v.quality.samples===4&&v.quality.fxaa&&v.quality.bloom&&v.quality.shadowMap===2048&&v.quality.pcf&&v.quality.fog,'HOOG preset niet beschikbaar');
 for(const m of s.materials)m.onError=(_,msg)=>r.errors.push(String(msg).slice(0,1000));await deadline(s.whenReadyAsync(),90000,'shaders');v.load_ms=performance.now()-start;
 v.textures=s.textures.map(t=>({name:t.name,width:t.getSize().width,height:t.getSize().height}));
 for(const [name,pos] of Object.entries(views)){
  status(k+' · '+name);cam.position.copyFromFloats(...pos);cam.setTarget(B.Vector3.FromArray(t));await warm(e,s,4);const f=await deCapture(e,s,c,name==='low');frames[k+'_'+name]=f.png;
  const times=[];let last=performance.now();for(let i=0;i<12;i++){await paint();frame(e,s);const now=performance.now();times.push(now-last);last=now}
  v.views[name]={position:pos,target:t,stats:f.stats,readback:f.readback,frame_intervals_ms:times};
 }
 status(k+' · beweging');const submit=[];for(let i=0;i<12;i++){const f=i/11;cam.position.copyFromFloats(t[0]+540-160*f,310-120*f,t[2]+330+140*f);cam.setTarget(B.Vector3.FromArray(t));await paint();const start=performance.now();frame(e,s);submit.push(performance.now()-start)}
 v.motion_cpu_submit_ms=submit;v.js_heap=performance.memory?.usedJSHeapSize??null;v.status='PASS';
 }finally{s.dispose()}
}
function deDisplay(frames){const root=$('results');root.replaceChildren();for(const z of ['D','E'])for(const name of ['high','oblique','low']){const div=document.createElement('div');div.className='pair';const h=document.createElement('p');h.className='viewtitle';h.textContent=z+' · '+name;div.append(h);for(const k of [z+'A',z+'B']){if(!frames[k+'_'+name])continue;const col=document.createElement('div'),p=document.createElement('p'),img=document.createElement('img');p.textContent=k.endsWith('A')?'A · referentie':'B · kandidaat';img.src=frames[k+'_'+name];img.alt=p.textContent;col.append(p,img);div.append(col)}root.append(div)}}
let deRunning=false;
async function deRun(){
 if(deRunning)return;deRunning=true;$('run').disabled=true;const c=$('view'),frames={},r={revision:DE_REV,backend:'webgpu',utc:new Date().toISOString(),userAgent:navigator.userAgent,secureContext:isSecureContext,version:B?.Engine?.Version,dimensions:[W,H],quality:DE_QUALITY,variants:{},errors:[],status:'INCONCLUSIVE'};
 let engine,phase='environment';try{
 status('WebGPU omgeving controleren');check(B?.Engine.Version===VERSION&&navigator.gpu&&isSecureContext,'WebGPU/versie');
 r.before=await deadline(fetch('/battery').then(x=>x.json()),10000,'battery').catch(e=>({status:'INCONCLUSIVE',error:String(e)}));
 engine=new B.WebGPUEngine(c,{antialias:true,preserveDrawingBuffer:true,stencil:true,adaptToDeviceRatio:false});await deadline(engine.initAsync({jsPath:'/vendor/glslang.js',wasmPath:'/vendor/glslang.wasm'},{jsPath:'/vendor/twgsl.js',wasmPath:'/vendor/twgsl.wasm'}),45000,'WebGPU init');
 check(engine.isWebGPU===true,'backend');engine.setHardwareScalingLevel(1);engine.setSize(W,H);check(engine.getRenderWidth()===W&&engine.getRenderHeight()===H,'frame dimensions');
 r.renderer=engine.getGlInfo?.()??null;engine.onContextLostObservable?.add(()=>r.errors.push('context lost'));r.probe=await probe(engine,c);phase='fixture';
 const response=await fetch('/terrain.json');check(response.ok,'terrain');const grid=await response.json();
 for(const k of DE_KEYS)await deVariant(engine,c,k,grid[k[0]],r,frames);check(!r.errors.length,r.errors.join('; '));r.status='PASS';
 }catch(e){r.errors.push(String(e));r.failed_phase=phase}
 finally{engine?.dispose();deDisplay(frames);status('Bewijs opslaan en automatisch naar Drive · '+r.status);try{const res=await deadline(fetch('/record',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({report:r,frames})}),450000,'bewijs');const result=await res.json();check(res.ok,result.error);status(r.status+' · Download/'+result.file+' · Drive '+result.backup)}catch(e){status('Bewijs lokaal niet bevestigd: '+String(e))}deRunning=false;$('run').disabled=false}
}
$('run').onclick=deRun;
