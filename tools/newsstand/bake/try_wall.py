import sys,time
sys.path.insert(0,'.')
import numpy as np
from PIL import Image
import scene as s, exr
tex,out,ppm,walls=sys.argv[1],sys.argv[2],float(sys.argv[3]),sys.argv[4]=='1'
t=time.time();sc=s.reset(tex)
half=s.PERIOD/2 if walls else s.PERIOD/2+1
s.cabinet(sc,tex,half,walls=walls,title='Tinfoil Orchestra' if walls else None,font=sys.argv[5],title_x=-half+.075)
s.camera(sc,-s.PERIOD/2,s.PERIOD/2,-3*s.ROW,s.HEADER,ppm)
s.render(sc,out+'.exr',96)
a=exr.read(out+'.exr');print(a.shape,a[...,:3].mean((0,1)),time.time()-t)
Image.fromarray((exr.tone(a[...,:3])*255+.5).astype('uint8')).save(out+'.png')
