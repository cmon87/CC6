#!/usr/bin/env python3
"""CC6 browser updater R01. Only loopback, fixed Git source and release allowlist."""
import argparse, datetime, hashlib, hmac, http.server, json, os, pathlib, re, secrets, shutil, socket, subprocess, sys, tempfile, threading, time, urllib.request

BRANCH='refs/heads/candidate/migration-r00'
BASE='6b67b4b3c8b1cc57c84de21f5925d028dde55d61'
MANIFEST='config/browser_release.json'
FETCH_REF='refs/cc6/browser-update/candidate'
FILES=('app.js','index.html','style.css','serve.py')
ORIGINS={'https://github.com/cmon87/CC6','https://github.com/cmon87/CC6.git','git@github.com:cmon87/CC6.git','ssh://git@github.com/cmon87/CC6.git'}
PORT=8790
# Only trusted, verified release code is imported; no browser-supplied path or command.
CHILD='''import importlib.util,sys,http.server
s=importlib.util.spec_from_file_location('cc6_release',sys.argv[1]);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);m.preflight();http.server.ThreadingHTTPServer(('127.0.0.1',int(sys.argv[2])),m.Handler).serve_forever()'''

def need(ok,msg):
    if not ok: raise ValueError(msg)
def sha(b):return hashlib.sha256(b).hexdigest()
def atomic(path,data):
    fd,tmp=tempfile.mkstemp(prefix='.state-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def oid(s):
    need(isinstance(s,str) and re.fullmatch('[0-9a-f]{40}',s),'Ongeldige Git commit');return s

def stop_child(p):
    if p and p.poll() is None:
        p.terminate()
        try:p.wait(timeout=8)
        except subprocess.TimeoutExpired:p.kill();p.wait(timeout=5)

class Manager:
    def __init__(self,repo,root,base=BASE):
        self.repo=pathlib.Path(repo).resolve();self.root=pathlib.Path(root).resolve();self.base=oid(base)
        self.root.mkdir(parents=True,exist_ok=True);self.releases=self.root/'releases';self.releases.mkdir(exist_ok=True)
        self.state_path=self.root/'state.json';self.state=json.loads(self.state_path.read_text()) if self.state_path.exists() else {'current':None,'previous':None}
        need(set(self.state)=={'current','previous'},'Ongeldige lokale status')
        for v in self.state.values():
            if v is not None:oid(v)
        self.lock=threading.RLock();self.job={'state':'idle','step':'Gereed','detail':'','started':None};self.checked=None;self.child=None;self.child_port=None;self.active=None
    def git(self,*args,timeout=30):
        env=dict(os.environ,GIT_TERMINAL_PROMPT='0',GIT_OPTIONAL_LOCKS='0',GIT_NO_REPLACE_OBJECTS='1')
        # Do not log stdout/stderr from credentials/helpers to browser.
        p=subprocess.run(['git','-C',str(self.repo),'-c','protocol.ext.allow=never','-c','protocol.file.allow=never',*args],capture_output=True,timeout=timeout,env=env)
        need(p.returncode==0,'Git actie mislukt: '+args[0]+'. Controleer verbinding of Git toegang.');return p.stdout
    def validate_repo(self):
        need(self.git('remote','get-url','origin').decode().strip() in ORIGINS,'Origin is niet cmon87/CC6')
        need(self.git('rev-parse','--is-inside-work-tree').strip()==b'true','CC6 werkmap ontbreekt')
    def descendant(self,commit,parent):
        self.git('merge-base','--is-ancestor',oid(parent),oid(commit))
    def update_status(self,step,detail=''):
        with self.lock:self.job.update(step=step,detail=detail)
        print(step,detail,flush=True)
    def spec(self,ref):
        oid(ref);self.descendant(ref,self.base)
        raw=self.git('show',ref+':'+MANIFEST);need(len(raw)<8192,'Release manifest te groot');m=json.loads(raw)
        need(set(m)=={'schema','revision','path','files'} and m['schema']==1,'Ongeldig release manifest')
        need(re.fullmatch(r'R\d{2}[A-Z]?',m['revision'] or ''),'Ongeldige revisie')
        need(m['path']=='labs/babylon_geo_'+m['revision'].lower(),'Ongeldig releasepad')
        need(set(m['files'])==set(FILES) and all(isinstance(h,str) and re.fullmatch('[a-f0-9]{64}',h) for h in m['files'].values()),'Ongeldige bestanden of hashes')
        return m
    def verify_dir(self,d,m):
        need(d.is_dir() and not d.is_symlink(),'Release ontbreekt of is geen normale map')
        for n in FILES:
            p=d/n;need(p.is_file() and not p.is_symlink() and sha(p.read_bytes())==m['files'][n],n+' lokale hash wijkt af')
    def stage(self,ref,m):
        d=self.releases/ref
        if d.exists():self.verify_dir(d,m);return d
        need(shutil.disk_usage(self.root).free>=30_200_000_000,'Minder dan 30 GB reserve plus 200 MB staging')
        with tempfile.TemporaryDirectory(prefix='.stage-',dir=self.releases) as tmp:
            tmp=pathlib.Path(tmp);out=tmp/'release';out.mkdir()
            for i,n in enumerate(FILES,1):
                self.update_status(f'Bestand {i}/{len(FILES)} controleren',n)
                loc=ref+':'+m['path']+'/'+n
                mode=self.git('ls-tree',ref,'--',m['path']+'/'+n).split(None,1)[0];need(mode in (b'100644',b'100755'),'Geen regulier Git bestand')
                size=int(self.git('cat-file','-s',loc));need(0<size<=2_000_000,'Bestand te groot')
                b=self.git('show',loc);need(len(b)==size and sha(b)==m['files'][n],n+' SHA256 wijkt af')
                (out/n).write_bytes(b)
            compile((out/'serve.py').read_bytes(),str(out/'serve.py'),'exec');self.verify_dir(out,m)
            need(not d.exists(),'Release is intussen aanwezig');os.rename(out,d)
        return d
    def inspect(self):
        with self.lock:self.checked=None
        self.update_status('Git controleren','Vaste CC6 kandidaatbranch ophalen');self.validate_repo()
        self.git('fetch','--no-tags','--no-recurse-submodules','--no-write-fetch-head','origin',BRANCH+':'+FETCH_REF,timeout=90)
        ref=oid(self.git('rev-parse','--verify',FETCH_REF+'^{commit}').decode().strip());m=self.spec(ref)
        if self.state['current']:self.descendant(ref,self.state['current'])
        # A docs-only commit does not trigger an unnecessary reinstall.
        same=False
        if self.state['current']:
            cur=self.spec(self.state['current']);same=(m==cur)
        with self.lock:self.checked=None if same else {'ref':ref,'revision':m['revision']}
        self.update_status('Geen nieuwe versie' if same else 'Update beschikbaar',m['revision']+' · '+ref[:12]);return self.checked
    def launch(self,ref,m,d):
        self.verify_dir(d,m);self.update_status('Lokale server voorbereiden','Bestaande assets en bibliotheken controleren')
        # Reserve a candidate port, then child binds it. Collision is handled as startup failure.
        with socket.socket() as sock:sock.bind(('127.0.0.1',0));port=sock.getsockname()[1]
        logfile=self.root/('startup-'+ref+'.log')
        with logfile.open('ab') as log:
            p=subprocess.Popen([sys.executable,'-c',CHILD,str(d/'serve.py'),str(port)],stdout=log,stderr=log,cwd=str(d))
        try:
            until=time.monotonic()+120
            while time.monotonic()<until:
                need(p.poll() is None,'Nieuwe server stopt tijdens voorbereiding. Log: '+logfile.name)
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/health',timeout=.5) as r:info=json.loads(r.read(16384))
                    if info.get('revision')==m['revision'] and info.get('code_sha256')==m['files'] and info.get('port')==port and p.poll() is None:
                        with urllib.request.urlopen(f'http://127.0.0.1:{port}/',timeout=1) as page:
                            need(sha(page.read(2_000_001))==m['files']['index.html'],'HTML health hash wijkt af')
                        return p,port
                except (OSError,ValueError):pass
                time.sleep(.25)
            raise ValueError('Nieuwe server geeft geen geldige health respons binnen 120 s. Log: '+logfile.name)
        except BaseException:stop_child(p);raise
    def activate(self,ref,rollback=False):
        ref=oid(ref);m=self.spec(ref);old=self.state['current'];need(ref!=old or self.child is None or self.child.poll() is not None,'Versie is al actief')
        if old and not rollback:self.descendant(ref,old)
        if rollback:need(ref==self.state['previous'],'Geen geldige vorige versie')
        d=self.stage(ref,m);p,port=self.launch(ref,m,d)
        try:
            self.update_status('Versie activeren','Health controle geslaagd; vorige versie blijft herstelbaar')
            new={'current':ref,'previous':old if ref!=old else self.state['previous']}
            atomic(self.state_path,json.dumps(new).encode())
        except BaseException:stop_child(p);raise
        with self.lock:
            prior=self.child;self.child=p;self.child_port=port;self.active={'ref':ref,'revision':m['revision']};self.state=new;self.checked=None
        try:stop_child(prior)
        except Exception as e:print('Vorige eigen server kon niet worden gestopt:',e,flush=True)
        self.update_status('Versie actief',m['revision']+' · '+ref[:12]);return new
    def snapshot(self):
        with self.lock:
            running=self.child is not None and self.child.poll() is None
            return {'job':dict(self.job),'active':self.active or ({'ref':self.state['current'],'revision':'Geïnstalleerd'} if self.state['current'] else None),'running':running,'url':f'http://127.0.0.1:{self.child_port}/' if running else None,'previous':self.state['previous'],'available':self.checked}
    def record(self,action,outcome):
        # Never change an installed version just because evidence backup fails.
        step,detail=self.job['step'],self.job['detail']
        self.update_status('Bewijs opslaan',step+' · '+detail)
        try:
            evidence=pathlib.Path('/storage/emulated/0/Documents/CC6/evidence')
            if not evidence.parent.is_dir():evidence=self.root/'evidence'
            evidence.mkdir(exist_ok=True)
            stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+secrets.token_hex(4)
            p=evidence/('CC6_BROWSER_UPDATE_R01_'+stamp+'.json');data={'schema':1,'manager_sha256':sha(pathlib.Path(__file__).read_bytes()),'action':action,'status':outcome,'snapshot':self.snapshot(),'scope':'local server health, not GPU or visual acceptance'}
            with p.open('xb') as f:f.write(json.dumps(data,indent=2).encode())
            if shutil.which('rclone') and evidence.parent.name=='CC6':
                remote='drive:CC6/evidence/'+p.name
                opts=['--contimeout','15s','--timeout','30s','--retries','1']
                subprocess.run(['rclone','copyto',str(p),remote,'--immutable',*opts],capture_output=True,check=True,timeout=60)
                r=subprocess.run(['rclone','lsjson',remote,'--stat','--hash',*opts],capture_output=True,check=True,timeout=45)
                info=json.loads(r.stdout);need(info['Size']==p.stat().st_size and {k.lower():v for k,v in info['Hashes'].items()}['md5']==hashlib.md5(p.read_bytes()).hexdigest(),'Bewijshash wijkt af')
                self.update_status(step,detail+' · Drive bewijs bevestigd')
            else:self.update_status(step,detail+' · Bewijs lokaal')
        except Exception: self.update_status(step,detail+' · Drive bewijs niet bevestigd')
    def submit(self,action):
        with self.lock:
            need(self.job['state']!='busy','Er loopt al een actie')
            if action=='install':need(self.checked is not None,'Controleer eerst op updates');ref=self.checked['ref']
            elif action=='rollback':need(self.state['previous'] is not None,'Geen vorige versie');ref=self.state['previous']
            elif action=='start':need(self.state['current'] is not None,'Controleer en installeer eerst een versie');need(self.child is None or self.child.poll() is not None,'Server draait al');ref=self.state['current']
            else:need(action=='check','Onbekende actie');ref=None
            self.job={'state':'busy','step':'Actie gestart','detail':action,'started':time.time()}
        def work():
            try:
                if action=='check':self.inspect()
                else:self.activate(ref,rollback=action=='rollback')
                if action!='check':self.record(action,'PASS')
                with self.lock:self.job['state']='success'
            except Exception as e:
                self.update_status('Actie mislukt',str(e));
                if action!='check':self.record(action,'INCONCLUSIVE')
                with self.lock:self.job['state']='error'
        threading.Thread(target=work,daemon=True).start()
    def close(self):stop_child(self.child)

class Handler(http.server.BaseHTTPRequestHandler):
    def reply(self,status,body,mime='application/json'):
        if not isinstance(body,bytes):body=json.dumps(body).encode()
        self.send_response(status);self.send_header('Content-Type',mime);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('X-Frame-Options','DENY');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'none'; script-src 'self'; style-src 'self'; connect-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'");self.end_headers();self.wfile.write(body)
    def host_ok(self):return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_GET(self):
        if not self.host_ok():self.reply(403,{'error':'Host geweigerd'});return
        if self.path=='/status':self.reply(200,self.server.manager.snapshot());return
        if self.path=='/':self.reply(200,HTML.replace('__TOKEN__',self.server.token).encode(),'text/html; charset=utf-8');return
        if self.path=='/ui.js':self.reply(200,JS.encode(),'text/javascript; charset=utf-8');return
        if self.path=='/ui.css':self.reply(200,CSS.encode(),'text/css; charset=utf-8');return
        self.reply(404,{'error':'Onbekend pad'})
    def do_POST(self):
        try:
            need(self.host_ok() and self.headers.get('Origin')==f'http://127.0.0.1:{self.server.server_port}','Herkomst geweigerd')
            need(hmac.compare_digest(self.headers.get('X-CC6-Token',''),self.server.token),'Sessie ongeldig; herlaad de pagina')
            need(self.headers.get('Content-Type')=='application/json' and self.headers.get('Content-Length')=='2' and self.rfile.read(2)==b'{}','Geen parameters toegestaan')
            need(self.path in ('/check','/install','/rollback','/start'),'Onbekende actie');self.server.manager.submit(self.path[1:]);self.reply(202,{'accepted':True})
        except Exception as e:self.reply(400,{'error':str(e)})

HTML='''<!doctype html><html lang="nl"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="cc6-token" content="__TOKEN__"><title>CC6 Update Manager</title><link rel="stylesheet" href="/ui.css"></head><body><main><h1>CC6 · Update Manager R01</h1><p>Lokale beheerlaag · GitHub kandidaatbranch</p><section><small>Geïnstalleerd</small><h2 id="current">Controleren…</h2><p id="available"></p><p id="previous"></p><a id="open" hidden target="_blank" rel="noopener">Wereld openen</a></section><section id="activity" data-state="idle" role="status" aria-live="polite"><b id="step">Verbinden…</b><div id="detail"></div><small id="elapsed"></small></section><div class="actions"><button id="check" disabled>Controleren op updates</button><button id="install" disabled>Installeren en starten</button><button id="start" disabled>Server starten</button><button id="rollback" disabled>Vorige versie herstellen</button></div><p>De bestaande wereld blijft actief totdat de nieuwe lokale server technisch gereed is. Een geslaagde installatie is geen GPU of beeldacceptatie.</p></main><script src="/ui.js"></script></body></html>'''
CSS='''*{box-sizing:border-box}body{margin:0;background:#15191e;color:#e4e9ef;font:15px system-ui}main{max-width:640px;margin:auto;padding:16px}h1{font-size:20px;margin:0}h2{font-size:19px;margin:6px 0}p,small{color:#aab8c5}section{border:1px solid #465260;border-radius:8px;padding:12px;margin:12px 0}button,a{font:inherit;border:1px solid #64748b;border-radius:6px;background:#303c4a;color:#fff;padding:12px;min-height:44px;text-decoration:none}a:not([hidden]){display:inline-block}button:active{background:#52708f;transform:scale(.98)}button:disabled{opacity:.42}.actions{display:grid;grid-template-columns:1fr 1fr;gap:8px}#activity[data-state=busy]{border-color:#7bb3ee}#activity[data-state=error]{border-color:#e69486}#activity[data-state=success]{border-color:#85b998}#activity[data-state=busy] b:before{content:'◌ ';animation:spin 1s linear infinite;display:inline-block}@keyframes spin{to{transform:rotate(360deg)}}#detail{overflow-wrap:anywhere;margin:6px 0}@media(max-width:340px){.actions{grid-template-columns:1fr}}'''
JS='''"use strict";const $=id=>document.getElementById(id),token=document.querySelector('meta[name=cc6-token]').content,ids=['check','install','start','rollback'];let sending=false,polling=false;
function lock(){for(const id of ids)$(id).disabled=true}function error(e){$('activity').dataset.state='error';$('step').textContent='Verbinding of actie mislukt';$('detail').textContent=String(e)}
function draw(s){const j=s.job,b=j.state==='busy'||sending; $('activity').dataset.state=j.state;$('step').textContent=j.step;$('detail').textContent=j.detail;$('elapsed').textContent=j.state==='busy'&&j.started?Math.max(0,Math.floor(Date.now()/1000-j.started))+' s verstreken':'';$('current').textContent=s.active?s.active.revision+' · '+s.active.ref.slice(0,12)+(s.running?' · actief':' · gestopt'):'Nog niet gestart';$('available').textContent=s.available?'Beschikbaar: '+s.available.revision+' · '+s.available.ref.slice(0,12):'';$('previous').textContent=s.previous?'Herstelpunt: '+s.previous.slice(0,12):'Nog geen herstelpunt';$('open').hidden=!s.url;if(s.url)$('open').href=s.url;$('check').disabled=b;$('install').disabled=b||!s.available;$('rollback').disabled=b||!s.previous;$('start').disabled=b||s.running||!s.active}
async function poll(){if(polling||sending)return;polling=true;try{const r=await fetch('/status',{cache:'no-store'});if(!r.ok)throw Error('HTTP '+r.status);const data=await r.json();if(!sending)draw(data)}catch(e){lock();error(e)}finally{polling=false}}
async function act(id){if(sending)return;sending=true;lock();$('activity').dataset.state='busy';$('step').textContent='Actie aanvragen…';$('detail').textContent=$(id).textContent;try{const r=await fetch('/'+id,{method:'POST',headers:{'Content-Type':'application/json','X-CC6-Token':token},body:'{}'});const d=await r.json();if(!r.ok)throw Error(d.error)}catch(e){error(e)}finally{sending=false;await poll()}}
for(const id of ids)$(id).onclick=()=>act(id);poll();setInterval(poll,700);'''

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--repo',type=pathlib.Path,default=pathlib.Path.home()/'CC6');ap.add_argument('--root',type=pathlib.Path,default=pathlib.Path.home()/'CC6_UPDATE');a=ap.parse_args()
    m=Manager(a.repo,a.root);m.validate_repo()
    with http.server.ThreadingHTTPServer(('127.0.0.1',PORT),Handler) as s:
        s.manager=m;s.token=secrets.token_urlsafe(32);url=f'http://127.0.0.1:{PORT}/';print('CC6 Update Manager: '+url,flush=True)
        # Resume previously installed release without downloading; manager still works on failure.
        if m.state['current']:m.submit('start')
        if shutil.which('termux-open-url'):subprocess.Popen(['termux-open-url',url])
        try:s.serve_forever()
        finally:m.close()
if __name__=='__main__':main()
