"""Integrated R05 server regression fixture; no real GPU, GDAL CLI, network or Drive."""
import base64, gzip, hashlib, http.client, importlib.util, io, json, pathlib, shutil, tempfile, threading, unittest
from unittest.mock import patch
from PIL import Image

HERE=pathlib.Path(__file__).resolve().parent
SERVER=HERE/'serve.py'
if not SERVER.exists():SERVER=HERE.parent/'babylon_geo_r05'/'serve.py'
spec=importlib.util.spec_from_file_location('r05_server',SERVER)
s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)

class Integration(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=pathlib.Path(self.tmp.name)
        self.base=self.root/'derived/geodata/R05_PREVIEW';self.base.parent.mkdir(parents=True)
        self.remote={};self.patches=patch.multiple(s,REG_ROOT=self.root,MESH_ROOT=self.base,EVIDENCE=self.root/'evidence',MESH_INFO=None,REG_JOB=dict(s.REG_JOB,state='idle',done=0),rc=self.fake_rc)
        self.patches.start();self.addCleanup(self.tmp.cleanup);self.addCleanup(self.patches.stop)
        self.home=patch.object(pathlib.Path,'home',return_value=self.root);self.home.start();self.addCleanup(self.home.stop)
        self.disk=patch.object(s.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(100_000_000_000,40_000_000_000,60_000_000_000));self.disk.start();self.addCleanup(self.disk.stop)
        self.server=s.http.server.ThreadingHTTPServer(('127.0.0.1',0),s.Handler);self.port=self.server.server_port
        self.thread=threading.Thread(target=self.server.serve_forever,daemon=True);self.thread.start();self.addCleanup(self.server.server_close);self.addCleanup(self.server.shutdown)
    def fake_rc(self,*args):
        if args[0]=='copyto':
            b=pathlib.Path(args[1]).read_bytes();name=args[2]
            if name in self.remote:assert self.remote[name]==b
            self.remote[name]=b;return b''
        if args[0]=='lsjson':
            b=self.remote[args[1]];return json.dumps({'Size':len(b),'Hashes':{'MD5':hashlib.md5(b).hexdigest()}}).encode()
        raise AssertionError(args)
    def request(self,method,path,body=None,origin=True):
        c=http.client.HTTPConnection('127.0.0.1',self.port,timeout=10);h={}
        if body is not None:h.update({'Content-Type':'application/json','Origin':f'http://127.0.0.1:{self.port}' if origin else 'http://example.org'})
        c.request(method,path,body=body,headers=h);r=c.getresponse();b=r.read();status=r.status;c.close();return status,b
    def test_http_and_worker(self):
        s.mesh_init();code,b=self.request('GET','/region/status');self.assertEqual(code,200);self.assertIsNone(json.loads(b)['mesh']);self.assertEqual(self.request('GET','/region.glb')[0],404)
        self.assertEqual(self.request('POST','/region/start','{}',origin=False)[0],400)
        self.assertEqual(self.request('POST','/region/start','{"x":1}')[0],400)
        # Synchronous fixture for actual worker, using deterministic 49 tiles. No original data overwritten.
        f=io.BytesIO();Image.new('RGB',(500,500),(70,90,110)).save(f,format='JPEG',quality=90);jpg=f.getvalue()
        with patch.object(s,'mesh_read',side_effect=lambda base,tile,kind:tile),patch.object(s,'mesh_native_read',return_value=([0.25]*2500,jpg)):
            s.mesh_worker()
        info=json.loads(self.request('GET','/region/status')[1]);self.assertEqual(info['state'],'success');self.assertEqual(info['mesh']['triangles'],245000);self.assertEqual(info['backup'],'PASS')
        code,b=self.request('GET','/region.glb');self.assertEqual(code,200);self.assertEqual(hashlib.sha256(b).hexdigest(),info['mesh']['sha256']);self.assertEqual(len(b),info['mesh']['bytes']);self.assertEqual(b[:4],b'glTF')
        self.assertEqual(len(list(s.EVIDENCE.glob('CC6_REGION_MESH_R05_*.json.gz'))),1);self.assertEqual(len(self.remote),3)
        # Reload checks local digest and exposes same preview, and a repeated backup reuses bytes.
        s.MESH_INFO=None;s.mesh_init();self.assertEqual(s.mesh_status()['mesh']['sha256'],info['mesh']['sha256']);s.mesh_worker();self.assertEqual(s.mesh_status()['state'],'success');self.assertEqual(s.mesh_receipt()['triangles'],245000)
    def test_source_guard(self):
        tile='116000_484000';p=self.root/tile/'DTM'/'DTM.tif';p.parent.mkdir(parents=True);p.write_bytes(b'wrong');(p.parent/'receipt.json').write_text(json.dumps({'sha256':s.MESH_EXPECTED[tile]['DTM'],'tile':tile,'kind':'DTM','status':'PASS'}))
        with self.assertRaises(ValueError):s.mesh_read(self.root,tile,'DTM')
    def test_native_adapter_parser(self):
        import struct
        f=io.BytesIO();Image.new('RGB',(500,500)).save(f,format='JPEG');jpg=f.getvalue()
        def cli(args,timeout):
            self.assertIn('-ovr',args)
            if 'ENVI' in args:
                p=pathlib.Path(args[-1]);p.write_bytes(struct.pack('<2500f',*([1.25]*2499+[-9999.])))
                p.with_suffix('.hdr').write_text('ENVI\nsamples = 50\nlines = 50\nbands = 1\nheader offset = 0\ndata type = 4\nbyte order = 0\ndata ignore value = -9999\n')
            else:pathlib.Path(args[-1]).write_bytes(jpg)
        with patch.object(s,'reg_command',side_effect=cli):h,j=s.mesh_native_read(self.root/'d.tif',self.root/'r.tif',self.root)
        self.assertEqual(h[0],1.25);self.assertTrue(s.math.isnan(h[-1]));self.assertEqual(j,jpg)
    def test_failed_or_concurrent_job(self):
        self.base.mkdir();(self.base/'partial.txt').write_text('preserve');s.mesh_worker();self.assertEqual(s.mesh_status()['state'],'error');self.assertEqual((self.base/'partial.txt').read_text(),'preserve')
        s.reg_set(state='busy');self.assertEqual(self.request('POST','/region/start','{}')[0],400)

if __name__=='__main__':unittest.main(verbosity=2)
