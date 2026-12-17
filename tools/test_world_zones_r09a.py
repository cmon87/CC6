import json
import sys
import unittest
import zipfile
from pathlib import Path
from world_zones_r09a import CX, CZ, bounds_zone, zone, SIZES


class Zones(unittest.TestCase):
    def test_exact_boundaries(self):
        for i, size in enumerate(SIZES):
            self.assertEqual(zone(size/2), i)
            self.assertEqual(zone(size/2+0.001), i+1)

    def test_crossing(self):
        self.assertEqual(bounds_zone(CX+249, CZ, CX+251, CZ+1), (0,1))
        self.assertEqual(bounds_zone(CX-1000, CZ-1000, CX+1000, CZ+1000), (0,2))

    def test_bad_bounds(self):
        with self.assertRaises(ValueError):
            bounds_zone(1,0,0,1)


def check_archive(path):
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        report=json.loads(z.read('report.json'))
        for name, row in {**report['geometry'], **report['objects']}.items():
            data=z.read(name+'.u8')
            assert len(data)==row['total'] and all(i<6 for i in data)
            assert {k:data.count(i) for i,k in enumerate('ABCDEF')}==row['counts']
        assert sum(r['total'] for r in report['geometry'].values())==1245465
        assert report['objects']['base_buildings']['total']==1554
        assert sum(r['source_intersection_ring_m2'] for r in report['coverage'].values())==49000000
        print('PASS archive CRC, counts, zone bytes, source-area partition, triangle and building totals')


if __name__=='__main__':
    if len(sys.argv)>1:
        check_archive(Path(sys.argv.pop(1)))
    unittest.main()
