"""Run with Blender --background --factory-startup --disable-autoexec --python-exit-code 1."""
from pathlib import Path
import argparse
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
from mathutils import Matrix
from atelier import (mm, SURFACES, evaluated, open_model, record, inventory, select_parts, visible_avatar, measure_file,
                     fit_report, topology_report, relief_report, layers_report, append_group, awake, keep_size, group, fresh, save_draft, signature, image_info)


def command_line():
    parser = argparse.ArgumentParser(prog='outfit.py')
    cmd = parser.add_subparsers(dest='command', required=True)
    for key in ('inspect', 'measure', 'fit', 'export'):
        p = cmd.add_parser(key)
        p.add_argument('file', type=Path)
        p.add_argument('--frame', type=int)
        if key in ('fit', 'inspect'):
            p.add_argument('--report', type=Path, required=True)
        if key == 'inspect':
            continue
        p.add_argument('--body', action='append', default=[], help='Body object, repeatable')
        p.add_argument('--body-group', action='append', default=[], help='Body collection, repeatable')
        if key == 'measure':
            p.add_argument('--out', type=Path, required=True)
            continue
        p.add_argument('--garment-group', required=(key=='export'))
        if key == 'fit':
            p.add_argument('--visible-avatar', action='store_true',
                           help='Check the visible wearer, optionally scoped by --body-group')
            p.add_argument('--wardrobe', type=Path,
                           help='Optional separate BLEND collection, or garment-only FBX/GLB')
        if key == 'export':
            p.add_argument('--out-dir', type=Path, required=True)
            p.add_argument('--stem', required=True)
            p.add_argument('--formats', nargs='+', choices=['blend','glb','fbx'], default=['blend'])
    p = cmd.add_parser('topology')
    p.add_argument('file', type=Path)
    p.add_argument('--report', type=Path, required=True)
    p.add_argument('--garment-group', help='Omit it for a garment-only file')
    p.add_argument('--against', type=Path, help='The denser BLEND this version was made from')
    p.add_argument('--against-group', help='Its garment collection, if the name differs')
    p = cmd.add_parser('relief', help='Which garment materials have a normal map, and which are recorded as smooth')
    p.add_argument('file', type=Path)
    p.add_argument('--report', type=Path, required=True)
    p.add_argument('--garment-group', help='Omit it for a garment-only file')
    p = cmd.add_parser('standalone', help='Write only the clothing of a dressed file, also when the body has bones')
    p.add_argument('file', type=Path)
    p.add_argument('--garment-group', default='Outfit')
    p.add_argument('--out', type=Path, required=True)
    p = cmd.add_parser('layers', help='Which garment pieces cross each other')
    p.add_argument('file', type=Path)
    p.add_argument('--report', type=Path, required=True)
    p.add_argument('--garment-group', help='Omit it for a garment-only file')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    if args.command in ('topology', 'relief', 'layers', 'standalone'):
        args.frame = None
    if args.command == 'topology':
        if args.against and not (args.against_group or args.garment_group):
            parser.error('Name the garment collection of --against with --against-group.')
    if args.command == 'fit' and args.visible_avatar and args.body:
        parser.error('Scope --visible-avatar with --body-group or use explicit --body selections.')
    return args


def garment_objects(args):
    if args.wardrobe and args.wardrobe.suffix.lower() in {'.fbx', '.glb', '.gltf'}:
        if args.garment_group:
            raise ValueError("Use a garment-only interchange file without --garment-group.")
        prior = set(bpy.data.objects)
        path = args.wardrobe.resolve(strict=True)
        # The two importers treat the scene's unit scale differently. Let both work in metres, then convert once.
        units = bpy.context.scene.unit_settings
        own = units.system, units.scale_length
        units.system, units.scale_length = 'METRIC', 1.
        try:
            if path.suffix.lower()=='.fbx':
                status = bpy.ops.wm.fbx_import(filepath=str(path))
            else:
                status = bpy.ops.import_scene.gltf(filepath=str(path), import_pack_images=True)
        finally:
            units.system, units.scale_length = own
        if 'FINISHED' not in status:
            raise RuntimeError(f"Could not import: {path}")
        new = set(bpy.data.objects)-prior
        objects = [o for o in bpy.context.scene.objects if o in new]
        keep_size(new, objects, 1000./mm())
    else:
        if not args.garment_group:
            raise ValueError("Specify the exact --garment-group for this scene or .blend.")
        coll = append_group(args.wardrobe, args.garment_group) if args.wardrobe else group(args.garment_group)
        objects = list(coll.all_objects)
    return [o for o in objects if o.type in SURFACES]


def exchange(path, items):
    bpy.ops.object.select_all(action='DESELECT')
    for o in items:
        o.select_set(True)
    bpy.context.view_layer.objects.active = items[0]
    if set(bpy.context.selected_objects) != set(items):
        raise ValueError("Hidden or unselectable export object. Check the draft view layer.")
    if path.suffix == '.fbx':
        status = bpy.ops.export_scene.fbx(
            filepath=str(path), use_selection=True, object_types={'MESH'},
            apply_unit_scale=True, apply_scale_options='FBX_SCALE_UNITS', axis_forward='-Z',
            axis_up='Y', add_leaf_bones=False, use_mesh_modifiers=False, bake_anim=False,
            mesh_smooth_type='FACE', path_mode='COPY', embed_textures=True)
    else:
        # GLB node coordinates are metres. Blender's exporter emits raw Blender units.
        # On a static unparented draft, convert the export transform, never the mesh.
        factor = mm()/1000.
        restore = [(o,o.matrix_world.copy()) for o in items] if factor!=1. else []
        try:
            for o, old in restore:
                o.matrix_world = Matrix.Scale(factor,4) @ old
            bpy.context.view_layer.update()
            status = bpy.ops.export_scene.gltf(
                filepath=str(path), export_format='GLB', use_selection=True, export_yup=True,
                export_texcoords=True, export_normals=True, export_materials='EXPORT',
                export_animations=False, export_skins=False, export_morph=False,
                export_cameras=False, export_lights=False, export_apply=False)
        finally:
            for o, old in restore:
                o.matrix_world = old
            bpy.context.view_layer.update()
    if 'FINISHED' not in status or not path.is_file():
        raise RuntimeError(f"Export failed: {path}")


def brief(report, reliefs):
    pieces = report['garments']
    bounds = [[op(p['bounds_mm'][side][j] for p in pieces.values()) for j in range(3)]
              for side, op in enumerate((min, max))]
    body_bounds = {key:part['bounds_mm'] for key,part in report['body'].items()}
    return dict(garments=len(pieces), triangles=report['garment_triangles'], bounds_mm=bounds,
                body_bounds_mm=body_bounds,
                contacts=report['triangle_pairs'], images=report['images'],
                relief_pictures=reliefs,
                uv_missing=[k for k,v in pieces.items() if not v['active_uv']],
                no_material=[k for k,v in pieces.items() if not v['materials'] or None in v['materials']],
                flat_uv=sum(v.get('flat_uv_triangles',0) for v in pieces.values()),
                degenerate=sum(v['degenerate_triangles'] for v in pieces.values()))


def relief_count(items):
    """Garment materials that show a normal map. Missing materials are reported separately."""
    return relief_report(items)['pictures'] if any(m for o in items for m in o.data.materials) else 0


def publish(args, scene, body):
    """Export a clean static master and standalone clothing, then load each result again."""
    stem = args.stem.strip()
    if not stem or Path(stem).name != stem or any(x in stem for x in '<>:/\\|?*"') or stem in {'.','..'}:
        raise ValueError("Use a plain filename stem.")
    formats = list(dict.fromkeys(args.formats))
    wardrobe = group(args.garment_group)
    clothing = list(wardrobe.all_objects)
    selected = set(clothing+body)
    if any(o.type!='MESH' or o.modifiers or o.parent or o.library or o.constraints or
           o.animation_data or not o.visible_get() or o.hide_render for o in selected):
        raise ValueError("Static exporter requires visible, independent, local plain meshes. "
                         "Keep rigs and modifiers in the master and export a separate evaluated copy. "
                         "For outfit.blend from a body with bones, use the standalone command.")
    extra = [o.name for o in scene.objects if o not in selected and o.type not in {'CAMERA','LIGHT'}]
    if extra or len(bpy.data.scenes) != 1:
        raise ValueError(f"Start from a clean single-scene draft. Unselected objects: {extra[:10]}")
    if set(body) & set(clothing) or not clothing:
        raise ValueError("Missing clothing or body accidentally inside wardrobe.")
    if any(o.data.shape_keys and any(abs(k.value)>1e-7 for k in o.data.shape_keys.key_blocks[1:])
           for o in selected) and set(formats) != {'blend'}:
        raise ValueError("Freeze the chosen nonzero shape in a separate interchange copy first.")
    originals = {o.name:signature(o) for o in body}
    expected_names = {o.name for o in clothing}
    source_mm = mm()
    preflight = fit_report(body, clothing)
    source = brief(preflight, relief_count(clothing))
    textured = any(mat and mat.node_tree and
                   any(node.type=='TEX_IMAGE' and node.image and node.image.source=='FILE'
                       for node in mat.node_tree.nodes)
                   for o in clothing for mat in o.data.materials)
    directory = fresh(args.out_dir)
    directory.mkdir()
    record(directory/'source-fit.json', preflight)
    if any(img['missing'] for img in source['images']):
        raise ValueError("Missing texture files. See source-fit.json.")
    outputs = []
    # Build the standalone scene last, in a fresh Blender file instead of editing the master.
    for ext in sorted(formats, key=lambda x: x == 'blend'):
        print('Exporting', ext, flush=True)
        full = directory/(stem+'.'+ext)
        only = directory/(stem+'-Outfit.'+ext)
        if ext=='blend':
            save_draft(full, portable=True)
            units = scene.unit_settings.system, scene.unit_settings.scale_length
            bpy.ops.wm.read_factory_settings(use_empty=True)
            isolated = bpy.context.scene
            isolated.name = stem + ' | Outfit'
            isolated.unit_settings.system, isolated.unit_settings.scale_length = units
            append_group(full, args.garment_group)
            save_draft(only, portable=True)
        else:
            exchange(full, body+clothing)
            exchange(only, clothing)
        outputs += [(full, True),(only, False)]
    checks = {}
    problems = []
    for file, has_body in outputs:
        print('Reopening',file.name,flush=True)
        current = open_model(file, embedded_only=True)
        own_images = image_info()
        meshes = [o for o in current.objects if o.type=='MESH']
        if not has_body:
            if len(meshes)!=len(expected_names) or set(originals) & {o.name for o in meshes}:
                raise ValueError(f"Wrong contents in standalone wardrobe: {file.name}")
            # Rejoin just the requested body from the actual draft without saving either source.
            if args.file.suffix.lower()!='.blend':
                raise ValueError("Use a prepared .blend draft as the export source.")
            with bpy.data.libraries.load(str(args.file.resolve()), link=False) as (_, dst):
                dst.objects = list(originals)
            imported_body = list(dst.objects)
            for o in imported_body:
                current.collection.objects.link(o)
            bpy.context.view_layer.update()
            if source_mm != mm():
                for o in imported_body:
                    o.matrix_world = Matrix.Scale(source_mm/mm(),4) @ o.matrix_world
            wear = meshes
        else:
            imported_body = [current.objects[n] for n in originals]
            wear = [o for o in meshes if o not in imported_body]
        bpy.context.view_layer.update()
        data = fit_report(imported_body, wear)
        check = brief(data, relief_count(wear))
        check['images'] = own_images
        if file.suffix == '.blend':
            equal = ({o.name:signature(o) for o in imported_body} == originals)
            only_wear = {o.name for o in group(args.garment_group).all_objects} == expected_names
            check['collection_preserved'] = only_wear
            if has_body:
                check['body_preserved'] = equal
            if not only_wear or not equal:
                problems.append(file.name+' changed body or garment group')
        extent_err = max(abs(a-b) for s,t in zip(source['bounds_mm'],check['bounds_mm']) for a,b in zip(s,t))
        body_err = max(abs(a-b) for key, bounds in source['body_bounds_mm'].items()
                       for s,t in zip(bounds, check['body_bounds_mm'][key]) for a,b in zip(s,t))
        check['body_bounds_delta_mm'] = round(body_err,6)
        if body_err > 0.01:
            problems.append(file.name+' changed body position or scale')
        check['bounds_delta_mm'] = round(extent_err, 6)
        if extent_err > 0.01:
            problems.append(file.name+' changed placement or scale')
        if len(wear)!=source['garments'] or check['triangles']!=source['triangles']:
            problems.append(file.name+' geometry counts changed')
        if textured and not own_images:
            problems.append(file.name+' no garment images found')
        if any(im['missing'] or (im['source']=='FILE' and not im['packed']) for im in own_images):
            problems.append(file.name+' contains missing or external images')
        for field in ('contacts','flat_uv','degenerate'):
            if check[field] > source[field]:
                problems.append(file.name+' increased '+field)
        if check['relief_pictures'] < source['relief_pictures']:
            problems.append(file.name+' lost normal maps')
        for field in ('no_material','uv_missing'):
            if len(check[field])>len(source[field]):
                problems.append(file.name+' increased '+field)
        if check['contacts']:
            record(directory/(file.name+'.contacts.json'), data['contacts'])
        checks[file.name] = check
    record(directory/'readback.json', dict(source=source, outputs=checks, differences=problems))
    if problems:
        raise RuntimeError(f"Inspect readback.json before delivery: {problems}")
    print(f"Reloaded {len(outputs)} files. Source contact pairs: {source['contacts']}")


def leans_on(ob):
    """What a garment refers to, by object name: its parent, and the targets of modifiers and constraints."""
    found = {ob.parent.name: 'parent'} if ob.parent else {}
    for holder in [*ob.modifiers, *ob.constraints]:
        for prop in holder.bl_rna.properties:
            target = getattr(holder, prop.identifier, None) if prop.type == 'POINTER' else None
            if isinstance(target, bpy.types.Object):
                found.setdefault(target.name, holder.name)
    return found


def standalone(args):
    """Write the garment collection alone and compare it with the dressed file. The body may have bones and shape keys."""
    if args.file.suffix.lower() != '.blend' or args.out.suffix.lower() != '.blend':
        raise ValueError("Use the dressed .blend and a new .blend for the clothing.")
    out = fresh(args.out)
    scene = open_model(args.file)

    def facts():
        items = list(group(args.garment_group).all_objects)
        wear = [o for o in items if o.type in SURFACES]
        if not wear:
            raise ValueError("No clothing in this collection.")
        with awake(wear):
            points = {o.name: evaluated(o)[0] for o in wear}
        return dict(names={o.name for o in items}, points=points,
                    data={o.name: signature(o) for o in wear}, relief=relief_count(wear),
                    materials={o.name: [m.name if m else None for m in o.data.materials] for o in wear})
    before = facts()
    links = {o.name: leans_on(o) for o in group(args.garment_group).all_objects}
    units, frame = (scene.unit_settings.system, scene.unit_settings.scale_length), scene.frame_current
    bpy.ops.wm.read_factory_settings(use_empty=True)
    alone = bpy.context.scene
    alone.name = args.garment_group
    alone.unit_settings.system, alone.unit_settings.scale_length = units
    append_group(args.file, args.garment_group)
    # Bones that move the clothing come along. Anything else, such as the body itself, must not.
    extra = [o for o in bpy.data.objects if o.name not in before['names']]
    bones = [o for o in extra if o.type in ('ARMATURE', 'EMPTY')]
    shapes = {b.custom_shape for o in bones if o.type == 'ARMATURE' for b in o.pose.bones if b.custom_shape}
    wrong = [o.name for o in extra if o not in bones and o not in shapes]
    if wrong:
        who = [f'{name} ({how}) -> {target}' for name, row in links.items() for target, how in row.items() if target in wrong]
        raise ValueError(f"The clothing still refers to {wrong}, which would go into the file with it. "
                         f"Apply or remove these links in a copy of the dressed file first: {who or 'drivers or node inputs'}")
    for o in bones:
        alone.collection.objects.link(o)
    alone.frame_set(frame)
    save_draft(out, portable=True)
    try:
        open_model(out, embedded_only=True)
        after, problems = facts(), []
        for key in ('names', 'data', 'relief', 'materials'):
            if after[key] != before[key]:
                problems.append(key)
        if not problems and max(abs(after['points'][n]-p).max() for n, p in before['points'].items()) > .01:
            problems.append('placement or shape')
        lost = [i['name'] for i in image_info() if i['missing'] or (i['source'] == 'FILE' and not i['packed'])]
        if problems or lost:
            raise RuntimeError(f"The clothing changed on the way: {problems}. Missing or external images: {lost}")
    except Exception:
        out.unlink()
        raise
    print(f"Clothing only: {len(after['names'])} objects, same place and shape as worn. "
          f"Bones that came along: {[o.name for o in bpy.data.objects if o.type == 'ARMATURE']}. {out}")


def main():
    args = command_line()
    if args.command=='export' and args.file.suffix.lower()!='.blend':
        raise ValueError("Export from a clean .blend draft.")
    if args.command=='standalone':
        standalone(args)
        return
    s = open_model(args.file)
    if args.frame is not None:
        s.frame_set(args.frame)
    if args.command=='inspect':
        record(args.report, inventory(s))
        return
    if args.command=='topology':
        items = group(args.garment_group).all_objects if args.garment_group else s.objects
        items = [o for o in items if o.type in SURFACES]
        source = None
        if args.against:
            name = args.against_group or args.garment_group
            # Both versions may be kept side by side in one working file.
            same = args.against.resolve(strict=True) == args.file.resolve(strict=True)
            coll = group(name) if same else append_group(args.against, name)
            source = [o for o in coll.all_objects if o.type in SURFACES]
        result = topology_report(items, source)
        record(args.report, result)
        print(f"{result['triangles']} triangles in {result['objects']} objects, {result['materials']} materials")
        for name, row in list(result['parts'].items())[:12]:
            print(f"{row['triangles']:8d}  {name}")
        print(f"To fix: {result['to_fix']}. Kept with a reason: {result['to_look']}")
        for name, row in result['parts'].items():
            for key in row['fix']:
                print(f"{name}: {key} {row[key]} at mm {row['where_mm'][key][:3]}")
        if source:
            drift = result['drift_mm']
            print(f"Source: {result['source_triangles']} triangles. Drift p95/max mm: "
                  f"added {drift['added']['p95']}/{drift['added']['max']}, "
                  f"lost {drift['lost']['p95']}/{drift['lost']['max']}")
        return
    if args.command=='relief':
        items = group(args.garment_group).all_objects if args.garment_group else s.objects
        result = relief_report([o for o in items if o.type in SURFACES])
        record(args.report, result)
        print(f"{result['materials']} materials: {result['pictures']} with a normal map, {result['smooth']} recorded as "
              f"smooth. To fix: {result['to_fix']}. To look at: {result['to_look']}")
        for name, row in result['parts'].items():
            if row['fix'] or row['look']:
                print(f"{name}: " + ', '.join(row['fix'] + ['look: '+x for x in row['look']]))
        return
    if args.command=='layers':
        items = group(args.garment_group).all_objects if args.garment_group else s.objects
        result = layers_report(items)
        record(args.report, result)
        print(f"{result['objects']} pieces. Crossing pairs to look at: {result['to_look']}. Recorded joints: {result['joined']}")
        for row in result['crossings'][:24]:
            print(' x '.join(row['pieces']), row['triangle_pairs'], row['bounds_mm'])
        return
    if args.command == 'fit' and args.visible_avatar:
        # Resolve the wearer before appending external clothing, including its dependencies.
        exclude = group(args.garment_group).all_objects if args.garment_group and not args.wardrobe else ()
        body = visible_avatar(args.body_group, exclude)
    else:
        body = select_parts(args.body,args.body_group)
    if args.command=='measure':
        measure_file(body, args.out)
    elif args.command=='fit':
        clothes = garment_objects(args)
        result = fit_report(body, clothes, visible_context=args.visible_avatar)
        record(args.report,result)
        print(f"Surface objects: {len(result['body'])} body, {len(clothes)} garments. "
              f"Intersecting triangle pairs: {result['triangle_pairs']}")
        if result['visual_only']:
            print("Check visually, outside the triangle test:", result['visual_only'])
        for hit in result['contacts'][:16]:
            print(hit['body'],hit['garment'],hit['triangle_pairs'],hit['garment_face_center_bounds_mm'])
    elif args.command=='export':
        publish(args,s,body)


if __name__=='__main__':
    main()
