"""Garment shapes that sit on a measured body: tops, camisole, ruffles, slouchy tubes, shoes, bows, beads.

Every default is a measurement in mm of the bundled female body (812 mm to the base of the neck). For another body or design, measure it and pass changed values. World mm, front is -Y, the wearer's left is +X (sx=1), right is sx=-1.
Every shape is made once in tests/garments.py."""
from sew import *
from atelier import awake
from pattern import Sections

# ---------------------------------------------------------------- tops
TOP=dict(
    hem=613., center=((600,-10),(640,-10),(700,-4),(752,15)),          # torso axis: (height, y)
    armhole=(79.,15.,788.), tilt=(14.,68.),                            # centre, and how the plane leans (x, z)
    front='wrap',                                                      # or 'closed'
    neck=((84,819),(77,806),(60,783),(33,764.5),(7,746),(-18,717),(-42,682)),   # seam of the band, wearer's left, (x, z)
    edge=((76,819),(70,808),(52,789),(27,772),(0,753),(-24,724),(-48,689)),     # free edge of the band
    back_neck=((84,819),(78,809),(66,797),(48,787),(24,783),(0,782)),
    back_edge=((76,820),(71,814),(60,805),(44,797),(22,792.5),(0,791)),
    over=((-9,613),(6,624),(24,645),(35,664),(42,682)),                # wrap: front edge of the outer layer, hem to tie
    under=((-46,613),(-46,630),(-44,650),(-42,682)),                   # wrap: end of the layer below
    ease=3.2, slack=2.2, hem_ease=5.5, layer=2.6, band=9.,             # distances from the skin and between layers
    arm=((80,15,789),(130,18,788),(200,20,786),(260,20,783),(320,14,793)), sleeve=318., cuff=50.,  # arm axis, sleeve end, flare (0: none)
    waist=668., elbow=212., folds=1.)                                  # where soft folds gather, and how strong
UVS=400.  # mm per UV unit, so that knits on every part share one scale
R_LOW,R_ARM,NF,NB,NBAND=30,22,40,44,3
def torso_frame(body,S0):
    """Side seam and armhole curves on the skin for both sides."""
    yc=lambda z: np.interp(z,*zip(*S0['center'])); HEM=S0['hem']
    out={}
    for sx in(1,-1):
        C=np.array(S0['armhole']); e2=np.array([S0['tilt'][0],0,S0['tilt'][1]]); e2/=np.linalg.norm(e2); e1=np.array([0,-1.,0]); fl=np.array([sx,1,1])
        arc=[]
        for back in(0,1):
            ph=np.linspace(-90,90,R_ARM+1)*np.pi/180; dirs=[np.cos(a)*(e1 if not back else -e1)+np.sin(a)*e2 for a in ph]
            raw=np.array([body.ray(C*fl,v*fl) for v in dirs]); raw=even(raw,R_ARM+1); arc.append(raw)
        zs=np.linspace(HEM,arc[0][0][2],R_LOW+1); seam=np.array([body.ray((0,yc(z),z),(sx,0,0)) for z in zs]); seam[-1]=arc[0][0]
        seam[-6:-1]=[ (1-t)*seam[-7]+t*seam[-1] for t in np.arange(1,6)/6]
        out[sx]=dict(seam=seam,front=arc[0],back=arc[1])
    return out
def taut(line,front,d):
    y=line[:,1].copy(); lim=y-d if front else y+d; y=lim.copy()
    for _ in range(400):
        q=y.copy(); q[1:-1]=.5*(y[:-2]+y[2:]); y=np.minimum(lim,q) if front else np.maximum(lim,q); y[0],y[-1]=lim[0],lim[-1]
    line=line.copy(); line[:,1]=y; return line
def onskin(body,xz,front=True,d=3.):
    s=-1 if front else 1; r=[]
    for x,z in xz: r.append(body.ray((x,s*300,z),(0,-s,0)))
    return taut(np.array(r),front,d)
def top(body,inner=None,**changes):
    """Long-sleeved knit top in one connected piece. inner: Skin of the garment worn below. See TOP for the values."""
    assert not set(changes)-set(TOP),f'Unknown: {set(changes)-set(TOP)}'
    S0={**TOP,**changes}; HEM=S0['hem']; yc=lambda z: np.interp(z,*zip(*S0['center'])); wrap=S0['front']=='wrap'; cami=inner
    under=[(cami,2.0,False)] if cami else []; X0=S0['armhole'][0]; Ya=S0['armhole'][1]
    k=Cloth(); T=torso_frame(body,S0)
    sid={}
    for sx in(1,-1):
        t=T[sx]; a=k.add(t['seam']); f=k.add(t['front'][1:-1]); top=k.add(t['front'][-1:]); b=k.add(t['back'][1:-1])
        sid[sx]=dict(front=np.r_[a,f,top],back=np.r_[a,b,top],ring=np.r_[a[-1:],b,top,f[::-1]],S=top[0])
    def pts(i): return k.pts()[i]
    S={sx:pts([sid[sx]['S']])[0] for sx in(1,-1)}
    # neck seam (outer edge of the band) and its inner edge, drawn for the wearer's left and mirrored
    outer=S0['neck']
    inner=S0['edge']
    def neckfront(sx,pl,n,first):
        xz=curve([(sx*x,z) for x,z in pl],n); q=xz.copy(); q[0]=q[1]; L=onskin(body,q); L[0]=first; 
        return L
    def shoulder(sx,x): return body.ray((sx*x,Ya,S0['armhole'][2]+112),(0,0,-1))+[0,0,3]
    back_o=S0['back_neck']; back_i=S0['back_edge']; xs_=inner[0][0]
    def neckback(pl,n,a,b,front=False):
        full=[(x,z) for x,z in pl]+[(-x,z) for x,z in pl[-2::-1]]; xz=curve(full,n); xz[0]=xz[1]; xz[-1]=xz[-2]
        L=onskin(body,xz,front); L[0]=a; L[-1]=b; return L
    R=R_LOW+R_ARM+1
    def panel(edgeL,edgeR,bottom,top,iL,iR,tag,d_uv,flip):
        g=coons(edgeL,edgeR,bottom,top); ids=np.empty(g.shape[:2],int)
        fresh=np.ones(ids.shape,bool)
        if iL is not None: ids[:,0]=iL; fresh[:,0]=False
        if iR is not None: ids[:,-1]=iR; fresh[:,-1]=False
        ids[fresh]=k.add(g[fresh]); 
        v=np.r_[0,np.cumsum(np.linalg.norm(np.diff(g,axis=0),axis=2).mean(1))]/UVS
        u=np.linspace(0,d_uv,g.shape[1])/UVS; uv=np.stack(np.broadcast_arrays(u[None,:],v[:,None]),-1)
        k.grid(ids,uv,0,flip,tag); return ids
    fr={}
    for sx,name in((1,'U'),(-1,'M')) if wrap else ():
        e=pts(sid[sx]['front']); top=neckfront(sx,outer,NF+1,S[sx]); bend=S0['over' if name=='M' else 'under']
        ed=onskin(body,curve(bend,R))
        # hem by angle from the side to the free edge
        a1=np.arctan2(ed[0][0],-(ed[0][1]-yc(HEM))); an=np.linspace(sx*np.pi/2,a1,NF+1)
        hem=np.array([body.ray((0,yc(HEM),HEM),(np.sin(a),-np.cos(a),0)) for a in an]); hem[0]=e[0]; hem[-1]=ed[0]; top[-1]=ed[-1]
        ids=panel(e,ed,hem,top,sid[sx]['front'],None,name,150,flip=sx>0); fr[sx]=ids
    e1,e2=pts(sid[1]['back']),pts(sid[-1]['back']); an=np.linspace(np.pi/2,1.5*np.pi,NB+1)
    hem=np.array([body.ray((0,yc(HEM),HEM),(np.sin(a),-np.cos(a),0)) for a in an]); hem[0],hem[-1]=e1[0],e2[0]
    top=neckback(back_o,NB+1,S[1],S[-1]); bk=panel(e1,e2,hem,top,sid[1]['back'],sid[-1]['back'],'B',190,False)
    if wrap:
        # neck band: tie -> right shoulder -> back -> left shoulder -> left front end
        out=np.r_[fr[-1][-1][::-1],bk[-1][::-1][1:],fr[1][-1][1:]]
        iR=neckfront(-1,inner,NF+1,shoulder(-1,xs_)); iL=neckfront(1,inner,NF+1,shoulder(1,xs_)); iB=neckback(back_i,NB+1,shoulder(1,xs_),shoulder(-1,xs_))
        inn=np.vstack([iR[::-1],iB[::-1][1:],iL[1:]]); po=pts(out)
    else:
        f1,f2=pts(sid[-1]['front']),pts(sid[1]['front']); an=np.linspace(-np.pi/2,np.pi/2,NB+1)
        hem=np.array([body.ray((0,yc(HEM),HEM),(np.sin(a),-np.cos(a),0)) for a in an]); hem[0],hem[-1]=f1[0],f2[0]
        line=[p for p in outer if p[0]>=0]; line=line if line[-1][0]==0 else [*line,(0,line[-1][1]-3)]; low=[p for p in inner if p[0]>=0]; low=low if low[-1][0]==0 else [*low,(0,low[-1][1]-3)]
        top_=neckback(line,NB+1,S[1],S[-1],True)[::-1]; fc=panel(f1,f2,hem,top_,sid[-1]['front'],sid[1]['front'],'F',190,False)
        out=np.r_[fc[-1],bk[-1][1:]]; iF=neckback(low,NB+1,shoulder(1,xs_),shoulder(-1,xs_),True)[::-1]; iB=neckback(back_i,NB+1,shoulder(1,xs_),shoulder(-1,xs_))
        inn=np.vstack([iF,iB[1:]]); po=pts(out)
    rows=[out]+[k.add(po*(1-t)+inn*t) for t in np.arange(1,NBAND+1)/NBAND]
    ids=np.array(rows)
    if not wrap: ids[1:,-1]=ids[1:,0]   # the band closes on itself
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(inn*.5+po*.5,axis=0),axis=1))]/UVS
    # the ribs of the band run across it
    uv=np.stack(np.broadcast_arrays(s[None,:],(np.arange(NBAND+1)*S0['band']/NBAND)[:,None]/UVS),-1); k.grid(ids,uv,1,False,'band'); band=ids
    # band on the curved lower front edge of the outer layer
    medge=np.zeros((0,0),int)
    if wrap:
        e=fr[-1][:,-1]; q=pts(e); tan=np.gradient(q,axis=0); tan/=np.linalg.norm(tan,axis=1,keepdims=True); sd=np.cross(tan,[0,1.,0]); sd/=np.linalg.norm(sd,axis=1,keepdims=True); sd*=np.where(sd[:,:1]>0,1,-1)
        rows=[e]+[k.add(np.c_[(q+sd*7*t)[:,:2],np.maximum((q+sd*7*t)[:,2],HEM)]) for t in np.arange(1,3)/2]; ids=np.array(rows); medge=ids; s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(q,axis=0),axis=1))]/UVS
        uv=np.stack(np.broadcast_arrays(s[None,:],(np.arange(3)*3.5)[:,None]/UVS),-1); k.grid(ids,uv,1,True,'M_edge')
    # sleeves
    sl={}
    for sx in(1,-1):
        ring=sid[sx]['ring']; n=len(ring); XE=S0['sleeve']; q_=XE/318; X=np.r_[np.linspace(90,200*q_,25),np.linspace(204*q_,XE,27)]; ax_,ay_,az_=zip(*S0['arm'])
        ang=np.linspace(-90,270,n,endpoint=False)*np.pi/180  # armpit -> back -> top -> front
        rows=[ring]; base=pts(ring)
        for x in X:
            c=np.array([x,np.interp(x,ax_,ay_),np.interp(x,ax_,az_)])
            w=np.array([body.ray(c*[sx,1,1],(0,np.cos(a),np.sin(a))) for a in ang]); t=ss(x,84,104)
            tilt=(1-ss(x,88,125))*(-np.sin(ang))*9*-1; w[:,0]=sx*(x+tilt*.5)
            rows.append(k.add(w))
        last=rows[-1]
        ids=np.array(rows); ids=np.c_[ids,ids[:,:1]]
        L=np.r_[0,np.cumsum(np.r_[12,np.diff(X)])]/UVS; uu=np.linspace(0,150,n+1)/UVS
        uv=np.stack(np.broadcast_arrays(uu[None,:],-L[:,None]+.95),-1); k.grid(ids,uv,0,sx<0,'sleeve%d'%sx); sl[sx]=(ids,X,ang)
    k.outward(body); P=k.pts(); n=len(P); fixed=np.zeros(n,bool); fixed[[i for e in k.rim() for i in e]]=True
    d=np.full(n,S0['ease']); dmax=np.full(n,S0['ease']+S0['slack']); x,y,z=P.T.copy(); tor=np.abs(x)<90
    loose=S0['hem_ease']*(1-ss(z,HEM-1,HEM+42)); d[tor]+=loose[tor]; dmax[tor]+=loose[tor]+1.2
    bust=tor&(y<0)&(z>690); dmax[bust]+=16*(1-ss(np.abs(x[bust]),30,55))
    mo=np.zeros(n,bool)
    if wrap: mo[np.unique(np.r_[fr[-1].ravel(),medge.ravel(),band[:,:NF+1].ravel()])]=True
    rise=S0['layer']*ss(x,-74,-54)*mo; d+=rise; dmax+=rise
    k.relax([(body,0,True),*under],d,dmax,fixed,70)
    P=k.pts(); e=band[-1]; ln=P[e].copy(); far=ss(np.abs(ln[:,0]),50,64)[:,None]
    for _ in range(14):
        q=ln.copy(); q[1:-1]=(ln[:-2]+2*ln[1:-1]+ln[2:])/4; ln+= (q-ln)*far
    loc,nor,dist=body.near(ln); ln+=nor*np.clip(3.0-dist,-2,3)[:,None]*far; P[e]=ln
    for r in(1,2):
        P[band[r]]=P[band[r]]*(1-far)+(P[band[0]]*(1-r/3)+ln*r/3)*far
    loc,nor,dist=body.near(P[band].reshape(-1,3)); g=P[band].reshape(-1,3)+nor*np.maximum(0,2.9-dist)[:,None]; P[band.ravel()]=g; k.P=[P]
    if wrap:
        u=Cloth(); u.P=[k.pts()]; u.n=n; ui=np.zeros(n,bool); ui[np.unique(np.r_[fr[1].ravel(),band[:,-NF-1:].ravel()])]=True
        u.F=[f for f in k.F if all(ui[i] for i in f)]; u.UV=[None]*len(u.F); us=u.skin()
        free=mo&(x>-60); k.relax([(body,0,True),*under,(us,2.4,False)],d,dmax+1.5,fixed,25,.35,mask=free)
        # the free edge of the outer layer lies on the layer below, and the bands stand slightly proud
        P=k.pts(); pull=np.zeros(n); g=fr[-1]; m=len(g)
        for r in range(12): pull[g[m-1-r]]=np.maximum(pull[g[m-1-r]],1-r/12)
        pull[band[:,:NF+1].ravel()]=1; idx=np.flatnonzero((pull>0)&(P[:,0]>-8)&(P[:,1]<0)&(P[:,2]<760)); w_=pull[idx]*ss(P[idx,0],-8,8); loc,nor,dist=us.near(P[idx]); t_=np.where((dist>3.0),3.0-dist,0)*w_; P[idx]+=nor*t_[:,None]; k.P=[P]
        k.relax([(body,0,True),(us,2.3,False)],d*0+1,np.full(n,99.),np.zeros(n,bool),4,.25,mask=free&(pull>0))
    P=k.pts(); N=k.normals(P); up=np.zeros(n); up[band[1:3].ravel()]=.9; up[band[3]]=.5; hem_=tor&(P[:,2]<HEM+8)&~fixed; up[hem_]+=.9; up[tor&fixed&(P[:,2]<HEM+3)]+=.7; P+=N*up[:,None]; k.P=[P]
    # soft folds: waist, the pull towards the tie, elbows
    P=k.pts(); N=k.normals(P); x,y,z=P.T; th=np.arctan2(x,-(y-5)); w=np.zeros(n); tr=np.abs(x)<84
    env=np.exp(-((z-S0['waist'])/24)**2)
    w+=tr*env*1.5*(1+np.sin(2*np.pi*(z+5*np.sin(2*th+.6)+3*np.sin(3*th))/17))*(.55+.45*np.cos(th*1.5+.4)**2)
    tx,tz=(np.array(outer[-1])+inner[-1])/2 if wrap else (0,0); dx,dz=x+tx-1,z-tz-.5; r=np.hypot(dx,dz); fan=np.arctan2(dz,-dx)
    w+=mo*tr*(y<10)*1.1*ss(r,8,30)*(1-ss(r,55,100))*(1+np.sin(fan*11))
    ax=np.abs(x); sl_=ax>100
    w+=sl_*np.exp(-((ax-S0['elbow'])/22)**2)*1.5*(1+np.sin(2*np.pi*(ax+4*np.sin(np.arctan2(z-787,y-18)*2))/15))
    w+=sl_*np.exp(-((ax-120)/16)**2)*.7*(1+np.sin(2*np.pi*(ax+.35*(z-787))/14))
    w[fixed&(ax<100)]=0; w*=S0['folds']
    P+=N*w[:,None]; k.P=[P]
    # flared, gathered cuffs
    for sx in(1,-1) if S0['cuff'] else ():
        CW=S0['cuff']; ids,X,ang=sl[sx]; last=ids[-1,:-1]; q=k.pts()[last]; c0=q.mean(0); rel=q-c0; rows=[ids[-1]]; m=len(ang); XF=np.linspace(XE+4,XE+CW,13)
        for xx in XF:
            t=(xx-XE)/CW; rad=17+17.5*t**1.25; ph=9*ang+.7*np.sin(2*ang+sx); amp=4.2*t**1.4
            c=np.array([0,np.interp(xx,[XE,XE+.54*CW,XE+CW],[c0[1],9,4]),np.interp(xx,[XE,XE+CW],[c0[2],790])])
            rr=rad+amp*np.cos(ph); blend=ss(xx,XE-2,XE+18); g=np.stack([np.full(m,sx*(xx+2.2*t*t*np.cos(ph+.8))),c[1]+rr*np.cos(ang),c[2]+rr*np.sin(ang)],1)
            h=c+rel*(1+.35*t); h[:,0]=sx*xx; g=h*(1-blend)+g*blend; i=k.add(g); rows.append(np.r_[i,i[:1]])
        idf=np.array(rows); vv=.95-(np.r_[X[-1],XF]-78)/UVS; uu=np.linspace(0,150,m+1)/UVS
        k.grid(idf,np.stack(np.broadcast_arrays(uu[None,:],vv[:,None]),-1),0,sx<0,'cuff%d'%sx)
    k.pts(); k.info=dict(band=band)
    k.lip(k.rim(),1.0,3.5)
    return k
# ---------------------------------------------------------------- camisole
CAMI=dict(hem=622., top=((0,781),(20,783),(50,785),(68,776),(90,749),(115,747),(140,752),(180,756)),   # (degrees from the front, height)
    center=((600,-10),(640,-10),(700,-4),(760,10),(800,12)), ease=1.1, bust=690., strap=53., strap_width=5.2, shoulder=(12.,770.))
def camisole(body,**changes):
    """Close-fitting tube with a lace strip and two straps. Returns body, lace, [left strap, right strap]."""
    assert not set(changes)-set(CAMI),f'Unknown: {set(changes)-set(CAMI)}'
    S0={**CAMI,**changes}; NC=88; HM=S0['hem']; sy,sz=S0['shoulder']
    k=Cloth(); th=np.linspace(-np.pi,np.pi,NC,endpoint=False); R=34; rows=[]
    yc=lambda z: np.interp(z,*zip(*S0['center']))
    tz=np.interp(np.abs(np.degrees(th)),*zip(*S0['top'])); tz=(np.roll(tz,1)+tz+np.roll(tz,-1))/3
    for r in np.linspace(0,1,R):
        z=HM+(tz-HM)*r; rows.append(k.add([body.ray((0,yc(q),q),(np.sin(a),-np.cos(a),0)) for a,q in zip(th,z)]))
    ids=np.array(rows); ids=np.c_[ids,ids[:,:1]]; uv=np.stack(np.meshgrid(np.linspace(0,1,NC+1),np.linspace(0,1,R)),-1); k.grid(ids,uv,0,False,'body')
    P=k.pts(); n=len(P); fixed=np.zeros(n,bool); fixed[ids[0]]=True; fixed[ids[-1]]=True
    x,y,z=P.T.copy(); d=np.full(n,S0['ease']); dm=np.full(n,S0['ease']+.9); b=(y<0)&(z>S0['bust']); dm[b]+=15*(1-ss(np.abs(x[b]),28,52))
    k.relax([(body,0,True)],d,dm,fixed,90)
    P=k.pts()
    # upper edge bridges the front like a string
    e=ids[-1,:-1]; q=P[e]; f=(q[:,1]<0); y=q[:,1].copy()
    for _ in range(200):
        s=.5*(np.roll(y,1)+np.roll(y,-1)); y=np.where(f&(np.abs(q[:,0])<45),np.minimum(q[:,1],s),q[:,1])
    P[e,1]=y; k.P=[P]; k.relax([(body,0,True)],d,dm+3,fixed,15)
    # lace along the upper edge
    P=k.pts(); N=k.normals(P); top=ids[-1,:-1]; a=P[ids[-3,:-1]]; b_=P[top]; up=b_-a; up/=np.linalg.norm(up,axis=1,keepdims=True); base=b_+N[top]*.7
    rr=[]; 
    for t in(-8,-3.5,0,4,8): 
        g=base+up*t; loc,nor,dist=body.near(g); g+=nor*np.maximum(0,1.9-dist)[:,None]
        if t<0: loc,nor,dist=k.skin().near(g); g+=nor*np.maximum(0,.7-dist)[:,None]
        rr.append(g)
    l=Cloth(); li=np.array([l.add(g) for g in rr]); li=np.c_[li,li[:,:1]]
    L=np.r_[0,np.cumsum(np.linalg.norm(np.diff(np.vstack([b_,b_[:1]]),axis=0),axis=1))]; L/=L[-1]
    l.grid(li,np.stack(np.broadcast_arrays(L[None,:],np.array([0,.28,.5,.75,1])[:,None]),-1),0)
    # straps follow the skin over the shoulder
    st=[]
    for sx in(1,-1):
        X=S0['strap']; pts=[]
        for a in np.linspace(0,1,41):
            ang=np.pi*a; o=np.array([sx*(X+3*np.sin(ang)),sy,sz]); pts.append(body.ray(o,(0,-np.cos(ang),np.sin(ang))))
        p=np.array(pts); keep=(p[:,2]>np.interp(np.arange(41),[0,20,40],[sz+12,sz,sz-15])); p=p[keep]
        for _ in range(3): p[1:-1]=(p[:-2]+2*p[1:-1]+p[2:])/4
        p=even(p,26); s=Cloth(); w=S0['strap_width']/2; g=strip(p,np.tile([sx*1.,0,0],(26,1)),4,np.full(26,w))
        loc,nor,dist=body.near(g.reshape(-1,3)); g=(loc+nor*2.1).reshape(g.shape); i=s.add(g).reshape(26,4)
        s.grid(i,np.stack(np.broadcast_arrays(np.linspace(0,1,4)[None,:],np.linspace(0,1,26)[:,None]),-1),0,sx<0); s.lip(s.rim(),.6,.6); st.append(s)
    k.lip(k.rim(),.4,3)
    return k,l,st
# ---------------------------------------------------------------- skirt
SKIRT=dict(waist=643., crotch=508., half_width=130., yoke=3.1, wave=8.4,
    tiers=((620,560,26,24,1),(594,513,33,27,2),(556,468,43,29,3)))          # top, bottom, flare, folds, random seed; top tier first
def ruffle_skirt(body,**changes):
    """Tiers of gathered cloth on a yoke. Returns yoke, [tiers], and the fold phase of every tier for cloths.pleats."""
    assert not set(changes)-set(SKIRT),f'Unknown: {set(changes)-set(SKIRT)}'
    S0={**SKIRT,**changes}; W0,C0,HW=S0['waist'],S0['crotch'],S0['half_width']
    cut=Sections(body.p,body.faces); NC=240; th=np.linspace(-np.pi,np.pi,NC,endpoint=False); box={0:(-HW,HW)}
    lev=np.array([500,508,516,526,538,550,562,575,590,605,620,632,642.]); lev=C0+(lev-508)*(W0-1-C0)/134; hull=cut.rings(lev,0,steps=NC,box=box); 
    cen=np.stack([np.zeros(len(lev)),(hull[:,:,1].min(1)+hull[:,:,1].max(1))/2],1); dirs=np.stack([np.sin(th),-np.cos(th)],1)
    rad=np.einsum('rck,ck->rc',hull[:,:,:2]-cen[:,None],dirs)
    for _ in range(6): rad=(np.roll(rad,1,1)+2*rad+np.roll(rad,-1,1))/4
    def base(z,off):
        """Points round the hips at heights z(theta). Below the hips the cloth hangs straight."""
        z=np.broadcast_to(z,(NC,)); q=np.maximum(z,C0); r=np.array([np.interp(q[i],lev,rad[:,i]) for i in range(NC)]); cy=np.interp(q,lev,cen[:,1]); r=r+off
        return np.stack([r*np.sin(th),cy-r*np.cos(th),z],1)
    y=Cloth(); zz=np.linspace(min(545,S0['tiers'][-1][0]-11),W0,14); tube(y,[base(z,S0['yoke']) for z in zz]); y.lip(y.rim(),.6,3)
    tiers=[]; ph=[]; prev=None
    for i,(za,zb,o,n,seed) in enumerate(S0['tiers']):
        rng=np.random.default_rng(seed*7); a=rng.uniform(0,6.28,6); p=n*th+1.5*np.sin(2*th+a[0])+1.2*np.sin(3*th+a[1])+.9*np.sin(5*th+a[2])
        amp=1+.32*np.sin(4*th+a[3])+.2*np.sin(7*th+a[4]); k=Cloth(); rows=[]; R=13; keep=[]
        for s in np.linspace(1,0,R):   # hem first
            f=s**.9; A=(S0['wave']+i*.6)*amp*s**.9; fold=np.cos(p)+.22*np.cos(2*p); z=za+(zb-za)*s+s**2*(3.8*np.cos(p)+3*np.sin(2*th+a[5]))
            side=1-.22*np.cos(th)**2; r=3.4+o*f*side+A*(fold-.35); r=np.maximum(r,4.0+.6*s)
            if i==0: r=np.where(z>za-12,np.minimum(r,5.6),r)
            if prev is not None:
                pz,pr=prev; lim=np.array([np.interp(z[j],pz[:,j],pr[:,j],left=99) for j in range(NC)]); lim=np.min([np.roll(lim,q) for q in range(-4,5)],0); r=np.maximum(np.minimum(r,lim-5.2),4.0)
            keep.append((z.copy(),r.copy()))
            q=base(z,r); sway=3.4*amp*s*np.sin(p); q[:,0]+=sway*np.cos(th); q[:,1]+=sway*np.sin(th); rows.append(q)
        prev=(np.array([q[0] for q in keep]),np.array([q[1] for q in keep])); tube(k,rows,uvs(R,NC+1)); tiers.append(k); ph.append(np.r_[p,p[0]+2*np.pi*n])
    return y,tiers,ph
def shorts(body_ob,coll,mat,bottom=484.,top=618.,ease=.9,half_width=120.):
    """Close-fitting shorts from the faces of the body between two heights."""
    import bmesh
    with awake([body_ob]): dg=bpy.context.evaluated_depsgraph_get(); me=body_ob.evaluated_get(dg).to_mesh(); b=bmesh.new(); b.from_mesh(me); b.transform(body_ob.matrix_world)
    for l in list(b.loops.layers.uv): b.loops.layers.uv.remove(l)
    for z,s in((bottom/mm(),-1),(top/mm(),1)): bmesh.ops.bisect_plane(b,geom=b.verts[:]+b.edges[:]+b.faces[:],plane_co=(0,0,z),plane_no=(0,0,s),clear_outer=True)
    bmesh.ops.delete(b,geom=[v for v in b.verts if abs(v.co.x)>half_width/mm()],context='VERTS'); bmesh.ops.triangulate(b,faces=[f for f in b.faces if len(f.verts)>4]); b.normal_update()
    for l in list(b.verts.layers.shape): b.verts.layers.shape.remove(l)
    uv=b.loops.layers.uv.new('GarmentUV'); nn={v:v.normal.copy() for v in b.verts}
    for f in b.faces:
        a=[np.arctan2(l.vert.co.x,-l.vert.co.y-4/mm())/6.2832+.5 for l in f.loops]; m=np.mean([l.vert.co.x for l in f.loops]); 
        if max(a)-min(a)>.5: a=[t+1 if t<.5 else t for t in a]
        for l,t in zip(f.loops,a): l[uv].uv=(min(t,1.),(l.vert.co.z*mm()-bottom)/(top-bottom))
        f.smooth=True; f.material_index=0
    for v in b.verts: v.co+=nn[v]*ease/mm()
    n=bpy.data.meshes.new('Inner shorts'); b.to_mesh(n); b.free(); 
    for x in list(n.attributes):
        if x.name.startswith('sculpt') or x.name in('crease_edge',): n.attributes.remove(x)
    n.materials.clear(); n.materials.append(mat); o=bpy.data.objects.new('Inner shorts',n); coll.objects.link(o); return o
# ---------------------------------------------------------------- legs
WARMER=dict(top=262., hem=55.5, slant=8.,    # rolled edge, mean height of the hem, how much higher it is in front
    axis=((45,41,12),(60,41,13),(100,42,16),(220,42,8),(262,45,8)), width=24.6)   # leg centre by height (z, x, y), inner radius
def leg_warmer(body,sx,**changes):
    """Straight, thick tube: snug rolled cuff, three big slouches of the same width down to the shoe,
    slanted folds between them, and a hem that is tucked in, high over the instep and low at the heel."""
    assert not set(changes)-set(WARMER),f'Unknown: {set(changes)-set(WARMER)}'
    S0={**WARMER,**changes}; TZ=S0['top']; lz,lx,ly=zip(*S0['axis']); NC=56; R=68; th=np.linspace(-np.pi,np.pi,NC,endpoint=False); a=th*sx   # a: 0 front, +90 outside, 180 back
    q=np.linspace(0,1,R); hem=S0['hem']+S0['slant']*np.cos(a); k=Cloth(); rows=[]
    def leg(z,ang):
        c=np.array([sx*np.interp(z,lz,lx),np.interp(z,lz,ly)]); return c,np.linalg.norm(body.ray((*c,z),(np.sin(ang),-np.cos(ang),0))[:2]-c)
    Z=hem[None,:]+(TZ-hem)[None,:]*q[:,None]; C=np.zeros((R,NC,2)); L=np.zeros((R,NC))
    for i in range(R):
        for j in range(NC): C[i,j],L[i,j]=leg(Z[i,j],th[j])
    side=np.sin(a); fb=np.cos(a); real=Z; Z=55.5+(Z-S0['hem'])*206.5/(TZ-S0['hem'])   # the folds stretch with the length
    base=S0['width']+3.0*(1-ss(Z,120,175))+(1.4+1.8*(1-ss(Z,120,170)))*np.abs(fb); LL=L+2.4; base=.5*(base+LL+np.sqrt((base-LL)**2+6))-.6
    puff=np.zeros((R,NC))
    for zc,amp,A,w in((204,5,2.6,10),(161,-9.5,8.2,14),(111,-5,8.6,15),(68,-3,7.6,13.5)):
        puff+=A*(1+.16*np.sin(2*a+zc))*np.exp(-np.abs((Z-(zc+amp*side+2.5*np.sin(2*a+zc*.7)))/w)**2.2)
    # slanted folds: a groove with a soft ridge above it. (angle, height, slope mm per radian, reach, depth)
    for ac,zc,sl,wa,dp in((-.35,184,17,.75,3.0),(.45,139,-19,.8,3.6),(-.5,92,16,.75,3.0),(1.9,182,-14,.7,2.6),(2.2,136,18,.8,3.2),(2.9,90,-17,.8,3.2),(-2.2,176,15,.8,2.8),(-1.7,128,-16,.7,3.0),(-2.7,96,12,.6,2.0)):
        da=(a-ac+np.pi)%(2*np.pi)-np.pi; t=(Z-zc-sl*da); e=np.exp(-(da/wa)**2); puff+=1.35*e*(-dp*np.exp(-(t/4.4)**2)+.6*dp*np.exp(-((t-9)/6)**2))
    snug=ss(Z,196,226); r=(base+puff)*(1-snug)+np.maximum(L+2.8,S0['width'])*snug
    r+=snug*1.7*np.exp(-((Z-257)/3.4)**2)-snug*.5*np.exp(-((Z-250)/2.5)**2)   # rolled edge
    Z=real; d=Z-hem[None,:]; tuck=np.sqrt(np.clip(1-(1-np.clip(d/13,0,1))**2,0,1)); r=r-(1-tuck)*7.5     # round, tucked-in hem
    r=np.maximum(r,L+2.6)
    for i in range(R):
        x=C[i,:,0]+r[i]*np.sin(th); y=C[i,:,1]-r[i]*np.cos(th); x=np.where(x*sx<1.6,sx*1.6,x); rows.append(np.stack([x,y,Z[i]],1))
    U=np.linspace(0,187/400.,NC+1); V=(q*(TZ-S0['hem']+18.5))/400; tube(k,rows,np.stack(np.broadcast_arrays(U[None,:],V[:,None]),-1)); k.lip(k.rim(),1.6,6); return k
def heel_knit(body,rim,sx=1):
    """The part of the knit that goes on into the shoe behind the heel."""
    n=25; ang=np.linspace(np.radians(128),np.radians(232),n); c=np.array([41.,12.]); k=Cloth(); rows=[]; ra=np.arctan2(rim[:,0]-c[0],-(rim[:,1]-c[1]))%(2*np.pi); o=np.argsort(ra)
    low=np.interp(ang,ra[o],rim[o,2])+.6
    for t in np.linspace(0,1,7):
        z=low+(62-low)*t; rows.append([body.ray((*c,zz),(np.sin(g),-np.cos(g),0)) for zz,g in zip(z,ang)])
    P=np.array(rows); s=P.shape; _,N,D=body.near(P.reshape(-1,3)); P=(P.reshape(-1,3)+N*1.4).reshape(s); i=k.add(P).reshape(s[:2])
    k.grid(i,np.stack(np.broadcast_arrays(np.linspace(0,47/400,n)[None,:],np.linspace(0,18/400,7)[:,None]),-1)); k.outward(body); return k
# ---------------------------------------------------------------- shoes, built on the wearer's left foot
def shoe(body):
    """Round-toed flat with a stacked heel for the wearer's left foot, flat on z=0. Mirror every piece for the right.
    Returns upper, piping, sole, [straps], heel block, and the leg-warmer knit that goes on into the shoe."""
    NC=72; th=np.linspace(-np.pi,np.pi,NC,endpoint=False); c=np.array([42.,-14.]); D=np.stack([np.sin(th),-np.cos(th)],1)
    p=body.p; ft=p[(p[:,0]>0)&(p[:,2]<34)][:,:2]; sup=(ft-0)@np.stack([np.sin(np.linspace(-np.pi,np.pi,180,endpoint=False)),-np.cos(np.linspace(-np.pi,np.pi,180,endpoint=False))]); h=sup.max(0)+3.2; NN=np.stack([np.sin(np.linspace(-np.pi,np.pi,180,endpoint=False)),-np.cos(np.linspace(-np.pi,np.pi,180,endpoint=False))],1)
    dd=D@NN.T; num=(h-NN@c)[None,:]; r=np.min(np.where(dd>1e-6,num/np.maximum(dd,1e-6),1e9),1); 
    # a round toe: the outline is at least a broad oval in front
    t_=np.linspace(0,np.pi,181); ov=np.c_[43.2-25.6*np.sign(np.cos(t_))*np.abs(np.cos(t_))**.86,-50-46.5*np.sin(t_)**.86]; va=np.arctan2(ov[:,0]-c[0],-(ov[:,1]-c[1])); vr=np.linalg.norm(ov-c,axis=1); oi=np.argsort(va); front=np.abs(th)<va.max(); r=np.where(front,np.maximum(r,np.interp(th,va[oi],vr[oi])),r)
    # even spacing round the outline
    o=c+D*r[:,None]; lo=np.vstack([o,o[:1]]); o=even(lo,NC+1)[:-1]
    for _ in range(2): o=(np.roll(o,1,0)+2*o+np.roll(o,-1,0))/4
    v=o-c; an=np.arctan2(v[:,0],-v[:,1]); a=np.degrees(np.abs(an)); zo=np.interp(a,[0,25,60,100,140,180],[24,24,22,23,36,44])
    op=np.array([body.ray((*c,z),(np.sin(t),-np.cos(t),0)) for z,t in zip(zo,an)])
    for _ in range(6): op=(np.roll(op,1,0)+2*op+np.roll(op,-1,0))/4
    _,nor,dist=body.near(op); op+=nor*(2.0-dist)[:,None]
    k=Cloth(); rows=[]; S=np.linspace(0,1,15)
    for s in S:
        t=1-np.cos(s*np.pi/2); q=o+(op[:,:2]-o)*t**1.6; z=-.8+(op[:,2]+.8)*np.sin(s*np.pi/2)**.75; rows.append(np.c_[q,z])
    ids=tube(k,rows,uvs(15,NC+1)); P=k.pts(); n=len(P); fx=np.zeros(n,bool); fx[ids[0]]=True; fx[ids[-1]]=True
    k.relax([(toebox(body),1.4,False)],np.full(n,1.9),np.full(n,99.),fx,7,.3); P=k.pts(); P[ids[0]]=np.c_[o,np.full(NC,-.8)]; k.P=[P]
    top_rim=[e for e in k.rim() if P[e[0],2]>6]; rim_line=P[ids[-1]]; k.lip(top_rim,1.0,4)
    pipe=Cloth(); m=6; T=np.roll(rim_line,-1,0)-np.roll(rim_line,1,0); T/=np.linalg.norm(T,axis=1,keepdims=True); _,nn,_=body.near(rim_line); b=np.cross(T,nn); b/=np.linalg.norm(b,axis=1,keepdims=True); nn=np.cross(b,T)
    pid=np.array([pipe.add(rim_line+ .9*(np.cos(q)*nn+np.sin(q)*b)) for q in np.linspace(0,2*np.pi,m,endpoint=False)]); pid=np.r_[pid,pid[:1]]; pipe.grid(np.c_[pid,pid[:,:1]],uvs(m+1,NC+1)); pipe.outward(Skin(rim_line_tube(rim_line),tubef(NC)))
    # outsole: even welt that climbs to the heel, sprung toe, raised waist, and a separate stacked heel
    s=Cloth(); O=lambda e: o+ (o-c)/np.linalg.norm(o-c,axis=1,keepdims=True)*e; y=o[:,1]; FL=-8.2; HY=4.
    zt=1.2*ss(-y,55,92)+4.0*ss(y,-30,36); zb=FL+4.2*ss(-y,66,94)**1.3+4.4*ss(y,-34,HY-3)
    lev=[(1.0,0),(2.0,.03),(2.3,.10),(2.3,.30),(1.5,.35),(2.3,.40),(2.3,.63),(1.5,.68),(2.2,.73),(1.9,.93),(1.0,1.0)]
    sr=[np.c_[O(-.4),np.full(NC,-.7)],np.c_[O(-.1),zt-.4]]+[np.c_[O(e),zt+(zb-zt)*f] for e,f in lev]
    si=[s.add(q) for q in sr]
    def close(ring,z,flip):
        rr=[ring]; P0=s.pts()[ring]; mid=P0.mean(0)
        for f in(.6,.22): q=mid+(P0-mid)*f; q[:,2]=P0[:,2] if z is None else z; rr.append(s.add(q))
        g=np.array(rr); g=np.c_[g,g[:,:1]]; pc=s.pts()[g]; uv=(pc[:,:,:2]-[5,-100])/160; s.grid(g,uv,0,flip); cc=s.add([s.pts()[rr[-1]].mean(0)])[0]; 
        for i in range(NC):
            q=[int(rr[-1][i]),int(rr[-1][(i+1)%NC]),int(cc)]; q=q[::-1] if flip else q; s.F.append(q); s.UV.append([tuple((s.pts()[j][:2]-[5,-100])/160) for j in q]); s.M.append(0); s.owner.append(s.g)
    g=np.array(si); s.grid(np.c_[g,g[:,:1]],uvs(len(si),NC+1),0,True); s.g+=1; close(si[0],None,False); close(si[-1],None,True)
    h=Cloth(); O2=O(1.2); back=np.flatnonzero(O2[:,1]>HY); an2=np.arctan2(O2[back,0]-c[0],-(O2[back,1]-c[1]))%(2*np.pi); back=back[np.argsort(an2)]; arc=O2[back]
    side_=lambda p,q: p+(q-p)*((HY-p[1])/(q[1]-p[1])); A0=side_(O2[(back[0]-1)%NC],arc[0]); A1=side_(O2[(back[-1]+1)%NC],arc[-1])
    if A0[0]<A1[0]: pass
    br=np.linspace(0,1,9)[1:-1,None]; bend=np.c_[np.zeros(7),1.6*np.sin(np.pi*br[:,0])]; loop=np.vstack([A0[None],arc,A1[None],A1+(A0-A1)*br+bend]); mid=loop.mean(0); nh=len(loop)
    un=(loop-mid)/np.linalg.norm(loop-mid,axis=1,keepdims=True); top=-3.6
    hl=[(0,top),(0,top-.7),(-.7,top-1.0),(0,top-1.3),(0,top-2.4),(-.7,top-2.7),(0,top-3.0),(0,FL+.4),(-.7,FL)]
    hi=np.array([h.add(np.c_[loop+un*e,np.full(nh,z)]) for e,z in hl]+[h.add(np.c_[mid+(loop-mid)*f,np.full(nh,FL)]) for f in(.6,.25)]); h.grid(np.c_[hi,hi[:,:1]],uvs(len(hi),nh+1)); cc=h.add([[*mid,FL]])[0]
    for i in range(nh): h.F.append([int(hi[-1][i]),int(hi[-1][(i+1)%nh]),int(cc)]); h.UV.append([(.4,.98),(.6,.98),(.5,1.)]); h.M.append(0); h.owner.append(0)
    # crossed straps
    st=[]
    for j,(y0,y1,off) in enumerate([(-38,-5,1.7),(-5,-38,2.7)]):
        a=np.linspace(0,1,33); f=np.radians(4+172*a); yy=y0+(y1-y0)*ss(a,.02,.98); pp=np.array([body.ray((42,t,20),(np.cos(q),0,np.sin(q))) for t,q in zip(yy,f)])
        for _ in range(10): pp[1:-1]=(pp[:-2]+2*pp[1:-1]+pp[2:])/4
        pp=even(pp,33); loc,nor,dist=body.near(pp); nor=(np.roll(nor,1,0)+nor+np.roll(nor,-1,0)); nor[0]=nor[1];nor[-1]=nor[-2]; nor/=np.linalg.norm(nor,axis=1,keepdims=True); tan=np.gradient(pp,axis=0); sd=np.cross(tan,nor); sd/=np.linalg.norm(sd,axis=1,keepdims=True)
        g=strip(pp,sd,4,3.0); q=g.reshape(-1,3)
        for _ in range(3): loc,nr,ds=body.near(q); q=q+nr*np.where(ds<off,off-ds,0)[:,None]
        q=q.reshape(g.shape); z=Cloth(); i=z.add(q).reshape(33,4); z.grid(i,uvs(33,4),0); z.outward(body); z.lip(z.rim(),.5,.4); st.append(z)
    return k,pipe,s,st,h,heel_knit(body,rim_line)
def toebox(body):
    import bmesh
    p=body.p; q=p[(p[:,0]>0)&(p[:,1]<-26)&(p[:,2]<33)]; b=bmesh.new(); [b.verts.new(v) for v in q]; g=bmesh.ops.convex_hull(b,input=b.verts); bmesh.ops.recalc_face_normals(b,faces=b.faces)
    b.verts.index_update(); s=Skin([v.co[:] for v in b.verts],[[v.index for v in f.verts] for f in b.faces]); b.free(); return s
def rim_line_tube(L):
    return np.vstack([L+[0,0,.05],L-[0,0,.05]])
def tubef(n): return [[i,(i+1)%n,n+(i+1)%n,n+i] for i in range(n)]
# ---------------------------------------------------------------- small things
def ball(c,r,seg=20,rows=12,frame=np.eye(3)):
    k=Cloth(); t=np.linspace(-np.pi/2+.02,np.pi/2-.02,rows); a=np.linspace(-np.pi,np.pi,seg,endpoint=False); r=np.broadcast_to(r,3)
    tube(k,[np.asarray(c)+(np.stack([np.cos(q)*np.sin(a)*r[0],-np.cos(q)*np.cos(a)*r[1],np.full(seg,np.sin(q)*r[2])],1))@frame for q in t],uvs(rows,seg+1)); return k
def ring(c,R,r,ax1,ax2,seg=18,m=6):
    k=Cloth(); ax1,ax2=np.asarray(ax1,float),np.asarray(ax2,float); n=np.cross(ax1,ax2); a=np.linspace(0,2*np.pi,seg,endpoint=False); rows=[]
    for q in np.linspace(0,2*np.pi,m+1)[:-1]: rows.append(np.asarray(c)+(R+r*np.cos(q))*(np.cos(a)[:,None]*ax1+np.sin(a)[:,None]*ax2)+r*np.sin(q)*n)
    ids=np.array([k.add(x) for x in rows]); ids=np.r_[ids,ids[:1]]; k.grid(np.c_[ids,ids[:,:1]],uvs(m+1,seg+1)); 
    return k
def choker(body,height=839.,axis=12.):
    """Band round the neck with a bead. Returns band, hoop, cap, bead, clasp."""
    NC=64; th=np.linspace(-np.pi,np.pi,NC,endpoint=False); k=Cloth(); rows=[]
    for z in height+np.array([-5.5,-4,0,4,5.5]):
        q=[]; 
        for a in th:
            zz=z+1.5*np.cos(a)*-1; h=body.ray((0,axis,zz),(np.sin(a),-np.cos(a),0)); q.append(h+np.array([np.sin(a),-np.cos(a),0])*1.2)
        rows.append(np.array(q))
    R=np.array(rows)
    for _ in range(8): R=(np.roll(R,1,1)+2*R+np.roll(R,-1,1))/4
    R=np.array([ (lambda L,N,D: q+N*np.maximum(0,1.1-D)[:,None])(*body.near(q)) for q in R]); tube(k,list(R),uvs(5,NC+1)); k.lip(k.rim(),.7,1.5)
    f=R[0][NC//2]; b=R[2][0]; e=np.array([0,-1.,0]); c=f+[0,-1.6,-1.2]; hoop=ring(c,2.1,.45,(0,1,0),(0,0,1)); cap=ball(c+[0,-.4,-3.0],(1.5,1.5,1.1),12,7); 
    pc=c+np.array([0,0,-8.4]); L,N,D=body.near(pc[None]); pc=pc+N[0]*max(0,7.0-D[0]); pearl=ball(pc,5.8,24,14)
    clasp=ball(b+[0,1.0,0],(2.6,1.2,4.6),14,8); return k,hoop,cap,pearl,clasp
def bow(o,R,U,N,size,width,tails,drop=.45,obst=None,gap=1.6):
    """size: loop length. tails: list of (points in world mm)."""
    o=np.asarray(o,float); fr=[np.asarray(v,float)/np.linalg.norm(v) for v in(R,U,N)]; R,U,N=fr; out=Cloth(); n=25
    for s in(-1,1):
        t=np.linspace(0,1,n); rr=(1-np.cos(2*np.pi*t))/2; A=R*s*np.cos(drop)-U*np.sin(drop); B=U*np.cos(drop)+R*s*np.sin(drop)
        bend=-.10*size*np.sin(np.pi*rr); path=o+A*(rr**.9*size)[:,None]+N*((np.sin(2*np.pi*t))*size*.17*(.35+.65*rr)+size*.10+size*.06*rr)[:,None]+B*(-np.sin(2*np.pi*t)*size*.20*rr)[:,None]+B*(bend*0)[:,None]
        w=width/2*(.42+.58*ss(rr,0,.6)); side=B+N*(.22*np.sin(2*np.pi*t))[:,None]; side/=np.linalg.norm(side,axis=1,keepdims=True)
        g=strip(path,side,5,w); m=np.linspace(-1,1,5)**2; g+= N[None,None]*(m*-.05*size)[None,:,None]
        if obst is not None:
            q=g.reshape(-1,3)
            for ob in obst: L,Nn,D=ob.near(q,14); L=np.nan_to_num(L); D=np.nan_to_num(D,nan=99); q=q+Nn*np.where((D<gap)&(D>-10),gap-D,0)[:,None]
            g=q.reshape(g.shape)
        i=out.add(g).reshape(n,5); out.grid(i,uvs(n,5),0)
    for path in tails:
        p=curve(path,22); tan=np.gradient(p,axis=0); tan/=np.linalg.norm(tan,axis=1,keepdims=True); side=np.cross(N,tan); side/=np.linalg.norm(side,axis=1,keepdims=True); w=width/2*(.5+.5*ss(np.linspace(0,1,22),0,.16)); g=strip(p,side,4,w)
        g[-1]+=tan[-1]*np.array([0,1.3,2.6,3.9])[:,None]*width/11
        i=out.add(g).reshape(22,4); out.grid(i,uvs(22,4),0)
    k=ball(o+N*size*.17,(width*.46,width*.34,width*.55),16,9,frame=np.stack([R,-N,U])); return out,k
def hang(start,n,dx,length,skins,lift=2.4,sway=0):
    """A ribbon end drawn tight over whatever is below it, seen along n."""
    n=np.array([n[0],n[1],0],float); n/=np.linalg.norm(n); r=np.array([-n[1],n[0],0]); T=np.linspace(0,1,26); q=[]; s=[]
    for t in T:
        p=np.asarray(start)+r*(dx*t**.8+sway*np.sin(3*t))-np.array([0,0,1.])*length*t; q.append(p-n*p.dot(n)); best=-1e9
        for k in skins:
            h=k.t.ray_cast((p+n*250).tolist(),(-n).tolist())[0]
            if h: best=max(best,np.array(h[:]).dot(n))
        s.append(best+lift)
    s=np.array(s); s[0]=max(s[0],np.asarray(start).dot(n)); lo=s.copy()
    for _ in range(600): m=s.copy(); m[1:-1]=.5*(s[:-2]+s[2:]); s=np.maximum(lo,m); s[-1]=max(lo[-1],s[-2]-.2)
    return [a+n*v for a,v in zip(q,s)][::3]
