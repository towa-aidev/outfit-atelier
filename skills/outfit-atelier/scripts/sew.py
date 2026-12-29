"""Sew garments as quad grids that stay outside the body. World mm, front is -Y, the wearer's left is +X.

    from sew import *                       # Skin, Cloth, curve, coons, strip, tube ...
    body = Skin.of(bpy.data.objects['Body'])
    k = Cloth(); tube(k, rings); k.relax([(body, 0, True)], d=2, dmax=4, fixed=edge)
    k.outward(body); k.lip(k.rim(), 1, 4); k.build(collection, 'Top', [material])

`relax` is a geometric net that evens itself out between two distances. It is not a cloth simulation.
Finished shapes are in garments.py. Dimensions always come from measuring the wearer."""
import bpy
import numpy as np
from mathutils.bvhtree import BVHTree
from atelier import join_geometry, mm

def ss(x,a,b):
    """0 below a, 1 above b, smooth in between."""
    t=np.clip((np.asarray(x,float)-a)/(b-a),0,1); return t*t*(3-2*t)

class Skin:
    """A surface that cloth must stay outside of."""
    def __init__(s,p,f): s.p=np.asarray(p,float); s.faces=f; s.t=BVHTree.FromPolygons(s.p.tolist(),[list(map(int,q)) for q in f])
    @classmethod
    def of(cls,*objects):
        """From Blender objects, in world mm, with shape keys and modifiers applied."""
        return cls(*join_geometry(objects)[:2])
    def near(s,P,reach=1e9):
        """Closest surface points, their normals, and signed distances (positive outside)."""
        loc=np.full((len(P),3),np.nan); nor=np.zeros((len(P),3)); 
        for i,q in enumerate(P.tolist()):
            a,n,_,_=s.t.find_nearest(q,reach)
            if a is not None: loc[i]=a; nor[i]=n
        v=P-loc; dist=np.linalg.norm(v,axis=1); side=np.sign(np.einsum('ij,ij->i',v,nor)); side[side==0]=1
        return loc,nor,dist*side
    def ray(s,o,d):
        """First hit from o along d. Start inside a limb to find its skin."""
        d=np.asarray(d,float); d=d/np.linalg.norm(d); o=np.asarray(o,float)
        h=s.t.ray_cast(o.tolist(),d.tolist())[0]
        if h is None: raise ValueError(f'ray misses {o} {d}')
        return np.array(h[:])

def curve(pts,n,smooth=0):
    """Resample a polyline through pts at n even steps, rounded by Catmull-Rom."""
    p=np.asarray(pts,float); q=np.vstack([2*p[0]-p[1],p,2*p[-1]-p[-2]]); out=[]
    for i in range(len(p)-1):
        a,b,c,d=q[i:i+4]; t=np.linspace(0,1,40,endpoint=False)[:,None]
        out.append(.5*(2*b+(c-a)*t+(2*a-5*b+4*c-d)*t**2+(3*b-a-3*c+d)*t**3))
    return even(np.vstack(out+[p[-1:]]),n)
def even(p,n,w=None):
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(p,axis=0),axis=1))]; t=(np.linspace(0,1,n) if w is None else w)*s[-1]
    return np.stack([np.interp(t,s,p[:,k]) for k in range(p.shape[1])],1)
def coons(left,right,bottom,top):
    """rows x cols grid. left/right run bottom->top, bottom/top run left->right."""
    R,C=len(left),len(bottom); r=np.linspace(0,1,R)[:,None,None]; c=np.linspace(0,1,C)[None,:,None]
    g=(1-c)*left[:,None]+c*right[:,None]+(1-r)*bottom[None]+r*top[None]
    g-=(1-r)*(1-c)*left[0]+(1-r)*c*right[0]+r*(1-c)*left[-1]+r*c*right[-1]
    return g

class Cloth:
    """Quad mesh put together from grids whose edges may share points."""
    def __init__(s): s.P=[]; s.F=[]; s.UV=[]; s.M=[]; s.n=0; s.tag={}; s.owner=[]; s.g=0
    def add(s,pts):
        pts=np.asarray(pts,float).reshape(-1,3); i=np.arange(s.n,s.n+len(pts)); s.P.append(pts); s.n+=len(pts); return i
    def pts(s): s.P=[np.vstack(s.P)]; return s.P[0]
    def grid(s,ids,uv,mat=0,flip=False,tag=None):
        a=len(s.F); R,C=ids.shape
        for r in range(R-1):
            for c in range(C-1):
                k=[(r,c),(r,c+1),(r+1,c+1),(r+1,c)]
                if flip: k=k[::-1]
                q=[int(ids[x]) for x in k]; 
                if len(set(q))<4:
                    keep=[j for j in range(4) if q[j]!=q[j-1]]; k=[k[j] for j in keep]; q=[q[j] for j in keep]
                    if len(set(q))<3: continue
                s.F.append(q); s.UV.append([tuple(uv[x]) for x in k]); s.M.append(mat)
        s.owner+=[s.g]*(len(s.F)-a); s.g+=1
        if tag: s.tag[tag]=np.unique(ids)
    def outward(s,skin):
        """Turn whole connected patches so that they face away from the skin."""
        P=s.pts(); own=s.owner; own=np.array(own)
        for g in np.unique(own):
            k=np.flatnonzero(own==g); pick=k[::max(1,len(k)//60)]; c=np.array([P[s.F[i]].mean(0) for i in pick]); _,n,_=skin.near(c); v=0
            for i,m in zip(pick,n):
                q=P[s.F[i]]; v+=np.sign(np.cross(q[1]-q[0],q[2]-q[0]).dot(m))
            if v<0:
                for i in k: s.F[i]=s.F[i][::-1]; s.UV[i]=s.UV[i][::-1]
    def nbr(s):
        E=set()
        for f in s.F:
            for a,b in zip(f,f[1:]+f[:1]): E.add((min(a,b),max(a,b)))
        return np.array(sorted(E))
    def rim(s):
        n={}
        for f in s.F:
            for a,b in zip(f,f[1:]+f[:1]): n.setdefault((min(a,b),max(a,b)),[]).append((a,b))
        return [v[0] for v in n.values() if len(v)==1]
    def normals(s,P=None):
        P=s.pts() if P is None else P; N=np.zeros_like(P)
        for f in s.F:
            q=P[f]; v=np.cross(q[2]-q[0],q[-1]-q[1]) if len(f)==4 else np.cross(q[1]-q[0],q[2]-q[0]); N[f]+=v
        return N/np.maximum(np.linalg.norm(N,axis=1,keepdims=True),1e-9)
    def relax(s,skins,d,dmax,fixed,iters=60,lam=.5,mask=None):
        """Taut cloth: even out the net, keep each point between d and dmax from the skin."""
        P=s.pts(); E=s.nbr(); n=len(P); deg=np.bincount(E.ravel(),minlength=n)[:,None]
        d=np.broadcast_to(d,(n,)); dmax=np.broadcast_to(dmax,(n,)); move=np.ones(n,bool) if mask is None else mask
        for it in range(iters):
            S=np.zeros_like(P); np.add.at(S,E[:,0],P[E[:,1]]); np.add.at(S,E[:,1],P[E[:,0]])
            Q=P+lam*(S/np.maximum(deg,1)-P); go=move&~fixed; P[go]=Q[go]
            for skin,extra,main in skins:
                idx=np.flatnonzero(move); loc,nor,dist=skin.near(P[idx]); need=(d[idx] if main else extra)
                low=dist<need; 
                if not main: low&=(dist>-12)
                push=np.where(low,need-dist,0)
                if main: push=np.where(dist>dmax[idx],(dmax[idx]-dist)*.6,push)
                far=np.abs(dist)>1.0
                dirn=np.where(far[:,None],(P[idx]-loc)/np.where(far,dist,1)[:,None],nor)
                P[idx]+=dirn*push[:,None]
        s.P=[P]; return P
    def lip(s,rim,depth,back,mat_from=True):
        """Fold an open edge to the inside so that the cloth shows its thickness."""
        P=s.pts(); N=s.normals(P); nxt={}
        for a,b in rim: nxt[a]=b
        inn={}
        F0=len(s.F); faces={}
        for k,f in enumerate(s.F):
            for a,b in zip(f,f[1:]+f[:1]): faces[(a,b)]=k
        # direction into the cloth: average of the neighbours that are not on the rim
        E=s.nbr(); on=set(x for e in rim for x in e); acc={}
        for a,b in E:
            for u,v in((a,b),(b,a)):
                if u in on and v not in on: acc.setdefault(u,[]).append(P[v]-P[u])
        def inward(u):
            v=np.mean(acc.get(u,[np.zeros(3)]),0); v=v-N[u]*v.dot(N[u]); l=np.linalg.norm(v); return v/l if l>1e-6 else v
        ids=sorted(on); q=np.array([P[u]-N[u]*depth for u in ids]); r=np.array([P[u]-N[u]*depth+inward(u)*back for u in ids])
        i1=dict(zip(ids,s.add(q))); i2=dict(zip(ids,s.add(r)))
        for a,b in rim:
            k=faces[(a,b)]; f=s.F[k]; ua=s.UV[k][f.index(a)]; ub=s.UV[k][f.index(b)]; e=.004
            s.F+= [[b,a,int(i1[a]),int(i1[b])],[int(i1[b]),int(i1[a]),int(i2[a]),int(i2[b])]]
            dn=lambda t,m:(t[0],t[1]+m*e)
            s.UV+= [[ub,ua,dn(ua,1),dn(ub,1)],[dn(ub,1),dn(ua,1),dn(ua,2),dn(ub,2)]]; s.M+= [s.M[k]]*2
        s.pts()
    def skin(s): return Skin(s.pts(),s.F)
    def build(s,coll,name,mats):
        P=s.pts(); ok=[]
        for i,f in enumerate(s.F):
            q=P[f]; ar=sum(np.linalg.norm(np.cross(q[j]-q[0],q[j+1]-q[0])) for j in range(1,len(f)-1)); ok.append(ar>1e-5 and all(np.linalg.norm(np.cross(q[j]-q[0],q[j+1]-q[0]))>1e-6 for j in range(1,len(f)-1)))
        s.F,s.UV,s.M=[[x for x,o in zip(L,ok) if o] for L in(s.F,s.UV,s.M)]
        used=np.zeros(len(P),bool); used[[i for f in s.F for i in f]]=True; m=np.cumsum(used)-1
        me=bpy.data.meshes.new(name); me.from_pydata((P[used]/mm()).tolist(),[],[[int(m[i]) for i in f] for f in s.F]); me.update()
        uv=me.uv_layers.new(name='GarmentUV',do_init=False); flat=np.array([c for f in s.UV for c in f],'f4'); uv.uv.foreach_set('vector',flat.ravel())
        for x in mats: me.materials.append(x)
        me.polygons.foreach_set('material_index',s.M); me.polygons.foreach_set('use_smooth',[True]*len(s.F)); me.update()
        if me.validate(clean_customdata=False): print('! validate changed',name)
        o=bpy.data.objects.new(name,me); coll.objects.link(o); return o

def strip(path,side,n_across=3,w=None):
    """rows along path, columns across. side: unit vectors per path point, w: half widths."""
    t=np.linspace(-1,1,n_across)[None,:,None]; return path[:,None]+side[:,None]*t*np.asarray(w).reshape(-1,1,1)

def uvs(R,C): return np.stack(np.meshgrid(np.linspace(0,1,C),np.linspace(0,1,R)),-1)
def tube(k,rows,uv=None,mat=0):
    """Closed rings sewn bottom to top into cloth k. Returns the point ids, one row per ring."""
    ids=np.array([k.add(r) for r in rows]); k.grid(np.c_[ids,ids[:,:1]],uvs(len(rows),len(rows[0])+1) if uv is None else uv,mat); return ids
def mirror(k):
    """The same piece for the other side of the body."""
    m=Cloth(); m.P=[k.pts()*[-1,1,1]]; m.n=k.n; m.F=[f[::-1] for f in k.F]; m.UV=[u[::-1] for u in k.UV]; m.M=list(k.M); m.owner=list(k.owner); m.g=k.g; return m
def face_out(ob):
    """Turn the faces of a closed small object (bead, sole, knot) outwards."""
    import bmesh
    bm=bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.recalc_face_normals(bm,faces=bm.faces); bm.to_mesh(ob.data); bm.free()
