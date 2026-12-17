"use strict";

// CPU-only reference for a 4s proof. Not a renderer or accepted export profile.
const profile = Object.freeze({fps: 30, duration_s: 4, ipd_m: 0.064});
const frameCount = profile.fps * profile.duration_s;
const add = (a, b) => a.map((v, i) => v + b[i]);
const scale = (a, k) => a.map(v => v * k);
const dot = (a, b) => a.reduce((s, v, i) => s + v * b[i], 0);
const cross = (a, b) => [a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0]];
function normalized(a) {
  const magnitude = Math.hypot(...a);
  if (!Number.isFinite(magnitude) || magnitude < 1e-12) throw Error("invalid orientation");
  return scale(a, 1/magnitude);
}
function frame(index) {
  if (!Number.isInteger(index) || index < 0 || index >= frameCount) throw Error("invalid frame");
  const t = index/profile.fps;
  const position = [t/8, 1.6, 0];
  const forward = normalized([Math.sin(t/12), 0, -Math.cos(t/12)]);
  const right = normalized(cross(forward, [0,1,0]));
  const up = normalized(cross(right, forward));
  return {index, pts: {numerator: index, denominator: profile.fps}, position, forward, right, up,
    eyes: [
      {id:"left", position:add(position,scale(right,-profile.ipd_m/2))},
      {id:"right", position:add(position,scale(right,profile.ipd_m/2))}
    ]};
}
// Rectangular equirectangular hemisphere reference; pixel centers chosen by caller.
function direction(frameState,u,v) {
  if (!Number.isFinite(u) || !Number.isFinite(v) || u<0 || u>1 || v<0 || v>1) throw Error("invalid UV");
  const yaw = (u-0.5)*Math.PI, pitch = (0.5-v)*Math.PI;
  return add(add(scale(frameState.forward,Math.cos(pitch)*Math.cos(yaw)),
      scale(frameState.right,Math.cos(pitch)*Math.sin(yaw))),scale(frameState.up,Math.sin(pitch)));
}
function framesFrom(index) {
  if(!Number.isInteger(index)||index<0||index>frameCount) throw Error("invalid checkpoint");
  return Array.from({length:frameCount-index},(_,i)=>frame(index+i));
}
module.exports={profile,frameCount,frame,framesFrom,direction,dot};
