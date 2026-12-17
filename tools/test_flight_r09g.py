"""Offline R09G seam, archive, route and HTTP checks. No GPU or invented native evidence."""
import argparse, hashlib, importlib.util, json, os, subprocess, threading, urllib.request, zipfile
from pathlib import Path
import numpy as np
from build_d_hlod_r09f import arr,load
ROOT=Path(__file__).resolve().parents[1]
def sha(b):return hashlib.sha256(b).hexdigest()
def vertices(p):
    d,b=load(p)
    return arr(d,b,d['meshes'][0]['primitives'][0]['attributes']['POSITION'])
def main(a):
    s=importlib.util.spec_from_file_location('flight',ROOT/'labs/flight_r09g/serve.py');m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m.REPORT=m.validate_bundle(a.assets);m.STORE=a.assets;m.base.ASSET=a.world;m.base.EXTRA=a.overlay;m.GIT='0'*40
    with zipfile.ZipFile(a.world) as z:m.base.REPORT=json.loads(z.read('report.json'))
    g=vertices(a.directory/'gap.glb');f=vertices(a.directory/'F.glb');w=vertices(a.world_glb)
    def edge(p,pred):return {tuple(v) for v in p[pred]}
    for k in (0,2):
        for v in [w[:,k].min(),w[:,k].max()]:
            x=edge(w,w[:,k]==v);y=edge(g,g[:,k]==v)
            # All original 351 edge vertices with serialized float precision.
            assert len(x)==351 and x<=y,(k,v,len(x),len(x-y))
        for v in [-6000,6000]:
            x=edge(g,g[:,k]==v);y=edge(f,(f[:,k]==v)&(abs(f[:,2-k])<=6000))
            assert len(x)==49 and x==y,(k,v,len(x),len(x-y),len(y-x))
    # Serialized triangles are valid and normals correspond to winding; check roof/wall city samples across all tiles.
    d,b=load(a.directory/'city.glb');tri=0
    for node in d['nodes']:
        for p in d['meshes'][node['mesh']]['primitives']:
            v=arr(d,b,p['attributes']['POSITION']);n=arr(d,b,p['attributes']['NORMAL']);ix=arr(d,b,p['indices']).reshape(-1,3)
            assert ix.max()<len(v)
            t=v[ix].astype(float);c=np.cross(t[:,1]-t[:,0],t[:,2]-t[:,0]);assert np.isfinite(c).all()
            assert np.all(np.sum(c*n[ix[:,0]],axis=1)>0),node['name'];tri+=len(ix)
    assert tri==m.REPORT['files']['city.glb']['triangles']
    checks={}
    with m.http.server.ThreadingHTTPServer(('127.0.0.1',0),m.Handler) as server:
        thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
        url='http://127.0.0.1:'+str(server.server_port)+'/'
        try:
            def read(n):
                with urllib.request.urlopen(url+n,timeout=30) as f:return f.read()
            assert json.loads(read('health'))['bundle']==m.DIGEST
            assert json.loads(read('world.json'))['asset']==m.base.DIGEST
            assert json.loads(read('flight.json'))['files']==m.REPORT['files']
            for n in m.FILES:assert sha(read(n))==m.REPORT['files'][n]['sha256']
            assert read('world_geometry.js')==m.geometry()
            assert read('')==(m.ROOT/'index.html').read_bytes()
            for n in ('app.js','route.js','style.css'):assert read(n)==(m.ROOT/n).read_bytes()
            checks['http_bundle_and_html']='PASS'
            try:urllib.request.urlopen(urllib.request.Request(url+'health',headers={'Host':'bad'}));raise AssertionError('foreign host accepted')
            except urllib.error.HTTPError as e:assert e.code==403
            checks['http_foreign_host_rejected']='PASS'
        finally:server.shutdown()
    # Exercise route monotonic descent, finite positions and full orbit using same runtime function.
    route="""const {routeAt,ROUTE_DURATION}=require(process.argv[1]);let last=routeAt(0),max=0;for(let i=.01;i<=ROUTE_DURATION;i+=.01){let r=routeAt(i);if(r.altitude<124.99||r.altitude>5000.01||r.radius<239.99||r.pos.some(x=>!Number.isFinite(x))||r.altitude>last.altitude+.01)throw Error(JSON.stringify(r));max=Math.max(max,Math.hypot(...r.pos.map((v,k)=>(v-last.pos[k])*100)));last=r;}const a=routeAt(95),b=routeAt(ROUTE_DURATION);if(Math.hypot(...a.pos.map((x,k)=>x-b.pos[k]))>.01)throw Error('orbit not closed');console.log(JSON.stringify({samples:11752,max_speed_mps:max,start:routeAt(0),end:b}));"""
    out=subprocess.check_output(['node','-e',route,str(m.ROOT/'route.js')],text=True)
    subprocess.run(['node','--check',str(m.ROOT/'app.js')],check=True)
    print(json.dumps({'revision':'R09G','checks':{'archive_readback':'PASS','BGT_49_hashes':'PASS','serialized_gap_both_edges':'PASS','city_winding_indices':'PASS','route_cpu':'PASS','app_js_syntax':'PASS',**checks,'native':'NOT_RUN','visual':'NOT_RUN'},'route':json.loads(out),'bundle':m.DIGEST,'triangles_city':tri,'scope':'host CPU and HTTP only, not S25 GPU'},indent=2))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    for n in ('assets','world','overlay','world_glb','directory'):p.add_argument(n,type=Path)
    main(p.parse_args())
