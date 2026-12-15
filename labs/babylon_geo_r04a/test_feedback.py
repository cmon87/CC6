"""Offline R03B regression: HTTP, validation, receipt retry and occupied port.
No browser/GPU or live Drive claim. Run: python test_feedback.py
"""
import base64,gzip,hashlib,http.server,importlib.util,json,pathlib,tempfile,threading,unittest,urllib.request,urllib.error
from unittest.mock import patch
S=importlib.util.spec_from_file_location('r03b',pathlib.Path(__file__).with_name('serve.py')); m=importlib.util.module_from_spec(S);S.loader.exec_module(m)
PNG=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jR1sAAAAASUVORK5CYII=')
F={'category':'terrein','score':4,'comment':'Test','camera':{'alpha':0.1,'beta':0.5,'radius':650,'target':[0,0,0],'position':[1,2,3]},'layers':{'buildings':True,'water':False}}
class Tests(unittest.TestCase):
 def test_feedback_validation(self):
  m.validate_feedback(F)
  for bad in [{**F,'score':True},{**F,'category':'bad'},{**F,'score':None,'comment':' '},{**F,'camera':{**F['camera'],'radius':float('nan')}},{**F,'layers':{'water':1,'buildings':True}}]:
   with self.assertRaises(ValueError):m.validate_feedback(bad)
 def test_publish_no_overwrite(self):
  with tempfile.TemporaryDirectory() as d:
   p=pathlib.Path(d);a=p/'a';b=p/'b';a.write_bytes(b'a');m.publish_new(a,b);self.assertEqual(b.read_bytes(),b'a');a.write_bytes(b'b')
   with self.assertRaises(FileExistsError):m.publish_new(a,b)
   self.assertEqual(b.read_bytes(),b'a')
 def test_http_and_retry(self):
  with tempfile.TemporaryDirectory() as d:
   d=pathlib.Path(d);local=d/'evidence';local.mkdir();terrain=d/'terrain';terrain.write_bytes(b'terrain');remote={};failure=[True]
   def rc(*args):
    if args[0]=='copyto':
     if failure[0]:raise OSError('fixture offline')
     data=pathlib.Path(args[1]).read_bytes();key=args[2]
     if key in remote and remote[key]!=data:raise ValueError('conflict')
     remote[key]=data;return b''
    data=remote[args[1]];return json.dumps({'Size':len(data),'Hashes':{'md5':hashlib.md5(data).hexdigest()}}).encode()
   with patch.multiple(m,EVIDENCE=local,TERRAIN=terrain,LOCK={'version':'9.40.0'},rc=rc),patch.object(m.shutil,'disk_usage',return_value=type('Disk',(),{'free':40_000_000_000})()):
    srv=http.server.ThreadingHTTPServer(('127.0.0.1',0),m.Handler);th=threading.Thread(target=srv.serve_forever,daemon=True);th.start();base='http://127.0.0.1:'+str(srv.server_port)
    def post(path,data,origin=base):
     req=urllib.request.Request(base+path,data=json.dumps(data).encode(),headers={'Origin':origin,'Content-Type':'application/json'})
     with urllib.request.urlopen(req) as r:return json.load(r)
    try:
     with urllib.request.urlopen(base+'/health') as r:self.assertEqual(json.load(r)['code_sha256'],m.code_hashes())
     report={'schema':1,'stage':'CC6 Babylon native R03','backend':'webgl2','status':'PASS','feedback':F};data={'report':report,'screenshot':'data:image/png;base64,'+base64.b64encode(PNG).decode()}
     with self.assertRaises(urllib.error.HTTPError):post('/evidence',data,'http://example.invalid')
     with self.assertRaises(urllib.error.HTTPError):post('/evidence',{'report':report,'screenshot':None})
     result=post('/evidence',data);self.assertTrue(result['backup'].startswith('INCONCLUSIVE'));receipt=local/result['file'];self.assertTrue(receipt.exists());self.assertEqual(len(list(local.iterdir())),2)
     with gzip.open(receipt,'rt') as f:r=json.load(f)
     self.assertEqual(r['feedback'],F);self.assertEqual(r['code_sha256'],m.code_hashes());self.assertEqual(r['screenshot_sha256'],hashlib.sha256(PNG).hexdigest())
     failure[0]=False;self.assertEqual(post('/retry',{'file':receipt.name})['backup'],'PASS');self.assertEqual(len(remote),2);self.assertEqual(len(list(local.iterdir())),2)
     self.assertEqual(post('/retry',{'file':receipt.name})['backup'],'PASS')
     with self.assertRaises(urllib.error.HTTPError):post('/retry',{'file':'../outside.json.gz'})
     receipt.with_name(receipt.name[:-8]+'.png').write_bytes(b'changed')
     with self.assertRaises(urllib.error.HTTPError):post('/retry',{'file':receipt.name})
    finally:srv.shutdown();srv.server_close();th.join()
 def test_port_reuse_and_conflict(self):
  with http.server.ThreadingHTTPServer(('127.0.0.1',0),http.server.SimpleHTTPRequestHandler) as foreign:
   t=threading.Thread(target=foreign.serve_forever,daemon=True);t.start()
   try:
    with patch.object(m,'PORT',foreign.server_port):
     srv,port=m.open_server();self.assertIsNotNone(srv);self.assertNotEqual(port,foreign.server_port);tt=threading.Thread(target=srv.serve_forever,daemon=True);tt.start()
     try:self.assertEqual(m.open_server(),(None,port))
     finally:srv.shutdown();srv.server_close();tt.join()
   finally:foreign.shutdown();t.join()
if __name__=='__main__':unittest.main(verbosity=2)
