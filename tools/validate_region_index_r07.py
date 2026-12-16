#!/usr/bin/env python3
"""Independent readback of regional ownership and job index; no geometry solver."""
import argparse, collections, gzip, hashlib, itertools, json, pathlib, unittest
import region_index_r07 as r
from shapely.geometry import box

class Contract(unittest.TestCase):
    def test_owner_grid(self):
        self.assertEqual(r.owner(box(113090,481010,113110,481030)),(113100,481000))
        self.assertEqual(r.owner(box(112980,481010,113010,481030)),(112900,481000))
    def test_positive_area(self):
        self.assertEqual(r.coverage_tiles((113000,481000,114000,482000)),['113000_481000'])
        self.assertEqual(len(r.coverage_tiles((113950,481950,114050,482050))),4)
    def test_outer_context(self):
        self.assertFalse(r.inside(r.expand((113000,481000,113200,481200),150)))
        self.assertTrue(r.inside(r.expand((113200,481200,113400,481400),150)))
    def test_large_footprint(self):
        self.assertFalse(r.inside((113100,481100,113800,481150),r.expand((113200,481000,113400,481200),150)))
    def test_job_contract(self):
        self.assertEqual(len(r.jobs()),1225)

def check(p,report):
    raw=p.read_bytes();s=json.loads(report.read_text());assert hashlib.sha256(raw).hexdigest()==s['index_sha256'];d=json.loads(gzip.decompress(raw));assert d['bbox_rd']==list(r.BBOX)
    jobs=d['jobs'];buildings=d['buildings'];water=d['water_reference_only'];assert len(jobs)==1225 and len(buildings)==63022 and len(water)==2289
    owners=collections.Counter();children=[];expected_pairs=set();deferred=collections.Counter();sources=0
    for k,j in jobs.items():
        x,y,X,Y=j['bbox_rd'];assert X-x==Y-y==200 and k==f'{x}_{y}' and (x-113000)%200==(y-481000)%200==0
        children+=j['children_100m'];assert len(j['children_100m'])==4
        for i in j['building_ids']:
            owners[i]+=1;assert buildings[i]['group_200m_rd']==[x,y]
        for h,c in j['contexts'].items():
            h=int(h);assert c['bbox_rd']==[x-h,y-h,X+h,Y+h]
            a,b,A,B=c['bbox_rd'];expected=[]
            for i,jj in itertools.product(range(113000,120000,1000),range(481000,488000,1000)):
                if i<A and i+1000>a and jj<B and jj+1000>b:expected.append(f'{i}_{jj}')
            assert c['source_tiles']==sorted(expected);sources+=len(expected)
        for dx,dy in ((200,0),(0,200)):
            n=f'{x+dx}_{y+dy}'
            if n in jobs:expected_pairs.add((k,n,'x' if dx else 'y'))
    assert len(children)==len(set(children))==4900
    assert set(owners).isdisjoint(d['owner_outside']) and set(owners)|set(d['owner_outside'])==set(buildings) and set(owners.values())=={1}
    for i,b in buildings.items():
        deferred[b['disposition']]+=1;assert b['id']==i and b['source_tiles'] and len(b['source_tiles'])==len(set(b['source_tiles']))
        x,y=b['owner_100m_rd'];assert x%100==y%100==0 and b['group_200m_rd']==[x//200*200,y//200*200]
        assert (i in d['owner_outside'])==(b['disposition']=='DEFERRED_OWNER_OUTSIDE')
    assert len(d['priority_radion_distance_only'])==len(set(d['priority_radion_distance_only']))==1225 and set(d['priority_radion_distance_only'])==set(jobs)
    assert {(e['a'],e['b'],e['axis']) for e in d['shared_group_edges']}==expected_pairs and len(expected_pairs)==len(d['shared_group_edges'])==2380
    assert all(e['state']=='NOT_RUN' for e in d['shared_group_edges'])
    return {'status':'PASS','scope':'independent index readback, not solver/mesh acceptance','index_sha256':s['index_sha256'],'groups':len(jobs),'unique_children':len(set(children)),'group_edges':len(expected_pairs),'source_dependency_references':sources,'assigned_once':len(owners),'dispositions':dict(deferred),'water_reference_count':len(water)}
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('index',type=pathlib.Path);p.add_argument('report',type=pathlib.Path);p.add_argument('output',type=pathlib.Path);a=p.parse_args();result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Contract));assert result.wasSuccessful();d=check(a.index,a.report);d['fixtures']={'run':result.testsRun,'failures':len(result.failures),'errors':len(result.errors)};a.output.write_text(json.dumps(d,indent=2)+'\n');print(json.dumps(d,indent=2),flush=True)
