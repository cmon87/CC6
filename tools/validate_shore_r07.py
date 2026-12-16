#!/usr/bin/env python3
"""Independent GLB readback versus original R07A water footprints."""
import argparse, numpy as np, shapely, trimesh, zipfile, json, hashlib, pathlib as P
from shapely.geometry import shape,box

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(p):return hashlib.sha256(P.Path(p).read_bytes()).hexdigest()
def main():
    p=argparse.ArgumentParser();p.add_argument('pilot',type=P.Path);p.add_argument('glb',type=P.Path);p.add_argument('out',type=P.Path);a=p.parse_args();need(sha(a.pilot)=='0a4aab43f88efe4e74238e178137d430c7e1c0a7f82adcbffae9a07003ee96df','pilot hash');m=trimesh.load(a.glb,force='mesh',process=False)
    with zipfile.ZipFile(a.pilot) as z:
        r=json.loads(z.read('report.json'));area=box(*r['bbox_rd']);w=shapely.union_all([shape(f['geometry']).intersection(area) for f in json.loads(z.read('water_footprints_rd.json'))['features']]);origin=r['rd_origin']
    v=np.column_stack([m.vertices[:,0]+origin[0],origin[1]-m.vertices[:,2]]);t=shapely.polygons(v[m.faces]);land=area.difference(w);buf=land.buffer(.00002);shapely.prepare(buf);bad=int((~shapely.covers(buf,t)).sum());ar=float(shapely.area(t).sum());need(bad==0 and abs(ar-land.area)<.1,'exported coverage');need(np.all(m.face_normals[:,1]>0),'upward faces')
    f=m.faces;e=np.sort(np.concatenate([f[:,[0,1]],f[:,[1,2]],f[:,[2,0]]]),axis=1);e,c=np.unique(e,axis=0,return_counts=True);badedge=int((~shapely.covers(land.boundary.buffer(.00002),shapely.linestrings(v[e[c==1]]))).sum());need(badedge==0 and c.max()==2,'exported edge topology')
    out={'status':'PASS','triangles':len(t),'outside_20um_tolerance':bad,'area_delta_m2':ar-land.area,'unexpected_open_edges':badedge,'nonmanifold_edges':int((c>2).sum()),'tolerance_m':.00002,'pilot_sha256':sha(a.pilot),'glb_sha256':sha(a.glb),'validator_sha256':sha(__file__)}
    with a.out.open('x') as q:json.dump(out,q,indent=2,allow_nan=False)
    print(out)
if __name__=='__main__':main()
