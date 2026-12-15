"""R04 local source-preparation fixture tests. No native CLI/network claim."""
import array,datetime,gzip,hashlib,json,math,os,pathlib,re,shutil,subprocess,sys,tempfile,unittest,urllib.request,urllib.parse,uuid
from unittest.mock import patch
from types import SimpleNamespace

def need(ok,msg):
    if not ok:raise ValueError(msg)
# In Git the production code is in serve.py; for offline test, use exact embedded fragment.
P=pathlib.Path(__file__).with_name('serve.py')
if P.exists():
    import importlib.util
    spec=importlib.util.spec_from_file_location('r04',P);mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);ns=mod.__dict__
else:
    ns=dict(globals());exec(compile(pathlib.Path(__file__).with_name('region.py').read_text(),'region.py','exec'),ns)

def raw_fixture(base,z,m,n,order=0):
    raw=base/'mask.bin';header=base/'mask.hdr';a=array.array('f',z+m)
    if (order==0)!=(sys.byteorder=='little'):a.byteswap()
    raw.write_bytes(a.tobytes());header.write_text(f'ENVI\nsamples = {n}\nlines = {n}\nbands = 2\nheader offset = 0\ndata type = 4\ninterleave = bsq\nbyte order = {order}\n');return raw,header

class TestRegion(unittest.TestCase):
    def test_grid(self):
        grid=ns['reg_grid']();self.assertEqual(len(set(grid)),49);self.assertEqual(grid[0],(116000,484000));self.assertEqual(set(ns['REG_SOURCE_INDEX']),{ns['reg_key'](*q) for q in grid});self.assertTrue(all(v['bytes']>0 and len(v['sha256'])==64 for v in ns['REG_SOURCE_INDEX'].values()))
    def test_mask(self):
        with tempfile.TemporaryDirectory() as d:
            base=pathlib.Path(d);nan=float('nan')
            for endian in (0,1):
                p,h=raw_fixture(base,[-1.,nan,2.,3.],[1.,nan,1.,1.],2,endian);r=ns['reg_validate_mask'](p,h,2);self.assertEqual((r['valid'],r['missing'],r['min_m'],r['max_m']),(3,1,-1.,3.))
            p,h=raw_fixture(base,[-1.,nan,2.,3.],[1.,0.,1.,1.],2)
            with self.assertRaises(ValueError):ns['reg_validate_mask'](p,h,2)
            p,h=raw_fixture(base,[-1.,nan,2.,3.],[1.,nan,0.,1.],2)
            with self.assertRaises(ValueError):ns['reg_validate_mask'](p,h,2)
    def test_grid_meta(self):
        data={'driverShortName':'GTiff','size':[1000,1000],'geoTransform':[116000,1,0,485000,0,-1],'coordinateSystem':{'wkt':'PROJCRS["RD",ID["EPSG",28992]]'},'bands':[{'type':'Byte','checksum':1}]*3}
        with patch.dict(ns,reg_command=lambda *a,**k:json.dumps(data)):
            self.assertEqual(ns['reg_meta'](pathlib.Path('x'),116000,484000,1,1000,'RGB',True)['epsg'],28992)
            data['geoTransform'][0]+=1
            with self.assertRaises(ValueError):ns['reg_meta'](pathlib.Path('x'),116000,484000,1,1000,'RGB',True)
    def test_reuse_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            base=pathlib.Path(d);calls=[];key='116000_484000';source=ns['REG_SOURCE_INDEX'][key]['sha256']
            def fixture(x,y,p):calls.append(1);p.write_bytes(b'fixture');return {'source_sha256':source,'meta':{}}
            with patch.dict(ns,reg_rgb=fixture),patch.object(shutil,'disk_usage',return_value=SimpleNamespace(free=40_000_000_000)):
                r=ns['reg_one'](base,116000,484000,'RGB');self.assertEqual(ns['reg_one'](base,116000,484000,'RGB'),r);self.assertEqual(len(calls),1)
                p=base/key/'RGB/RGB.tif';p.write_bytes(b'conflict')
                with self.assertRaises(ValueError):ns['reg_one'](base,116000,484000,'RGB')
                self.assertEqual(p.read_bytes(),b'conflict')
    def test_pending_failure(self):
        with tempfile.TemporaryDirectory() as d:
            base=pathlib.Path(d)
            def fixture(x,y,p):p.write_bytes(b'partial');raise ValueError('failure')
            with patch.dict(ns,reg_dtm=fixture),patch.object(shutil,'disk_usage',return_value=SimpleNamespace(free=40_000_000_000)):
                with self.assertRaises(ValueError):ns['reg_one'](base,116000,484000,'DTM')
                self.assertFalse((base/'116000_484000/DTM').exists());self.assertEqual(len(list(base.glob('.pending-*/DTM.tif'))),1)
    def test_backup_manifest(self):
        with tempfile.TemporaryDirectory() as d:
            base=pathlib.Path(d);p=base/'116000_484000/RGB';p.mkdir(parents=True);(p/'RGB.tif').write_bytes(b'x');(p/'receipt.json').write_text('{}');calls=[]
            def cmd(args,timeout=0):
                if args[1]=='copy':
                    names=pathlib.Path(args[args.index('--files-from')+1]).read_text().splitlines();self.assertEqual(set(names),{'116000_484000/RGB/RGB.tif','116000_484000/RGB/receipt.json'});calls.append(names);return ''
                return json.dumps([{'Path':n,'Size':(base/n).stat().st_size,'Hashes':{'MD5':ns['reg_hash'](base/n,'md5')}} for n in calls[0]])
            with patch.dict(ns,reg_command=cmd):self.assertEqual(ns['reg_backup'](base,[{'tile':'116000_484000','kind':'RGB'}]),'PASS')
if __name__=='__main__':unittest.main(verbosity=2)
