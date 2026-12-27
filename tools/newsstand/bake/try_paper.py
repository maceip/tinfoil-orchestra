import sys,time
sys.path.insert(0,'.')
import numpy as np
from PIL import Image
import scene as s, exr
tex,out,ppm=sys.argv[1],sys.argv[2],float(sys.argv[3])
t=time.time();sc=s.reset(tex);s.cabinet(sc,tex,2.0)
i=72/.0254
a,st=s.paper(sc,612/i,792/i,int(sys.argv[4]),int(sys.argv[5]))
s.camera(sc,-.17,.17,-2*s.ROW,-s.ROW,ppm)
s.render(sc,out+'.exr',96);b=exr.read(out+'.exr');print(b.shape,time.time()-t)
Image.fromarray((exr.tone(b[...,:3])*255+.5).astype('uint8')).save(out+'.png')
s.id_pass(sc,a,st);s.render(sc,out+'_id.exr',1);b=exr.read(out+'_id.exr');print(time.time()-t,np.unique(b[...,2].round(3)))
Image.fromarray((np.clip(b[...,:3],0,1)*255).astype('uint8')).save(out+'_id.png')
