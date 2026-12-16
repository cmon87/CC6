"""CPU and real HTTP fixture checks for R06; no real PDOK, AHN or Drive requests."""
import gzip, hashlib, http.client, importlib.util, json, pathlib, shutil, tempfile, threading, unittest
from unittest.mock import patch
HERE=pathlib.Path(__file__).resolve().parent
SERVER=HERE/'serve.py'
if not SERVER.exists():SERVER=HERE.parent/'babylon_geo_r06c'/'serve.py'
spec=importlib.util.spec_from_file_location('r06_server',SERVER);s=importlib.util.module_from_spec(spec);spec.loader.exec_module(s)
BOX=[116000,484000,117000,485000]

def f(id,active=True):
 return {'type':'Feature','geometry':{'type':'Polygon','coordinates':[[[116010,484010],[116020,484010],[116020,484020],[116010,484010]]]},'properties':{'lokaal_id':id,'eind_registratie':None if active else '2025-01-01','termination_date':None,'status':'bestaand','plus_status':None}}
def page(fs,m=None,links=()):return {'type':'FeatureCollection','features':fs,'numberReturned':len(fs),'numberMatched':m,'links':list(links)}
class Sources(unittest.TestCase):
 def test_pagination_and_history(self):
  p1=page([f('a',False),f('a')],3,[{'rel':'next','href':'?offset=2'}]);p2=page([f('b')],3)
  r=s.detail_collect('pand',BOX,lambda url,path:(p2 if 'offset=2' in url else p1,100,s.DETAIL_RD))
  self.assertEqual((r['count'],r['current'],r['coverage']),(3,2,'PASS'));self.assertEqual(r['active_ids'],['a','b'])
  r=s.detail_collect('waterdeel',BOX,lambda *a:(page([]),100,None));self.assertEqual(r['coverage'],'INCONCLUSIVE')
 def test_bad_pages(self):
  for d in [page([f('a')],2),page([f('a'),f('a')]),page([f('a')],1,[{'rel':'next','href':'https://example.org/items'}]),page([],0,[{'rel':'next','href':'?offset=1'}])]:
   with self.assertRaises(ValueError):s.detail_collect('pand',BOX,lambda *a:(d,100,None))
 def test_resume_and_conflict(self):
  with tempfile.TemporaryDirectory() as t,patch.object(s.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(100_000_000_000,40_000_000_000,60_000_000_000)):
   base=pathlib.Path(t);doc=s.detail_collect('pand',BOX,lambda *a:(page([f('x')],1),100,None))
   with patch.object(s,'detail_collect',return_value=doc) as get:
    r=s.detail_one(base,*BOX[:2],'pand');self.assertEqual(s.detail_one(base,*BOX[:2],'pand'),r);self.assertEqual(get.call_count,1)
    (base/'116000_484000/pand/pand.json.gz').write_bytes(b'changed')
    with self.assertRaises(ValueError):s.detail_one(base,*BOX[:2],'pand')
 def test_real_native_adapter_mask(self):
  # Native CLI outputs two-band BSQ; valid 1, missing NaN. No interpolation.
  import struct
  with tempfile.TemporaryDirectory() as t:
   p=pathlib.Path(t)/'m.bin';p.write_bytes(struct.pack('<8f',1.,2.,float('nan'),3.,1.,1.,float('nan'),1.));h=p.with_suffix('.hdr');h.write_text('ENVI\nsamples = 2\nlines = 2\nbands = 2\nheader offset = 0\ndata type = 4\nbyte order = 0\ninterleave = bsq\n')
   self.assertEqual(s.reg_validate_mask(p,h,2)['valid'],3);p.write_bytes(struct.pack('<8f',1.,2.,float('nan'),3.,1.,1.,0.,1.))
   with self.assertRaises(ValueError):s.reg_validate_mask(p,h,2)
 def test_worker_stops_one_source_and_completes_others(self):
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t);calls=[];proofs=[]
   def one(base,x,y,k):
    calls.append((x,y,k))
    if k=='waterdeel':raise ValueError('network fixture')
    return {'tile':s.reg_key(x,y),'kind':k,'coverage':'PASS'}
   def proof(files):proofs.append(json.load(gzip.open(files[0],'rt')));return 'PASS'
   with patch.multiple(s,REG_ROOT=root,EVIDENCE=root/'evidence',MESH_INFO={'sha256':'a'*64},REG_JOB=dict(s.REG_JOB),reg_grid=lambda:[(116000,484000),(117000,484000)],detail_one=one,detail_backup=lambda *a:'PASS',backup_files=proof,reg_command=lambda *a:'GDAL 3.13.4',DETAIL_TOTAL=6),patch.object(pathlib.Path,'home',return_value=root),patch.object(s.shutil,'which',return_value='yes'),patch.object(s.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(100_000_000_000,40_000_000_000,60_000_000_000)):
    s.detail_worker();self.assertEqual(s.REG_JOB['state'],'error');self.assertEqual(len([c for c in calls if c[2]=='waterdeel']),1);self.assertEqual(proofs[0]['completed'],4);self.assertEqual(proofs[0]['backup'],'PASS');self.assertEqual(proofs[0]['status'],'INCONCLUSIVE')
 def test_worker_complete_coverage_separate(self):
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t);proofs=[]
   def proof(files):proofs.append(json.load(gzip.open(files[0],'rt')));return 'PASS'
   with patch.multiple(s,REG_ROOT=root,EVIDENCE=root/'evidence',MESH_INFO={'sha256':'a'*64},REG_JOB=dict(s.REG_JOB),detail_one=lambda base,x,y,k:{'tile':s.reg_key(x,y),'kind':k,'coverage':'PASS' if k=='DSM' else 'INCONCLUSIVE'},detail_backup=lambda *a:'PASS',backup_files=proof,reg_command=lambda *a:'GDAL 3.13.4'),patch.object(pathlib.Path,'home',return_value=root),patch.object(s.shutil,'which',return_value='yes'),patch.object(s.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(100_000_000_000,40_000_000_000,60_000_000_000)):
    s.detail_worker();self.assertEqual(s.REG_JOB['state'],'success');self.assertEqual(proofs[0]['completed'],147);self.assertEqual(proofs[0]['status'],'PASS');self.assertEqual(proofs[0]['source_coverage'],'INCONCLUSIVE')
 def test_backup_verification(self):
  with tempfile.TemporaryDirectory() as t:
   base=pathlib.Path(t);folder=base/'116000_484000/pand';folder.mkdir(parents=True);(folder/'pand.json.gz').write_bytes(b'fixture');(folder/'receipt.json').write_text('{}');actual=[]
   for f in folder.iterdir():actual.append({'Path':str(f.relative_to(base)),'Size':f.stat().st_size,'Hashes':{'MD5':hashlib.md5(f.read_bytes()).hexdigest()}})
   def cli(args,*a):
    if args[1]=='copy':
     names=pathlib.Path(args[args.index('--files-from')+1]).read_text().splitlines();self.assertEqual(set(names),{r['Path'] for r in actual});self.assertIn('--immutable',args);return ''
    return json.dumps(actual)
   with patch.object(s,'reg_command',side_effect=cli):
    self.assertEqual(s.detail_backup(base,[{'tile':'116000_484000','kind':'pand'}]),'PASS');actual[0]['Size']+=1
    with self.assertRaises(ValueError):s.detail_backup(base,[{'tile':'116000_484000','kind':'pand'}])
 def test_http_guard_and_status(self):
  with patch.multiple(s,MESH_INFO=None,REG_JOB=dict(s.REG_JOB,state='idle',total=147,done=0)):
   server=s.http.server.ThreadingHTTPServer(('127.0.0.1',0),s.Handler);port=server.server_port;thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
   def request(method,path,body=None,origin='http://example.org'):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=10);h={} if body is None else {'Content-Type':'application/json','Origin':origin};c.request(method,path,body=body,headers=h);r=c.getresponse();b=r.read();st=r.status;c.close();return st,b
   try:
    st,b=request('GET','/detail/status');self.assertEqual(st,200);self.assertEqual(json.loads(b)['total'],147);self.assertEqual(request('GET','/region.glb')[0],404)
    self.assertEqual(request('POST','/detail/start','{}')[0],400);self.assertEqual(request('POST','/detail/start','{}',f'http://127.0.0.1:{port}')[0],400)
    s.MESH_INFO={'sha256':'a'*64,'triangles':228300,'missing_cells':8350,'total_cells':122500,'bytes':9009580,'bbox_rd':list(s.REG_BBOX)};s.reg_set(state='busy');self.assertEqual(request('POST','/detail/start','{}',f'http://127.0.0.1:{port}')[0],400)
   finally:server.shutdown();server.server_close();thread.join()
 def test_startup_contract_real_mesh(self):
  # The real R05 GLB/report are supplied through a test environment variable.
  import os
  base=pathlib.Path(os.environ['CC6_R05_TEST_ROOT'])
  for missing in (False,True):
   with tempfile.TemporaryDirectory() as tmp:
    with patch.multiple(s,MESH_ROOT=pathlib.Path(tmp) if missing else base,MESH_INFO=None,REG_JOB=dict(s.REG_JOB),asset_preflight=lambda:None,PORT=0):
     server,port=s.prepare_server();port=server.server_port
     thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
     try:
      c=http.client.HTTPConnection('127.0.0.1',port,timeout=10);c.request('GET','/detail/status');r=c.getresponse();data=json.loads(r.read());self.assertEqual(r.status,200);c.close()
      self.assertEqual((data['schema'],data['revision'],data['phase'],data['total'],data['done']),(1,'R06C','detail-sources',147,0))
      self.assertEqual(data['state'],'error' if missing else 'idle')
      if missing:self.assertIsNone(data['mesh'])
      else:self.assertEqual(data['mesh']['sha256'],'adc1f9c866a7f7e64ad72e8421f4ef42b4f866143dbf551184e71f47d30fe9e8')
      c=http.client.HTTPConnection('127.0.0.1',port,timeout=10);c.request('GET','/region/status');r=c.getresponse();r.read();self.assertEqual(r.status,404);c.close()
     finally:server.shutdown();server.server_close();thread.join()
 def test_manager_child_entrypoint_real_mesh(self):
  import os
  base=pathlib.Path(os.environ['CC6_R05_TEST_ROOT'])
  for missing in (False,True):
   with tempfile.TemporaryDirectory() as tmp:
    with patch.multiple(s,MESH_ROOT=pathlib.Path(tmp) if missing else base,MESH_INFO=None,REG_JOB=dict(s.REG_JOB),asset_preflight=lambda:None,detail_worker=lambda:None):
     # Exact installed manager sequence after module import, not prepare_server().
     s.preflight();server=s.http.server.ThreadingHTTPServer(('127.0.0.1',0),s.Handler);port=server.server_port
     thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
     def call(method,path,body=None):
      c=http.client.HTTPConnection('127.0.0.1',port,timeout=10);h={} if body is None else {'Content-Type':'application/json','Origin':f'http://127.0.0.1:{port}'};c.request(method,path,body=body,headers=h);r=c.getresponse();data=json.loads(r.read());status=r.status;c.close();return status,data
     try:
      status,data=call('GET','/detail/status');self.assertEqual(status,200);self.assertEqual((data['revision'],data['total'],data['done']),('R06C',147,0))
      self.assertEqual(data['state'],'error' if missing else 'idle')
      if missing:self.assertIsNone(data['mesh'])
      else:self.assertEqual(data['mesh']['sha256'],'adc1f9c866a7f7e64ad72e8421f4ef42b4f866143dbf551184e71f47d30fe9e8')
      status,data=call('POST','/detail/start','{}');self.assertEqual(status,400 if missing else 202)
      if not missing:self.assertTrue(data['accepted']);self.assertEqual(call('GET','/detail/status')[1]['state'],'busy');self.assertEqual(call('POST','/detail/start','{}')[0],400)
     finally:server.shutdown();server.server_close();thread.join()
 def test_water_adaptive_pages_no_duplicates(self):
  from urllib.parse import urlparse,parse_qs
  seen=[]
  def get(url,path):
   q=parse_qs(urlparse(url).query);n=int(q['limit'][0]);offset=int(q.get('offset',['0'])[0]);seen.append((n,offset))
   if n==25:
    if offset==0:return page([f('a')],2,[{'rel':'next','href':'?limit=25&offset=1'}]),100,None
    raise s.DetailPageLimit('oversize fixture after first page')
   self.assertEqual(n,5)
   return (page([f('a')],2,[{'rel':'next','href':'?limit=5&offset=1'}]) if offset==0 else page([f('b')],2)),100,None
  r=s.detail_collect('waterdeel',BOX,get)
  self.assertEqual(seen,[(25,0),(25,1),(5,0),(5,1)]);self.assertEqual(r['active_ids'],['a','b']);self.assertEqual(r['coverage'],'PASS');self.assertEqual(r['page_limit'],5);self.assertEqual(len(r['rejected_attempts']),1)
 def test_single_water_feature_has_bounded_larger_page(self):
  from urllib.parse import urlparse,parse_qs
  limits=[]
  def get(url,path):
   n=int(parse_qs(urlparse(url).query)['limit'][0]);limits.append(n);return page([f('a')],1),9*1024*1024,None
  r=s.detail_collect('waterdeel',BOX,get);self.assertEqual(limits,[25,5,1]);self.assertEqual(r['page_limit'],1);self.assertEqual(r['page_byte_limit'],32*1024*1024)
  with self.assertRaises(s.DetailTileLimit):s.detail_collect('waterdeel',BOX,lambda *a:(page([f('a')],1),33*1024*1024,None))
 def test_tile_limit_does_not_block_other_water_tiles(self):
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t);calls=[];proofs=[]
   def one(base,x,y,k):
    calls.append((x,y,k))
    if k=='waterdeel' and x==116000:raise s.DetailTileLimit('large tile fixture')
    return {'tile':s.reg_key(x,y),'kind':k,'coverage':'PASS'}
   def proof(files):proofs.append(json.load(gzip.open(files[0],'rt')));return 'PASS'
   with patch.multiple(s,REG_ROOT=root,EVIDENCE=root/'evidence',MESH_INFO={'sha256':'a'*64},REG_JOB=dict(s.REG_JOB),reg_grid=lambda:[(116000,484000),(117000,484000)],detail_one=one,detail_backup=lambda *a:'PASS',backup_files=proof,reg_command=lambda *a:'GDAL 3.13.4',DETAIL_TOTAL=6),patch.object(pathlib.Path,'home',return_value=root),patch.object(s.shutil,'which',return_value='yes'),patch.object(s.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(100_000_000_000,40_000_000_000,60_000_000_000)):
    s.detail_worker();self.assertEqual(len(calls),6);self.assertEqual(proofs[0]['completed'],5);self.assertEqual(proofs[0]['errors'][0]['scope'],'tile');self.assertEqual(proofs[0]['backup'],'PASS')
 def test_resume_native_100_receipts_before_47_missing(self):
  import os
  report=json.load(gzip.open(os.environ['CC6_R06B_TEST_REPORT'],'rt'));self.assertEqual(report['completed'],100)
  with tempfile.TemporaryDirectory() as t:
   root=pathlib.Path(t);base=root/s.DETAIL_REL;cached={(r['tile'],r['kind']) for r in report['layers']};calls=[];proofs=[]
   for tile,k in cached:
    p=base/tile/k/'receipt.json';p.parent.mkdir(parents=True,exist_ok=True);p.write_text('{}')
   def one(base,x,y,k):
    tile=s.reg_key(x,y);calls.append((tile,k));return {'tile':tile,'kind':k,'coverage':'PASS'}
   def proof(files):proofs.append(json.load(gzip.open(files[0],'rt')));return 'PASS'
   with patch.multiple(s,REG_ROOT=root,EVIDENCE=root/'evidence',MESH_INFO={'sha256':'a'*64},REG_JOB=dict(s.REG_JOB),detail_one=one,detail_backup=lambda *a:'PASS',backup_files=proof,reg_command=lambda *a:'GDAL 3.13.4'),patch.object(pathlib.Path,'home',return_value=root),patch.object(s.shutil,'which',return_value='yes'),patch.object(s.shutil,'disk_usage',return_value=shutil._ntuple_diskusage(100_000_000_000,40_000_000_000,60_000_000_000)):
    s.detail_worker();self.assertEqual(set(calls[:100]),cached);self.assertEqual(len(set(calls)),147);self.assertEqual(len(calls[100:]),47);self.assertTrue(all(k=='waterdeel' for _,k in calls[100:]));self.assertEqual(proofs[0]['completed'],147)
if __name__=='__main__':unittest.main(verbosity=2)
