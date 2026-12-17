"""CC6 R03: GLB diagnostic only. Execute inside Blender Android."""
import bpy
import gpu
import hashlib
import json
import struct
import traceback
import time
from pathlib import Path
from datetime import datetime, timezone

ROOT = Path('/storage/emulated/0/Download')
RUN = datetime.now().strftime('%Y%m%d_%H%M%S_%f')
OUT = ROOT / ('CC6_Blender_R03_' + RUN)
OUT.mkdir()
R = dict(revision='R03', utc=datetime.now(timezone.utc).isoformat(),
         blender=bpy.app.version_string, build=bpy.app.build_hash.decode(),
         gpu=gpu.platform.renderer_get(), backend=gpu.platform.backend_type_get(),
         script_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
         scope='GLB only; no CC6 scene or model modified', tests={}, completed=False)

def save():
    temp = OUT / 'report.tmp'
    temp.write_text(json.dumps(R, indent=2), encoding='utf-8')
    temp.replace(OUT / 'report.json')

def inspect(path):
    raw = path.read_bytes()
    if len(raw) < 20 or struct.unpack_from('<4sII', raw) != (b'glTF', 2, len(raw)):
        raise ValueError('Invalid GLB header')
    size, kind = struct.unpack_from('<I4s', raw, 12)
    if kind != b'JSON' or 20 + size > len(raw):
        raise ValueError('Invalid GLB JSON chunk')
    d = json.loads(raw[20:20+size])
    mesh_info = []
    for m in d.get('meshes', []):
        count = 0
        for p in m['primitives']:
            if p.get('mode', 4) != 4:
                raise ValueError('Non-triangle primitive')
            a = p.get('indices', p['attributes']['POSITION'])
            n = d['accessors'][a]['count']
            if n % 3:
                raise ValueError('Invalid triangle index count')
            count += n // 3
        mesh_info.append(dict(name=m.get('name'), triangles=count))
    return dict(file=str(path), bytes=len(raw), sha256=hashlib.sha256(raw).hexdigest(),
                scenes=d.get('scenes', []), active_scene=d.get('scene'),
                nodes=d.get('nodes', []), meshes=mesh_info)

def new_scene(label):
    s = bpy.data.scenes.new('CC6_R03_' + label + '_' + RUN)
    window.scene = s
    if bpy.context.scene != s:
        raise RuntimeError('Active context did not switch to requested scene')
    bpy.context.view_layer.update()
    return s

def import_test(path, expected, target, info, expected_dims=None):
    before_objects = {o.as_pointer() for o in bpy.data.objects}
    info['before_scene'] = bpy.context.scene.name
    info['target_scene'] = target.name
    try:
        info['operator_result'] = sorted(bpy.ops.import_scene.gltf(filepath=str(path)))
    except Exception:
        info['import_exception'] = traceback.format_exc()
    bpy.context.view_layer.update()
    info['after_scene'] = bpy.context.scene.name
    new = [o for o in bpy.data.objects if o.as_pointer() not in before_objects]
    info['new_objects'] = []
    for o in new:
        item = dict(name=o.name, type=o.type, scenes=[s.name for s in o.users_scene],
                    collections=[c.name for c in o.users_collection], dimensions=list(o.dimensions))
        if o.type == 'MESH':
            o.data.calc_loop_triangles()
            item['triangles'] = len(o.data.loop_triangles)
        info['new_objects'].append(item)
    meshes = [o for o in info['new_objects'] if o['type'] == 'MESH']
    checks = dict(operator_finished='FINISHED' in info.get('operator_result', []),
                  one_mesh=len(meshes) == 1,
                  in_target_scene=len(meshes) == 1 and target.name in meshes[0]['scenes'],
                  triangles_match=len(meshes) == 1 and meshes[0]['triangles'] == expected)
    if expected_dims is not None:
        checks['dimensions_match'] = len(meshes) == 1 and all(
            abs(a-b) < .001 for a,b in zip(meshes[0]['dimensions'],expected_dims))
    info['checks'] = checks
    return all(checks.values())

def previous():
    files = sorted(ROOT.glob('CC6_Blender_R02_*/lod_probe.glb'),
                   key=lambda p:p.stat().st_mtime, reverse=True)
    if not files:
        return dict(status='NOT_RUN', reason='R02 GLB not found')
    info = R['tests']['r02_reimport']
    info['glb'] = inspect(files[0])
    meshes = info['glb']['meshes']
    nodes = [n for n in info['glb']['nodes'] if 'mesh' in n]
    info['export_checks'] = dict(one_scene=len(info['glb']['scenes']) == 1,
        one_mesh=len(meshes) == 1, one_mesh_node=len(nodes) == 1,
        triangles_match=len(meshes) == 1 and meshes[0]['triangles'] == 80)
    save()
    passed = import_test(files[0], 80, new_scene('old_import'), info)
    info['status'] = 'PASS' if passed and all(info['export_checks'].values()) else 'INCONCLUSIVE'
    return info

def controlled():
    info = R['tests']['controlled_roundtrip']
    source = new_scene('export')
    bpy.ops.mesh.primitive_cube_add(size=2)
    obj = bpy.context.object
    obj.name = 'CC6_R03_UNIQUE_CUBE'
    bpy.context.view_layer.update()
    expected = list(obj.dimensions)
    file = OUT / 'controlled.glb'
    props = bpy.ops.export_scene.gltf.get_rna_type().properties.keys()
    opts = dict(filepath=str(file), export_format='GLB', use_selection=True)
    if 'use_active_scene' in props:
        opts['use_active_scene'] = True
    info['export_options'] = opts
    info['expected_dimensions'] = expected
    info['export_result'] = sorted(bpy.ops.export_scene.gltf(**opts))
    info['glb'] = inspect(file)
    meshes = info['glb']['meshes']
    nodes = [n for n in info['glb']['nodes'] if 'mesh' in n]
    info['export_checks'] = dict(finished='FINISHED' in info['export_result'],
        one_scene=len(info['glb']['scenes']) == 1, one_mesh=len(meshes) == 1,
        one_mesh_node=len(nodes) == 1, triangles_match=len(meshes) == 1 and meshes[0]['triangles'] == 12,
        marker_match=len(nodes) == 1 and nodes[0].get('name') == obj.name)
    save()
    passed = import_test(file, 12, new_scene('fresh_import'), info, expected)
    info['status'] = 'PASS' if passed and all(info['export_checks'].values()) else 'INCONCLUSIVE'
    return info

def run(name, fn):
    R['tests'][name] = dict(status='RUNNING')
    save()
    start = time.monotonic()
    print('CC6 R03:', name, 'RUNNING', flush=True)
    try:
        R['tests'][name] = fn()
    except Exception:
        R['tests'][name].update(status='INCONCLUSIVE', traceback=traceback.format_exc())
    R['tests'][name]['seconds'] = round(time.monotonic()-start, 3)
    save()
    print('CC6 R03:', name, R['tests'][name]['status'], flush=True)

save()
window = bpy.context.window
if window is None:
    R['cleanup'] = 'NOT_RUN: no visible window'
    R['completed'] = True
    save()
    raise RuntimeError('No Blender window')
original = window.scene
collections = ('objects','meshes','materials','images','cameras','worlds','scenes',
               'collections','textures','node_groups','actions','armatures','lights','curves')
before = {n:{o.as_pointer() for o in getattr(bpy.data,n)} for n in collections}
try:
    run('r02_reimport', previous)
    # A fresh known-size mesh also checks dimensions and the isolated export.
    run('controlled_roundtrip', controlled)
finally:
    try:
        window.scene = original
        new_ids = [o for n in collections for o in getattr(bpy.data,n) if o.as_pointer() not in before[n]]
        bpy.data.batch_remove(ids=new_ids)
        assert window.scene == original
        R['cleanup'] = 'PASS: original scene restored, probe data removed'
    except Exception:
        R['cleanup'] = 'INCONCLUSIVE: ' + traceback.format_exc()
    R['completed'] = True
    save()
    print('CC6 R03 report:', OUT / 'report.json', flush=True)

def popup(self, context):
    for name,val in R['tests'].items():
        self.layout.label(text=name + ': ' + val['status'])
    self.layout.label(text='Rapport in Download/' + OUT.name)

bpy.context.window_manager.popup_menu(popup, title='CC6 GLB R03', icon='INFO')
