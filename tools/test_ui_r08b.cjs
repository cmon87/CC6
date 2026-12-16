// Test only DOM controls, view selection, diagnostic ordering and lock release.
const assert=require('node:assert/strict'),fs=require('node:fs'),vm=require('node:vm');
const dir=__dirname+'/../labs/babylon_geo_r08b/';
const html=fs.readFileSync(dir+'index.html','utf8');
const ids=new Map([...html.matchAll(/id="([^"]+)"/g)].map(([,id])=>[id,{dataset:{},setAttribute(){},removeAttribute(){}}]));
const context={assert,window:{addEventListener(){},BABYLON:{}},BABYLON:{Engine:{Version:'9.40.0'}},document:{getElementById(k){assert(ids.has(k),k);return ids.get(k)}},setInterval(){},performance};
const src=fs.readFileSync(dir+'app.js','utf8');
assert(src.trimEnd().endsWith('start();'));
const result=vm.runInNewContext(src.slice(0,src.lastIndexOf('start();'))+`
(async()=>{
 const tests=[];let calls=0;
 run=async backend=>{tests.push(backend);return {backend,status:backend==='webgpu'?'INCONCLUSIVE':'PASS'}};
 publish=async reports=>{assert.equal(reports.length,2);calls++;return {backup:'PASS',file:'fixture'}};
 syncControls();const promise=$('both').onclick();assert($('both').disabled);
 await $('both').onclick();await promise;assert.equal(tests.join(','),'webgpu,webgl2');assert.equal(calls,1);
 assert(!$('both').disabled);assert.equal(action,null);
 publish=async()=>{throw Error('offline')};await $('both').onclick();
 assert(!$('both').disabled);assert.equal(action,null);
 assert.equal(Object.keys(VIEWS).join(','),'high,reveal,low,circle,louwes,groen,spots');
 assert(qualityScale(1400,2400,3,4096,'high')**2*1400*2400<2500001);
})()`,context);
result.then(()=>console.log('PASS controls, busy, backend order, failure recovery, views and pixel budget (no GPU)')).catch(e=>{console.error(e);process.exitCode=1});
