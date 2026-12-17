import hashlib,pathlib,subprocess,sys,tempfile,zipfile,time,json,shutil
from datetime import datetime,timezone

download=pathlib.Path('/storage/emulated/0/Download').resolve(strict=True)
archive=pathlib.Path(sys.argv[0]).resolve(strict=True)
monitor_only='--monitor' in sys.argv[1:]
def read_json(p):
    try:return json.loads(p.read_text())
    except (OSError,ValueError):return {}
def get_battery():
    reading={'status':'NOT_RUN','epoch':time.time(),'utc':datetime.now(timezone.utc).isoformat()}
    try:
        b=subprocess.run(['termux-battery-status'],capture_output=True,text=True,timeout=4)
        if b.returncode==0:reading.update(status='PASS',data=json.loads(b.stdout))
    except (OSError,ValueError,subprocess.TimeoutExpired):pass
    return reading
def mem():
    try:
        d={l.split(':')[0]:int(l.split()[1]) for l in pathlib.Path('/proc/meminfo').read_text().splitlines() if l.startswith(('MemAvailable:','MemTotal:'))}
        return f"{d['MemAvailable']/1048576:.2f} / {d['MemTotal']/1048576:.2f} GiB beschikbaar"
    except Exception:return 'niet beschikbaar'
def seconds(v):
    if not isinstance(v,(float,int)):return '--'
    v=max(0,int(v));return f'{v//60:02}:{v%60:02}'
def dashboard(report,bat):
    r=read_json(report) if report else {}
    p=read_json(report.parent/'progress.json') if report else {}
    rows=r.get('levels',[])
    completed=sum(x.get('status')=='PASS' for x in rows)
    cols=shutil.get_terminal_size((42,24)).columns
    barwidth=max(10,min(28,cols-12))
    count=len(rows) or 6
    bar='█'*round(barwidth*completed/count)+'░'*(barwidth-round(barwidth*completed/count))
    print('\033[2J\033[H',end='')
    print('CC6 | BLENDER BENCHMARK')
    print(f'{completed}/{count} niveaus  [{bar}]  {100*completed/count:.0f}%')
    print('Percentage = afgeronde niveaus, niet totale rendertijd.')
    try:
        started=datetime.fromisoformat(r['utc']).timestamp()
        elapsed=r.get('elapsed_seconds') if r.get('completed') else time.time()-started
        print('Totale tijd: '+seconds(elapsed)+' | '+datetime.now().strftime('%H:%M:%S'))
    except (KeyError,ValueError,TypeError):pass
    print('─'*min(cols,52))
    active=next((x for x in rows if x.get('phase')=='RENDERING'),None)
    current=p.get('level')
    phase=p.get('phase')
    if active and (not current or phase not in ('RENDERING','VERIFYING')):
        current=rows.index(active)+1;phase='RENDERING'
    if current and phase in ('RENDERING','VERIFYING'):
        row=rows[current-1] if 0<current<=len(rows) else {}
        res=row.get('resolution',p.get('resolution',['?','?']))
        started=p.get('render_started_epoch') or row.get('render_started_epoch')
        if not started and report:
            try:started=report.stat().st_mtime
            except OSError:pass
        print(f"NU: {current}/{count}  {res[0]}×{res[1]}  {row.get('samples','?')} samples")
        print(f"Fase: {phase}   Tijd: {seconds(time.time()-started) if started else '--'}")
        done,total=p.get('samples_done'),p.get('samples_total')
        if phase=='RENDERING' and type(done)==int and type(total)==int and total>0 and done<=total:
            print(f"Blender: {done}/{total} samples ({100*done/total:.1f}%)")
        else: print('Blender: geen betrouwbaar samplepercentage ontvangen')
        raw=p.get('stats')
        if raw: print('Statistiek: '+str(raw).replace('\n',' ')[:max(50,cols*2)])
    elif phase in ('SUPERSAMPLING','CLEANUP'):print('NU: '+phase)
    elif not r: print('Wacht op start van Blender...')
    print('─'*min(cols,52))
    for i,x in enumerate(rows,1):
        res=x.get('resolution',['?','?'])
        state='GEREED' if x.get('status')=='PASS' else ('ACTIEF' if x is active else x.get('status','WACHT'))
        if state=='NOT_RUN':state='WACHT'
        duration=x.get('seconds')
        shown=f'{duration:.2f}s' if isinstance(duration,(float,int)) else '--'
        print(f"{i}  {res[0]}×{res[1]}  {x.get('samples','?'):>4}  {state:<9} {shown}")
    print('─'*min(cols,52))
    b=bat.get('data',{})
    print(f"Accu: {b.get('temperature','--')} °C  |  {b.get('percentage','--')}%")
    print(f"RAM: {mem()}")
    print('Temperatuur = accu, niet GPU. Geen GPU% beschikbaar.')
    if r.get('stop_reason'):print('STOP: '+str(r['stop_reason']))
    if r.get('completed'):
        print('Eindstatus: '+str(r.get('status'))+' | Bewijs in Download')
    else:print('Verversing 2 s; accu circa 15 s. Ctrl+C stopt alleen monitor.')
    sys.stdout.flush()
    return r
def latest():
    files=list(download.glob('CC6_Blender_Benchmark_R0[12]_*/report.json'))
    return max(files,key=lambda p:p.stat().st_mtime) if files else None

if monitor_only:
    report=latest()
    if not report:sys.exit('Geen R01/R02 benchmarkrapport gevonden.')
    t=0;bat={};attached_telemetry=None
    for candidate in download.glob('CC6_Benchmark_R02_start_*/session.json'):
        if read_json(candidate).get('report')==str(report):
            attached_telemetry=candidate.parent/'telemetry.json';break
    try:
        while True:
            if time.monotonic()-t>=15 or not bat:
                bat=get_battery();t=time.monotonic()
                if attached_telemetry is not None:
                    try:
                        tmp=attached_telemetry.parent/('telemetry_monitor_'+str(__import__('os').getpid())+'.tmp')
                        tmp.write_text(json.dumps(bat));tmp.replace(attached_telemetry)
                    except FileNotFoundError:pass
            if dashboard(report,bat).get('completed'):break
            time.sleep(2)
    except KeyboardInterrupt:print('\nMonitor gestopt; Blender blijft ongemoeid.')
    sys.exit(0)

if archive.parent!=download:sys.exit('Plaats het ZIP bestand in Download.')
digest=hashlib.sha256(archive.read_bytes()).hexdigest()
with zipfile.ZipFile(archive) as z:
    if z.testzip() is not None:sys.exit('ZIP beschadigd')
    source=z.read('CC6_Blender_Benchmark_R02.py');wrapper=z.read('blender_start.py').decode()
    expected=z.read('script.sha256').decode().strip()
if hashlib.sha256(source).hexdigest()!=expected:sys.exit('Script hash mismatch')
folder=pathlib.Path(tempfile.mkdtemp(prefix='CC6_Benchmark_R02_start_',dir=download))
script=folder/'CC6_Blender_Benchmark_R02.py';entry=folder/'blender_start.py'
telemetry=folder/'telemetry.json';session=folder/'session.json'
script.write_bytes(source)
def save_battery(reading):
    try:
        p=telemetry.with_suffix('.tmp');p.write_text(json.dumps(reading));p.replace(telemetry)
    except FileNotFoundError:pass
bat=get_battery();save_battery(bat)
if bat.get('data',{}).get('temperature',0)>=43:
    sys.exit('Accu op ingestelde temperatuurgrens. Laat toestel afkoelen; ZIP behouden.')
entry.write_text('ARCHIVE='+repr(str(archive))+'\nARCHIVE_SHA256='+repr(digest)+'\nSCRIPT='+repr(str(script))+'\nTELEMETRY='+repr(str(telemetry))+'\nSESSION='+repr(str(session))+'\n'+wrapper)
print('Start Blender R02 benchmark; keer naar Termux terug of gebruik gesplitst scherm.',flush=True)
launch_epoch=time.time()
try:
    r=subprocess.run(['am','start','-W','-n','org.blender.blender/.BlenderActivity','--es','args','--python '+str(entry)],timeout=45,capture_output=True,text=True)
    if r.returncode or 'Error:' in r.stderr or 'Error:' in r.stdout:sys.exit('Start mislukt; ZIP behouden. '+r.stdout+r.stderr)
except subprocess.TimeoutExpired:
    print('Starttimeout; monitor kijkt alsnog naar de voortgang.',flush=True)
start=time.monotonic();t=0;report=None
try:
    while time.monotonic()-start<2700:
        if not report:
            info=read_json(session)
            if info.get('report'):report=pathlib.Path(info['report'])
            elif not folder.exists():
                candidate=latest()
                if candidate and candidate.stat().st_mtime>=launch_epoch:report=candidate
        if time.monotonic()-t>=15:
            bat=get_battery();save_battery(bat);t=time.monotonic()
        state=dashboard(report,bat)
        if (not folder.exists() or (folder/'done').exists()) and state.get('completed'):break
        time.sleep(2)
    else: print('Monitoring tijdslimiet bereikt. Blender niet afgebroken.')
except KeyboardInterrupt:print('\nMonitor gestopt; Blender blijft ongemoeid. Heropen met --monitor.')
