import json
import sys
import unittest
from pathlib import Path
from audit_surface_r09b import barycentric_height, region
from world_zones_r09a import CX, CZ, sha


class Surface(unittest.TestCase):
    def test_interpolate(self):
        a,b,c=(0,0,0),(2,2,0),(0,4,2)
        self.assertAlmostEqual(barycentric_height(a,b,c,.5,.5),1.5)
        self.assertIsNone(barycentric_height(a,b,c,2,2))

    def test_degenerate(self):
        self.assertIsNone(barycentric_height((0,0,0),(1,3,1),(2,4,2),1,1))

    def test_zones(self):
        self.assertEqual(region(CX+250,CZ),'A')
        self.assertEqual(region(CX+250.01,CZ),'B')
        self.assertIsNone(region(CX+750.01,CZ))


if __name__=='__main__':
    if len(sys.argv)>1:
        candidate, report=Path(sys.argv.pop(1)),Path(sys.argv.pop(1))
        r=json.loads(report.read_text())
        assert sha(candidate)==r['candidate_glb_sha256']
        assert r['target_edge_count_before']==[1,1] and r['target_edge_count_after']==2
        assert r['local_unpaired_before']-r['local_unpaired_after']==2
        print('PASS candidate hash and local seam repair evidence')
    unittest.main()
