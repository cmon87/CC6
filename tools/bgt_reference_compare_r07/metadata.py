#!/usr/bin/env python3
import json,gzip,sys,collections as C,pathlib as P,zipfile,hashlib
from bgt_compare_r07 import ogc,active,time,sha,need,KINDS

def run(root,dir,audit_zip,output):
    with zipfile.ZipFile(audit_zip) as z:audit=json.loads(z.read('CC6_BGT_AUDIT_R07.json'))
    exp={(r['tile'],r['kind']):r['sha256'] for r in audit['layer_results']}; seen=set();old={k:{} for k in KINDS}
    for f in root.rglob('*.gz'):
        raw=f.read_bytes();d=json.loads(gzip.decompress(raw));k=d['kind'];key=('_'.join(map(str,d['bbox_rd'][:2])),k);need(key not in seen and sha(raw)==exp[key],'audited payload mismatch');seen.add(key)
        for feat in d['features']:
            p=ogc(feat)
            if active(p):old[k][p['id']]=p
    need(seen==set(exp),'missing tiles');out={}
    for k in KINDS:
        ids=json.loads((dir/(k+'_ids.json')).read_text());ref=ids['current_reference'];need(set(old[k])==set(ref)==set(audit['active_ids'][k]),'different ID sets');dif=[];counts=C.Counter()
        for i,p in old[k].items():
            q=ref[i].copy()
            for field in ('registration','publication','end','termination'):q[field]=time(q[field])
            attrs={x:[p[x],q[x]] for x in ('registration','publication','end','termination','status','plus_status','level') if p[x]!=q[x]}
            if attrs:dif.append({'id':i,'attributes':attrs});counts.update(attrs.keys())
        out[k]={'matched_ids':len(ref),'attribute_differences':dict(counts),'differences':dif};print(k,len(ref),'metadata diff',dict(counts),'sample',dif[:2],flush=True)
    output.write_text(json.dumps(out,indent=2,ensure_ascii=False))
if __name__=='__main__':run(*map(P.Path,sys.argv[1:5]))
