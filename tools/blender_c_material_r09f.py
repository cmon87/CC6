"""Offline material/UV preparation; run in isolated Blender process; no rendering."""
import bpy, sys, json, hashlib, time
from pathlib import Path
t=time.monotonic()
source, out=map(Path,sys.argv[sys.argv.index('--')+1:])
bpy.ops.wm.read_factory_settings(use_empty=True)
assert 'FINISHED' in bpy.ops.import_scene.gltf(filepath=str(source/'C_fixture_buildings.glb'))
obs=[o for o in bpy.context.scene.objects if o.type=='MESH']
assert len(obs)==118
def material(name,base=None,em=None):
    m=bpy.data.materials.new(name);m.use_nodes=True
    nd=m.node_tree.nodes;links=m.node_tree.links
    bs=nd.get('Principled BSDF');bs.inputs['Roughness'].default_value=.88
    bs.inputs['Base Color'].default_value=(.24,.24,.24,1)
    for fn, socket in [(base,'Base Color'),(em,'Emission Color')]:
        if fn:
            tex=nd.new('ShaderNodeTexImage');tex.image=bpy.data.images.load(str(out/fn),check_existing=True)
            tex.extension='CLIP' if name=='C roof' else 'REPEAT'
            links.new(tex.outputs['Color'],bs.inputs[socket])
    if em:bs.inputs['Emission Strength'].default_value=1
    return m
roof=material('C roof','roof.png')
walls=[material('C wall '+str(i),f'wall{i}.png',f'emission{i}.png') for i in range(2)]
bottom=material('C underside')
counts={'roof':0,'wall':0,'bottom':0,'cut':0}
for obj in obs:
    me=obj.data
    family=int(hashlib.sha256(obj['bgt_id'].encode()).hexdigest()[:8],16)%2
    base=min((obj.matrix_world @ v.co).z for v in me.vertices)
    me.materials.clear()
    for m in [roof,walls[family],bottom]:me.materials.append(m)
    uv=me.uv_layers.new(name='CC6 UV')
    # Blender x east y north z up; glTF y up z south.
    for face in me.polygons:
        n=(obj.matrix_world.to_3x3()@face.normal).normalized()
        kind='roof' if n.z>.5 else 'bottom' if n.z<-.5 else 'wall'
        if kind=='wall':
            pts=[obj.matrix_world @ me.vertices[i].co for i in face.vertices]
            if any(all(abs(v[axis]+origin-bound)<.001 for v in pts)
                   for axis,origin,bound in [(0,116736.927,115500),(0,116736.927,115750),(1,484336.787,484250),(1,484336.787,484500)]):
                kind='cut'
        face.material_index={'roof':0,'wall':1,'bottom':2,'cut':2}[kind]
        counts[kind]+=1
        for li in face.loop_indices:
            v=obj.matrix_world @ me.vertices[me.loops[li].vertex_index].co
            if kind=='roof':
                coords=((v.x+116736.927-115500)/250,(v.y+484336.787-484250)/250)
            elif kind=='wall':
                coords=((v.x*(-n.y)+v.y*n.x)/12,(v.z-base)/11.6)
            else:coords=(0,0)
            uv.data[li].uv=coords
bpy.ops.object.select_all(action='DESELECT')
for o in obs:o.select_set(True)
bpy.context.view_layer.objects.active=obs[0]
result=bpy.ops.export_scene.gltf(filepath=str(out/'C_fixture_materials.glb'),export_format='GLB',use_selection=True,use_active_scene=True,export_extras=True,export_texcoords=True,export_normals=True)
assert 'FINISHED' in result
(out/'blender_report.json').write_text(json.dumps({'blender':bpy.app.version_string,'objects':len(obs),'triangles_by_surface':counts,'elapsed_seconds':round(time.monotonic()-t,3),'render':'NOT_RUN','export':list(result)},indent=2))
