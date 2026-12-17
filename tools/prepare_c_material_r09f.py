"""Private C fixture texture generation. No renderer. Requires Pillow and NumPy."""
import argparse, hashlib, json
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
p=argparse.ArgumentParser()
p.add_argument('fixture',type=Path);p.add_argument('output',type=Path)
a=p.parse_args()
a.output.mkdir(exist_ok=True,parents=True)
rgb=a.fixture/'RGB_reference.tif'
assert hashlib.sha256((a.fixture/'C_fixture_buildings.glb').read_bytes()).hexdigest()=='75ee3367c41d78845945a4a490fd7c70ebb40216468a2d566c9fd433fc668be9'
# North-up one metre raster. Photographic colour is not winter reflectance.
im=Image.open(rgb).convert('RGB');assert im.size==(250,250)
arr=np.asarray(im,dtype=np.float32);gray=arr.mean(axis=2,keepdims=True)
snow=np.array([186,194,204],dtype=np.float32)
roof=np.clip((.3*arr+.7*gray)*.42+snow*.58,0,255).astype('uint8')
Image.fromarray(roof).save(a.output/'roof.png')
# Repeat 12m x 11.6m: 4 bays x 4 floors; design hypothesis, not a survey.
for family,wall in enumerate([(106,87,77),(128,132,137)]):
    rng=np.random.default_rng(20261217+family)
    n=512
    noise=rng.integers(-5,6,(n,n,1))
    base=Image.fromarray(np.clip(np.array(wall)+noise,0,255).astype('uint8'))
    em=Image.new('RGB',(n,n));d=ImageDraw.Draw(base);e=ImageDraw.Draw(em)
    for row in range(4):
        for col in range(4):
            x=col*128+31;y=row*128+26
            w=66 if family==0 else 78;h=65
            d.rectangle((x-5,y-5,x+w+5,y+h+5),fill=(83,82,80))
            d.rectangle((x,y,x+w,y+h),fill=(26,33,42))
            d.line((x+w//2,y,x+w//2,y+h),fill=(90,94,97),width=4)
            d.rectangle((x-6,y+h+5,x+w+6,y+h+8),fill=(151,148,143))
            if rng.random()<.30:
                color=[(182,116,54),(206,167,105),(140,160,185)][int(rng.integers(3))]
                e.rectangle((x+3,y+3,x+w//2-3,y+h-3),fill=color)
                e.rectangle((x+w//2+3,y+3,x+w-3,y+h-3),fill=tuple(int(v*.72) for v in color))
    base.save(a.output/f'wall{family}.png');em.save(a.output/f'emission{family}.png')
print('Prepared roof and four shared wall maps')
