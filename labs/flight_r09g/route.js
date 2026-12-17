'use strict';
// Provisional world inspection route, not final choreography or soundtrack sync.
const ROUTE_DURATION=117.526, ORBIT_START=95, ORBIT_RATE=2*Math.PI/(ROUTE_DURATION-ORBIT_START);
function interpolate(t,knots){
 for(let i=1;i<knots.length;i++){
  const [a,x,dx]=knots[i-1],[b,y,dy]=knots[i];
  if(t<=b){const h=b-a,s=Math.max(0,(t-a)/h),s2=s*s,s3=s2*s;return (2*s3-3*s2+1)*x+(s3-2*s2+s)*h*dx+(-2*s3+3*s2)*y+(s3-s2)*h*dy;}
 }
 return knots.at(-1)[1];
}
function routeAt(time){
 const t=Math.max(0,Math.min(ROUTE_DURATION,time));
 const radius=interpolate(t,[[0,3200,0],[52.15,2700,-22],[70,1470,-85],[85,580,-45],[95,240,0],[ROUTE_DURATION,240,0]]);
 const y=interpolate(t,[[0,5000,0],[35,4950,-3],[52.15,4700,-25],[70,2440,-152],[85,570,-95],[95,125,0],[ROUTE_DURATION,125,0]]);
 const angle=t>=ORBIT_START?(t-ORBIT_START)*ORBIT_RATE:interpolate(t,[[0,-2.8,0],[52.15,-2.4,.01],[85,-1.4,.06],[95,0,ORBIT_RATE]]);
 const x=radius*Math.cos(angle),z=radius*Math.sin(angle);
 const lookPitch=interpolate(t,[[0,22,0],[35,28,.4],[52.15,47,1.3],[70,65,0],[85,49,-2],[95,Math.atan2(117,240)*180/Math.PI,0],[ROUTE_DURATION,Math.atan2(117,240)*180/Math.PI,0]])*Math.PI/180;
 const pos=[x+.073,y,z-.213],target=[pos[0]-Math.cos(angle)*Math.cos(lookPitch)*1000,y-Math.sin(lookPitch)*1000,pos[2]-Math.sin(angle)*Math.cos(lookPitch)*1000];
 return {t,pos,target,radius,altitude:y,phase:t<52.15?'Nadering':t<85?'Afdaling':t<95?'Afremmen':'Cirkelvlucht'};
}
if(typeof module!=='undefined')module.exports={routeAt,ROUTE_DURATION};
