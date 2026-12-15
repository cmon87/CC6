#!/usr/bin/env python3
"""Bounded AHN5 pilot retrieval; no production import or source overwrite."""
import datetime, gzip, hashlib, json, os, pathlib, shutil, subprocess, sys, urllib.parse, urllib.request, uuid, xml.etree.ElementTree as ET

ROOT = pathlib.Path('/storage/emulated/0/Documents/CC6')
BBOX = (116487, 484087, 116987, 484587)
SERVICES = {'DTM': 'https://api.ellipsis-drive.com/v3/ogc/wcs/51e11c02-1065-463d-a0b0-263d80293b16', 'DSM': 'https://api.ellipsis-drive.com/v3/ogc/wcs/a4a8a27b-e36e-4dd5-a75b-f7b6c18d33ec'}
RESERVE = 30_000_000_000

def need(ok, msg):
    if not ok: raise ValueError(msg)

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()

def run(args, timeout=120):
    p = subprocess.run(args, capture_output=True, text=True, timeout=timeout, env={**os.environ,'GDAL_PAM_ENABLED':'NO','GDAL_CACHEMAX':'128','LC_ALL':'C'})
    need(p.returncode == 0, f'{args[0]} rc={p.returncode}: {p.stderr[-1000:]}')
    return p.stdout

def get(url, params, dest, cap):
    q = url + '?' + urllib.parse.urlencode(params)
    with urllib.request.urlopen(urllib.request.Request(q, headers={'User-Agent':'CC6 regional pilot/1'}), timeout=45) as r, dest.open('xb') as f:
        total=0
        while True:
            data=r.read(65536)
            if not data: break
            total+=len(data); need(total<=cap, 'Response too large'); f.write(data)
    return q

def coverage_id(data):
    doc=ET.fromstring(data)
    need(doc.tag.split('}')[-1]=='WCS_Capabilities' and doc.attrib.get('version')=='1.0.0', 'Unsupported WCS capabilities/version')
    names=[]
    for node in doc.iter():
        if node.tag.split('}')[-1]=='CoverageOfferingBrief':
            names.extend(c.text.strip() for c in node if c.tag.split('}')[-1]=='name' and c.text)
    names=list(dict.fromkeys(names)); need(len(names)==1, f'Ambiguous coverage: {names}')
    return names[0]

def validate(j):
    need(j.get('driverShortName')=='GTiff' and j.get('size')==[1000,1000], 'Unexpected raster format/size')
    gt=j.get('geoTransform',[]); expected=[BBOX[0],.5,0,BBOX[3],0,-.5]
    need(len(gt)==6 and all(abs(a-b)<1e-6 for a,b in zip(gt,expected)), 'Unexpected grid')
    wkt=j.get('coordinateSystem',{}).get('wkt',''); need('28992' in wkt or '7415' in wkt, 'RD CRS not identified')
    bs=j.get('bands',[]); need(len(bs)==1 and bs[0].get('type') in ('Float32','Float64'), 'Unexpected height band')
    b=bs[0]; need(type(b.get('checksum')) is int and 'minimum' in b and 'maximum' in b, 'No valid height samples')
    pct=float(b.get('metadata',{}).get('',{}).get('STATISTICS_VALID_PERCENT',-1)); need(0<pct<=100, 'Missing or empty valid coverage')
    need(-100<=b['minimum']<=b['maximum']<=1000, 'Height values outside broad diagnostic range')
    return {'geotransform':gt,'wkt':wkt,'type':b['type'],'checksum':b['checksum'],'nodata':b.get('noDataValue'),'valid_percent':pct,'min_m':b['minimum'],'max_m':b['maximum']}

def upload(p, remote):
    run(['rclone','copyto',str(p),remote,'--immutable','--contimeout','15s','--timeout','60s','--retries','1'],180)
    m=json.loads(run(['rclone','lsjson',remote,'--stat','--hash','--timeout','60s','--retries','1']))
    hashes={k.lower():v for k,v in m.get('Hashes',{}).items()};need(m['Size']==p.stat().st_size and hashes.get('md5')==hashlib.md5(p.read_bytes()).hexdigest(),'Backup mismatch')

def main():
    need(os.environ.get('CC6_SCRIPT_REF'),'Pinned Git ref required')
    need(shutil.disk_usage(ROOT).free>=RESERVE+256*1024*1024,'Insufficient reserve')
    need(all(shutil.which(x) for x in ('gdalinfo','rclone')),'Missing CLI')
    stamp=datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]
    dest=ROOT/'geodata'/'AHN5_PILOT'/stamp;dest.mkdir(parents=True,exist_ok=False)
    report={'schema':1,'stage':'ahn5-pilot-source','status':'INCONCLUSIVE','git_ref':os.environ['CC6_SCRIPT_REF'],'script_sha256':sha(pathlib.Path(__file__)),'bbox_rd':BBOX,'pixel_m':.5,'source_version':'AHN5','source_attribution':'Actueel Hoogtebestand Nederland (AHN)','vertical_reference_source':'https://www.ahn.nl/dataroom','gdal':run(['gdalinfo','--version']).strip(),'layers':{},'errors':[]}
    for kind,url in SERVICES.items():
        print('AHN5',kind,flush=True); rec={'service':url,'status':'INCONCLUSIVE'};report['layers'][kind]=rec
        try:
            cap=dest/(kind+'_capabilities.xml');rec['capabilities_url']=get(url,{'service':'WCS','request':'GetCapabilities','version':'1.0.0'},cap,2_000_000);rec['capabilities_sha256']=sha(cap)
            cid=coverage_id(cap.read_bytes());rec['coverage_id']=cid
            p=dest/(kind+'.tif');rec['url']=get(url,{'service':'WCS','version':'1.0.0','request':'GetCoverage','coverage':cid,'crs':'EPSG:28992','response_crs':'EPSG:28992','bbox':','.join(map(str,BBOX)),'width':1000,'height':1000,'format':'GeoTIFF'},p,32_000_000)
            rec.update(validate(json.loads(run(['gdalinfo','-json','-stats','-checksum',str(p)]))))
            rec.update(path=str(p.relative_to(ROOT)),bytes=p.stat().st_size,sha256=sha(p))
            for f in (cap,p): upload(f,'drive:CC6/backup/'+str(f.relative_to(ROOT)))
            rec['backup']='PASS';rec['status']='PASS';print(kind,'PASS',rec['valid_percent'],'percent valid',flush=True)
        except Exception as e:
            report['errors'].append(kind+': '+str(e));print('HOLD',kind,e,flush=True)
    report['free_bytes']=shutil.disk_usage(ROOT).free
    if not report['errors'] and report['free_bytes']>=RESERVE: report['status']='PASS'
    proof=ROOT/'evidence'/('CC6_AHN_PROBE_R01_'+stamp+'.json.gz')
    with gzip.open(proof,'xt',encoding='utf-8') as f:json.dump(report,f,ensure_ascii=False)
    upload(proof,'drive:CC6/evidence/'+proof.name);print('Report',proof,report['status'],flush=True)
    return 0 if report['status']=='PASS' else 1

if __name__=='__main__':
    try: sys.exit(main())
    except Exception as e: print('HOLD',e,file=sys.stderr,flush=True);sys.exit(1)
