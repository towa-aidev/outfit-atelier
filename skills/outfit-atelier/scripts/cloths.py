"""Knit, lace and pleat pictures drawn from numbers, with matching normal maps where the kit asks for them.

    rib('textures/Knit', light, dark)            -> Knit.png + Knit-Normal.png, one tile of mm_ x mm_
    lace('textures/Lace')                        -> one scallop with alpha, 13 x 16 mm
    tulle('textures/Tulle1.png', phases[0], 1)   -> shading of gathered tiers from garments.ruffle_skirt"""
import os
from sew import *
from pattern import fabric, relief_picture, cloth_pictures

def save(path,a):
    h,w,_=a.shape; im=bpy.data.images.new(os.path.basename(path),w,h,alpha=True); q=np.ones((h,w,4),'f4'); q[:,:,:a.shape[2]]=np.clip(a,0,1)
    im.pixels.foreach_set(q[::-1].ravel()); im.file_format='PNG'; im.save(filepath=path); bpy.data.images.remove(im)
def rgb(h): return np.array(list(bytes.fromhex(h)),float)/255
def noise(n,rng,lo,hi):
    f=np.fft.fftfreq(n)*n; r=np.hypot(*np.meshgrid(f,f)); z=np.fft.ifft2(np.fft.fft2(rng.normal(size=(n,n)))*((r>=lo)&(r<=hi))).real; return z/z.std()
def rib(path,light,dark,ribs=4,mm_=18.,rows=9,n=768,wool=0.,depth=.62,seed=1):
    """Vertical ribs made of V stitches. One picture covers mm_ x mm_."""
    rng=np.random.default_rng(seed); y,x=np.mgrid[0:n,0:n]/n; a=x*ribs; f=a-np.floor(a)
    ridge=np.clip(1-np.abs(f-.5)/.46,0,1); round_=np.sqrt(np.clip(1-(1-ridge)**2,0,1))
    leg=np.abs(f-.5); v=(y*rows*1.0+leg*1.5)%1; st=np.sin(np.pi*v)**.7; mid=np.exp(-((f-.5)/.035)**2)
    pur=np.sin(np.pi*((y*rows+.5)%1))**2*(1-np.clip(ridge*4,0,1))
    h=depth*round_+.16*st*round_-.12*mid*round_+.10*pur; fuzz=noise(n,rng,20,150); h=h+.012*(1+wool*2)*fuzz
    t=np.clip(.12+.80*round_*(.72+.28*st)-.16*mid*round_+.10*pur,0,1)[:,:,None]
    c=rgb(dark)*(1-t)+rgb(light)*t; c+= (.016+.028*wool)*fuzz[:,:,None]+.012*noise(n,rng,2,9)[:,:,None]
    save(path+'.png',c); relief_picture(path+'-Normal.png',h,(mm_,mm_))
def lace(path):
    W,H=512,640; w,ht=13.,16.; Y,X=np.mgrid[0:H,0:W]; x=(X+.5)/W*w-w/2; y=(H-Y-.5)/H*ht
    edge=11.4+3.6*np.sqrt(np.clip(1-(x/(w/2))**2,0,1)); a=(y<edge).astype(float); rim=np.clip(1-np.abs(y-edge+.55)/.55,0,1)
    thread=np.zeros_like(x); net=np.maximum(np.abs(np.sin((x+y)*2*np.pi/2.6)),np.abs(np.sin((x-y)*2*np.pi/2.6))); mesh=(np.minimum(np.abs(np.sin((x+y)*np.pi/1.3)),np.abs(np.sin((x-y)*np.pi/1.3)))<.36)
    r=np.hypot(x,y-11.3); an=np.arctan2(y-11.3,x); pet=(r<1.15+1.15*np.abs(np.cos(2.5*an)))&(r>.55)
    r2=np.hypot(np.abs(x)-w/2,y-9.6); an2=np.arctan2(y-9.6,np.abs(x)-w/2); pet|=(r2<.8+1.2*np.abs(np.cos(3*an2)))&(r2>.5)
    vine=np.abs(y-(7.9+.8*np.cos(2*np.pi*x/w*2)))<.38
    low=y<6.8; solid=pet|vine|low|(rim>0)|mesh; a*=solid
    h=.10*mesh+.34*pet+.26*vine+.36*rim+.12*low+.10*low*np.exp(-((y-6.2)/.3)**2)
    k=np.exp(-np.linspace(-2,2,9)**2); k/=k.sum()
    for ax in(0,1): h=sum(np.roll(h,i-4,ax)*k[i] for i in range(9))
    t=np.clip(.45+h*1.8,0,1)[:,:,None]; c=rgb('BBA8A0')*(1-t)+rgb('FDF1E3')*t; save(path+'.png',np.dstack([c,a])); relief_picture(path+'-Normal.png',h*a,(w,ht),tile=False)
def tulle(path,phase,seed,clear=.9,dark='8B8699',light='C6C1CE',trim='F4F1F6'):
    W,H=2048,512; rng=np.random.default_rng(seed); u=(np.arange(W)+.5)/W; ph=np.interp(u,np.linspace(0,1,len(phase)),phase); v=(H-np.arange(H)-.5)/H  # v=0 at the hem
    v=v[:,None]; s=.5+.5*np.cos(ph)[None,:]; fine=.5+.5*np.cos(ph*3+1.3*np.sin(ph*.5))[None,:]
    sh=.16+.62*s**1.2+.16*fine*(.35+.65*v); sh=sh*(1-.30*ss(v,.62,1)); t=np.clip(sh,0,1)[:,:,None]
    c=rgb(dark)*(1-t)+rgb(light)*t; al=np.full((H,W),clear); n=np.zeros((H,W)); 
    line=np.clip(1-np.abs(v-.022)/.016,0,1)+.85*np.clip(1-np.abs(v-.088)/.008,0,1); line=np.broadcast_to(np.clip(line*1.6,0,1),(H,W))[:,:,None]
    c=c*(1-line)+rgb(trim)*line; al=np.maximum(al,line[:,:,0]*.98); save(path,np.dstack([c,al]))
def alpha(mat):
    """Use the alpha of the colour picture for holes and sheer cloth."""
    t=mat.node_tree; b=next(n for n in t.nodes if n.type=='BSDF_PRINCIPLED'); im=next(n for n in t.nodes if n.type=='TEX_IMAGE' and 'Normal' not in n.image.name); t.links.new(im.outputs['Alpha'],b.inputs['Alpha'])
def picture(mat,path):
    """A colour picture alone, for smooth cloth."""
    t=mat.node_tree; b=next(n for n in t.nodes if n.type=='BSDF_PRINCIPLED'); im=t.nodes.new('ShaderNodeTexImage'); im.image=bpy.data.images.load(path); uv=t.nodes.new('ShaderNodeUVMap'); uv.uv_map='GarmentUV'
    t.links.new(uv.outputs['UV'],im.inputs['Vector']); t.links.new(im.outputs['Color'],b.inputs['Base Color'])
