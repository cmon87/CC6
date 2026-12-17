"""Read-only zoning of the pinned R08/R08A packages; no mesh mutation or GPU."""
import argparse
import hashlib
import json
import math
import struct
import zipfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGION = json.loads((ROOT / 'config/region_r01.json').read_text(encoding='utf-8'))
SOURCES = json.loads((ROOT / 'assets/SOURCES.json').read_text(encoding='utf-8'))
NAMES = 'ABCDEF'
SIZES = (500, 1500, 3000, 7000, 12000)
P = REGION['pilot_bbox']
CENTER = ((P[0]+P[2])/2, (P[1]+P[3])/2)
OX, OY = REGION['rd_origin']
CX, CZ = CENTER[0]-OX, OY-CENTER[1]


def sha(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f, 'sha256').hexdigest()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def zone(distance):
    return next((i for i, size in enumerate(SIZES) if distance <= size/2), 5)


def bounds_zone(x0, z0, x1, z1):
    # Conservative nearest square, not a centroid; a boundary object stays whole.
    require(all(map(math.isfinite, (x0, z0, x1, z1))) and x0 <= x1 and z0 <= z1, 'invalid bounds')
    near = max(x0-CX, CX-x1, z0-CZ, CZ-z1, 0)
    far = max(abs(x0-CX), abs(x1-CX), abs(z0-CZ), abs(z1-CZ))
    return zone(near), zone(far)


def points_bounds(points):
    xs, zs = zip(*points)
    return min(xs), min(zs), max(xs), max(zs)


def read_glb(raw):
    magic, version, total, length, typ = struct.unpack_from('<4sIIII', raw)
    require((magic, version, total, typ) == (b'glTF', 2, len(raw), 0x4e4f534a), 'GLB header')
    doc = json.loads(raw[20:20+length])
    size, typ = struct.unpack_from('<II', raw, 20+length)
    require(typ == 0x004e4942 and 28+length+size == len(raw), 'BIN chunk')
    data = memoryview(raw)[28+length:]
    def accessor(index, expected_type, component, fmt):
        a = doc['accessors'][index]; v = doc['bufferViews'][a['bufferView']]
        stride = struct.calcsize(fmt); start = v.get('byteOffset', 0)+a.get('byteOffset', 0)
        require(a['type'] == expected_type and a['componentType'] == component and not a.get('sparse') and v.get('byteStride', stride) == stride and v['buffer'] == 0, 'accessor contract')
        end = start+a['count']*stride
        require(0 <= start <= end <= len(data) and end <= v.get('byteOffset', 0)+v['byteLength'], 'accessor bounds')
        return list(struct.iter_unpack(fmt, data[start:end]))
    meshes = {}
    require(len(doc['nodes']) == len(doc['meshes']) and all(n == {'name': doc['meshes'][i]['name'], 'mesh': i} for i,n in enumerate(doc['nodes'])), 'unexpected transforms')
    for mesh in doc['meshes']:
        require(len(mesh['primitives']) == 1, 'primitive count')
        p = mesh['primitives'][0]; require(p.get('mode',4)==4, 'triangle mode')
        pos = accessor(p['attributes']['POSITION'], 'VEC3', 5126, '<fff')
        component = doc['accessors'][p['indices']]['componentType']
        require(component in (5123,5125), 'index type')
        indices = [i[0] for i in accessor(p['indices'], 'SCALAR', component, '<H' if component==5123 else '<I')]
        require(len(indices)%3==0 and min(indices)>=0 and max(indices)<len(pos), 'triangle indices')
        meshes[mesh['name']] = (pos,indices)
    return meshes


def main(world, layers, output):
    require(not output.exists(), 'output already exists')
    pinned = [SOURCES['r08_integrated_world']['asset'], SOURCES['r08a_world']['asset']]
    for path, ref in zip((world,layers),pinned):
        require(path.stat().st_size==ref['bytes'] and sha(path)==ref['sha256'], f'input identity: {path.name}')
    with zipfile.ZipFile(world) as w, zipfile.ZipFile(layers) as l:
        require(w.testzip() is None and l.testzip() is None, 'ZIP CRC')
        meshes = read_glb(w.read('world.glb')); base = json.loads(w.read('instances.json')); overlay = json.loads(l.read('layers.json'))
    report = {'schema':'cc6.world.zones.r09a/1','center_rd':CENTER,'origin_rd':REGION['rd_origin'],'outer_sizes_m':SIZES,'inputs':[r['sha256'] for r in pinned], 'coverage':{},'geometry':{},'objects':{},'limitations':['Bounding-box priority, not clipped geometry or actual runtime LOD','Existing R08/R08A only; no native render or geographic acceptance','E only overlaps existing source border; remaining E and F unacquired']}
    files = {}
    def assign(category, boxes, target):
        codes = bytearray(); cross = 0
        for box in boxes:
            a,b = bounds_zone(*box); codes.append(a); cross += a!=b
        counts = Counter(codes)
        target[category] = {'total':len(codes),'counts':{k:counts[i] for i,k in enumerate(NAMES)},'boundary_crossing_bbox':cross}
        files[category+'.u8'] = bytes(codes)
    def triangle_boxes(pos, indices):
        for i in range(0,len(indices),3):
            yield points_bounds((pos[j][0],pos[j][2]) for j in indices[i:i+3])
    for name,(pos,indices) in meshes.items():
        assign('mesh_'+name,triangle_boxes(pos,indices),report['geometry'])
    pos,indices = meshes['roofs']; offset = 0; boxes = []
    require(len(overlay['roofs'])==len(base['buildings']),'roof row count')
    for r in overlay['roofs']:
        start,count = r[-2:]; require(start==offset and count>0,'corrected R08A roof mapping')
        boxes.append(points_bounds((pos[j][0],pos[j][2]) for j in indices[3*start:3*(start+count)])); offset += count
    require(offset*3==len(indices),'roof coverage')
    assign('base_buildings',boxes,report['objects'])
    def point_boxes(rows,x,z):
        return ((r[x],r[z],r[x],r[z]) for r in rows)
    for name in ('trees','clusters','lights','poles','signals'):
        assign('base_'+name,point_boxes(base[name],1,3),report['objects'])
    assign('base_lines',(points_bounds((p[0],p[2]) for p in r[1]) for r in base['lines']),report['objects'])
    require(len(overlay['trees'])==len(base['trees']),'tree mapping')
    assign('overlay_extra',point_boxes(overlay['extra'],0,2),report['objects'])
    assign('overlay_lights',point_boxes(overlay['lights'],2,4),report['objects'])
    assign('overlay_items',point_boxes(overlay['items'],2,4),report['objects'])
    assign('overlay_rails',(points_bounds((p[0],p[2]) for p in r[1]) for r in overlay['rails']),report['objects'])
    assign('overlay_cables',(points_bounds(([tuple(p) for p in r[4][2]] if r[4] else [])+[(r[2][0],r[2][2]),(r[3][0],r[3][2])]) for r in overlay['cables']),report['objects'])
    # Reuse base tree/building row mappings; do not double count overlay references.
    report['aliases']={'overlay_trees':'base_trees','overlay_roofs':'base_buildings (corrected R08A roof ranges; base pre-degenerate ranges not used)'}
    source = REGION['central_bbox']; previous = 0
    for letter,size in zip(NAMES,SIZES):
        x,y=CENTER; h=size/2; bbox=[x-h,y-h,x+h,y+h]
        covered=max(0,min(source[2],bbox[2])-max(source[0],bbox[0]))*max(0,min(source[3],bbox[3])-max(source[1],bbox[1]))
        report['coverage'][letter]={'bbox_rd':bbox,'square_area_m2':size**2,'ring_area_m2':size**2-(0 if letter=='A' else SIZES[NAMES.index(letter)-1]**2),'source_intersection_ring_m2':covered-previous}; previous=covered
    report['coverage']['F']={'source_intersection_ring_m2':0}
    report['encoding']='Each u8 byte is 0=A to 5=F, in original triangle/row order; no geometry changed. Crossing bbox retains highest priority. Point layers are anchors, not full extents.'
    output.parent.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(output,'x',compression=zipfile.ZIP_DEFLATED) as z:
        for name,data in sorted({**files,'report.json':json.dumps(report,indent=2,sort_keys=True).encode()}.items()):
            info=zipfile.ZipInfo(name); info.compress_type=zipfile.ZIP_DEFLATED; z.writestr(info,data)
    with zipfile.ZipFile(output) as z:
        require(z.testzip() is None and all(z.read(k)==v for k,v in files.items()),'output roundtrip')
    print(json.dumps(report,indent=2)); print('SHA256',sha(output))


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ('world','layers','output'): parser.add_argument(key,type=Path)
    args=parser.parse_args(); main(args.world,args.layers,args.output)
