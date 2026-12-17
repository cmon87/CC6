"""Isolated Android EEVEE film capability probe; no production scene is edited."""
import bpy, gpu, json, hashlib, time, random, math, traceback
from datetime import datetime, timezone
from pathlib import Path
from mathutils import Vector
from array import array

ROOT = Path('/storage/emulated/0/Download')
OUT = ROOT / ('CC6_Blender_Render_R01_' + datetime.now().strftime('%Y%m%d_%H%M%S_%f'))
OUT.mkdir()
REPORT = OUT / 'report.json'
R = dict(revision='Render R01', utc=datetime.now(timezone.utc).isoformat(),
         blender=bpy.app.version_string, build=bpy.app.build_hash.decode(),
         gpu=gpu.platform.renderer_get(), backend=gpu.platform.backend_type_get(),
         script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
         scope='Synthetic night city; not CC6 production assets or Babylon WebGPU',
         frames=[], completed=False, status='INCONCLUSIVE', visual_acceptance='NOT_RUN')
def save():
    p=OUT/'report.tmp'
    p.write_text(json.dumps(R,indent=2),encoding='utf-8')
    p.replace(REPORT)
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

def pixels(path):
    img=bpy.data.images.load(str(path),check_existing=False)
    try:
        w,h=img.size
        if (w,h)!=(720,540): raise RuntimeError('Frame dimensions wrong: '+str((w,h)))
        a=array('f',[0])*(w*h*4); img.pixels.foreach_get(a)
        # Sparse samples avoid expensive Python pixel loops on Android.
        values=[sum(a[i:i+3])/3 for i in range(0,len(a),4*17)]
        finite=all(math.isfinite(v) for v in values)
        contrast=max(values)-min(values)
        if not finite or contrast<.05: raise RuntimeError('Blank or invalid render')
        return dict(size=[w,h],sample_luminance_range=[min(values),max(values)],
                    sample_luminance_mean=sum(values)/len(values),
                    bytes=path.stat().st_size,sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    finally: bpy.data.images.remove(img)

window=bpy.context.window
if window is None:
    R['error']='No visible Blender window';R['completed']=True;save()
    raise RuntimeError(R['error'])
original=window.scene
collections=('objects','meshes','materials','images','cameras','worlds','scenes','collections','lights','node_groups','textures')
before={n:{o.as_pointer() for o in getattr(bpy.data,n)} for n in collections}
start=time.monotonic()
try:
    scene=bpy.data.scenes.new('CC6_Render_R01')
    window.scene=scene
    if bpy.context.scene!=scene: raise RuntimeError('Could not isolate scene')
    engines={e.identifier for e in scene.render.bl_rna.properties['engine'].enum_items}
    scene.render.engine=next(e for e in ('BLENDER_EEVEE','BLENDER_EEVEE_NEXT') if e in engines)
    scene.render.resolution_x=720;scene.render.resolution_y=540
    scene.render.resolution_percentage=100
    scene.render.fps=25;scene.render.fps_base=1
    scene.render.film_transparent=False
    scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGB'
    scene.render.image_settings.color_depth='8'
    scene.render.use_file_extension=True
    sample_setting='engine default'
    eevee=getattr(scene,'eevee',None)
    if eevee is not None and hasattr(eevee,'taa_render_samples'):
        eevee.taa_render_samples=32;sample_setting=eevee.taa_render_samples
    cam,windows=build(scene)
    R['settings']=dict(engine=scene.render.engine,resolution=[720,540],aspect='4:3 square pixels',
                       fps=25,samples=sample_setting,objects=len(scene.objects),window_quads=windows)
    R['status']='INCONCLUSIVE';save()
    # Discrete camera positions provide a functional sequence, not a continuous movie benchmark.
    for i,loc in enumerate([(32,-42,27),(29,-38,24),(26,-34,21)],1):
        scene.frame_set(i);cam.location=loc;aim(cam,(0,3,4))
        bpy.context.view_layer.update()
        f=OUT/('frame_%03d.png'%i);scene.render.filepath=str(f)
        print('CC6: rendering frame',i,'of 3',flush=True)
        started=time.monotonic()
        result=bpy.ops.render.render(write_still=True)
        elapsed=time.monotonic()-started
        if 'FINISHED' not in result or not f.is_file(): raise RuntimeError('Frame not saved')
        info=pixels(f)
        R['frames'].append(dict(frame=i,file=f.name,seconds=round(elapsed,3),status='PASS',**info))
        save()
    if len({f['sha256'] for f in R['frames']})!=3: raise RuntimeError('Frames were not distinct')
    R['status']='PASS'
except Exception:
    R['error']=traceback.format_exc()
finally:
    try:
        window.scene=original
        ids=[o for n in collections for o in getattr(bpy.data,n) if o.as_pointer() not in before[n]]
        bpy.data.batch_remove(ids=ids)
        if window.scene!=original: raise RuntimeError('Original scene not restored')
        R['cleanup']='PASS'
    except Exception:
        R['cleanup']='INCONCLUSIVE';R['cleanup_error']=traceback.format_exc()
    R['elapsed_seconds']=round(time.monotonic()-start,3)
    R['completed']=True;save()
    print('CC6 render report:',REPORT,flush=True)
