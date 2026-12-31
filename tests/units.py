"""Clothing from files with other unit scales must keep its real size and its contacts. Run via tests/smoke.py."""
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills' / 'outfit-atelier' / 'scripts'))
sys.path.append(str(Path(__file__).resolve().parent))
import atelier
import outfit
from tailoring import invoke

# A file set to no units keeps an old number that must not count.
UNITS = {'metre': ('METRIC', 1.), 'centimetre': ('METRIC', .01), 'millimetre': ('METRIC', .001), 'none': ('NONE', .01)}
BOX = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]


def empty(unit):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene.unit_settings
    s.system, s.scale_length = UNITS[unit]
    return bpy.context.scene


def box(name, size, coll, at=(0, 0, 0)):
    """A box in millimetres, whatever the units of the scene."""
    k = 1/atelier.mm()
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata([(x*size*k/2, y*size*k/2, z*size*k/2) for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)], [], BOX)
    ob = bpy.data.objects.new(name, mesh)
    coll.objects.link(ob)
    ob.location = [a*k for a in at]
    return ob


def wardrobe(path, unit):
    """Clothing with an offset, a parent and bent bones outside the collection, a hidden piece and an instance."""
    root = empty(unit).collection
    k = 1/atelier.mm()
    wear = atelier.add_group('Outfit')
    box('Shirt', 500, wear, (0, 0, 40))
    holder = bpy.data.objects.new('Holder', None)
    root.objects.link(holder)
    holder.location, holder.rotation_euler = (120*k, 0, 0), (0, 0, .4)
    box('Badge', 60, wear, (200, 10, 90)).parent = holder
    bones = bpy.data.objects.new('Bones', bpy.data.armatures.new('Bones'))
    root.objects.link(bones)
    bpy.context.view_layer.objects.active = bones
    bpy.ops.object.mode_set(mode='EDIT')
    b = bones.data.edit_bones.new('Arm')
    b.head, b.tail = (0, 0, 0), (300*k, 0, 0)
    bpy.ops.object.mode_set(mode='OBJECT')
    bones.pose.bones['Arm'].rotation_mode = 'XYZ'
    bones.pose.bones['Arm'].rotation_euler = (0, 0, .7)
    sleeve = box('Sleeve', 80, wear, (260, 0, 0))
    sleeve.vertex_groups.new(name='Arm').add(range(8), 1, 'REPLACE')
    sleeve.modifiers.new('Bones', 'ARMATURE').object = bones
    box('Spare', 90, wear, (0, 300, 0)).hide_viewport = True
    lace = bpy.data.collections.new('Lace')
    box('Lace piece', 30, lace, (5, 0, 0))
    shown = bpy.data.objects.new('Lace here', None)
    shown.instance_type, shown.instance_collection, shown.location = 'COLLECTION', lace, (0, -260*k, 0)
    wear.objects.link(shown)
    bpy.context.view_layer.update()
    atelier.save_draft(path, portable=True)


def real(name):
    return atelier.evaluated(bpy.data.objects[name])[0]


def lace():
    dg = bpy.context.evaluated_depsgraph_get()
    return [np.array(i.matrix_world.translation)*atelier.mm() for i in dg.object_instances if i.is_instance]


def refused(word, *args):
    try:
        atelier.append_group(*args)
    except ValueError as error:
        assert word in str(error), error
    else:
        raise AssertionError(f'Accepted, but should have stopped at {word!r}')


def check():
    root = Path.cwd() / 'unit fixtures'
    root.mkdir()
    for unit in UNITS:
        wardrobe(root/(unit+' outfit.blend'), unit)
        empty(unit)
        box('Body', 480, atelier.add_group('Body'), (30, 20, 10))
        atelier.save_draft(root/(unit+' body.blend'), portable=True)
    scene = empty('metre')
    plain = box('Shirt', 500, scene.collection, (0, 0, 40))
    for ext in ('.glb', '.fbx'):
        outfit.exchange(root/('shirt'+ext), [plain])

    pieces, truth, hits = ('Shirt', 'Badge', 'Sleeve'), None, set()
    for body in UNITS:
        for unit in UNITS:
            atelier.open_model(root/(body+' body.blend'))
            coll = atelier.append_group(root/(unit+' outfit.blend'), 'Outfit')
            seen = {n: real(n) for n in pieces}
            seen['Lace'] = np.array(lace())
            bpy.data.objects['Spare'].hide_viewport = False
            bpy.context.view_layer.update()
            seen['Spare'] = real('Spare')
            truth = truth or seen
            for n, p in truth.items():
                assert p.shape == seen[n].shape and abs(seen[n]-p).max() < .02, (body, unit, n, abs(seen[n]-p).max())
            assert {o.name for o in coll.all_objects} == {*pieces, 'Spare', 'Lace here'}
            made = bpy.data.objects['Shirt'].data.vertices[7].co.x*(1000*UNITS[unit][1] if UNITS[unit][0] != 'NONE' else 1000)
            assert abs(made-250) < .01, 'The mesh itself was changed'
            # Reading the other file's units leaves nothing behind.
            assert len(bpy.data.scenes) == 1 and {o.name for o in bpy.data.objects} == {
                'Body', *pieces, 'Spare', 'Lace here', 'Lace piece', 'Holder', 'Bones'}
            report = root/f'{body} {unit}.json'
            invoke(outfit.main, 'fit', root/(body+' body.blend'), '--body-group', 'Body',
                   '--wardrobe', root/(unit+' outfit.blend'), '--garment-group', 'Outfit', '--report', report)
            contacts = json.loads(report.read_text(encoding='utf-8'))['contacts']
            hits.add(tuple(sorted((c['garment'], c['triangle_pairs']) for c in contacts if c['garment'] in pieces)))
        for ext in ('.glb', '.fbx'):
            report = root/f'{body}{ext}.json'
            invoke(outfit.main, 'fit', root/(body+' body.blend'), '--body-group', 'Body', '--wardrobe', root/('shirt'+ext), '--report', report)
            low, high = next(iter(json.loads(report.read_text(encoding='utf-8'))['garments'].values()))['bounds_mm']
            assert np.allclose((low, high), ((-250, -250, -210), (250, 250, 290)), atol=.02), (body, ext, low, high)
    assert abs(truth['Shirt'].max(0)-truth['Shirt'].min(0)-500).max() < .01
    assert len(hits) == 1 and len(next(iter(hits))) == 2, ('Contacts depend on the unit scale', hits)

    # Beside a denser version from a file with other units, nothing has drifted.
    invoke(outfit.main, 'topology', root/'metre outfit.blend', '--garment-group', 'Outfit',
           '--against', root/'centimetre outfit.blend', '--report', root/'beside.json')
    drift = json.loads((root/'beside.json').read_text(encoding='utf-8'))['drift_mm']
    rows = [row['max'] for k in ('added', 'lost') for n, row in drift[k]['parts'].items() if n.startswith(pieces)]
    assert len(rows) == 6 and max(rows) < .02, drift

    # The scene that shows the collection decides. Two that disagree, or a piece held by animation, stop with a reason.
    atelier.open_model(root/'centimetre outfit.blend')
    other = bpy.data.scenes.new('Other')
    other.unit_settings.scale_length = 1.
    atelier.save_draft(root/'two scenes.blend', portable=True)
    other.collection.children.link(bpy.data.collections['Outfit'])
    atelier.save_draft(root/'two owners.blend', portable=True)
    atelier.open_model(root/'centimetre outfit.blend')
    shirt = bpy.data.objects['Shirt']
    shirt.scale = (1, 1, 1)
    shirt.keyframe_insert('scale', frame=1)
    atelier.save_draft(root/'animated.blend', portable=True)
    bpy.data.libraries.write(str(root/'no scene.blend'), {bpy.data.collections['Outfit']})
    empty('metre')
    atelier.append_group(root/'two scenes.blend', 'Outfit')
    assert abs(real('Shirt')-truth['Shirt']).max() < .02
    empty('metre')
    refused('different unit scales', root/'two owners.blend', 'Outfit')
    empty('metre')
    refused('Shirt', root/'animated.blend', 'Outfit')
    empty('centimetre')
    atelier.append_group(root/'no scene.blend', 'Outfit')
    assert abs(real('Badge')-truth['Badge']).max() < .02


if __name__ == '__main__':
    check()
    print('OK: clothing keeps its real size and contacts between files with different unit scales.')
