"""Reproducible CPU/HTTP tests against synthetic data, not Android GPU evidence."""
import importlib.util, tempfile, pathlib,struct,zlib,zipfile,json,threading,urllib.request,time,subprocess
P=pathlib.Path
s=importlib.util.spec_from_file_location('d',P(__file__).with_name('CC6_Inventory_Atlas_R01.py'));m=importlib.util.module_from_spec(s);s.loader.exec_module(m)
with tempfile.TemporaryDirectory() as td:
 d=P(td)
 def chunk(k,data):return struct.pack('>I',len(data))+k+data+struct.pack('>I',zlib.crc32(k+data)&0xffffffff)
 png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',1,1,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b'\0\xff\0\0'))+chunk(b'IEND',b'')
 assert m.png_info(png)['width']==1
 try:m.png_info(png[:-1]);raise AssertionError('truncated PNG accepted')
 except ValueError:pass
 (d/'a.bin').write_bytes(b'a'*65536);(d/'b.bin').write_bytes(b'a'*65536);(d/'c.bin').write_bytes(b'b'*65536)
 entries,r=m.inventory([d]);assert len(entries)==3 and r['complete_within_scope']
 dd=m.duplicates(entries,budget=2**20);assert dd['candidate_savings_bytes']==65536 and len(dd['verified_groups'])==1
 z=d/'test.zip'
 with zipfile.ZipFile(z,'w',zipfile.ZIP_DEFLATED) as f:f.writestr('atlas.png',png);f.writestr('report.json',json.dumps({'files':{'atlas.png':{'sha256':m.digest(png)}}}))
 rr,raw=m.inspect_archive(z,m.sha(z),'TEST');assert rr['status']=='PASS' and raw==png and rr['members'][0]['pin_status']=='PASS'
 assert m.inspect_archive(z,'0'*64,'TEST')[0]['status']=='PROJECT_FAIL'
 zp=m.write_zip({'test':'synthetic'},entries,d);assert zipfile.ZipFile(zp).testzip() is None
 assert m.classify({'native':{'report':{'tests':{'original_blob_Babylon':{'status':'INCONCLUSIVE'},'direct_http_Babylon':{'status':'PASS'}}}}}).startswith('Sterke aanwijzing')
 orig=m.log;urls=[]
 def cap(msg):
  orig(msg)
  if msg.startswith('Native atlasproef: '):urls.append(msg.split(': ',1)[1])
 m.log=cap
 result={};t=threading.Thread(target=lambda:result.update(m.browser_probe(png,port_wait=10,open_browser=False)));t.start()
 for _ in range(50):
  if urls:break
  time.sleep(.05)
 url=urls[0];o=urllib.request.build_opener(urllib.request.ProxyHandler({}))
 with o.open(url+'atlas.png') as f:assert f.read()==png and f.headers['Content-Type']=='image/png' and f.headers['Content-Security-Policy']==m.CSP
 req=urllib.request.Request(url+'result',data=json.dumps({'revision':'R01','backend':'webgpu','tests':{},'synthetic':True}).encode(),headers={'Origin':url.rstrip('/'),'Content-Type':'application/json'})
 assert o.open(req).status==200;t.join(10);assert result['report']['synthetic']
 js=d/'probe.js';js.write_text(m.JS)
 subprocess.run(['node','--check',str(js)],check=True)
 print('PASS CPU/HTTP synthetic checks and JS syntax; Android/WebGPU NOT_RUN')
