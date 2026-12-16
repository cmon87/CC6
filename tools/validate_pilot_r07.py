#!/usr/bin/env python3
"""Independent readback for the R07 CPU geographic pilot. No rendering."""
import argparse, pathlib as P, json, hashlib, numpy as np, trimesh, rasterio, shapely
from shapely.geometry import Polygon, MultiPolygon, box, shape
from rasterio.windows import from_bounds
import pilot_r07 as m

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(x):return hashlib.sha256(x.read_bytes()).hexdigest()
def validate(o,dtm_path):
    r=json.loads((o/'report.json').read_text());need(r['script_sha256']==sha(P.Path(m.__file__)),'producer identity');need(sha(dtm_path)==r['inputs']['dtm'],'DTM identity');need(all(sha(o/k)==v['sha256'] and (o/k).stat().st_size==v['bytes'] for k,v in r['outputs'].items()),'output hashes')
    with rasterio.open(o/'ground_candidate.tif') as d:ground=d.read(1);tr=d.transform
    with rasterio.open(o/'ground_provenance.tif') as d:prov=d.read(1);need(d.transform==tr,'provenance grid')
    with rasterio.open(o/'water_mask.tif') as d:water=d.read(1).astype(bool);need(d.transform==tr,'water grid')
    with rasterio.open(dtm_path) as d:
        w=from_bounds(*m.BBOX,transform=d.transform);dtm=d.read(1,window=w);need(d.window_transform(w)==tr,'DTM grid')
    need(np.array_equal(prov==1,np.isfinite(dtm)&~water),'observed coverage');need(np.array_equal(ground[prov==1],dtm[prov==1]),'observed samples');need(np.array_equal(np.isnan(ground),water),'water/land finite samples');need(np.array_equal(prov==4,water),'water provenance')
    scene=trimesh.load(o/'building_envelopes.glb',force='scene');rows={x['id']:x for x in r['buildings'] if x['status']=='CANDIDATE'};need(set(scene.geometry)==set(rows),'GLB IDs');errors=[]
    for ident,g in scene.geometry.items():
        q=rows[ident];expected=q['footprint_area_m2']*q['envelope_height_m'];errors.append(abs(g.volume-expected)/expected);need(g.is_watertight and g.is_winding_consistent and g.volume>0 and len(g.faces)==q['faces'],'GLB topology '+ident)
    need(max(errors)<1e-4,'GLB volume tolerance')
    poly=Polygon([(0,0),(10,0),(10,10),(0,10)],holes=[[(2,2),(4,2),(4,4),(2,4)]])
    for g in [poly,MultiPolygon([poly,box(12,0,14,2)])]:
        g=shapely.affinity.translate(g,116700,484300);mesh=m.volume(g,1,5);need(mesh.is_watertight and abs(mesh.volume-g.area*4)<1e-6,'synthetic extrusion')
    wt=json.loads((o/'water_triangles_rd.json').read_text());wf=json.loads((o/'water_footprints_rd.json').read_text());geos={f['properties']['id']:shape(f['geometry']).intersection(m.AREA) for f in wf['features']};need(len(wt)==len(geos)==r['water']['objects'] and set(geos)=={v['id'] for v in wt},'water IDs');deltas=[]
    for v in wt:
        need(v['height_m'] is None,'unverified water height');ts=[Polygon(t) for t in v['triangles_rd']];g=geos[v['id']];u=shapely.union_all(ts);err=abs(sum(t.area for t in ts)-g.area);need(err<=max(1e-6,g.area*1e-8) and g.symmetric_difference(u).area<=max(1e-6,g.area*1e-8),'water triangle coverage');deltas.append(err)
    return {'schema':1,'stage':'R07 pilot independent output readback','source_report_sha256':sha(o/'report.json'),'validator_sha256':sha(P.Path(__file__)),'checks':{'all_output_hashes':'PASS','ground_observed_exact':'PASS','ground_water_no_finite_samples':'PASS','glb_id_topology_and_volume':'PASS','synthetic_hole_multipolygon':'2/2 PASS','water_triangles_coverage_no_height':'PASS'},'glb_objects':len(scene.geometry),'glb_faces':sum(len(g.faces) for g in scene.geometry.values()),'max_glb_relative_volume_error':max(errors),'max_water_triangle_area_error_m2':max(deltas),'scope':'CPU verification; native, visual, true roof and water elevations NOT_RUN/INCONCLUSIVE. Not regional production.'}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('output',type=P.Path);p.add_argument('dtm',type=P.Path);p.add_argument('report',type=P.Path);a=p.parse_args();v=validate(a.output,a.dtm)
    with a.report.open('x') as f:json.dump(v,f,indent=2,allow_nan=False)
    print(json.dumps(v,indent=2))
