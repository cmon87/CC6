# R06 independent regional building/water/DSM source acquisition. Reuses proven RD grid and R04 validator.
DETAIL_REL=pathlib.Path('derived/geodata/R06_SOURCES')
DETAIL_KINDS=('pand','waterdeel','DSM')
DETAIL_TOTAL=147
DETAIL_DSM='https://api.ellipsis-drive.com/v3/ogc/wcs/a4a8a27b-e36e-4dd5-a75b-f7b6c18d33ec'
DETAIL_COVERAGE='fc9d369f-94ca-4373-8281-a6854edb67c9'
DETAIL_BGT='https://api.pdok.nl/kadaster/bgt/ogc/v1/collections/'
DETAIL_RD='http://www.opengis.net/def/crs/EPSG/0/28992'
DETAIL_LIMIT=500
DETAIL_CAP={'pand':32*1024*1024,'waterdeel':32*1024*1024,'DSM':64*1024*1024}

def detail_json(obj):return json.dumps(obj,sort_keys=True,separators=(',',':'),ensure_ascii=False,allow_nan=False).encode()
def detail_active(f):
    p=f.get('properties') or {};need(all(k in p for k in ('eind_registratie','termination_date','status','plus_status')),'BGT statusvelden ontbreken')
    return p['eind_registratie'] is None and p['termination_date'] is None and p['status']=='bestaand' and p['plus_status'] in (None,'bestaand')

def detail_polygon(f,bbox):
    g=f.get('geometry') or {};c=g.get('coordinates');typ=g.get('type');need(typ in ('Polygon','MultiPolygon') and isinstance(c,list) and c,'BGT polygoon verwacht')
    lo=[float('inf')]*2;hi=[-float('inf')]*2
    for p in ([c] if typ=='Polygon' else c):
        need(isinstance(p,list) and p,'Lege polygoon')
        for ring in p:
            need(isinstance(ring,list) and len(ring)>=4 and ring[0]==ring[-1],'Ongeldige ring')
            for v in ring:
                need(isinstance(v,list) and len(v)>=2 and all(type(n) in (float,int) and math.isfinite(n) for n in v[:2]),'Ongeldige coordinaat')
                x,y=v[:2];need(0<=x<=300000 and 280000<=y<=630000,'RD coordinaten niet plausibel');lo[0]=min(lo[0],x);lo[1]=min(lo[1],y);hi[0]=max(hi[0],x);hi[1]=max(hi[1],y)
    need(hi[0]>=bbox[0] and lo[0]<=bbox[2] and hi[1]>=bbox[1] and lo[1]<=bbox[3],'BGT object buiten tegel')

def detail_request(url,path):
    u=urllib.parse.urlparse(url);need((u.scheme,u.netloc,u.path)==('https','api.pdok.nl',path),'Onverwachte BGT vervolg URL')
    req=urllib.request.Request(url,headers={'User-Agent':'CC6 regional sources R06','Accept':'application/geo+json, application/json'})
    with urllib.request.urlopen(req,timeout=45) as r:
        v=urllib.parse.urlparse(r.geturl());need((v.scheme,v.netloc,v.path)==(u.scheme,u.netloc,u.path),'Onverwachte BGT redirect')
        crs=r.headers.get('Content-Crs');need(not crs or crs.strip('<> ')==DETAIL_RD,'BGT response CRS wijkt af')
        data=r.read(8*1024*1024+1);need(len(data)<=8*1024*1024,'BGT pagina te groot')
    return json.loads(data),len(data),crs

def detail_collect(kind,bbox,get=None):
    get=get or detail_request;endpoint=DETAIL_BGT+kind+'/items';path=urllib.parse.urlparse(endpoint).path
    url=endpoint+'?'+urllib.parse.urlencode({'f':'json','limit':DETAIL_LIMIT,'bbox':','.join(map(str,bbox)),'bbox-crs':DETAIL_RD,'crs':DETAIL_RD})
    features=[];pages=[];seen=set();fingerprints=set();matched=set();total=0;current=[]
    while url:
        need(url not in seen and len(pages)<64,'BGT paginalimiet of lus');seen.add(url)
        u=urllib.parse.urlparse(url);need((u.scheme,u.netloc,u.path)==('https','api.pdok.nl',path),'Onverwachte BGT vervolg URL')
        doc,n,crs=get(url,path);total+=n;need(total<=DETAIL_CAP[kind],'BGT laag te groot')
        fs=doc.get('features');need(doc.get('type')=='FeatureCollection' and isinstance(fs,list) and len(fs)<=DETAIL_LIMIT,'Ongeldige FeatureCollection')
        need('numberReturned' not in doc or str(doc['numberReturned'])==str(len(fs)),'BGT aantal wijkt af')
        for f in fs:
            detail_polygon(f,bbox);h=hashlib.sha256(detail_json(f)).hexdigest();need(h not in fingerprints,'Dubbel BGT record binnen tegel');fingerprints.add(h);features.append(f)
            if detail_active(f):current.append((f.get('properties') or {}).get('lokaal_id'))
        m=doc.get('numberMatched');
        if (type(m) is int and m>=0) or (isinstance(m,str) and m.isdigit()):matched.add(int(m))
        nxt=[x['href'] for x in doc.get('links',[]) if x.get('rel')=='next' and isinstance(x.get('href'),str)]
        need(len(nxt)<=1 and (fs or not nxt),'BGT onduidelijke paginering')
        pages.append({'url':url,'returned':len(fs),'number_matched':m,'bytes':n,'content_crs':crs,'features_sha256':hashlib.sha256(detail_json(fs)).hexdigest()})
        url=urllib.parse.urljoin(url,nxt[0]) if nxt else None
    need(len(matched)<=1 and (not matched or len(features)==next(iter(matched))),'BGT bronaantal wijkt af')
    need(all(isinstance(x,str) and x for x in current) and len(set(current))==len(current),'BGT actieve ID ontbreekt of dubbel binnen tegel')
    # Across tiles, IDs can repeat because features intersect multiple bounding boxes; defer deduplication to masks.
    return {'schema':1,'kind':kind,'bbox_rd':bbox,'source':endpoint,'requested_crs':DETAIL_RD,'features':features,'active_ids':current,'count':len(features),'current':len(current),'pages':pages,'coverage':'PASS' if matched else 'INCONCLUSIVE','source_total':next(iter(matched)) if matched else None,'geometry_scope':'ring structure, RD plausibility; topology not independently checked'}

def detail_dsm(x,y,p):
    url=DETAIL_DSM+'?'+urllib.parse.urlencode({'service':'WCS','version':'1.0.0','request':'GetCoverage','coverage':DETAIL_COVERAGE,'crs':'EPSG:28992','response_crs':'EPSG:28992','bbox':f'{x},{y},{x+1000},{y+1000}','width':2000,'height':2000,'format':'GeoTIFF'})
    n=0
    with urllib.request.urlopen(urllib.request.Request(url,headers={'User-Agent':'CC6 regional sources R06'}),timeout=45) as r,p.open('xb') as f:
        v=urllib.parse.urlparse(r.geturl());need(v.scheme=='https' and v.hostname=='api.ellipsis-drive.com','Onverwachte DSM redirect');end=time.monotonic()+240
        while True:
            data=r.read(65536)
            if not data:break
            n+=len(data);need(n<=DETAIL_CAP['DSM'] and time.monotonic()<=end,'DSM omvang/tijd overschreden');f.write(data)
    meta=reg_meta(p,x,y,.5,2000,'DTM',True)
    with tempfile.TemporaryDirectory(prefix='.mask-',dir=p.parent) as tmp:
        raw=pathlib.Path(tmp)/'mask.bin';reg_command(['gdal_translate','-strict','-of','ENVI','-ot','Float32','-co','INTERLEAVE=BSQ',str(p),str(raw)],180)
        meta.update(reg_validate_mask(raw,raw.with_suffix('.hdr'),2000))
    return {'source':url,'source_version':'AHN5','attribution':'Actueel Hoogtebestand Nederland (AHN)','meta':meta,'coverage':'PASS','scope':'DSM surface, not ground; missing heights retained'}

def detail_name(kind):return 'DSM.tif' if kind=='DSM' else kind+'.json.gz'
def detail_one(base,x,y,kind):
    key=reg_key(x,y);out=base/key/kind;box=[x,y,x+1000,y+1000];name=detail_name(kind)
    if out.exists():
        need(out.is_dir() and not out.is_symlink(),'Bronmap ongeldig');r=json.loads((out/'receipt.json').read_text());p=out/name
        need(r.get('schema')==1 and r.get('kind')==kind and r.get('tile')==key and r.get('bbox_rd')==box and r.get('status')=='PASS' and r.get('sha256')==reg_hash(p) and r.get('bytes')==p.stat().st_size,'Bestaande bron wijkt af: '+key+' '+kind)
        need(r.get('source','').startswith(DETAIL_DSM+'?') if kind=='DSM' else r.get('source')==DETAIL_BGT+kind+'/items','Bronidentiteit wijkt af');return r
    need(shutil.disk_usage(base).free>=30_200_000_000+DETAIL_CAP[kind],'Opslagreserve te laag');out.parent.mkdir(parents=True,exist_ok=True)
    stage=pathlib.Path(tempfile.mkdtemp(prefix='.pending-'+key+'-'+kind+'-',dir=base));p=stage/name
    try:
        if kind=='DSM':r=detail_dsm(x,y,p)
        else:
            d=detail_collect(kind,box);r={k:d[k] for k in ('source','count','current','coverage','source_total','geometry_scope')};r['pages']=len(d['pages']);r['features_sha256']=hashlib.sha256(detail_json(d['features'])).hexdigest()
            with p.open('xb') as f:f.write(gzip.compress(detail_json(d),mtime=0))
        r.update(schema=1,tile=key,kind=kind,bbox_rd=box,status='PASS',sha256=reg_hash(p),md5=reg_hash(p,'md5'),bytes=p.stat().st_size)
        with (stage/'receipt.json').open('x') as f:json.dump(r,f,sort_keys=True,allow_nan=False);f.flush();os.fsync(f.fileno())
        need(not out.exists(),'Uitvoerconflict');stage.rename(out);return r
    except Exception as e:raise ValueError(str(e)+'; diagnostiek behouden: '+stage.name) from e

def detail_backup(base,rows):
    if not rows:return 'NOT_RUN'
    expected={}
    for r in rows:
        for n in (detail_name(r['kind']),'receipt.json'):
            rel=r['tile']+'/'+r['kind']+'/'+n;p=base/rel;expected[rel]=(p.stat().st_size,reg_hash(p,'md5'))
    with tempfile.TemporaryDirectory(prefix='cc6-r06-',dir=str(pathlib.Path.home())) as tmp:
        listing=pathlib.Path(tmp)/'files.txt';listing.write_text('\n'.join(sorted(expected))+'\n');remote='drive:CC6/backup/'+str(DETAIL_REL)
        reg_command(['rclone','copy',str(base),remote,'--files-from',str(listing),'--immutable','--checksum','--transfers','2','--checkers','4','--contimeout','15s','--timeout','90s','--retries','1'],3600)
        docs=json.loads(reg_command(['rclone','lsjson',remote,'--recursive','--files-only','--hash','--contimeout','15s','--timeout','90s','--retries','1'],180));actual={r['Path']:r for r in docs}
        for rel,(size,md5) in expected.items():
            a=actual.get(rel,{});need(a.get('Size')==size and {k.lower():v for k,v in a.get('Hashes',{}).items()}.get('md5')==md5,'Drive controle mislukt: '+rel)
    return 'PASS'

def detail_worker():
    rows=[];errors=[];blocked=set();backup='NOT_RUN';lock=None;owned=False;proof=None;base=REG_ROOT/DETAIL_REL
    try:
        lock=(pathlib.Path.home()/'.cc6-migration.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB);owned=True
        need(MESH_INFO is not None,'R05 preview ontbreekt; herstel eerst R05');need(all(shutil.which(x) for x in ('gdalinfo','gdal_translate','rclone')),'GDAL/rclone ontbreekt')
        version=reg_command(['gdalinfo','--version'],30).strip();need(re.match(r'GDAL 3\.13\.4(?:\b|,)',version),'GDAL versie gewijzigd')
        base.mkdir(parents=True,exist_ok=True)
        remaining=sum(DETAIL_CAP[k] for x,y in reg_grid() for k in DETAIL_KINDS if not (base/reg_key(x,y)/k/'receipt.json').is_file());need(shutil.disk_usage(base).free>=30_500_000_000+remaining,'Onvoldoende opslagreserve plus worst-case bronbudget')
        for x,y in reg_grid():
            for k in DETAIL_KINDS:
                # Preserve independently completed receipts even after a source type is blocked.
                if k in blocked and not (base/reg_key(x,y)/k/'receipt.json').is_file():continue
                reg_set(step=f'{len(rows)+1}/{DETAIL_TOTAL} · {k}',detail=reg_key(x,y)+' · bron controleren of ophalen'+(' · gestopte bronnen: '+', '.join(sorted(blocked)) if blocked else ''),done=len(rows))
                try:rows.append(detail_one(base,x,y,k));reg_set(done=len(rows))
                except Exception as e:blocked.add(k);errors.append({'kind':k,'tile':reg_key(x,y),'error':str(e)})
    except Exception as e:errors.append({'kind':'preflight','error':str(e)})
    if rows and owned:
        try:reg_set(step='Drive reservekopie controleren',detail=f'{len(rows)} bronlagen');backup=detail_backup(base,rows)
        except Exception as e:backup='INCONCLUSIVE: '+str(e)
    acquisition='PASS' if len(rows)==DETAIL_TOTAL and not errors and backup=='PASS' else 'INCONCLUSIVE'
    coverage='PASS' if acquisition=='PASS' and all(r['coverage']=='PASS' for r in rows) else 'INCONCLUSIVE'
    try:
        EVIDENCE.mkdir(exist_ok=True);proof=EVIDENCE/('CC6_REGION_SOURCES_R06_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]+'.json.gz')
        report={'schema':1,'stage':'regional-detail-sources-r06','status':acquisition,'source_coverage':coverage,'script_sha256':sha(__file__),'r05_sha256':MESH_INFO['sha256'] if MESH_INFO else None,'bbox_rd':list(REG_BBOX),'layers':rows,'completed':len(rows),'expected':DETAIL_TOTAL,'errors':errors,'backup':backup,'gdal':locals().get('version'),'free_bytes':shutil.disk_usage(REG_ROOT).free,'scope':'BGT pand/waterdeel raw records + active IDs and AHN5 DSM; no topology, cross-tile deduplication, masks, reconstruction or mesh acceptance'}
        with gzip.open(proof,'xt') as f:json.dump(report,f,allow_nan=False)
        need(backup_files([proof])=='PASS','Drive eindrapport niet bevestigd')
    except Exception as e:acquisition='INCONCLUSIVE';errors.append({'kind':'proof','error':str(e)})
    finally:
        if lock:lock.close()
    reg_set(state='success' if acquisition=='PASS' else 'error',step='Detailbronnen gereed' if acquisition=='PASS' else 'Bronverwerking onvolledig · hervatten',detail=f'{len(rows)}/{DETAIL_TOTAL} · brondekking {coverage} · '+(str(errors[0]) if errors else 'Geen uitvoerfouten')+(' · '+proof.name if proof else ''),done=len(rows),backup=backup)

def detail_start():
    with REG_LOCK:
        need(MESH_INFO is not None,'R05 regionale mesh ontbreekt');need(REG_JOB['state']!='busy','Verwerking loopt al');REG_JOB.update(state='busy',step='Detailbronnen voorbereiden',detail='Gebouwen, water en DSM',done=0,total=DETAIL_TOTAL,backup='NOT_RUN',started=time.time())
    threading.Thread(target=detail_worker,daemon=True).start()

def detail_init():
    mesh_init();reg_set(total=DETAIL_TOTAL,done=0,step='R06 detailbronnen · gereed voor start' if MESH_INFO else 'R05 preview ontbreekt',detail='BGT pand/waterdeel en AHN5 DSM; bestaande bronontvangsten worden hergebruikt bij hervatten',backup='NOT_RUN')
