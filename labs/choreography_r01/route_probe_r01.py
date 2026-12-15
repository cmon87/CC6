#!/usr/bin/env python3
"""Neutral numerical descent/orbit fixture, not an accepted shot, schedule or flight model."""
import json, math
ORIGIN=(116736.927,484336.787)
BBOX=(113000,481000,120000,488000)
# Only a geometry fixture; all values are provisional, not music or storyboard timing.
CFG={'duration_s':120.,'start_y_m':6000.,'orbit_y_m':450.,'start_radius_m':650.,'orbit_radius_m':500.,'descent_end':.75,'turn_start':.55,'turn_ramp_end':.78,'orbit_speed_rad_s':.09}
def smooth(u):
    u=max(0.,min(1.,u));return u**3*(10+u*(-15+6*u))
def smooth_integral(u):
    u=max(0.,min(1.,u));return u**4*(2.5+u*(-3+u))
def position(t,c=CFG):
    assert 0<=t<=1
    f=smooth(t/c['descent_end']);r=c['start_radius_m']+(c['orbit_radius_m']-c['start_radius_m'])*f
    y=c['start_y_m']+(c['orbit_y_m']-c['start_y_m'])*f
    a,b=c['turn_start'],c['turn_ramp_end'];w=c['orbit_speed_rad_s']*c['duration_s'];u=(t-a)/(b-a)
    theta=w*((b-a)*smooth_integral(u)+max(0,t-b))
    return (r*math.cos(theta),y,r*math.sin(theta))
def dist(a,b):return math.dist(a,b)
def main():
    pts=[position(i/12000) for i in range(12001)];descent=pts[:9001];horizontal=sum(math.hypot(b[0]-a[0],b[2]-a[2]) for a,b in zip(descent,descent[1:]));vertical=descent[0][1]-descent[-1][1]
    checks={'finite':all(math.isfinite(x) for p in pts for x in p),'descending':all(a[1]>=b[1]-1e-8 for a,b in zip(pts,pts[1:])), 'steep_fixture':horizontal/vertical<.2,'central_ground_track':all(BBOX[0]<=ORIGIN[0]+x<=BBOX[2] and BBOX[1]<=ORIGIN[1]-z<=BBOX[3] for x,y,z in pts),'orbit_radius':all(abs(math.hypot(x,z)-CFG['orbit_radius_m'])<1e-8 for x,y,z in pts[9000:]),'orbit_height':all(abs(y-CFG['orbit_y_m'])<1e-8 for x,y,z in pts[9000:])}
    # Finite difference velocity on both sides of all piecewise joins. Test only fixture continuity.
    dv=[];eps=1e-6
    for t in (CFG['turn_start'],CFG['descent_end'],CFG['turn_ramp_end']):
        a,b,c=position(t-eps),position(t),position(t+eps);left=[(v-u)/(eps*CFG['duration_s']) for u,v in zip(a,b)];right=[(v-u)/(eps*CFG['duration_s']) for u,v in zip(b,c)];dv.append(dist(left,right))
    checks['join_velocity_continuous']=max(dv)<.01
    checks['nonzero_transition_speed']=dist(position(.75-1e-5),position(.75+1e-5))/(2e-5*CFG['duration_s'])>1
    assert all(checks.values()),checks
    print(json.dumps({'status':'PASS_FIXTURE_ONLY','config':CFG,'checks':checks,'horizontal_descent_path_m':horizontal,'vertical_descent_m':vertical,'horizontal_vertical_ratio':horizontal/vertical,'join_velocity_difference_m_s':dv,'coordinate_system':'RH X east, Y up, Z south, RD origin; relative fixture Y, not established NAP','open':['camera framing','ship clearance','dropship choreography','music timing','cloud visibility','D2 placement','horizon coverage','VR comfort','native render'],'samples':[{'t_normalized':i/20,'position_m':position(i/20)} for i in range(21)]},indent=2))
if __name__=='__main__':main()
