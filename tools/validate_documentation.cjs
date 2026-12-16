#!/usr/bin/env node
"use strict";
// Local consistency checks. No external calls, no acceptance or promotion.
const fs=require("node:fs"),path=require("node:path"),crypto=require("node:crypto");
function validate(read,hash){
 const errors=[],need=(x,m)=>{if(!x)errors.push(m)},j=p=>JSON.parse(read(p));
 const status=read("docs/STATUS.md"),plan=read("docs/EXECUTION_PLAN.md"),handoff=read("docs/HANDOFF.md"),agents=read("AGENTS.md"),dec=read("docs/DECISIONS.md"),parallel=read("docs/PARALLEL_WORK.md"),mig=read("docs/MIGRATION.md"),history=read("docs/history/INDEX.md"),src=j("assets/SOURCES.json"),region=j("config/region_r01.json"),rel=j("config/browser_release.json");
 const field=k=>{const prefix="- "+k+": ",v=status.split(/\r?\n/).filter(l=>l.startsWith(prefix));need(v.length===1,"Unieke statuswaarde ontbreekt/dubbel: "+k);return v[0]?.slice(prefix.length).trim()||""};
 const milestone=field("Volgende mijlpaal"),active=field("Browserrelease"),version=field("Babylon.js"),reserve=field("Opslagreserve");
 const critical=[...plan.matchAll(/^### (R\d+(?:[A-Z]|\.\d+)?) — [^\r\n]*\(kritiek pad\)$/gm)];
 need(/^R\d+(?:[A-Z]|\.\d+)?$/.test(milestone)&&critical.length===1&&critical[0][1]===milestone,"Actuele mijlpaal verschilt van uniek kritiek pad");
 need(active===rel.revision,"Status en releasepointer verschillen");
 need(/^R\d+[A-Z]?$/.test(rel.revision)&&rel.path==="labs/babylon_geo_"+rel.revision.toLowerCase(),"Ongeldige release of pad");
 need(reserve===String(region.reserve_bytes)+" bytes"&&region.reserve_bytes>=30000000000,"Opslagreserve/status/config inconsistent");
 need(agents.includes("Minimaal 30 GB")&&dec.includes("minimaal 30 GB"),"Opslagbesluit ontbreekt");
 need(JSON.stringify(region.central_bbox)===JSON.stringify(src.orthophoto.bbox)&&region.central_bbox[2]-region.central_bbox[0]===7000&&region.central_bbox[3]-region.central_bbox[1]===7000&&region.epsg===src.orthophoto.epsg,"Wereldscope bronbasis/CRS verschilt");
 const allow=read("tools/browser_update/manager.py").match(/^FILES\s*=\s*\(([^)\r\n]+)\)/m),files=allow?[...allow[1].matchAll(/['"]([^'"]+)['"]/g)].map(m=>m[1]).sort():[];
 need(files.length>0&&JSON.stringify(files)===JSON.stringify(Object.keys(rel.files).sort()),"Releasebestanden verschillen van managerallowlist");
 if(/^labs\/babylon_geo_r\d+[a-z]?$/.test(rel.path)){
 const m=read(rel.path+"/serve.py").match(/\bVERSION\s*=\s*['"]([^'"]+)['"]/);
 need(!!m&&m[1]===version&&/^\d+\.\d+\.\d+$/.test(version),"Babylon-versie verschilt van actieve server");
 for(const n of files){if(!/^[A-Za-z0-9_.]+$/.test(n)||n==="."||n===".."){errors.push("Onveilig releasebestand "+n);continue}const expected=rel.files[n];need(typeof expected==="string"&&/^[a-f0-9]{64}$/.test(expected),"Ongeldige hash "+n);if(hash)need(hash(rel.path+"/"+n)===expected,"Releasehash wijkt af: "+n)}
 }
 for(const doc of [status,plan,handoff,parallel])for(const m of doc.matchAll(/\bSOURCES\.([a-z][a-z0-9_]+)/g)){if(m[1]!=="json")need(Object.prototype.hasOwnProperty.call(src,m[1]),"Onbekende bronentry "+m[1])}
 for(const e of [src.r07l_geographic_world?.evidence,src.source_recovery_r04?.archive,src.cleanup_r01?.report])need(!!e&&typeof e.drive_id==="string"&&e.drive_id.length>8&&/^[a-f0-9]{64}$/.test(e.sha256||"")&&Number.isInteger(e.bytes)&&e.bytes>0,"Herstelverwijzing onvolledig");
 need(read("README.md").includes("docs/PARALLEL_WORK.md")&&handoff.includes("PARALLEL_WORK.md")&&parallel.includes("Architectural Building Factory")&&parallel.includes("Facade & Lighting Lab"),"Werkverdeling ontbreekt");
 need(agents.includes("enige normatieve bron")&&dec.includes("representatieve gemiddelde stand")&&mig.includes("volledige migratieacceptatie"),"Documenthiërarchie/water/migratiebesluit ontbreekt");
 need(read("docs/PARALLEL_WORK_R01.md").includes("Niet langer een actuele uitvoeringsinstructie"),"Historische werkverdeling niet gemarkeerd");
 need(read("docs/CONSISTENCY_AUDIT_R01.md").includes("Historische audit"),"Historische audit niet gemarkeerd");
 const parent=src.documentation_consolidation_20261216?.parent_git;need(/^[a-f0-9]{40}$/.test(parent||"")&&history.includes(parent),"Vaste historiebron ontbreekt");
 need(status.length<=15000&&plan.length<=18000&&handoff.length<=4000,"Actuele documenten te groot; archiveer historische logs");
 return errors;
}

function selfTest(read,hash){
 const status=read("docs/STATUS.md"),rel=JSON.parse(read("config/browser_release.json"));
 const field=k=>status.split(/\r?\n/).find(l=>l.startsWith("- "+k+": ")).slice(k.length+4);
 const current=field("Volgende mijlpaal"),active=field("Browserrelease"),ver=field("Babylon.js");
 const other=[...read("docs/EXECUTION_PLAN.md").matchAll(/^### (R\d+(?:[A-Z]|\.\d+)?) — /gm)].map(m=>m[1]).find(x=>x!==current)||"R999";
 const replace=(p,a,b)=>{const s=read(p),v=s.replace(a,b);if(v===s)throw Error("Selftest fixture ontbreekt: "+p);return v};
 const cases=[
 ["docs/STATUS.md",replace("docs/STATUS.md","Browserrelease: "+active,"Browserrelease: R999"),"Status en releasepointer"],
 ["docs/STATUS.md",replace("docs/STATUS.md","Babylon.js: "+ver,"Babylon.js: 0.0.0"),"Babylon-versie"],
 ["docs/STATUS.md",replace("docs/STATUS.md","Volgende mijlpaal: "+current,"Volgende mijlpaal: "+other),"kritiek pad"],
 ["config/region_r01.json",JSON.stringify({...JSON.parse(read("config/region_r01.json")),reserve_bytes:29000000000}),"Opslagreserve"],
 ["config/region_r01.json",JSON.stringify({...JSON.parse(read("config/region_r01.json")),central_bbox:[0,0,1,1]}),"Wereldscope"],
 ["config/browser_release.json",JSON.stringify({...rel,files:{}}),"managerallowlist"],
 ["docs/STATUS.md",status+"\nSOURCES.nonexistent_test_entry\n","Onbekende bronentry"],
 ["assets/SOURCES.json",(()=>{const s=JSON.parse(read("assets/SOURCES.json"));s.source_recovery_r04.archive.sha256="bad";return JSON.stringify(s)})(),"Herstelverwijzing"],
 ["docs/PARALLEL_WORK_R01.md",replace("docs/PARALLEL_WORK_R01.md","Niet langer een actuele uitvoeringsinstructie","Actuele instructie"),"Historische werkverdeling"],
 ["docs/HANDOFF.md",read("docs/HANDOFF.md")+"x".repeat(5000),"Actuele documenten te groot"],
 ["docs/DECISIONS.md",replace("docs/DECISIONS.md","representatieve gemiddelde stand","onbekend"),"Documenthiërarchie/water"],
 ["docs/history/INDEX.md",replace("docs/history/INDEX.md",JSON.parse(read("assets/SOURCES.json")).documentation_consolidation_20261216.parent_git,"wrong").replaceAll(JSON.parse(read("assets/SOURCES.json")).documentation_consolidation_20261216.parent_git,"wrong"),"Vaste historiebron"]
 ];
 for(const [p,v,expected] of cases){
  const result=validate(k=>k===p?v:read(k),hash);
  if(!result.some(e=>e.includes(expected)))throw Error("Regressie niet gedetecteerd: "+p+" / "+expected);
 }
 const name=Object.keys(rel.files)[0],p=rel.path+"/"+name;
 if(!validate(read,k=>k===p?"0".repeat(64):hash(k)).some(e=>e.includes("Releasehash wijkt af: "+name)))throw Error("Hashregressie niet gedetecteerd");
 return cases.length+1;
}

module.exports={validate,selfTest};
if(require.main===module){
 const root=path.resolve(__dirname,".."),read=p=>fs.readFileSync(path.join(root,p),"utf8"),hash=p=>crypto.createHash("sha256").update(fs.readFileSync(path.join(root,p))).digest("hex");
 try{const errors=validate(read,hash);if(errors.length){for(const e of errors)console.error("PROJECT_FAIL:",e);process.exitCode=1;}else {console.log("PASS: structure, scope, release file hashes and source references (no native/Drive/semantic acceptance)");if(process.argv.includes("--self-test"))console.log("PASS: "+selfTest(read,hash)+" negative regression tests");}}catch(e){console.error("INCONCLUSIVE: documentation validation could not complete:",e.message);process.exitCode=2;}
}
