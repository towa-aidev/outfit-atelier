"""Blender-only helpers for creating and checking separate outfit collections."""
from contextlib import contextmanager
from pathlib import Path
import hashlib
import json
import re
import bpy
import numpy as np
from mathutils import Matrix
from mathutils.bvhtree import BVHTree

SURFACES = {'MESH', 'CURVE', 'SURFACE', 'FONT'}


def fresh(path):
    path = Path(path).expanduser().absolute()
    if path.exists() or path.is_symlink():
        raise FileExistsError(f"Choose a new output path: {path}")
    path.parent.mkdir(exist_ok=True, parents=True)
    return path


def record(path, payload):
    with fresh(path).open('x', encoding='utf-8') as out:
        json.dump(payload, out, indent=2, ensure_ascii=False, allow_nan=False)
    print(f"Report: {path}", flush=True)


def open_model(path, *, embedded_only=False):
    if not bpy.app.background:
        raise RuntimeError("Use a separate background Blender process.")
    path = Path(path).expanduser().resolve(strict=True)
    ext = path.suffix.lower()
    if ext == '.blend':
        status = bpy.ops.wm.open_mainfile(filepath=str(path), load_ui=False, use_scripts=False)
    elif ext in {'.fbx', '.glb', '.gltf'}:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        if ext == '.fbx':
            if embedded_only and 'fbx' in dir(bpy.ops.import_scene):
                # Verify included media, with nearby-file searches disabled.
                status = bpy.ops.import_scene.fbx(filepath=str(path), use_image_search=False)
            else:
                status = bpy.ops.wm.fbx_import(filepath=str(path))
        else:
            status = bpy.ops.import_scene.gltf(filepath=str(path), import_pack_images=True)
    else:
        raise ValueError(f"Use a BLEND, FBX or glTF model: {path}")
    if 'FINISHED' not in status:
        raise RuntimeError(f"Could not load {path}")
    bpy.context.view_layer.update()
    return bpy.context.scene


def mm(scene=None):
    # Unitless files use the usual 1 BU = 1 m convention. Preserve authored scale.
    s = (scene or bpy.context.scene).unit_settings
    return 1000.0 * (s.scale_length if s.system != 'NONE' else 1.0)


def group(name):
    g = bpy.data.collections.get(name)
    root = bpy.context.scene.collection
    if g is None or g not in list(root.children_recursive):
        raise ValueError(f"No collection with this exact name in the current scene: {name!r}")
    return g


def add_group(name, parent=None):
    if name in bpy.data.collections:
        raise ValueError(f"Collection already exists: {name}")
    coll = bpy.data.collections.new(name)
    (parent or bpy.context.scene.collection).children.link(coll)
    return coll


def file_mm(path, name):
    """Millimetres per unit in the .blend that holds this collection, or None if it has no scene to say so."""
    with bpy.data.temp_data() as side:       # read apart, so that nothing in the open file is added or renamed
        with side.libraries.load(str(path), link=False) as (src, dst):
            dst.scenes = list(src.scenes)
        rows = [(name in {c.name for c in s.collection.children_recursive}, mm(s)) for s in side.scenes]
    found = {size for used, size in rows if used} or {size for _, size in rows}
    if len(found) > 1:
        raise ValueError(f"The scenes of {Path(path).name} have different unit scales: {sorted(found)} mm per unit. "
                         f"Keep {name!r} in one scene.")
    return found.pop() if found else None


def keep_size(new, wear, factor):
    """Give objects from a file with other units their real size back. Meshes stay as they are, only objects scale.
    `new` is everything that came in, also a parent or bones outside the clothing. `wear` is measured afterwards."""
    if abs(factor-1) < 1e-6:
        return
    def sizes():
        bpy.context.view_layer.update()
        found = {}
        with awake(wear):
            for o in wear:
                if o.type in SURFACES:
                    try:
                        found[o.name] = evaluated(o)[0]
                    except NoSurfaceError:
                        pass
        return found
    before = sizes()
    # What is only shown through an instance takes the scale of its instancer.
    shown = {m for o in new if o.instance_collection for m in o.instance_collection.all_objects}-set(wear)
    for o in new:
        if o.parent is None and o not in shown:
            o.matrix_world = Matrix.Scale(factor, 4) @ o.matrix_basis
            if o.animation_data:
                o.update_tag(refresh={'TIME'})   # keys would put the old size back at the next frame, so let them do it now
    after = sizes()
    off = [n for n, p in before.items() if abs(after[n]-p*factor).max() > .01+1e-5*abs(p*factor).max()]
    if off:
        raise ValueError(f"These pieces could not be brought to their real size: {off[:10]}. Animation or a constraint holds "
                         "them. Give both files the same Unit Scale first, or apply it in a copy.")
    print(f"The unit scales differ. Clothing scaled by {factor:g} to keep its real size.", flush=True)


def append_group(path, name, parent=None):
    """Append a local editable collection in its real size. Do not select by name again after a conflict."""
    p = Path(path).expanduser().resolve(strict=True)
    if p.suffix.lower() != '.blend':
        raise ValueError("Collection append requires a .blend file.")
    prior = set(bpy.data.objects)
    with bpy.data.libraries.load(str(p), link=False) as (src, dst):
        if name not in src.collections:
            raise ValueError(f"No such collection in {p.name}: {name!r}")
        dst.collections = [name]
    coll = dst.collections[0]
    if coll is None:
        raise ValueError(f"Could not append {name}")
    (parent or bpy.context.scene.collection).children.link(coll)
    bpy.context.view_layer.update()
    source = file_mm(p, name)
    if source is None:
        print(f"{p.name} has no scene, so its unit scale is unknown. Taken as the one of this file.", flush=True)
    else:
        keep_size(set(bpy.data.objects)-prior, list(coll.all_objects), source/mm())
    return coll


def select_parts(names=(), groups=()):
    scene = bpy.context.scene
    objects = {}
    for n in names:
        o = scene.objects.get(n)
        if o is None or o.type not in SURFACES:
            raise ValueError(f"Specify an existing surface object: {n!r}")
        objects[o.name] = o
    for n in groups:
        surfaces = [o for o in group(n).all_objects if o.type in SURFACES]
        if not surfaces:
            raise ValueError(f"No surfaces in body collection: {n!r}")
        objects.update((o.name, o) for o in surfaces)
    if not objects:
        raise ValueError("Identify the body with --body or --body-group after inspect.")
    return list(objects.values())


def visible_avatar(groups=(), exclude=()):
    """Fitting context on a reviewed single avatar, never a measurement or export selection."""
    bpy.context.view_layer.update()

    def render_members(layer):
        if layer.exclude or layer.collection.hide_render or layer.holdout:
            return
        yield from layer.collection.objects
        for child in layer.children:
            yield from render_members(child)

    members = set(render_members(bpy.context.view_layer.layer_collection))
    if groups:
        members.intersection_update(o for name in groups for o in group(name).all_objects)
    members.difference_update(exclude)
    parts = [o for o in bpy.context.scene.objects if o in members and
             (o.type in SURFACES or o.type == 'CURVES' or o.is_instancer) and
             o.visible_get() and not o.hide_render]
    if not parts:
        raise ValueError("No visible avatar parts. Check the selected collections and view layer.")
    return parts


class NoSurfaceError(ValueError):
    """An object can be visible even when it has no triangles for a surface test."""


def save_draft(path, pack=True, portable=False):
    """Write an independent .blend, never a revision on top of a source."""
    path = fresh(path)
    if not bpy.app.background or path.suffix.lower() != '.blend':
        raise ValueError("Save drafts as .blend in background mode.")
    bpy.context.preferences.filepaths.save_version = 0
    bpy.context.preferences.filepaths.file_preview_type = 'NONE'
    if pack:
        for img in bpy.data.images:
            if img.source == 'FILE' and img.users and not img.packed_file and not img.library:
                img.pack()
    if portable:
        if any(d.library is not None and d.users for data in
               (bpy.data.objects, bpy.data.meshes, bpy.data.materials, bpy.data.images,
                bpy.data.collections, bpy.data.node_groups) for d in data):
            raise ValueError('Localize linked dependencies in a separate draft first.')
        for img in bpy.data.images:
            if img.users and img.source == 'FILE' and img.packed_file:
                suffix = Path(img.filepath).suffix or '.'+img.file_format.lower()
                leaf = bpy.path.clean_name(img.name)
                if not leaf.lower().endswith(suffix.lower()):
                    leaf += suffix
                img.filepath_raw = '//textures/'+leaf
                for entry in img.packed_files:
                    entry.filepath = img.filepath_raw
    bpy.context.view_layer.update()
    status = bpy.ops.wm.save_as_mainfile(filepath=str(path), copy=True, relative_remap=not portable, compress=True)
    if 'FINISHED' not in status or not path.is_file():
        raise RuntimeError(f"Save failed for {path}")
    return path


def signature(ob):
    """Fingerprint the editable body, including shape-key coordinates and their active values."""
    if ob.type != 'MESH':
        return {}
    mesh = ob.data
    def coords(points):
        array = np.empty(len(points)*3, dtype=np.float32)
        points.foreach_get('co', array)
        return hashlib.sha256(array.tobytes()).hexdigest()
    topology = hashlib.sha256()
    for col, prop in [(mesh.loops, 'vertex_index'), (mesh.polygons, 'loop_start')]:
        a = np.empty(len(col), dtype=np.int32)
        col.foreach_get(prop, a)
        topology.update(a.tobytes())
    keys = mesh.shape_keys
    return dict(vertices=len(mesh.vertices), faces=len(mesh.polygons),
                position_sha256=coords(mesh.vertices), topology_sha256=topology.hexdigest(),
                keys=[dict(name=k.name, value=k.value, sha256=coords(k.data))
                      for k in keys.key_blocks] if keys else [])


def image_info():
    result = []
    for i in bpy.data.images:
        if not i.users or i.source not in {'FILE', 'TILED', 'SEQUENCE', 'MOVIE'}:
            continue
        packed = bool(i.packed_file)
        on_disk = Path(bpy.path.abspath(i.filepath, library=i.library)).is_file() if i.filepath else False
        result.append(dict(name=i.name, source=i.source, pixels=list(i.size), packed=packed,
                           color_space=i.colorspace_settings.name, path=i.filepath,
                           missing=i.source=='FILE' and not (packed or on_disk)))
    return result


def inventory(scene):
    data, everything = [], list(scene.objects)
    shown = {o: (o.visible_get(), [c.name for c in o.users_collection]) for o in everything}
    with awake(everything):
        place = {o: ([list(r) for r in o.matrix_world], [round(v*mm(), 4) for v in o.dimensions]) for o in everything}
    for o in everything:
        row = dict(name=o.name, type=o.type, collections=shown[o][1],
                   parent=o.parent.name if o.parent else None, visible=shown[o][0],
                   hide_render=o.hide_render, matrix_world=place[o][0], size_mm=place[o][1],
                   modifiers=[m.type for m in o.modifiers])
        if o.type == 'MESH':
            row.update(signature(o), uv_layers=[u.name for u in o.data.uv_layers],
                       materials=[m.name if m else None for m in o.data.materials])
        data.append(row)
    return dict(scene=scene.name, frame=scene.frame_current, mm_per_unit=mm(), objects=data,
                collections={c.name: [x.name for x in c.children]
                             for c in scene.collection.children_recursive}, images=image_info())


@contextmanager
def awake(objects):
    """Read pieces that are switched off in the viewport at their real place.

    Blender does not work out the place, bones and modifiers of an object while it, or every collection it is in, is
    disabled in viewports or excluded. Its old values would be read, as if it lay at the origin. Switch such objects on
    inside this block and put everything back afterwards. Objects hidden with the eye icon are worked out anyway."""
    root, on = bpy.context.scene.collection, set()
    def walk(layer, off):
        off = off or layer.collection.hide_viewport
        if not off and not layer.exclude:
            on.update(layer.collection.objects)
        for child in layer.children:
            walk(child, off)
    walk(bpy.context.view_layer.layer_collection, False)
    off = [o for o in objects if o.hide_viewport]
    added = [o for o in objects if o not in on]
    try:
        for o in off:
            o.hide_viewport = False
        for o in added:
            root.objects.link(o)
        if off or added:
            bpy.context.view_layer.update()
        yield bool(off or added)
    finally:
        for o in off:
            o.hide_viewport = True
        for o in added:
            if o.name in root.objects:
                root.objects.unlink(o)
        if off or added:
            bpy.context.view_layer.update()


def evaluated(obj, dg=None, audit=False):
    """Copy triangles in evaluated world millimetres. Include modifier output and shape keys. Hidden pieces work too."""
    with awake([obj]) as woken:
        return read_surface(obj, bpy.context.evaluated_depsgraph_get() if woken or dg is None else dg, audit)


def read_surface(obj, dg, audit):
    ev = obj.evaluated_get(dg)
    if not ev.is_evaluated:
        raise ValueError(f"Blender does not work out where {obj.name} is, because something keeps it hidden. "
                         "Show it in a copy of the file first.")
    mesh = ev.to_mesh()
    if mesh is None:
        raise NoSurfaceError(f"No mesh conversion for {obj.name}")
    try:
        mesh.calc_loop_triangles()
        if not mesh.loop_triangles:
            raise NoSurfaceError(f"Empty surface in selection: {obj.name}")
        xyz = np.empty((len(mesh.vertices), 3), np.float32)
        mesh.vertices.foreach_get('co', xyz.ravel())
        matrix = np.asarray(ev.matrix_world, dtype=np.float64)
        points = (xyz @ matrix[:3, :3].T + matrix[:3, 3]) * mm()
        tris = np.empty((len(mesh.loop_triangles), 3), np.int32)
        mesh.loop_triangles.foreach_get('vertices', tris.ravel())
        if not np.isfinite(points).all():
            raise ValueError(f"Non-finite coordinates: {obj.name}")
        info = dict(vertices=len(points), triangles=len(tris),
                    bounds_mm=[points.min(0).round(4).tolist(), points.max(0).round(4).tolist()])
        if audit:
            info.update(materials=[m.name if m else None for m in mesh.materials],
                        active_uv=mesh.uv_layers.active.name if mesh.uv_layers.active else None)
            pa, pb, pc = points[tris].transpose(1,0,2)
            areas = np.linalg.norm(np.cross(pb-pa, pc-pa), axis=1)
            info['degenerate_triangles'] = int((areas < 1e-9).sum())
            if mesh.uv_layers.active:
                uv = np.empty((len(mesh.loops), 2), np.float32)
                mesh.uv_layers.active.uv.foreach_get('vector', uv.ravel())
                if not np.isfinite(uv).all():
                    raise ValueError(f"Non-finite UVs: {obj.name}")
                loops = np.empty_like(tris)
                mesh.loop_triangles.foreach_get('loops', loops.ravel())
                a, b, c = uv[loops].astype(np.float64).transpose(1,0,2)
                s, t = (b-a).T, (c-a).T
                det = s[0]*t[1] - s[1]*t[0]
                info.update(flat_uv_triangles=int((abs(det)<1e-14).sum()),
                            mirrored_uv_triangles=int((det < -1e-14).sum()),
                            uv_outside_01=int(np.any((uv < -1e-5) | (uv > 1.00001), axis=1).sum()))
        return points, tris, info
    finally:
        ev.to_mesh_clear()


def join_geometry(objects, dg=None):
    points, tris, stops = [], [], []
    n = 0
    with awake(objects) as woken:
        for ob in objects:
            v, f, _ = evaluated(ob, None if woken else dg)
            points.append(v)
            tris.append(f+n)
            n += len(v)
            stops.append(n)
    if not points:
        raise ValueError("No surface to sample.")
    return np.vstack(points), np.vstack(tris), np.asarray(stops)


def measure_file(objects, path):
    if Path(path).suffix.lower() != '.npz':
        raise ValueError("Use .npz for measurements.")
    p, f, stops = join_geometry(objects)
    with fresh(path).open('xb') as buf:
        np.savez_compressed(buf, p=p, f=f, ends=stops,
                            objects=np.asarray([o.name for o in objects]), mm_per_unit=mm())
    print(f"Measured {len(p)} vertices and {len(f)} faces in world mm: {path}")


FACE_FAULTS = ('ngons', 'loose_vertices', 'loose_edges', 'crowded_edges', 'degenerate_triangles')


def keep_faces(ob, reason):
    """Record why the faces of a piece stay as they are, e.g. an existing garment that is not remade."""
    if not str(reason).strip():
        raise ValueError("Give a short reason.")
    ob['faces_note'] = str(reason).strip()


def topology_report(objects, against=None):
    """Face make-up per garment, and how far a lighter version lies from its source surface.

    'fix' lists faults that a finished garment must not have, 'where_mm' the first places of each.
    With a reason recorded by keep_faces they are listed under 'look' instead."""
    with awake([*objects, *(against or ())]):
        return count_faces(objects, against)


def count_faces(objects, against):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    parts, geometry = {}, {}
    for o in objects:
        p, f, info = evaluated(o, dg)
        ev = o.evaluated_get(dg)
        mesh = ev.to_mesh()
        try:
            sides = np.empty(len(mesh.polygons), np.int32)
            mesh.polygons.foreach_get('loop_total', sides)
            used = np.empty(len(mesh.loops), np.int32)
            mesh.loops.foreach_get('edge_index', used)
            ends = np.empty(len(mesh.edges)*2, np.int32)
            mesh.edges.foreach_get('vertices', ends)
            faces = np.bincount(used, minlength=len(mesh.edges))
            valence = np.bincount(ends, minlength=len(mesh.vertices))
            corner = np.empty(len(mesh.loops), np.int32)
            mesh.loops.foreach_get('vertex_index', corner)
            first = np.empty(len(mesh.polygons), np.int32)
            mesh.polygons.foreach_get('loop_start', first)
            pa, pb, pc = p[f].transpose(1, 0, 2)
            thin = np.linalg.norm(np.cross(pb-pa, pc-pa), axis=1) < 1e-9        # the same limit as in evaluated
            middle = p[ends.reshape(-1, 2)].mean(axis=1)
            spots = dict(ngons=[p[corner[a:a+n]].mean(0) for a, n in zip(first[sides>4][:8], sides[sides>4])],
                         loose_vertices=p[valence==0][:8], loose_edges=middle[faces==0][:8],
                         crowded_edges=middle[faces>2][:8], degenerate_triangles=p[f[thin]][:8].mean(axis=1))
            row = dict(triangles=info['triangles'], quads=int((sides==4).sum()),
                       triangle_faces=int((sides==3).sum()), ngons=int((sides>4).sum()),
                       loose_vertices=int((valence==0).sum()), loose_edges=int((faces==0).sum()),
                       open_edges=int((faces==1).sum()), crowded_edges=int((faces>2).sum()),
                       degenerate_triangles=int(thin.sum()), busy_poles=int((valence>5).sum()),
                       split_vertices=int(len(p)-len(np.unique(p.round(3), axis=0))),
                       materials=len(mesh.materials))
            if o.type=='MESH' and o.vertex_groups:
                amounts = [sum(g.weight>1e-6 for g in v.groups) for v in o.data.vertices]
                row.update(most_bones=max(amounts), unweighted_vertices=amounts.count(0))
            faults, note = [k for k in FACE_FAULTS if row[k]], str(o.get('faces_note', '')).strip()
            row.update(fix=[] if note else faults, look=faults if note else [], note=note,
                       where_mm={k: np.asarray(spots[k]).round(1).tolist() for k in faults})
        finally:
            ev.to_mesh_clear()
        parts[o.name] = row
        geometry[o.name] = (p, f)
    if not parts:
        raise ValueError("No surface to inspect.")
    order = sorted(parts, key=lambda k: -parts[k]['triangles'])
    result = dict(triangles=sum(x['triangles'] for x in parts.values()), objects=len(parts),
                  materials=len({m for o in objects for m in o.data.materials if m}),
                  to_fix=sum(bool(x['fix']) for x in parts.values()), to_look=sum(bool(x['look']) for x in parts.values()),
                  parts={k: parts[k] for k in order})
    if against is None:
        return result
    source = {o.name: evaluated(o, dg)[:2] for o in against}
    if not source:
        raise ValueError("No source surface to compare with.")

    def tree(items):
        points = np.vstack([p for p, _ in items.values()])
        start = np.cumsum([0]+[len(p) for p, _ in items.values()])
        tris = np.vstack([f+n for (_, f), n in zip(items.values(), start)])
        return BVHTree.FromPolygons(points.tolist(), tris.tolist(), all_triangles=True)

    def distances(items, target):
        rows, every = {}, []
        for name, (p, f) in items.items():
            # Corners alone can sit on the source while a flat face cuts through a curve.
            cloud = np.vstack([p, p[f].mean(axis=1)])
            cloud = cloud[::max(1, len(cloud)//20000)]
            d = np.array([target.find_nearest(q)[3] for q in cloud.tolist()])
            worst = cloud[int(d.argmax())]
            rows[name] = dict(p95=round(float(np.percentile(d, 95)), 3), max=round(float(d.max()), 3),
                              at_mm=worst.round(1).tolist())
            every.append(d)
        d = np.concatenate(every)
        rows = dict(sorted(rows.items(), key=lambda x: -x[1]['p95']))
        return dict(p95=round(float(np.percentile(d, 95)), 3), max=round(float(d.max()), 3), parts=rows)

    result['source_triangles'] = sum(len(f) for _, f in source.values())
    result['drift_mm'] = dict(added=distances(geometry, tree(source)), lost=distances(source, tree(geometry)))
    return result


# Fabrics whose surface is expected to have a relief picture. Only a reminder, never a verdict.
TEXTURED = re.compile(r'knit|(?<![a-z])rib(?!bon)|cable|denim|tweed|corduroy|leather|suede|(?<![a-z])lace(?!s)|wool|melton|fleece|'
                      r'ニット|リブ|編み|デニム|ツイード|コーデュロイ|革|レザー|スエード|レース|ウール', re.I)


def picture_stem(name):
    """Knit.png, Knit-Color.png and Knit-Normal.png share the stem 'knit'. Also tell if it is the normal map."""
    s = re.sub(r'\.\d{3}$', '', name.strip().lower())
    s = re.sub(r'\.(png|jpe?g|webp|tga|tiff?|exr|bmp)$', '', s)
    s = re.sub(r'\.\d{3}$', '', s)
    end = re.search(r'[-_ ](base[-_ ]?colou?r|colou?r|albedo|diffuse|normal)$', s)
    return (s[:end.start()], end.group(1) == 'normal') if end else (s, False)


def _feeding(socket, seen):
    """Unmuted nodes upstream of an input, including everything used inside node groups."""
    for link in socket.links:
        node = link.from_node
        if link.is_muted or node in seen:
            continue
        seen.add(node)
        if not node.mute:
            yield node
            if node.type == 'GROUP' and node.node_tree:
                for end in node.node_tree.nodes:
                    if end.type == 'GROUP_OUTPUT' and end.is_active_output:
                        for inner in end.inputs:
                            yield from _feeding(inner, seen)
        for source in node.inputs:
            yield from _feeding(source, seen)


def _placement(node):
    """UV map name and repeat of an image node. None means it is not a plain UV mapping."""
    spot, name = (0., 0., 0., 1., 1.), ''
    socket, mapped = node.inputs['Vector'], False
    while socket.links:
        link = socket.links[0]
        n = link.from_node
        if n.type == 'REROUTE':
            socket = n.inputs[0]
        elif n.type == 'MAPPING' and n.vector_type == 'POINT' and not mapped:
            place, turn, size = (n.inputs[k] for k in ('Location', 'Rotation', 'Scale'))
            if place.links or turn.links or size.links:
                return None
            spot = tuple(round(float(v), 4) for v in (*place.default_value[:2], turn.default_value[2],
                                                      *size.default_value[:2]))
            socket, mapped = n.inputs['Vector'], True
        elif n.type == 'UVMAP':
            name = n.uv_map
            break
        elif n.type == 'TEX_COORD' and link.from_socket.name == 'UV':
            break
        else:
            return None
    return name, spot


def _same_place(a, b):
    # An empty name stands for the active UV map, so it cannot contradict a named one.
    return a is None or b is None or (a[1] == b[1] and (not a[0] or not b[0] or a[0] == b[0]))


def slope_audit(image):
    """How steep a normal map is, the share of it that has any relief, and if green agrees
    with a surface that has real heights.

    Steepness and share are read from single pixels. Fine weaves would average out to flat.
    Slopes that come from heights have no curl, so d(slope X)/dV equals d(slope Y)/dU.
    With green pointing down the two become opposite: near -1 instead of near +1."""
    w, h = image.size
    if image.channels < 3 or min(w, h) < 8 or w*h > 40_000_000:
        return None, None, None
    a = np.empty(w*h*image.channels, np.float32)
    image.pixels.foreach_get(a)
    a = a.reshape(h, w, image.channels)[:, :, :3]
    # Scattered pixels: an even step would always land on the same side of a regular thread.
    p = a.reshape(-1, 3)
    if len(p) > 1_000_000:
        p = p[np.random.default_rng(0).integers(0, len(p), 1_000_000)]
    p = p*2-1
    p = p[:, :2]/np.maximum(p[:, 2:], .15)
    tilt = np.linalg.norm(p-np.median(p, axis=0), axis=1)
    steep, share = round(float(np.sqrt((tilt*tilt).mean())), 4), round(float((tilt > .02).mean()), 4)
    k = max(1, -(-max(w, h)//512))
    a = a[:h//k*k, :w//k*k].reshape(h//k, k, w//k, k, 3).mean(axis=(1, 3))*2-1
    z = np.maximum(a[:, :, 2], .15)
    x, y = a[:, :, 0]/z, a[:, :, 1]/z
    # Blender stores the bottom row first, so V grows with the row number.
    along = (x[2:, 1:-1]-x[:-2, 1:-1])/2
    across = (y[1:-1, 2:]-y[1:-1, :-2])/2
    size = [float(np.sqrt((d*d).mean())) for d in (along, across)] if along.size else [0, 0]
    if min(size) < .02:
        return steep, share, None
    return steep, share, round(float((along*across).mean()/(size[0]*size[1])), 3)


def relief_report(objects):
    """Per garment material: a normal map picture, a recorded reason for having none, or undecided.

    'fix' breaks the kit's rule. 'look' needs a person to look at the picture."""
    used = {}
    for o in objects:
        slots = [s.material for s in o.material_slots]
        if o.type == 'MESH' and slots:
            index = np.empty(len(o.data.polygons), np.int32)
            o.data.polygons.foreach_get('material_index', index)
            slots = [slots[i] for i in np.unique(np.minimum(index, len(slots)-1))]
        for mat in slots:
            if mat:
                used.setdefault(mat, set()).add(o.name)
    if not used:
        raise ValueError("No garment materials to inspect.")
    audits, parts = {}, {}
    for mat, owners in used.items():
        nodes, flagged = set(), set()
        for out in mat.node_tree.nodes if mat.node_tree else ():
            if out.type == 'OUTPUT_MATERIAL' and out.is_active_output:
                nodes.update(n for s in out.inputs for n in _feeding(s, set()))
        for n in nodes:
            for s in n.inputs:
                if (n.type == 'NORMAL_MAP' and s.name == 'Color') or (n.type == 'GROUP' and 'normal' in s.name.lower()):
                    flagged.update(x for x in _feeding(s, set()) if x.type == 'TEX_IMAGE')
        shots = [n for n in nodes if n.type == 'TEX_IMAGE' and n.image]
        normal = [n for n in shots if n in flagged or picture_stem(n.image.name)[1]]
        color = [n for n in shots if n not in normal and n.image.colorspace_settings.name != 'Non-Color']
        bump = any(n.type == 'BUMP' for n in nodes)
        note = str(mat.get('relief_note', '')).strip()
        fix, look, pictures = [], [], []
        for n in normal:
            img = n.image
            ready = bool(img.packed_file) or img.source == 'GENERATED' or (
                bool(img.filepath) and Path(bpy.path.abspath(img.filepath, library=img.library)).is_file())
            row = dict(name=img.name, pixels=list(img.size), color_space=img.colorspace_settings.name)
            if not ready:
                fix.append('missing')
            else:
                if img not in audits:
                    audits[img] = slope_audit(img)
                row['steepness'], row['relief_share'], row['green_up'] = audits[img]
                # A sheet may hold one embroidered corner, so judge by area before the average.
                if row['relief_share'] is not None and row['relief_share'] < .005:
                    fix.append('flat')
                elif row['steepness'] is not None and row['steepness'] < .01:
                    look.append('almost_flat')
                if row['green_up'] is not None and row['green_up'] < -.35:
                    look.append('green_down')
            if img.colorspace_settings.name != 'Non-Color':
                fix.append('color_space')
            stem, named = picture_stem(img.name)
            pair = [c for c in color if picture_stem(c.image.name)[0] == stem]
            if not color:
                fix.append('no_color_picture')
            elif not named or not pair:
                fix.append('name')
            elif not any(_same_place(_placement(n), _placement(c)) for c in pair):
                fix.append('layout')
            pictures.append(row)
        if normal:
            status = 'picture'
        elif note:
            status = 'smooth'
            if bump:
                look.append('bump_is_blender_only')
            if TEXTURED.search(mat.name) or any(TEXTURED.search(c.image.name) for c in color):
                look.append('sounds_textured')
        else:
            status = 'undecided'
            fix.append('bump_only' if bump else 'undecided')
        if normal and note:
            # A recorded reason explains an exception. A missing file is never an exception.
            look += [x for x in fix if x != 'missing']
            fix = [x for x in fix if x == 'missing']
        parts[mat.name] = dict(status=status, note=note, pictures=pictures,
                               color=sorted({c.image.name for c in color}), objects=sorted(owners),
                               fix=sorted(set(fix)), look=sorted(set(look)))
    count = lambda key: sum(p['status'] == key for p in parts.values())
    return dict(materials=len(parts), pictures=count('picture'), smooth=count('smooth'),
                to_fix=sum(bool(p['fix']) for p in parts.values()),
                to_look=sum(bool(p['look']) for p in parts.values()),
                parts=dict(sorted(parts.items(), key=lambda x: (not x[1]['fix'], not x[1]['look'], x[0]))))


def fit_report(body, clothes, *, visible_context=False):
    """Per garment and body object. BVH triangle intersections, not solid containment."""
    if not body or not clothes or set(body) & set(clothes):
        raise ValueError("Specify nonempty, disjoint body and garment surfaces.")
    with awake([*body, *clothes]):
        return find_contacts(body, clothes, visible_context)


def find_contacts(body, clothes, visible_context):
    bpy.context.view_layer.update()
    dg = bpy.context.evaluated_depsgraph_get()
    bodies, garments, contacts = {}, {}, []
    visual_only = {}
    bvh = BVHTree.FromPolygons
    for o in body:
        if visible_context and o.type not in SURFACES:
            visual_only[o.name] = o.type
            continue
        try:
            p, f, m = evaluated(o, dg)
        except NoSurfaceError:
            if not visible_context:
                raise
            visual_only[o.name] = 'NO_TRIANGLES'
            continue
        if visible_context and o.is_instancer:
            visual_only[o.name] = 'INSTANCES'
        bodies[o.name] = (bvh(p.tolist(), f.tolist(), all_triangles=True), m)
    if not bodies:
        raise ValueError("No avatar triangles to test. Inspect the visible geometry.")
    for o in clothes:
        p, f, m = evaluated(o, dg, True)
        garments[o.name] = m
        tree = bvh(p.tolist(), f.tolist(), all_triangles=True)
        for name, (ref, _) in bodies.items():
            hits = ref.overlap(tree)
            if hits:
                ids = np.unique(np.asarray(hits)[:,1])
                centers = p[f[ids]].mean(axis=1)
                contacts.append(dict(body=name, garment=o.name, triangle_pairs=len(hits),
                    garment_face_center_bounds_mm=[centers.min(0).round(3).tolist(),
                                                   centers.max(0).round(3).tolist()],
                    evaluated_garment_triangles=ids.tolist()))
    return dict(frame=bpy.context.scene.frame_current, body={k:v[1] for k,v in bodies.items()},
                garments=garments, contacts=contacts, visual_only=visual_only,
                triangle_pairs=sum(x['triangle_pairs'] for x in contacts),
                garment_triangles=sum(g['triangles'] for g in garments.values()),
                images=image_info())


def joined(ob, *others, reason):
    """Record that a piece is meant to touch others, e.g. a sole and its upper. layers_report keeps these apart."""
    if not str(reason).strip() or not others:
        raise ValueError("Name the touching pieces and a short reason.")
    notes = json.loads(ob.get('joined_to', '{}'))
    notes.update({getattr(o, 'name', o): str(reason).strip() for o in others})
    ob['joined_to'] = json.dumps(notes, ensure_ascii=False)


def layers_report(clothes):
    """Every pair of garment objects whose surfaces cross. Intended joints are listed apart.

    Like fit_report, this finds crossing triangles. A piece fully inside another is not a crossing."""
    clothes = [o for o in clothes if o.type in SURFACES]
    if not clothes:
        raise ValueError("No garment surfaces to compare.")
    bpy.context.view_layer.update()
    items = {}
    with awake(clothes):
        dg = bpy.context.evaluated_depsgraph_get()
        for o in clothes:
            p, f, _ = evaluated(o, dg)
            items[o.name] = (o, p, f, BVHTree.FromPolygons(p.tolist(), f.tolist(), all_triangles=True), p.min(0), p.max(0))
    names, look, known = list(items), [], []
    def reason(a, b):
        for one, two in ((a, b), (b, a)):
            notes = json.loads(items[one][0].get('joined_to', '{}'))
            if two in notes:
                return notes[two]
    for i, a in enumerate(names):
        for b in names[i+1:]:
            _, _, _, ta, la, ha = items[a]
            _, p, f, tb, lb, hb = items[b]
            if np.any(la > hb) or np.any(lb > ha):
                continue
            hits = ta.overlap(tb)
            if not hits:
                continue
            c = p[f[np.unique([h[1] for h in hits])]].mean(axis=1)
            row = dict(pieces=[a, b], triangle_pairs=len(hits),
                       bounds_mm=[c.min(0).round(1).tolist(), c.max(0).round(1).tolist()])
            why = reason(a, b)
            if why:
                row['joined'] = why
            (known if why else look).append(row)
    order = lambda rows: sorted(rows, key=lambda r: -r['triangle_pairs'])
    return dict(objects=len(names), to_look=len(look), joined=len(known), crossings=order(look), joints=order(known))
