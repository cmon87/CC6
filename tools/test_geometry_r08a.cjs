// No render. Inspect actual Babylon instance matrices, switching, spans and roof picks.
const fs=require('node:fs'),path=require('node:path'),crypto=require('node:crypto'),assert=require('node:assert/strict');
const [vendor,baseDir]=process.argv.slice(2);
const sha=data=>crypto.createHash('sha256').update(data).digest('hex');
assert.equal(sha(fs.readFileSync(vendor)),'d252dd1d16e568d1194273179c227341c602e5be3536eb84e118b160d72883a0');
const B=require(path.resolve(vendor));
const code=fs.readFileSync(__dirname+'/../labs/babylon_geo_r08a/app.js','utf8');
const read=f=>fs.readFileSync(path.join(baseDir,f)),base=JSON.parse(read('instances.json')),data=JSON.parse(read('layers.json'));
const bytes=read('near.bin'),stats=data.stats;
const engine=new B.NullEngine(),scene=new B.Scene(engine);
scene.useRightHandedSystem=true;
const live={camera:new B.ArcRotateCamera('test',1,1,800,B.Vector3.Zero(),scene),report:{}};
const material=(name,color)=>{const m=new B.StandardMaterial(name,scene);m.disableLighting=true;m.emissiveColor=B.Color3.FromHexString(color);return m;};
const {setView,forest,streetGeometry,roofIndex}=new Function('BABYLON','live','check','$',
 'let viewMode;'+code.slice(code.indexOf('const VIEWS='),code.indexOf('function camera('))+
 code.slice(code.indexOf('function forest('),code.indexOf('async function populate('))+
 'return {setView,forest,streetGeometry,roofIndex}')(B,live,assert,()=>({}));
const records=streetGeometry(scene,base,data,material);
assert.equal(records.counts.lamp+records.counts.spot,40657+405);
assert.equal(records.counts.rails,84);
assert.equal(records.placed.Overspanning,2512);
assert.equal(records.placed.Grondspot,214);
const strip=stats.infra.louwesweg,idx=new Set(strip.rows);
assert.equal(idx.size,28);
const cables=data.cables.filter(([ids])=>ids.some(i=>idx.has(i)));
assert.equal(cables.length,9);assert(strip.min_lens_above_max_contact_m>1.3);
assert.deepEqual(cables.map(c=>c[4][1]).sort((a,b)=>a-b),[8,10,10,10,10,10,10,10,10]);
assert.equal(data.cables.filter(c=>c[4]).reduce((n,c)=>n+c[0].length,0),2253);
for(const [ids,y] of cables){
 assert.equal(ids.length,2);
 for(const i of ids){assert(idx.has(i));assert.equal(data.lights[i][1],'Overspanning');assert.equal(data.lights[i][8],y);}
}
assert.equal(roofIndex(data.roofs,-1),-1);
for(const [i,[key,start,n]] of data.roofs.entries()){
 assert.equal(roofIndex(data.roofs,start),i);
 assert.equal(roofIndex(data.roofs,start+n-1),i);
 assert.equal(key,'CC6P'+sha('NL.IMGeo/'+base.buildings[i][0]).slice(0,16).toUpperCase());
}
forest(scene,base,data,bytes.buffer.slice(bytes.byteOffset,bytes.byteOffset+bytes.byteLength),{},material);
const frames={};
for(const view of ['high','reveal','low','circle','louwes','groen','spots','high']){
 setView(view);live.camera.getViewMatrix(true);scene.onBeforeRenderObservable.notifyObservers(scene);
 const planes=B.Frustum.GetPlanes(live.camera.getViewMatrix().multiply(live.camera.getProjectionMatrix(true)));
 for(const [id,k] of [['spots','Grondspot'],['louwes','Overspanning']]){
  if(view===id)assert(data.lights.some(([,kind,x,y,z,,,ok,wire])=>
    kind===k&&planes.every(p=>p.dotCoordinate(new B.Vector3(x,wire===undefined?y+.1:wire-.55,z))>=0)));
 }
 const f=live.forest;
 assert.equal(f.scrub,13863);assert.equal(f.canopy,6848);assert.equal(f.registered,8551);
 assert.equal(f.near+f.far,29262);
 if(view==='groen'||view==='louwes')assert(f.near>0);
 if(view==='high')assert.equal(f.near,0);
 const actual=[];
 for(const m of scene.meshes.filter(m=>m.isEnabled()&&/^(OAK|CHVOL|atlas|SPRUCE)/.test(m.name))){
  const h=m.getBoundingInfo().boundingBox;
  assert([...h.minimum.asArray(),...h.maximum.asArray()].every(Number.isFinite));
  const pos=m.getVerticesData('position');let height=0;
  for(let i=1;i<pos.length;i+=3)height=Math.max(height,pos[i]);
  for(const a of m.thinInstanceGetWorldMatrices()){
   assert(a.m.every(Number.isFinite));
   actual.push(a.m[5]*height);
  }
 }
 const expected=[...base.trees.map(t=>t[5]),...data.extra.map(t=>t[3])].sort((a,b)=>a-b);
 actual.sort((a,b)=>a-b);
 assert.equal(actual.length,expected.length);
 assert(actual.every((h,i)=>Math.abs(h-expected[i])<.001));
 frames[view]=[f.near,f.far,f.triangles];
}
console.log(JSON.stringify({version:B.Engine.Version,frames,geometry:records}));
scene.dispose();engine.dispose();
