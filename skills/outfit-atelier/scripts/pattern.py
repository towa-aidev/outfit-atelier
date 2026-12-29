"""Cut world-space sections from evaluated triangles, then sew editable quad panels.
Coordinates are in scene millimetres. No third-party packages outside Blender.
"""
from pathlib import Path

import bpy
import numpy as np
from atelier import fresh, join_geometry, mm, picture_stem


def _hull(pts):
    # CCW monotone chain. Do not follow small clefts between body parts.
    p = sorted(set(map(tuple, np.round(pts, 6))))
    def chain(seq):
        result = []
        for c in seq:
            while len(result) >= 2:
                a, b = result[-2:]
                if (b[0]-a[0])*(c[1]-a[1]) > (b[1]-a[1])*(c[0]-a[0]):
                    break
                result.pop()
            result.append(c)
        return result[:-1]
    loop = np.asarray(chain(p) + chain(reversed(p)), dtype=float)
    if len(loop)<3:
        raise ValueError("The section has no area. Check axis, level and crop.")
    return loop


class Sections:
    def __init__(self, points, triangles):
        self.p = np.asarray(points, dtype=float)
        f = np.asarray(triangles, dtype=int)
        edges = np.vstack([f[:,[0,1]], f[:,[1,2]], f[:,[2,0]]])
        edges = np.unique(np.sort(edges, axis=1), axis=0)
        self.a, self.b = self.p[edges].transpose(1,0,2)

    @classmethod
    def from_objects(cls, objects):
        p, f, _ = join_geometry(objects)
        return cls(p, f)

    @classmethod
    def from_npz(cls, path):
        with np.load(path, allow_pickle=False) as data:
            return cls(data['p'], data['f'])

    def cut(self, level, axis=2, box=None):
        """Crop the intersection points with optional world XYZ limits, e.g. {0: (0,100)}."""
        if axis not in (0,1,2):
            raise ValueError("axis must be 0 (X), 1 (Y) or 2 (Z)")
        idx = (self.a[:,axis] < level) != (self.b[:,axis] < level)
        start, delta = self.a[idx], self.b[idx]-self.a[idx]
        q = start + delta * ((level-start[:,axis])/delta[:,axis])[:,None]
        for k, (lo,hi) in (box or {}).items():
            q = q[(q[:,k]>=lo)&(q[:,k]<=hi)]
        if len(q)<3:
            raise ValueError(f"No usable section at {level} mm on axis {axis}.")
        return q

    def rings(self, levels, ease, *, axis=2, box=None, steps=80, start=-np.pi, stop=np.pi,
              closed=True):
        """Produce an offset convex envelope. One isolated body region per panel.
        For +Z the seam is at +Y, and angle 0 is front (-Y)."""
        z = np.asarray(levels, dtype=float)
        if z.ndim!=1 or len(z)<2 or not np.all(np.diff(z)>0):
            raise ValueError("Use two or more strictly increasing section levels.")
        if steps<3 or stop<=start or (closed and not np.isclose(stop-start,2*np.pi)):
            raise ValueError("Check azimuth and section count. Use closed=False for partial panels.")
        theta = np.linspace(start, stop, steps, endpoint=not closed)
        rays = np.column_stack([np.sin(theta), -np.cos(theta)])
        planes = [(axis+1)%3, (axis+2)%3]
        gap = np.broadcast_to(np.asarray(ease, float), z.shape)
        rings = np.empty((len(z), steps, 3), dtype=float)
        for i, level in enumerate(z):
            cloud = self.cut(level, axis, box)
            hull = _hull(cloud[:,planes])
            anchor = hull.mean(0)
            # Prefer stable centering when the bounding box centre lies inside the hull.
            tangent = np.roll(hull,-1,axis=0) - hull
            norm = np.column_stack([tangent[:,1], -tangent[:,0]])
            norm /= np.linalg.norm(norm,axis=1,keepdims=True)
            mid = (hull.min(0)+hull.max(0))/2
            if np.all(np.sum((hull-mid)*norm,axis=1)>1e-7):
                anchor = mid
            distance = np.sum((hull-anchor)*norm,axis=1) + gap[i]
            denom = norm @ rays.T
            radius = np.min(distance[:,None]/np.maximum(denom,1e-12), axis=0)
            if not np.all(radius>0):
                raise ValueError(f"Invalid ease at level {level}.")
            rings[i][:,planes] = anchor + radius[:,None]*rays
            rings[i,:,axis] = level
        return rings


def fabric(name, hex_rgb, roughness=.68, metal=0., *, smooth=None):
    """Create an independent material from sRGB. Existing materials are untouched.
    Give `smooth` a short reason when the surface needs no relief picture."""
    c = np.array(list(bytes.fromhex(hex_rgb.lstrip('#'))),float)/255
    if len(c)!=3:
        raise ValueError("Specify six hexadecimal digits.")
    rgba = (*np.where(c<=.04045, c/12.92, ((c+.055)/1.055)**2.4), 1.)
    mat = bpy.data.materials.new(name)
    if mat.node_tree is None:
        mat.use_nodes = True
    mat.diffuse_color = rgba
    mat.roughness, mat.metallic = roughness, metal
    bsdf = next(n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
    bsdf.inputs['Base Color'].default_value = rgba
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metal
    if smooth is not None:
        no_relief(mat, smooth)
    return mat


def no_relief(material, reason):
    """Record why a surface has no relief picture, or why an existing one differs from the rule."""
    reason = str(reason).strip()
    if not reason:
        raise ValueError("Write the reason, e.g. 'plain satin' or 'metal, no engraving'.")
    material['relief_note'] = reason
    return material


def relief_picture(path, heights_mm, size_mm, *, tile=True):
    """Save cloth heights as a tangent-space normal map with green up, the glTF convention.

    `heights_mm[0]` is the top row of the picture. `size_mm` is the width and height the whole
    picture covers on the cloth, so that the slopes are those of the real fabric."""
    h = np.asarray(heights_mm, dtype=float)
    if h.ndim != 2 or min(h.shape) < 4 or not np.isfinite(h).all():
        raise ValueError("Expected a finite (rows, columns) array of heights.")
    path = fresh(path)
    if path.suffix.lower() != '.png' or not picture_stem(path.name)[1]:
        raise ValueError("Name it after the colour picture: Knit.png and Knit-Normal.png.")
    step = size_mm[0]/h.shape[1], size_mm[1]/h.shape[0]
    p = np.pad(h, 1, mode='wrap' if tile else 'edge')
    n = np.stack([-(p[1:-1, 2:]-p[1:-1, :-2])/(2*step[0]),      # rises to the right: leans left
                  -(p[:-2, 1:-1]-p[2:, 1:-1])/(2*step[1]),      # up is against the row order
                  np.ones_like(h)], -1)
    n /= np.linalg.norm(n, axis=2, keepdims=True)
    data = np.ones((*h.shape, 4), np.float32)
    data[:, :, :3] = n[::-1]*.5+.5
    img = bpy.data.images.new(path.name, h.shape[1], h.shape[0], is_data=True)
    try:
        img.pixels.foreach_set(data.ravel())
        img.file_format = 'PNG'
        img.save(filepath=str(path))
    finally:
        bpy.data.images.remove(img)
    return path


def cloth_pictures(material, color, normal, *, repeat=(1, 1), strength=1., uv='GarmentUV'):
    """Attach a colour picture and its normal map through one shared mapping, so they stay aligned."""
    color, normal = Path(color).resolve(strict=True), Path(normal).resolve(strict=True)
    if picture_stem(normal.name) != (picture_stem(color.name)[0], True):
        raise ValueError(f"Name it after the colour picture: {color.stem}-Normal{normal.suffix}")
    tree = material.node_tree
    bsdf = next(n for n in tree.nodes if n.type == 'BSDF_PRINCIPLED')
    if bsdf.inputs['Normal'].links or bsdf.inputs['Base Color'].links:
        raise ValueError(f"{material.name} already has pictures. Work on a copy of the material.")
    spot = tree.nodes.new('ShaderNodeUVMap')
    spot.uv_map = uv
    tile = tree.nodes.new('ShaderNodeMapping')
    tile.inputs['Scale'].default_value = (*repeat, 1)
    tree.links.new(spot.outputs['UV'], tile.inputs['Vector'])
    bend = tree.nodes.new('ShaderNodeNormalMap')
    bend.uv_map = uv
    bend.inputs['Strength'].default_value = strength
    for file, space, target in [(color, 'sRGB', bsdf.inputs['Base Color']), (normal, 'Non-Color', bend.inputs['Color'])]:
        shot = tree.nodes.new('ShaderNodeTexImage')
        shot.image = bpy.data.images.load(str(file), check_existing=True)
        shot.image.colorspace_settings.name = space
        tree.links.new(tile.outputs['Vector'], shot.inputs['Vector'])
        tree.links.new(shot.outputs['Color'], target)
    tree.links.new(bend.outputs['Normal'], bsdf.inputs['Normal'])
    if 'relief_note' in material:
        del material['relief_note']
    return material


def panel(collection, name, rows, material, *, closed=True, reverse=False):
    """Sew ordered rings without welded UV seams. Each new panel has its own 0–1 UV space."""
    p = np.asarray(rows,dtype=float)
    if p.ndim!=3 or p.shape[2]!=3 or len(p)<2 or p.shape[1]<3 or not np.isfinite(p).all():
        raise ValueError("Expected a finite (row count, column count, 3) array.")
    n,m = p.shape[:2]
    cols = m if closed else m-1
    i,j = np.indices((n-1,cols))
    a,b = i*m+j, i*m+(j+1)%m
    quads = np.stack([a,b,b+m,a+m],-1).reshape(-1,4)
    u = np.stack([j,j+1,j+1,j],-1)/cols
    v = np.stack([i,i,i+1,i+1],-1)/(n-1)
    uv = np.stack([u,v],-1).reshape(-1,4,2)
    if reverse:
        quads = quads[:,::-1]
        uv = uv[:,::-1].copy()
        uv[:,:,0] = 1-uv[:,:,0]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata((p.reshape(-1,3)/mm()).tolist(), [], quads.tolist())
    mesh.update()
    if mesh.validate(clean_customdata=False):
        raise ValueError(f"Panel needs topology correction: {name}")
    layer = mesh.uv_layers.new(name='GarmentUV', do_init=False)
    layer.uv.foreach_set('vector',np.ascontiguousarray(uv,dtype='f4').ravel())
    mesh.materials.append(material)
    mesh.polygons.foreach_set('use_smooth', np.ones(len(quads),dtype=np.bool_))
    mesh.update()
    garment = bpy.data.objects.new(name,mesh)
    collection.objects.link(garment)
    return garment
