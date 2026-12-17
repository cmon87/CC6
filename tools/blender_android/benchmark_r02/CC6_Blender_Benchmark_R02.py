"""CC6 EEVEE progressive 4:3 benchmark. Native phone test only."""
import bpy, gpu, json, hashlib, time, random, math, traceback, struct, zlib, re
from datetime import datetime, timezone
from pathlib import Path
from mathutils import Vector

ROOT=Path('/storage/emulated/0/Download')
OUT=ROOT/('CC6_Blender_Benchmark_R02_'+datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
OUT.mkdir()
REPORT=OUT/'report.json'
PROGRESS=OUT/'progress.json'
if 'SESSION' in globals():
    p=Path(SESSION);p.write_text(json.dumps({'report':str(REPORT)}))
LIVE=dict(level=None,phase='STARTING',render_started_epoch=None,stats=None,samples_done=None,samples_total=None)
last_stats_write=0.0
def publish():
    try:
        tmp=PROGRESS.with_suffix('.tmp')
        tmp.write_text(json.dumps({**LIVE,'updated_epoch':time.time()}));tmp.replace(PROGRESS)
    except OSError: pass
def render_stats(stats):
    # RNA documents this callback as a string. Some builds/engines emit no sample counter.
    global last_stats_write
    try:
        raw=str(stats)
        match=re.search(r'(?:rendering|samples?)\s*[: ]?\s*(\d+)\s*/\s*(\d+)\s*(?:samples?)?',raw,re.I)
        if not match:
            match=re.search(r'\b(\d+)\s*/\s*(\d+)\s+samples?\b',raw,re.I)
        if match:
            done,total=map(int,match.groups())
            if total==LIVE.get('requested_samples') and 0<=done<=total:
                LIVE.update(samples_done=done,samples_total=total)
        LIVE['stats']=raw[-600:]
        now=time.monotonic()
        if now-last_stats_write>=1 or (LIVE.get('samples_done') is not None and LIVE.get('samples_done')==LIVE.get('samples_total')):
            publish();last_stats_write=now
    except Exception: pass
publish()

LEVELS=[
    ('01_baseline',720,540,32,1,6,False),
    ('02_medium',1280,960,64,1,6,False),
    ('03_high',1920,1440,128,2,8,False),
    ('04_2160p',2880,2160,256,2,12,False),
    ('05_4k',3840,2880,512,3,16,False),
    ('06_4k_ultra',3840,2880,1024,4,16,True)
]
R=dict(revision='Benchmark R02',utc=datetime.now(timezone.utc).isoformat(),
       blender=bpy.app.version_string,build=bpy.app.build_hash.decode(),
       gpu=gpu.platform.renderer_get(),backend=gpu.platform.backend_type_get(),
       script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
       scope='Same synthetic scene as Render R01, fixed camera; not CC6 production load',
       levels=[dict(name=n,resolution=[w,h],samples=s,shadow_rays=r,shadow_steps=t,raytracing=rt,status='NOT_RUN') for n,w,h,s,r,t,rt in LEVELS],
       completed=False,status='INCONCLUSIVE',visual_acceptance='NOT_RUN',
       stop_policy=dict(battery_c=43,minimum_available_ram_mib_4k=1536,previous_frame_seconds=600,total_seconds=1800))
def save():
    p=OUT/'report.tmp';p.write_text(json.dumps(R,indent=2));p.replace(REPORT)
save()

def material(name,color,roughness=.7,emission=None):
    m=bpy.data.materials.new(name)
    m.diffuse_color=(*color,1)
    m.use_nodes=True
    p=next(n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    p.inputs['Base Color'].default_value=(*color,1)
    p.inputs['Roughness'].default_value=roughness
    if emission:
        c,strength=emission
        p.inputs['Emission Color'].default_value=(*c,1)
        p.inputs['Emission Strength'].default_value=strength
    return m

def cube(name,location,scale,mat):
    bpy.ops.mesh.primitive_cube_add(size=1,location=location)
    o=bpy.context.object
    o.name=name
    o.dimensions=scale
    o.data.materials.append(mat)
    return o

def aim(o,target):
    o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()

def lamp(scene,name,kind,loc,energy,color,target=None):
    d=bpy.data.lights.new(name,kind); d.energy=energy; d.color=color
    o=bpy.data.objects.new(name,d); scene.collection.objects.link(o); o.location=loc
    if target is not None: aim(o,target)
    return o

def build(scene):
    rng=random.Random(6001)
    snow=material('CC6 snow',(.76,.80,.85),.86)
    asphalt=material('CC6 wet road',(.045,.055,.07),.38)
    roof=material('CC6 roof',(.30,.34,.40))
    facades=[material('CC6 facade '+str(i),c) for i,c in enumerate(
        [(.28,.29,.32),(.44,.40,.34),(.23,.27,.32),(.36,.34,.29)])]
    glow=material('CC6 warm windows',(.54,.29,.10),.35,((1,.50,.16),3.0))
    cold=material('CC6 cold windows',(.17,.28,.40),.4,((.35,.58,1),2.0))
    pole=material('CC6 metal',(.09,.10,.12),.55)
    cube('Snow ground',(0,0,-.22),(100,100,.4),snow)
    cube('Central road',(0,0,.005),(8,86,.04),asphalt)
    cube('Cross road',(0,0,.012),(92,6,.05),asphalt)
    vertices=[]; faces=[]; mids=[]
    def quad(points,mi):
        a=len(vertices);vertices.extend(points);faces.append(tuple(range(a,a+4)));mids.append(mi)
    for x in (-34,-22,-12,12,22,34):
        for y in (-31,-18,14,28):
            w=rng.uniform(6,9); dep=rng.uniform(7,10); floors=rng.randint(2,5); h=floors*2.7
            cube('House',(x,y,h/2),(w,dep,h),rng.choice(facades))
            cube('Snow roof',(x,y,h+.09),(w+.12,dep+.12,.18),snow)
            # Window quads are batched into a single mesh. Position slightly outside walls.
            for k in range(floors):
                z=1.5+k*2.7
                for j in range(3):
                    a=x+(j-1)*w/3
                    for yside in (y-dep/2-.025,y+dep/2+.025):
                        if rng.random()<.54:
                            quad([(a-.65,yside,z-.45),(a+.65,yside,z-.45),(a+.65,yside,z+.45),(a-.65,yside,z+.45)],rng.randrange(2))
                for j in range(3):
                    a=y+(j-1)*dep/3
                    for xside in (x-w/2-.025,x+w/2+.025):
                        if rng.random()<.54:
                            quad([(xside,a-.65,z-.45),(xside,a+.65,z-.45),(xside,a+.65,z+.45),(xside,a-.65,z+.45)],rng.randrange(2))
    mesh=bpy.data.meshes.new('Batched windows')
    mesh.from_pydata(vertices,[],faces);mesh.update()
    mesh.materials.append(glow);mesh.materials.append(cold)
    for poly,mi in zip(mesh.polygons,mids): poly.material_index=mi
    obj=bpy.data.objects.new('Batched emissive windows',mesh);scene.collection.objects.link(obj)
    for x,y in [(-5,-21),(5,-9),(-5,9),(5,23)]:
        cube('Lamp pole',(x,y,2.4),(.12,.12,4.8),pole)
        cube('Lamp head',(x,y,4.8),(.65,.35,.15),glow)
        light=lamp(scene,'Street light','POINT',(x,y,4.65),420,(1,.55,.24))
        light.data.shadow_soft_size=.35
    moon=lamp(scene,'Moon','SUN',(0,0,20),.65,(.55,.68,1),(10,15,0))
    moon.data.angle=math.radians(1.0)
    world=bpy.data.worlds.new('CC6 night sky');world.use_nodes=True
    bg=next(n for n in world.node_tree.nodes if n.type=='BACKGROUND')
    bg.inputs['Color'].default_value=(.025,.045,.085,1)
    bg.inputs['Strength'].default_value=.22
    scene.world=world
    cam=bpy.data.objects.new('Film camera',bpy.data.cameras.new('Film camera'))
    scene.collection.objects.link(cam);scene.camera=cam;cam.data.lens=36
    return cam,len(faces)


def telemetry():
    data={}
    try:
        sample=json.loads(Path(TELEMETRY).read_text())
        data['battery']=sample
        data['battery_age_seconds']=round(time.time()-sample['epoch'],2)
    except Exception: data['battery']={'status':'NOT_RUN'}
    try:
        line=next(l for l in Path('/proc/meminfo').read_text().splitlines() if l.startswith('MemAvailable:'))
        data['ram_available_mib']=round(int(line.split()[1])/1024,1)
    except Exception: pass
    return data

def stop_reason(w,elapsed,previous):
    t=telemetry()
    s=t.get('battery',{})
    if t.get('battery_age_seconds',999)<=90 and s.get('status')=='PASS':
        temp=s.get('data',{}).get('temperature')
        if isinstance(temp,(int,float)) and temp>=43:
            return 'Conservative battery temperature limit reached: '+str(temp),t
    if w>=3840 and t.get('ram_available_mib',99999)<1536:
        return 'Available system RAM below benchmark limit',t
    if elapsed>=1800 or (previous is not None and previous>=600):
        return 'Time budget reached before next level',t
    return None,t

def verify_png(path,expected):
    # CRC check every PNG chunk, parse IHDR and hash the exact file; no full float pixel copy at 4K.
    h=hashlib.sha256(); size=path.stat().st_size
    with path.open('rb') as f:
        signature=f.read(8);h.update(signature)
        if signature!=b'\x89PNG\r\n\x1a\n': raise RuntimeError('Invalid PNG')
        dimensions=None; end=False; idat=0
        while True:
            head=f.read(8)
            if not head: break
            if len(head)!=8: raise RuntimeError('Truncated PNG chunk header')
            h.update(head);length,kind=struct.unpack('>I4s',head)
            crc=zlib.crc32(kind);remain=length;first=b''
            while remain:
                b=f.read(min(remain,1024*1024))
                if not b: raise RuntimeError('Truncated PNG chunk')
                if kind==b'IHDR': first+=b
                h.update(b);crc=zlib.crc32(b,crc);remain-=len(b)
            check=f.read(4);h.update(check)
            if len(check)!=4 or struct.unpack('>I',check)[0]!=(crc&0xffffffff): raise RuntimeError('PNG CRC mismatch')
            if kind==b'IHDR': dimensions=struct.unpack_from('>II',first)
            if kind==b'IDAT': idat+=length
            if kind==b'IEND': end=True;break
        if f.read(1): raise RuntimeError('Unexpected trailing PNG data')
    if dimensions!=tuple(expected) or not end or idat<100: raise RuntimeError('PNG dimensions/content invalid')
    return dict(file=path.name,size=list(dimensions),bytes=size,sha256=h.hexdigest(),png_crc='PASS')

def configure(scene,s,r,t,rt):
    e=getattr(scene,'eevee',None)
    if e is None or not hasattr(e,'taa_render_samples'): raise RuntimeError('EEVEE sample count not configurable')
    result={}
    for prop,value in [('taa_render_samples',s),('shadow_ray_count',r),('shadow_step_count',t),('use_raytracing',rt)]:
        try:
            if not hasattr(e,prop): raise AttributeError(prop)
            setattr(e,prop,value);actual=getattr(e,prop)
            result[prop]=dict(requested=value,actual=actual,status='PASS' if actual==value else 'INCONCLUSIVE')
        except Exception as exc:
            result[prop]=dict(requested=value,status='NOT_RUN',reason=str(exc))
    if result['taa_render_samples']['status']!='PASS': raise RuntimeError('Requested sample count not applied')
    # At ultra, request full-resolution screen tracing where supported.
    if rt:
        try:
            opts=e.ray_tracing_options
            opts.resolution_scale='1'
            result['raytrace_resolution_scale']=dict(requested='1',actual=opts.resolution_scale,status='PASS' if opts.resolution_scale=='1' else 'INCONCLUSIVE')
        except Exception as exc: result['raytrace_resolution_scale']=dict(status='NOT_RUN',reason=str(exc))
        try:
            e.ray_tracing_method='SCREEN'
            result['raytrace_method']=dict(actual=e.ray_tracing_method,status='PASS' if e.ray_tracing_method=='SCREEN' else 'INCONCLUSIVE')
        except Exception as exc: result['raytrace_method']=dict(status='NOT_RUN',reason=str(exc))
    return result

def supersample(path):
    # Preserve 4K master: native Blender image resampling produces 2x linear supersampled final.
    image=bpy.data.images.load(str(path),check_existing=False)
    try:
        image.scale(1920,1440)
        dst=OUT/'06_supersampled_1920x1440.png'
        image.filepath_raw=str(dst);image.file_format='PNG';image.save()
        return dict(status='PASS',factor_linear=2,source=path.name,
                    filter='Blender Image.scale (implementation-defined resampling)',**verify_png(dst,(1920,1440)))
    finally: bpy.data.images.remove(image)

window=bpy.context.window
if window is None:
    R['error']='No visible Blender window';R['completed']=True;save();raise RuntimeError(R['error'])
original=window.scene
collections=('objects','meshes','materials','images','cameras','worlds','scenes','collections','lights','node_groups','textures')
before={n:{o.as_pointer() for o in getattr(bpy.data,n)} for n in collections}
start=time.monotonic();previous=None
handler_installed=False
try:
    bpy.app.handlers.render_stats.append(render_stats)
    handler_installed=True
except Exception: pass
R['live_stats_handler']='ATTACHED' if handler_installed else 'NOT_RUN'

try:
    scene=bpy.data.scenes.new('CC6_Benchmark_R02');window.scene=scene
    if bpy.context.scene!=scene: raise RuntimeError('Could not isolate scene')
    available={e.identifier for e in scene.render.bl_rna.properties['engine'].enum_items}
    scene.render.engine=next(e for e in ('BLENDER_EEVEE','BLENDER_EEVEE_NEXT') if e in available)
    scene.render.fps=25;scene.render.fps_base=1;scene.render.resolution_percentage=100
    scene.render.film_transparent=False;scene.render.image_settings.file_format='PNG'
    scene.render.image_settings.color_mode='RGB';scene.render.image_settings.color_depth='8'
    scene.render.use_file_extension=True
    cam,windows=build(scene);scene.frame_set(1);cam.location=(32,-42,27);aim(cam,(0,3,4))
    bpy.context.view_layer.update()
    R['scene']=dict(engine=scene.render.engine,objects=len(scene.objects),window_quads=windows,camera=list(cam.location),lens=cam.data.lens)
    for i,(name,w,h,s,r,t,rt) in enumerate(LEVELS):
        row=R['levels'][i];reason,measurement=stop_reason(w,time.monotonic()-start,previous)
        row['before']=measurement
        if reason:
            R['stop_reason']=reason;save();break
        row['status']='INCONCLUSIVE';row['phase']='RENDERING'
        row['render_started_epoch']=time.time()
        LIVE.update(level=i+1,name=name,resolution=[w,h],requested_samples=s,
                    phase='RENDERING',render_started_epoch=row['render_started_epoch'],
                    stats=None,samples_done=None,samples_total=None)
        last_stats_write=0.0;publish()
        row['actual_settings']=configure(scene,s,r,t,rt)
        scene.render.resolution_x=w;scene.render.resolution_y=h
        f=OUT/(name+'.png');scene.render.filepath=str(f)
        save();print('CC6 benchmark',i+1,'/ 6',w,h,s,'samples',flush=True)
        ts=time.monotonic();op=bpy.ops.render.render(write_still=True);previous=time.monotonic()-ts
        row['seconds']=round(previous,3);row['after']=telemetry()
        LIVE.update(phase='VERIFYING');publish()
        if 'FINISHED' not in op or not f.is_file(): raise RuntimeError('Render incomplete: '+name)
        row['image']=verify_png(f,(w,h));row['status']='PASS';row['phase']='DONE';save();LIVE.update(phase='DONE');publish()
    if all(row['status']=='PASS' for row in R['levels']):
        reason,measurement=stop_reason(3840,time.monotonic()-start,previous)
        if reason: R['supersampling']=dict(status='NOT_RUN',reason=reason)
        else:
            R['supersampling']=dict(status='INCONCLUSIVE');save();LIVE.update(phase='SUPERSAMPLING');publish()
            R['supersampling']=supersample(OUT/'06_4k_ultra.png')
        all_settings=all(v['status']=='PASS' for row in R['levels'] for v in row['actual_settings'].values())
        R['quality_settings_status']='PASS' if all_settings else 'INCONCLUSIVE'
        R['status']='PASS' if R['supersampling']['status']=='PASS' and all_settings else 'INCONCLUSIVE'
except Exception:
    R['error']=traceback.format_exc()
finally:
    if handler_installed:
        try: bpy.app.handlers.render_stats.remove(render_stats)
        except Exception: pass
    LIVE.update(phase='CLEANUP');publish()
    try:
        window.scene=original
        ids=[o for n in collections for o in getattr(bpy.data,n) if o.as_pointer() not in before[n]]
        bpy.data.batch_remove(ids=ids)
        if window.scene!=original: raise RuntimeError('Original scene not restored')
        R['cleanup']='PASS'
    except Exception: R['cleanup']='INCONCLUSIVE';R['cleanup_error']=traceback.format_exc()
    R['elapsed_seconds']=round(time.monotonic()-start,3);R['completed']=True
    save();LIVE.update(phase='COMPLETE');publish();print('CC6 benchmark report:',REPORT,flush=True)
