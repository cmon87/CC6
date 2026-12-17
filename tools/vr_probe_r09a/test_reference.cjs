"use strict";
const assert = require("node:assert/strict");
const {profile,frameCount,frame,framesFrom,direction,dot} = require("./reference.cjs");
const close = (x,y) => assert.ok(Math.abs(x-y)<1e-10, `${x} != ${y}`);
const same = (a,b) => a.forEach((v,i)=>close(v,b[i]));
const all = framesFrom(0);
assert.equal(frameCount,120);
assert.equal(all.flatMap(f=>f.eyes).length,240);
for (const f of all) {
  assert.equal(f.index,f.pts.numerator);
  assert.equal(f.pts.denominator,30);
  const [l,r]=f.eyes;
  assert.equal(l.id,"left"); assert.equal(r.id,"right");
  const delta=r.position.map((v,i)=>v-l.position[i]);
  close(Math.hypot(...delta),profile.ipd_m);
  close(dot(delta,f.right),profile.ipd_m);
  close(dot(delta,f.forward),0);
  close(dot(delta,f.up),0);
  same(r.position.map((v,i)=>(v+l.position[i])/2),f.position);
  same(direction(f,0.5,0.5),f.forward);
  same(direction(f,1,0.5),f.right);
  same(direction(f,0,0.5),f.right.map(v=>-v));
  same(direction(f,0.5,0),f.up);
  same(direction(f,0.5,1),f.up.map(v=>-v));
  for(const u of [0,0.25,0.5,0.75,1]) for(const v of [0,0.25,0.5,0.75,1]) {
    const d=direction(f,u,v); close(Math.hypot(...d),1); assert.ok(dot(d,f.forward)>=-1e-10);
  }
}
assert.deepEqual(all.slice(37),framesFrom(37));
assert.deepEqual(framesFrom(120),[]);
assert.throws(()=>frame(120)); assert.throws(()=>framesFrom(-1)); assert.throws(()=>direction(frame(0),1.01,0.5));
close((all.at(-1).pts.numerator+1)/profile.fps,4);
console.log("PASS: CPU-only 120 timestamps, 240 eye poses, 180 degree reference rays, deterministic checkpoint; GPU, actual render, encoding, playback NOT_RUN");
