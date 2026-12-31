"""A plain figure with bones: standing on heels, bending from there, the clothing alone, and faulty faces. Run via tests/smoke.py."""
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills' / 'outfit-atelier' / 'scripts'))
sys.path.append(str(Path(__file__).resolve().parent))
import atelier
import bend
import outfit
import rig
from pattern import fabric
from sew import Cloth, tube
from tailoring import figure, invoke, limb


def refused(word, fn, *args):
    try:
        invoke(fn, *args)
    except ValueError as error:
        assert word in str(error), error
    else:
        raise AssertionError(f'Accepted, but should have stopped at {word!r}')


def boned():
    """The plain figure of tailoring.py as one skin with feet, carried by bones."""
    scene, body, wear = figure()
    skin = bpy.data.materials['Skin']
    for sx, s in ((1, 'L'), (-1, 'R')):
        limb(body, 'Foot '+s, np.linspace((sx*41, 44, 14), (sx*44.5, -88, 12), 34), 12, skin)
    parts = list(body.objects)
    for o in parts:
        o.select_set(True)
    bpy.context.view_layer.objects.active = parts[0]
    bpy.ops.object.join()
    ob = parts[0]
    ob.name = 'Figure skin'
    bones = bend.make_rig(bend.joint_table(None), scene.collection)
    bones.name = 'Figure bones'
    bend.skin_body([ob], bones, [b.name for b in bones.data.bones])
    ob.parent = bones
    ob.modifiers.new('Bones', 'ARMATURE').object = bones
    bpy.context.view_layer.update()
    return wear, ob, bones


def check():
    root = Path.cwd() / 'stance fixtures'
    root.mkdir()
    wear, ob, bones = boned()
    made = atelier.signature(ob)
    flat = atelier.save_draft(root/'flat.blend', portable=True)

    # On heels: 30 degrees down, level toes 20 mm above the floor, and the very same mesh.
    invoke(rig.main, flat, '--heel', 30, '--platform', 20, '--out', root/'heels.blend')
    refused('already turned', rig.main, root/'heels.blend', '--heel', 10, '--out', root/'twice.blend')
    atelier.open_model(root/'heels.blend')
    ob, bones = bpy.data.objects['Figure skin'], bpy.data.objects['Figure bones']
    assert atelier.signature(ob) == made
    low = atelier.evaluated(ob)[0][:, 2].min()
    assert abs(low-20) < .1, low
    turned = rig.turned_bones(bones)
    assert set(turned) == {'foot.L', 'foot.R', 'toes.L', 'toes.R'} and all(abs(v-30) < .2 for v in turned.values()), turned
    marks = rig.foot_marks(bones)
    assert 25 < marks['L']['heel'][2]-marks['L']['toe_bottom'] < 60, marks
    assert np.allclose(np.multiply(marks['L']['ankle'], [-1, 1, 1]), marks['R']['ankle'], atol=.2), marks

    # A mule made on the raised foot, a sleeve, and a strap that the bones carry.
    cloth = fabric('Red cloth', 'B03040', smooth='plain cloth')
    wear, lift = bpy.data.collections['Outfit'], bones.location.z*1000
    p = atelier.evaluated(ob)[0]
    p = p[(p[:, 0] > 0) & (p[:, 2] < 90)]
    ys = np.linspace(-46, -4, 12)
    middle = [(p[abs(p[:, 1]-y) < 6].min(0)+p[abs(p[:, 1]-y) < 6].max(0))/2 for y in ys]
    limb(wear, 'Mule', [(m[0], y, m[2]) for m, y in zip(middle, ys)], 24, cloth)
    limb(wear, 'Sleeve', np.linspace((100, 16, 790+lift), (330, 12, 791+lift), 30), 20, cloth)
    dressed = atelier.save_draft(root/'dressed.blend', portable=True)
    before = dressed.read_bytes()
    base = [dressed, '--visible-avatar', '--body-group', 'Figure', '--garment-group', 'Outfit', '--no-render', '--poses', 'elbows-90']
    invoke(bend.main, *base, '--save', '--out-dir', root/'bend')
    shown = json.loads((root/'bend'/'bend.json').read_text(encoding='utf-8'))
    assert shown['start'] == 'pose in the file' and set(shown['turned_at_start']) == set(turned), shown['turned_at_start']
    for key in ('rest', 'elbows-90'):
        mule = shown['poses'][key]['pieces']['Mule']
        assert mule['body_crossings'] == 0 and abs(mule['stretch_p99']-1) < .02, (key, mule)
    assert shown['poses']['elbows-90']['pieces']['Sleeve']['stretch_p99'] > 1.05
    invoke(bend.main, *base, '--from-rest', '--out-dir', root/'from rest')
    level = json.loads((root/'from rest'/'bend.json').read_text(encoding='utf-8'))
    assert level['start'] == 'rest position' and not level['turned_at_start']
    assert level['poses']['rest']['pieces']['Mule']['body_crossings'] > 0, 'The foot should have gone flat inside the mule'

    # The clothing alone, from a body that the static exporter refuses.
    refused('standalone', outfit.main, 'export', dressed, '--body-group', 'Figure', '--garment-group', 'Outfit',
            '--out-dir', root/'copies', '--stem', 'Mule')
    invoke(outfit.main, 'standalone', dressed, '--out', root/'outfit.blend')
    assert dressed.read_bytes() == before
    atelier.open_model(root/'outfit.blend')
    assert set(bpy.data.objects.keys()) == {'Mule', 'Sleeve'} and not bpy.data.armatures, bpy.data.objects.keys()

    # Bones that carry a piece come along without the body. A link to the body stops the command and leaves no file.
    atelier.open_model(dressed)
    piece = bpy.data.objects['Sleeve']
    piece.vertex_groups.new(name='lowerArm.L').add(list(range(len(piece.data.vertices))), 1., 'REPLACE')
    piece.modifiers.new('Bones', 'ARMATURE').object = bpy.data.objects['Figure bones']
    carried = atelier.save_draft(root/'carried.blend', portable=True)
    piece.modifiers.new('Hug', 'SHRINKWRAP').target = bpy.data.objects['Figure skin']
    leaning = atelier.save_draft(root/'leaning.blend', portable=True)
    invoke(outfit.main, 'standalone', carried, '--garment-group', 'Outfit', '--out', root/'carried outfit.blend')
    scene = atelier.open_model(root/'carried outfit.blend')
    assert set(scene.objects.keys()) == set(bpy.data.objects.keys()) == {'Mule', 'Sleeve', 'Figure bones'}, bpy.data.objects.keys()
    refused('Sleeve (Hug) -> Figure skin', outfit.main, 'standalone', leaning, '--out', root/'leaning outfit.blend')
    assert not (root/'leaning outfit.blend').exists()

    # A body may say itself how far a slider moves a joint. That slider is then not read off the skin, others still are.
    atelier.open_model(flat)
    ob, bones = bpy.data.objects['Figure skin'], bpy.data.objects['Figure bones']
    for b in bones.data.bones:
        b['made'] = [*b.head_local, *b.tail_local, *b.matrix_local.to_3x3().col[2]]
    ob.shape_key_add(name='Basis', from_mix=False)
    for name in ('Belly', 'Taller'):
        key = ob.shape_key_add(name=name, from_mix=False)
        for p in key.data:
            p.co.z += .02 if name == 'Taller' else 0
            p.co.y -= .03 if name == 'Belly' and p.co.y < 0 else 0
    bones.data['joint_moves'] = json.dumps({'Belly': {'hand.L': [.01, 0, 0, .01, 0, 0]}})
    before = {b.name: np.array(b.head_local) for b in bones.data.bones}
    keys = ob.data.shape_keys.key_blocks
    keys['Belly'].value, keys['Taller'].value = .5, 1.
    rig.fit_bones(bones, ob)
    moved = {b.name: np.array(b.head_local)-before[b.name] for b in bones.data.bones}
    assert np.allclose(moved['hand.L'], (.005, 0, .02), atol=1e-4), moved['hand.L']
    assert np.allclose(moved['spine'], (0, 0, .02), atol=1e-4), moved['spine']

    # Faults in the faces are named with their place, unless a reason is recorded.
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    wear, cloth = atelier.add_group('Outfit'), fabric('Cloth', 'FFFFFF', smooth='plain cloth')
    k = Cloth()
    tube(k, [np.c_[30*np.cos(a), 30*np.sin(a), np.full(12, z)] for a in [np.linspace(0, 2*np.pi, 12, endpoint=False)] for z in (0, 20, 40)])
    k.build(wear, 'Good', [cloth])
    mesh = bpy.data.meshes.new('Bad')
    # A pentagon round (.1, 0, 0), three faces on one edge at x=.3, a loose point at x=.5, and a face without area at x=.6.
    five = [(.1+.01*np.cos(a), .01*np.sin(a), 0) for a in np.linspace(0, 2*np.pi, 5, endpoint=False)]
    mesh.from_pydata(five+[(.3, 0, 0), (.3, 0, .02), (.32, 0, .01), (.3, .02, .01), (.28, 0, .01), (.5, 0, 0),
                           (.6, 0, 0), (.61, 0, 0), (.62, 0, 0)], [], [(0, 1, 2, 3, 4), (5, 6, 7), (5, 6, 8), (5, 6, 9), (11, 12, 13)])
    mesh.materials.append(cloth)
    bad = bpy.data.objects.new('Bad', mesh)
    wear.objects.link(bad)
    faulty = atelier.save_draft(root/'faulty.blend', portable=True)
    atelier.keep_faces(bad, 'kept from the old outfit')
    kept = atelier.save_draft(root/'kept.blend', portable=True)
    for file, fix, look in ((faulty, 1, 0), (kept, 0, 1)):
        report = file.with_suffix('.json')
        invoke(outfit.main, 'topology', file, '--report', report)
        seen = json.loads(report.read_text(encoding='utf-8'))
        assert (seen['to_fix'], seen['to_look']) == (fix, look), seen
        row = seen['parts']['Bad']
        assert set(row['fix'] or row['look']) == {'ngons', 'loose_vertices', 'crowded_edges', 'degenerate_triangles'}, row
        assert [row['where_mm'][key][0][0] for key in ('ngons', 'crowded_edges', 'loose_vertices', 'degenerate_triangles')] == \
            [100, 300, 500, 610], row['where_mm']
        assert not seen['parts']['Good']['fix'] and not seen['parts']['Good']['look']


if __name__ == '__main__':
    check()
