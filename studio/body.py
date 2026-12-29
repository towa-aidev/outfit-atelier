"""Run in a fresh background Blender. Never run scripts from input files."""
from pathlib import Path
import json
import struct
import sys

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
from morphs import write_controls
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills' / 'outfit-atelier' / 'scripts'))
from atelier import open_model, save_draft, visible_avatar, evaluated, NoSurfaceError, image_info, record, mm
from rig import fit_all


def demo_files(directory):
    from demo import dummy, sew
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    form = dummy()[0]
    form.shape_key_add(name='Basis', from_mix=False)
    # The sample has three independent controls. No avatar-specific names or data.
    for label, z, spread, amount in [('肩幅', 885, 46, .11), ('腰のくびれ', 628, 62, -.115),
                                      ('腰回り', 449, 67, .085)]:
        key = form.shape_key_add(name=label, from_mix=False)
        key.slider_min = -1
        key.value = 0
        for point in key.data:
            mult = 1 + amount*np.exp(-((point.co.z*1000-z)/spread)**2)
            point.co.x *= mult
            if z != 885:
                point.co.y *= mult
    bpy.context.view_layer.update()
    src = save_draft(directory/'body.blend', portable=True)
    sew(form)
    save_draft(directory/'wear.blend', portable=True)
    return open_model(src)


def managed_paths(keys):
    anim = keys.animation_data
    if not anim:
        return set()
    paths = {f.data_path for f in anim.drivers}
    if anim.action:
        for layer in getattr(anim.action, 'layers', []):
            for strip in layer.strips:
                for channels in getattr(strip, 'channelbags', []):
                    paths.update(f.data_path for f in channels.fcurves)
        paths.update(f.data_path for f in getattr(anim.action, 'fcurves', []))
    return paths


def controls(objects):
    info, live, seen = [], {}, set()
    for ob in objects:
        if ob.type != 'MESH' or ob.data in seen:
            continue
        seen.add(ob.data)
        keys = ob.data.shape_keys
        if not keys or not keys.use_relative or keys.library or ob.data.library:
            continue
        blocked = managed_paths(keys)
        for i, key in enumerate(keys.key_blocks):
            if not i or key.mute or key.path_from_id('value') in blocked or key.slider_max <= key.slider_min:
                continue
            code = str(len(info))
            live[code] = key
            info.append(dict(id=code, part=ob.name, name=key.name,
                             min=round(key.slider_min, 6), max=round(key.slider_max, 6), value=round(key.value, 6)))
    return info, live


def preview(objects, directory, info, live):
    points, faces, skipped = [], [], []
    offsets = {}
    dg = bpy.context.evaluated_depsgraph_get()
    n = 0
    for obj in objects:
        if obj.type not in {'MESH', 'CURVE', 'SURFACE', 'FONT'}:
            skipped.append(obj.name)
            continue
        try:
            p, f, _ = evaluated(obj, dg)
        except NoSurfaceError:
            skipped.append(obj.name)
            continue
        if n+len(p)>2500000 or len(f)>5000000:
            raise ValueError('The preview mesh exceeds the vertex limit.')
        points.append(p.astype('<f4'))
        faces.append((f+n).astype('<u4'))
        offsets[obj.name] = (n, len(p), np.asarray(obj.evaluated_get(dg).matrix_world)[:3, :3] * mm())
        n += len(p)
        if obj.is_instancer:
            skipped.append(obj.name)
    if not n:
        raise ValueError('No visible surfaces in this view layer.')
    count = sum(map(len, faces))
    if count > 5000000:
        raise ValueError('The preview mesh exceeds the face limit.')
    with (directory/'view.bin').open('xb') as target:
        target.write(struct.pack('<4sII', b'BOV2', n, count))
        for a in points+faces:
            target.write(a.tobytes())
        drivers = write_controls(target, objects, offsets, info, live) if n <= 400000 and info else 0
    return dict(vertices=n, triangles=count, visualOnly=skipped, driverCount=drivers, schema=3)


def main():
    if not bpy.app.background:
        raise RuntimeError('Use background Blender.')
    job = Path(sys.argv[sys.argv.index('--')+1]).resolve(strict=True)
    directory = job.parent
    config = json.loads(job.read_text(encoding='utf-8'))
    if config['mode'] == 'demo':
        demo_files(directory)
    else:
        open_model(config['source'])
    objects = visible_avatar()
    info, live = controls(objects)
    if config['mode'] == 'shape':
        changes = config['changes']
        for value in changes:
            i = value['id']
            before = info[int(i)]
            if before['part'] != value['part'] or before['name'] != value['name']:
                raise ValueError('The selected shape keys changed.')
            key = live[i]
            if not key.slider_min-1e-6 <= value['value'] <= key.slider_max+1e-6:
                raise ValueError('Invalid control range.')
            key.value = value['value']
        bpy.context.view_layer.update()
        fit_all()
        if any(img.get('missing') for img in image_info()):
            raise ValueError('Some external images are missing.')
        save_draft(directory/'body.blend', portable=True)
        open_model(directory/'body.blend')
        objects = visible_avatar()
        info, live = controls(objects)
        actual = {(entry['part'], entry['name']):entry['value'] for entry in info}
        for item in changes:
            if abs(actual.get((item['part'],item['name']),float('inf'))-item['value']) > 1e-5:
                raise ValueError('The requested value did not survive a reload.')
    summary = preview(objects, directory, info, live)
    summary['keys'] = info
    summary['missingImages'] = sum(bool(img.get('missing')) for img in image_info())
    record(directory/'scan.json', summary)


if __name__ == '__main__':
    main()
