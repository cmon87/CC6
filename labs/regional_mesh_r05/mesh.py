# R05 regional preview; stdlib + already-installed GDAL CLI, no source modification.
import struct
MESH_ROOT=REG_ROOT/'derived/geodata/R05_PREVIEW'
MESH_STEP=20
MESH_N=50
MESH_INFO=None
MESH_EXPECTED={'116000_484000': {'RGB': '44455cc4fb83fec5a36448ff9ff0a3ae7608893ef6108b68a92c5c380a3e4c1a', 'DTM': '9f7598ec341188367c001448cdf2eb76c263ab66d3e6b9538b8348240b3233bc'}, '117000_484000': {'RGB': '04c24722151aa1ebe693c4e7f7d9ffd10d9f4821fa2809ed3c1febe0e875b050', 'DTM': '9ccce1d58ad0c3655a3a2474b0a70826c920f20039f4fcd82cdd127c8fb2a682'}, '116000_483000': {'RGB': '5dc1c5a30ec9d39febd558f4004bb4bed0d2f4b53d30811d3655ec27332bd355', 'DTM': '3f79a28468740e8e4e5945720ccdd6c1960e57c5874ed9f68114d69bba6a9f0b'}, '117000_483000': {'RGB': 'b1443787cdba108026042fc19961ef99d75d1bc4a0837d937d10f0d8418d3fa5', 'DTM': 'a76f888b169bce00a057eba8f4fc8792da21d6d732f3796d6bbec76feb1d02f0'}, '116000_485000': {'RGB': '44fdc8ab2573a663a98801610cc9387620ab25f351009b34a13700b5603795ea', 'DTM': 'b47b7372562bacc9035656c86b225ed15906e8f092ccddec928634f8ba10fec1'}, '115000_484000': {'RGB': 'a921bf9d1ca6c08af690b597bb146305bd107206a1bb2c26cac44560653c5530', 'DTM': '432df8a4c8ae189d496e734e8d2c2b7ac47becd69d2b864f0c1f4b216df60384'}, '117000_485000': {'RGB': '90ccdf3dbbfcadacb47433e0a779d5b2eaf6aac7722aeb97947d30fa808fc1a1', 'DTM': '12a9ee677613f8d2e41f4a9e57b54267d81100b4c41d3c9ab8e9f62d2ce40224'}, '115000_483000': {'RGB': '96f3638bdb7c8cce7f2b491f32460e8a1de95b3eeacd6813e9377107a715339c', 'DTM': '01504be37aa4f011e91156f66867978661a9f6af6126408f5cc5a24ebe28aff2'}, '115000_485000': {'RGB': '8ff6b4bd45e5226837162c7f6bc662619d1f637072fad3c541123d3f0a40128e', 'DTM': '8747be94ec7e84af8cb6341f39565ff37ac7e63edca145bab49812bce0fbdf86'}, '118000_484000': {'RGB': '6107fdd5af57615cbd9f1a378bbd35c798617db29f6e84de1df22658bec44f44', 'DTM': '15b30d4c82a8e6689ff969ff34e5c0aba184a57f38c4644104a722540a09095d'}, '116000_482000': {'RGB': '359991f7bc4b4805bed23b216bd0f34f58b951125e579a084ba49b26ed933617', 'DTM': 'f9b4867946be7ac101a081c17726a20315c095a78bce103c517d38abf78ab5ff'}, '118000_483000': {'RGB': '997584bfb55be5b2dcc99a9c84a799fa3171d91a36faee82312bb05e7e5245cb', 'DTM': '6e6cd088cd74bd844fe2d18ced40d32e43e9d616a67c418e5af1378335b90f84'}, '117000_482000': {'RGB': 'd63ff6aa2afd689d5b4285c35e3d35a38603b15ec6c94daae462540223b32214', 'DTM': '891805ee8292153ab9eaa82ac9ea29b7c37d50f48caa92280bc49dc92be068cd'}, '118000_485000': {'RGB': '2d49bc73abb7a6f2c3f6ae333aeedd6f0f3b260d4eb372535d7fb6b57bbbbcb4', 'DTM': '2d427f8233e5bc28a5f0d97bd9b709d13db9f8f7be14fa9bbea266dd5c32a3be'}, '116000_486000': {'RGB': '57f2d57422f5fa8028eb82d2b3c44a4408ccc927f6461fc6a1a2c1537e06fd78', 'DTM': 'd9be959481cc9e28489b2b58b7f75c126d0257471219bed75220b2cc7abb06c2'}, '115000_482000': {'RGB': '96b95a77f196d6f724ae8deb73a8b09faf472e5ac75a78fba859acd6039924e2', 'DTM': '6e3bef1d4110085da76d9458d37c140faf7f76a653160f67401457dcae2ef0d2'}, '114000_484000': {'RGB': '120c57635b6ff6c601f832004a2dd059ae46a4634fd6c7ba8ba3a5d32a72092d', 'DTM': 'a78eb322918bfcc5a1c38fe8da894b32cca98f28cacd464fac6044805430c0f4'}, '117000_486000': {'RGB': 'f85e85f66d698ea4b1fcdbc553695dab450e0ee4ea7120cdcde1623f73510011', 'DTM': '5760fba794282496d06fb91593de9466ad13e188050266750e76cb9bf853e75a'}, '114000_483000': {'RGB': 'eced9f0b9d968156093af4141d1ec2a0008358d970459ce4b74beb9238b26dbf', 'DTM': 'f4bbe37842b5f78a47e1fc7e71de1741141f9bfc3f1e74f7079a195a095c5277'}, '115000_486000': {'RGB': 'bc457ef1992a70ad80ca7265d87e7124977e3df57b9733a560373ec1b4a4f2b2', 'DTM': '9cc1abc4c64916a98f90f9788df6062d5274045b843eff8fc6289257bf6243db'}, '114000_485000': {'RGB': '78b6b71576b5a7fe7ca30ea0b8a2ae6e56f821394186c6b3e053dc8051913bdd', 'DTM': 'cd8137387ef7669f11a573495c05d19e3366443c1130186f13144274dc23afae'}, '118000_482000': {'RGB': 'f86192f3d643de83a1dcebb2a50d1980b2ffec3f523da96caca7c7978c992a72', 'DTM': 'd88c64d1e7e9732e0396ac2fcb95824ee13c84b0be0570f81bb9fb165b36bc69'}, '119000_484000': {'RGB': 'ad493064fafb7ac0ea307704e7aa8ef0eeae2b743bb89e06521733f0af36443e', 'DTM': 'f3bbc244a6b2b201f84b0f38a8992464d40c8f2c2084df50d7e325dee3a66234'}, '118000_486000': {'RGB': '89ea24894bd1f872682f1a4b9bbe3e5f7fe3d5f1ed87ba204a6b5fb84c74207c', 'DTM': 'b5b72d5e617291adfc6b3814302bc2e4356b6249c56bb9730648ae636ed97b16'}, '116000_481000': {'RGB': 'fb9b40304568b856afc5449d42fab3d9ecf65955d35f075fd8ebe6fbecec59db', 'DTM': '7cb8eb6f2aa9194aee114aa62089cb5abdb5b1fda5864494b13c4661ad68e585'}, '119000_483000': {'RGB': '66d4514a509f6ec1b8ca95dc8a03ff6069c9973f53c7c2125ae70775d0a911c2', 'DTM': 'b9727b7d8c0c9a1d70372e16c32f89c6059d5e3b6b7bb2edc245ee76574e64df'}, '114000_482000': {'RGB': 'e6ab09eca17a33e097d584513e1cc1e984db1bec5af37851320134838524a847', 'DTM': 'b819bc5f456535ff7c2f1965e681f00241837717d7de55b4d6e22da562c01b58'}, '117000_481000': {'RGB': '2f722afa2dceef5e75c30e68028c21832956477630ae03c39bbad3f844411e95', 'DTM': '84fff48aaab3ec7ca40d31f3cbd439ac19676382a02f97dc6e7fb5295e9d3d73'}, '119000_485000': {'RGB': '9931c4beaa2fc253882946a3a959e5f448929b710994e237fc3733c99b7196d4', 'DTM': '24ec2f684cae7a50235face32a59c43324eddc38b9422ccc912701fc7981da3b'}, '115000_481000': {'RGB': '180b35022186460eb13eb40d34d150deb23a039df0da74afd6efb8b87c2d5e52', 'DTM': 'e9234c8b9c247a1a3ba76ffbba820e713a1a872ffd0a139273dd6409c3708b5a'}, '114000_486000': {'RGB': '8a6d1c78a059f6138076dfd3a0aed8b629ed88badad590d197e4fe9e826ff40e', 'DTM': '0e65344c3db3b346a17f907f4accfb1c6e0f6745097258dad7979dd1dfad7e80'}, '116000_487000': {'RGB': '753d29a5d5097db26cfcb39c3ccc94114434f31725e1df1be13933c7d096bfad', 'DTM': '5300a78fc0f84b4c0c8bd03e29bb2e3ff9798bcb0d2cb460361dbffe794ea762'}, '113000_484000': {'RGB': '3fdb2cbb75e87cd9f9aa553a60da3fc6cddb66a7c2cb4b3c9a1d256980a343ee', 'DTM': '323d2c97ff3dbf5c58616ddcc14fb51d0210668efb98e3a91677fa2a5928b7a9'}, '117000_487000': {'RGB': '78cc1f2ea468b0d094a0949b35248004f5a7864a7eb6770e8be751840d28d820', 'DTM': '73be7adf314794f143db8772d7361bdc1dde8edb4c42a4262a1bc6a61546a0d4'}, '119000_482000': {'RGB': '81fa08bfee8b1b9710485e39e21bd22c254e418d8d11710a290bf61349714e58', 'DTM': 'fcd7036fe9c3d09b7687763632f76d06a7baba696c2f9c69208807f0db593cb5'}, '118000_481000': {'RGB': '9127577eb2082ef1e24c1fb96b2b22f62703d41aa9a444dba085d1dcb0366921', 'DTM': 'c86cfff31137207c8bd1b6340ae6231bed8cec98a0d71b43f2cfa0becd001efb'}, '113000_483000': {'RGB': '1dd7e10f813a58adefae0ea5987b1f2f28903ddd5b1e43f2ef94c33e6c7f9017', 'DTM': '85a57a3f42932c9a8a1ce1a8886c37f770602471e76afbee4821a0886179a4a6'}, '115000_487000': {'RGB': 'fd6935d07967dd3ad8407363b18aad1484dff6d4b4fc747a5f1d3956a23b9520', 'DTM': 'd04a9afee1edb7c7b80cfe867f40d951c0b380cf18ce99d749cd0fdf78253932'}, '113000_485000': {'RGB': '8180910515149eed00e5994a87f2d3cebc9673804f5133d8ee858b1d8b71b60a', 'DTM': '2c1aa619acd94cc907b1123e3271b7a53e06419cefe99d6f27659c279123f92c'}, '119000_486000': {'RGB': 'a86a912fb57d6a862b690627898dfd6e7911541cc5ff513bde5df42ec74835f4', 'DTM': 'ea3af62e409f824208a53eae1334be317e76005373cee0784ad8adffd0f454bc'}, '114000_481000': {'RGB': 'e8ee8d372d691fbac1bd0ea83ddb982af702779ce6996c70f7a1d286aa28c5eb', 'DTM': '835a66f3d648bc0e054334f1c5731c80d46a48252e7121bdd2348d104072ede6'}, '118000_487000': {'RGB': 'f121295221154b2b4eec7181eb59c1fb89bd18de7b4852ed116546b8c58feb2b', 'DTM': 'f36f61dcd6f35c56722035fc552fa8e2794022459a6ccb9061088954e6e24124'}, '113000_482000': {'RGB': '46241efae7f3d8fbd7eccc33963b0fb8457cf830f1a4ff893e68c2a7508d85c3', 'DTM': 'ee2541f94e7d7e55a7cf618b1f34714e22d52df7e827d723489062adac8b2236'}, '114000_487000': {'RGB': '3d3278dd80779aa4c0386b25f56a3c75f717a284a59cb7e64dd5dfb821261b4d', 'DTM': 'a5aa088e73a112cfd06010dab996168f41fc1e39e9945996021226567cc115e0'}, '113000_486000': {'RGB': '1dab1444dcb94c1c8be35472fd1c514a5589f118da0bf216f0dc8a0544314dae', 'DTM': '191bdf3fced8058c615bf852490893e6c07fc7ddbdaf0e3d86edc959909c959b'}, '119000_481000': {'RGB': 'be112fe5e4fd3adaacda8ca3b9bdc251e072cbcb75033fda0010b20530e13ef7', 'DTM': '665833ef6111f627e33b2c7b62867f385ebba18798a0c07831f88f0d9401f20b'}, '119000_487000': {'RGB': 'aacc178ca4c9e3bbf6e682d60605e3e41533b06eaef7ca6c5c7ecf3c5e27491c', 'DTM': 'd2b835e60f957b35b7a27ad0b6c1498ee372a7f5c013a4482b2ac3b8e90d9b9f'}, '113000_481000': {'RGB': '7c66a3a4fb0a2db8bd89644e3b35252284b6edd1077b7656293df923605b0d89', 'DTM': '02a622db3000700ec304b48b23d1e80d267badb5e5cff4cd3a3656be3a746e9d'}, '113000_487000': {'RGB': '5fe2ddc22929a29d99e4bbfb1f2653d67b99533f2954cf030a633c1a89fb96cc', 'DTM': 'd9cb854324db18d6f4580b916422ce8a4adfe39e5fb979dbffe0c3b4dcfa1694'}}
MESH_REPORT_SHA='60b3f9896ae1373a247381fb7ebbb46306aed04f32f4b00d64ce5d9b0eb29723'

def mesh_read(base,tile,kind):
    p=base/tile/kind/(kind+'.tif'); receipt=p.parent/'receipt.json'
    expected=MESH_EXPECTED[tile][kind]
    need(p.is_file() and not p.is_symlink() and receipt.is_file(),'Bron ontbreekt: '+tile+' '+kind)
    r=json.loads(receipt.read_text());need(r['sha256']==expected and r['tile']==tile and r['kind']==kind and r['status']=='PASS' and reg_hash(p)==expected,'Bronhash wijkt af: '+tile+' '+kind)
    return p

def mesh_native_read(dtm,rgb,tmp):
    # ENVI one band: 50x50 area means. GDAL honors source NaN nodata.
    raw=tmp/'height.bin';jpg=tmp/'color.jpg'
    reg_command(['gdal_translate','-q','-of','ENVI','-b','1','-ot','Float32','-outsize','50','50','-r','average','-ovr','NONE',str(dtm),str(raw)],120)
    header=(tmp/'height.hdr').read_text().lower()
    for key,val in [('samples',50),('lines',50),('bands',1),('data type',4),('header offset',0)]:need(re.search(r'(?m)^'+key+r'\s*=\s*'+str(val)+r'\s*$',header),'ENVI '+key)
    endian=re.search(r'(?m)^byte order\s*=\s*([01])\s*$',header);need(endian is not None,'ENVI byte order')
    b=raw.read_bytes();need(len(b)==10000,'ENVI byte count')
    heights=struct.unpack(('<' if endian.group(1)=='0' else '>')+'2500f',b)
    # GDAL may retain or set a finite nodata marker; never interpret that as height.
    nodata=re.search(r'(?m)^data ignore value\s*=\s*([^\n]+)',header)
    if nodata:
        v=float(nodata.group(1));heights=tuple(float('nan') if h==v else h for h in heights)
    reg_command(['gdal_translate','-q','-of','JPEG','-outsize','500','500','-r','average','-ovr','NONE','-co','QUALITY=90',str(rgb),str(jpg)],120)
    return heights,jpg.read_bytes()

def mesh_build(tiles,read,output,progress=lambda *a:None):
    # tiles are (x,y) RD lower left. Global shared vertices prevent tile cracks.
    xmin=min(x for x,y in tiles);xmax=max(x for x,y in tiles)+1000;ymin=min(y for x,y in tiles);ymax=max(y for x,y in tiles)+1000
    cols=(xmax-xmin)//20;rows=(ymax-ymin)//20
    need(len(tiles)*2500==cols*rows and len(set(tiles))==len(tiles),'Nonrectangular tile coverage')
    cell=[float('nan')]*(cols*rows);images={};measured=0
    for i,(x,y) in enumerate(tiles):
        heights,jpg=read(x,y);need(len(heights)==2500 and jpg[:2]==b'\xff\xd8' and jpg[-2:]==b'\xff\xd9','Invalid tile')
        ox=(x-xmin)//20;oz=(ymax-y-1000)//20;images[(x,y)]=jpg
        for z in range(50):
            v=heights[z*50:(z+1)*50];need(all(math.isnan(h) or math.isfinite(h) and -100<h<200 for h in v),'Invalid height')
            measured+=sum(math.isfinite(h) for h in v);cell[(oz+z)*cols+ox:(oz+z)*cols+ox+50]=v
        progress(i+1,len(tiles)*2,'Luchtfoto en hoogte samplen')
    stride=cols+1;verts=[float('nan')]*((rows+1)*stride);support=[0]*len(verts)
    for z in range(rows+1):
        for x in range(cols+1):
            v=[cell[j*cols+i] for j in (z-1,z) for i in (x-1,x) if 0<=j<rows and 0<=i<cols and math.isfinite(cell[j*cols+i])]
            if v:verts[z*stride+x]=sum(v)/len(v);support[z*stride+x]=len(v)
    doc={'asset':{'version':'2.0','generator':'CC6 regional measured-support preview R05'},'extensionsUsed':['KHR_materials_unlit'],'scene':0,'scenes':[{'nodes':[]}],'nodes':[],'meshes':[],'materials':[],'textures':[],'images':[],'samplers':[{'magFilter':9729,'minFilter':9987,'wrapS':33071,'wrapT':33071}],'bufferViews':[],'accessors':[],'buffers':[{}]};blob=bytearray();counts=[]
    def buf(b,target=None):
        while len(blob)%4:blob.append(0)
        n=len(doc['bufferViews']);r={'buffer':0,'byteOffset':len(blob),'byteLength':len(b)}
        if target:r['target']=target
        doc['bufferViews'].append(r);blob.extend(b);return n
    def acc(values,fmt,type_,target,dim,bounds=False):
        n=len(doc['accessors']);r={'bufferView':buf(struct.pack('<'+str(len(values))+fmt,*values),target),'componentType':5126 if fmt=='f' else 5123,'count':len(values)//dim,'type':type_}
        if bounds:r.update(min=[min(values[i::dim]) for i in range(dim)],max=[max(values[i::dim]) for i in range(dim)])
        doc['accessors'].append(r);return n
    for i,(x,y) in enumerate(tiles):
        ox=(x-xmin)//20;oz=(ymax-y-1000)//20;pos=[];uv=[];idx=[];mapping={}
        def vertex(lx,lz):
            key=(lx,lz)
            if key not in mapping:
                h=verts[(oz+lz)*stride+ox+lx];need(math.isfinite(h),'Unsupported vertex');mapping[key]=len(pos)//3
                pos.extend([x+lx*20-REG_ORIGIN[0],h,REG_ORIGIN[1]-(y+1000-lz*20)]);uv.extend([lx/50,lz/50])
            return mapping[key]
        for z in range(50):
            for xx in range(50):
                # No surface over cells with no measured samples; no hidden fill or extrapolation.
                if not math.isfinite(cell[(oz+z)*cols+ox+xx]):continue
                a,b,c,d=vertex(xx,z),vertex(xx+1,z),vertex(xx,z+1),vertex(xx+1,z+1);idx.extend([a,c,b,b,c,d])
        if idx:
            mat=len(doc['materials']);im=len(doc['images']);doc['images'].append({'bufferView':buf(images[(x,y)]),'mimeType':'image/jpeg'});doc['textures'].append({'source':im,'sampler':0});doc['materials'].append({'pbrMetallicRoughness':{'baseColorTexture':{'index':im},'metallicFactor':0,'roughnessFactor':1},'extensions':{'KHR_materials_unlit':{}}})
            primitive={'attributes':{'POSITION':acc(pos,'f','VEC3',34962,3,True),'TEXCOORD_0':acc(uv,'f','VEC2',34962,2)},'indices':acc(idx,'H','SCALAR',34963,1),'material':mat};m=len(doc['meshes']);doc['meshes'].append({'primitives':[primitive],'name':f'{x}_{y}'});doc['scenes'][0]['nodes'].append(len(doc['nodes']));doc['nodes'].append({'mesh':m})
        counts.append({'tile':f'{x}_{y}','triangles':len(idx)//3,'vertices':len(pos)//3});progress(len(tiles)+i+1,len(tiles)*2,'Gedeelde terreinmesh opbouwen')
    while len(blob)%4:blob.append(0)
    doc['buffers'][0]['byteLength']=len(blob);j=json.dumps(doc,separators=(',',':'),allow_nan=False).encode();j+=b' '*(-len(j)%4)
    with output.open('xb') as f:f.write(struct.pack('<4sII',b'glTF',2,12+8+len(j)+8+len(blob)));f.write(struct.pack('<I4s',len(j),b'JSON'));f.write(j);f.write(struct.pack('<I4s',len(blob),b'BIN\0'));f.write(blob);f.flush();os.fsync(f.fileno())
    return {'bbox_rd':[xmin,ymin,xmax,ymax],'origin':REG_ORIGIN,'step_m':20,'texture_pixel_m':2,'total_cells':cols*rows,'supported_cells':measured,'missing_cells':cols*rows-measured,'triangles':sum(c['triangles'] for c in counts),'tiles':counts,'scope':'20m area-mean preview only; omit unsupported cells, shared corner means; not reconstructed DTM, water/buildings/film quality NOT_RUN'}

def mesh_receipt():
    p=MESH_ROOT/'report.json';g=MESH_ROOT/'region.glb'
    if not p.is_file() or not g.is_file():return None
    r=json.loads(p.read_text());need(r['source_report_sha256']==MESH_REPORT_SHA and r['sha256']==reg_hash(g) and r['bytes']==g.stat().st_size and r['triangles']>0,'Regional mesh integrity');return r

def mesh_worker():
    global MESH_INFO
    lock=None;tmp=None;error=None;report=None
    try:
        lock=(pathlib.Path.home()/'.cc6-migration.lock').open('a');fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        need(shutil.disk_usage(REG_ROOT).free>=31_000_000_000,'Opslagreserve onvoldoende')
        old=mesh_receipt()
        if old:report=old
        else:
            need(not MESH_ROOT.exists(),'Onvolledige meshmap; behoud voor diagnose')
            tmp=pathlib.Path(tempfile.mkdtemp(prefix='R05_candidate_',dir=MESH_ROOT.parent));base=REG_ROOT/REG_REL
            def read(x,y):
                k=reg_key(x,y);d=mesh_read(base,k,'DTM');r=mesh_read(base,k,'RGB')
                with tempfile.TemporaryDirectory(dir=tmp) as t:return mesh_native_read(d,r,pathlib.Path(t))
            def progress(n,total,label):reg_set(done=n,step=label,detail=f'{n}/{total} stappen')
            g=tmp/'region.glb';report=mesh_build(reg_grid(),read,g,progress);report.update(schema=1,source_report_sha256=MESH_REPORT_SHA,sha256=reg_hash(g),bytes=g.stat().st_size,script_sha256=sha(__file__),status='PASS_CPU_PREVIEW_ONLY')
            need(report['bbox_rd']==list(REG_BBOX) and report['triangles']>0,'Regionale dekking ontbreekt')
            (tmp/'report.json').write_text(json.dumps(report,indent=2,allow_nan=False)+'\n');need(not MESH_ROOT.exists(),'Meshmap bestaat');tmp.rename(MESH_ROOT);tmp=None
        with REG_LOCK:MESH_INFO=report
        reg_set(step='Drive reservekopie opslaan',done=98,detail='Gevalideerde regionale preview')
        for f in (MESH_ROOT/'region.glb',MESH_ROOT/'report.json'):
            remote='drive:CC6/backup/derived/geodata/R05_PREVIEW/'+f.name
            rc('copyto',str(f),remote,'--immutable')
            m=json.loads(rc('lsjson',remote,'--stat','--hash'))
            need(m['Size']==f.stat().st_size and {k.lower():v for k,v in m['Hashes'].items()}['md5']==reg_hash(f,'md5'),'Mesh reservekopie niet bevestigd')
        EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_REGION_MESH_R05_'+datetime.datetime.now(datetime.timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8]+'.json.gz')
        with gzip.open(p,'xt') as f:json.dump(report,f,allow_nan=False)
        backup=backup_files([p]);need(backup=='PASS','Drive bewijs niet bevestigd: '+backup)
        reg_set(state='success',step='Regionale preview gereed',detail=f"{report['triangles']} driehoeken; {report['missing_cells']} ontbrekende 20m cellen",done=98,backup=backup)
    except Exception as e:
        error=str(e);reg_set(state='error',step='Mesh gestopt',detail=error,backup='INCONCLUSIVE')
        try:
            EVIDENCE.mkdir(exist_ok=True);p=EVIDENCE/('CC6_REGION_MESH_R05_ERROR_'+uuid.uuid4().hex[:8]+'.json.gz')
            with gzip.open(p,'xt') as f:json.dump({'status':'INCONCLUSIVE','error':error,'script_sha256':sha(__file__),'source_report_sha256':MESH_REPORT_SHA},f)
            backup_files([p])
        except Exception:pass
    finally:
        if lock:lock.close()

def mesh_start():
    with REG_LOCK:
        need(REG_JOB['state']!='busy','Verwerking loopt al');REG_JOB.update(state='busy',step='Regionale preview voorbereiden',detail='98 bestaande bronlagen controleren',done=0,backup='NOT_RUN',started=time.time())
    threading.Thread(target=mesh_worker,daemon=True).start()


def mesh_status():
    with REG_LOCK:
        return {**REG_JOB,'mesh':None if MESH_INFO is None else {k:MESH_INFO[k] for k in ('sha256','triangles','missing_cells','total_cells','bytes','bbox_rd')}}

def mesh_init():
    global MESH_INFO
    try:
        MESH_INFO=mesh_receipt()
        if MESH_INFO:reg_set(state='idle',step='Regionale preview beschikbaar',detail='Lokaal geverifieerd; reservekopie opnieuw controleren indien nodig',done=98,backup='NOT_RUN')
        else:reg_set(state='idle',step='Bronnen gereed · mesh nog niet gemaakt',detail='98 bronlagen op R04 bewijs; maak een inspectiemesh',done=0,backup='NOT_RUN')
    except Exception as e:reg_set(state='error',step='Meshcontrole mislukt',detail=str(e),backup='INCONCLUSIVE')
