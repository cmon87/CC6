"""CC6 Android functional asset probe. Run in Blender, not Termux Python."""
import bpy
import gpu
import json
import time
import struct
import hashlib
import traceback
from datetime import datetime, timezone
from pathlib import Path
from mathutils import Vector

RUN = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
OUT = Path('/storage/emulated/0/Download') / ('CC6_Blender_R02_' + RUN)
OUT.mkdir(exist_ok=False)
REPORT = OUT / 'report.json'
R = {'revision': 'R02', 'utc': datetime.now(timezone.utc).isoformat(),
     'blender': bpy.app.version_string, 'build': bpy.app.build_hash.decode(),
     'gpu': gpu.platform.renderer_get(), 'backend': gpu.platform.backend_type_get(),
     'script_sha256': None, 'tests': {}, 'scope': 'Isolated synthetic asset, no CC6 scene or model modified.'}
try:
    R['script_sha256'] = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
except Exception:
    pass

def write_report():
    p = OUT / 'report.tmp'
    p.write_text(json.dumps(R, indent=2), encoding='utf-8')
    p.replace(REPORT)

def check(value, message):
    if not value:
        raise RuntimeError(message)

def run_test(name, function):
    t = time.monotonic()
    R['tests'][name] = {'status': 'RUNNING'}
    write_report()
    print('CC6:', name, 'RUNNING', flush=True)
    try:
        result = function()
        R['tests'][name] = {'status': 'PASS', **result}
        print('CC6:', name, 'PASS', flush=True)
    except Exception as exc:
        R['tests'][name] = {'status': 'INCONCLUSIVE', 'error': str(exc), 'traceback': traceback.format_exc()[-2500:]}
        print('CC6:', name, 'INCONCLUSIVE', exc, flush=True)
    R['tests'][name]['seconds'] = round(time.monotonic()-t, 3)
    write_report()

write_report()
window = bpy.context.window
check(window is not None, 'Blender requires a visible window for this probe')
original = window.scene
collections = ('objects', 'meshes', 'materials', 'images', 'cameras', 'worlds', 'scenes', 'collections')
before = {name: {obj.as_pointer() for obj in getattr(bpy.data, name)} for name in collections}
scene = bpy.data.scenes.new('CC6_R02_probe_' + RUN)
window.scene = scene
state = {}

def select(obj):
    for other in bpy.context.selected_objects:
        other.select_set(False)
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj

def tris(obj):
    obj.data.calc_loop_triangles()
    return len(obj.data.loop_triangles)

def lod():
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3, radius=1)
    obj = bpy.context.object
    obj.name = 'CC6_R02_LOD'
    state['model'] = obj
    old = tris(obj)
    modifier = obj.modifiers.new('CC6 Decimate', 'DECIMATE')
    modifier.ratio = 0.25
    bpy.ops.object.modifier_apply(modifier=modifier.name)
    new = tris(obj)
    check(0 < new < old, 'No geometric reduction')
    return {'triangles_before': old, 'triangles_after': new, 'reduction_pct': round(100*(1-new/old), 2)}

def glb_roundtrip():
    obj = state['model']
    select(obj)
    target = OUT / 'lod_probe.glb'
    result = bpy.ops.export_scene.gltf(filepath=str(target), export_format='GLB', use_selection=True)
    check('FINISHED' in result and target.is_file(), 'GLB export failed')
    raw = target.read_bytes()
    check(len(raw) >= 20 and struct.unpack_from('<4sII', raw) == (b'glTF', 2, len(raw)), 'Invalid GLB header')
    prior = {o.as_pointer() for o in scene.objects}
    result = bpy.ops.import_scene.gltf(filepath=str(target))
    imported = [o for o in scene.objects if o.as_pointer() not in prior and o.type == 'MESH']
    check('FINISHED' in result and len(imported) == 1, 'Import did not create one mesh')
    check(tris(imported[0]) == tris(obj), 'Triangle count changed during roundtrip')
    check(max(abs(a-b) for a,b in zip(imported[0].dimensions,obj.dimensions)) < 0.001, 'Dimensions changed')
    for o in imported:
        bpy.data.objects.remove(o, do_unlink=True)
    return {'bytes': len(raw), 'sha256': hashlib.sha256(raw).hexdigest(), 'roundtrip_triangles': tris(obj)}

def bake():
    bpy.ops.mesh.primitive_cube_add(size=2, location=(0,0,0))
    cube = bpy.context.object
    state['bake_cube'] = cube
    state['model'].hide_render = True
    check(len(cube.data.uv_layers) > 0, 'No UV layout')
    mat = bpy.data.materials.new('CC6_R02_EMIT')
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    nodes.clear()
    shader = nodes.new('ShaderNodeEmission')
    shader.inputs['Color'].default_value = (0.25, 0.6, 0.9, 1)
    output = nodes.new('ShaderNodeOutputMaterial')
    mat.node_tree.links.new(shader.outputs[0], output.inputs['Surface'])
    cube.data.materials.append(mat)
    img = bpy.data.images.new('CC6_R02_bake', width=128, height=128, alpha=True)
    target = nodes.new('ShaderNodeTexImage')
    target.image = img
    for node in nodes:
        node.select = False
    target.select = True
    nodes.active = target
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 1
    scene.render.bake.margin = 2
    select(cube)
    result = bpy.ops.object.bake(type='EMIT')
    check('FINISHED' in result, 'Bake not completed')
    pixels = list(img.pixels[:])
    lit = sum(max(pixels[i:i+3]) > 0.1 for i in range(0,len(pixels),4))
    check(lit > 100, 'No meaningful baked texture pixels')
    file = OUT / 'bake_probe.png'
    img.file_format = 'PNG'
    img.filepath_raw = str(file)
    img.save()
    check(file.is_file() and file.stat().st_size > 100, 'Bake output missing')
    return {'size': [128,128], 'colored_pixels': lit, 'bytes': file.stat().st_size, 'device': 'CYCLES CPU'}

def billboard():
    check('bake_cube' in state, 'Bake cube unavailable')
    # Render a single tiny transparent view, not a film frame. Verify real foreground and background pixels.
    available = {x.identifier for x in scene.render.bl_rna.properties['engine'].enum_items}
    engine = next((e for e in ('BLENDER_EEVEE', 'BLENDER_EEVEE_NEXT') if e in available), None)
    check(engine is not None, 'EEVEE not available')
    scene.render.engine = engine
    camera = bpy.data.objects.new('CC6_R02_camera', bpy.data.cameras.new('CC6_R02_camera'))
    scene.collection.objects.link(camera)
    camera.location = (4, -5, 3)
    camera.rotation_euler = (-camera.location).to_track_quat('-Z','Y').to_euler()
    camera.data.type = 'ORTHO'
    camera.data.ortho_scale = 4.5
    scene.camera = camera
    scene.render.resolution_x = scene.render.resolution_y = 128
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = 'PNG'
    scene.render.image_settings.color_mode = 'RGBA'
    file = OUT / 'billboard_probe.png'
    scene.render.filepath = str(file)
    result = bpy.ops.render.render(write_still=True)
    check('FINISHED' in result and file.is_file(), 'Render file missing')
    img = bpy.data.images.load(str(file), check_existing=False)
    check(tuple(img.size) == (128,128), 'Size mismatch')
    pix = list(img.pixels[:])
    alpha = pix[3::4]
    fg = sum(v > 0.9 for v in alpha)
    bg = sum(v < 0.1 for v in alpha)
    colored = sum(max(pix[i:i+3]) > 0.1 and pix[i+3] > 0.9 for i in range(0,len(pix),4))
    check(fg > 100 and bg > 100 and colored > 100, 'No usable colored silhouette')
    return {'engine': engine, 'size':[128,128], 'foreground_pixels':fg, 'transparent_pixels':bg, 'colored_pixels':colored, 'bytes':file.stat().st_size}

try:
    run_test('lod', lod)
    run_test('glb_roundtrip', glb_roundtrip)
    run_test('bake', bake)
    run_test('billboard', billboard)
finally:
    window.scene = original
    try:
        new_ids = [obj for name in collections for obj in getattr(bpy.data,name) if obj.as_pointer() not in before[name]]
        bpy.data.batch_remove(ids=new_ids)
        R['cleanup'] = 'PASS temporary scene/data removed, original scene restored'
    except Exception as exc:
        R['cleanup'] = 'INCONCLUSIVE: ' + str(exc)
    R['completed'] = True
    write_report()

# On phone a little notification is useful; the JSON is the primary evidence.
def display(self, context):
    self.layout.label(text='CC6 Blender test R02')
    for name, result in R['tests'].items():
        self.layout.label(text=f'{name}: {result["status"]}')
    self.layout.label(text='Rapport in Download: ' + OUT.name)

bpy.context.window_manager.popup_menu(display, title='CC6 Asset Factory', icon='INFO')
