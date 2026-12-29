"""Sewing helpers, crossing pieces, the sheet comparison and the bend test on a plain figure. Run via tests/smoke.py."""
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills' / 'outfit-atelier' / 'scripts'))
import atelier
import bend
import compare
import garments
import outfit
from pattern import fabric
from sew import Cloth, Skin, mirror, tube


def invoke(fn, *args):
    old = sys.argv
    try:
        sys.argv = ['test', '--', *map(str, args)]
        return fn()
    finally:
        sys.argv = old


def limb(coll, name, path, radius, mat, steps=20):
    """Closed tube along X or Z through points in mm."""
    path = np.asarray(path, float)
    a = np.linspace(0, 2*np.pi, steps, endpoint=False)
    along = np.argmax(np.abs(path[-1]-path[0]))
    u, v = [np.eye(3)[i] for i in ((along+1) % 3, (along+2) % 3)]
    rows = [p+np.outer(np.cos(a), u)*r+np.outer(np.sin(a), v)*r for p, r in zip(path, np.broadcast_to(radius, len(path)))]
    k = Cloth()
    tube(k, rows)
    return k.build(coll, name, [mat])


def figure():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    body, wear = atelier.add_group('Figure'), atelier.add_group('Outfit')
    skin = fabric('Skin', 'E8C8BC', smooth='skin')
    line = lambda a, b, n: np.linspace(a, b, n)
    limb(body, 'Trunk', line((0, 0, 540), (0, 0, 850), 24), np.r_[np.full(20, 62.), 40, 25, 22, 22], skin)
    for sx, s in ((1, 'L'), (-1, 'R')):
        limb(body, 'Arm '+s, line((sx*60, 16, 790), (sx*380, 12, 791), 40), 16, skin)
        limb(body, 'Leg '+s, line((sx*45, 8, 560), (sx*41, 14, 10), 50), 24, skin)
    return scene, body, wear


def check():
    root = Path.cwd() / 'tailoring fixtures'
    root.mkdir()
    scene, body, wear = figure()
    cloth = fabric('Blue cloth', '3465C8', smooth='plain cloth')
    line = lambda a, b, n: np.linspace(a, b, n)
    sleeve = limb(wear, 'Sleeve', line((100, 16, 790), (330, 12, 791), 30), 20, cloth)
    limb(wear, 'Skirt', line((0, 0, 460), (0, 0, 640), 16), np.linspace(118, 70, 16), cloth, 48)
    # Two bands that cross on purpose, and one that crosses by accident.
    limb(wear, 'Cuff', line((320, 12, 791), (334, 12, 791), 4), [19, 21, 21, 19], cloth)
    limb(wear, 'Patch', line((200, 14, 790), (215, 14, 790), 4), [19, 21, 21, 19], cloth)
    atelier.joined(wear.objects['Cuff'], sleeve, reason='seam')
    wear.objects['Skirt']['follow'] = 'soft'

    # relax keeps a net outside the skin and lets it settle between two distances.
    skin = Skin.of(body.objects['Arm L'])
    k = Cloth()
    a = np.linspace(0, 2*np.pi, 24, endpoint=False)
    tube(k, [np.c_[np.full(24, x), 14+30*np.cos(a), 790.5+30*np.sin(a)] for x in np.linspace(120, 260, 15)])
    edge = np.zeros(k.n, bool)
    k.relax([(skin, 0, True)], np.full(k.n, 3.), np.full(k.n, 5.), edge, 30)
    far = skin.near(k.pts())[2]
    assert far.min() > 2.4 and far.max() < 6.5, (far.min(), far.max())
    k.outward(skin)
    k.lip(k.rim(), 1, 3)
    assert np.allclose(mirror(k).pts()[:, 0], -k.pts()[:, 0])
    ribbon, knot = garments.bow((0, -80, 700), (1, 0, 0), (0, 0, 1), (0, -1, 0), 30, 10, [[(0, -82, 700), (-6, -82, 670), (-9, -82, 640)]])
    span = np.ptp(ribbon.pts(), axis=0)
    assert 45 < span[0] < 70 and len(knot.F) > 50, span

    bpy.context.view_layer.update()
    file = atelier.save_draft(root/'figure.blend', portable=True)
    before = file.read_bytes()
    invoke(outfit.main, 'layers', file, '--garment-group', 'Outfit', '--report', root/'layers.json')
    found = json.loads((root/'layers.json').read_text(encoding='utf-8'))
    assert [r['pieces'] for r in found['crossings']] == [['Sleeve', 'Patch']] or \
        [set(r['pieces']) for r in found['crossings']] == [{'Sleeve', 'Patch'}], found
    assert [r['joined'] for r in found['joints']] == ['seam'], found

    # The sheet is the model's own silhouette, so its outline must fall on the drawn edge.
    sheet = np.ones((200, 300, 3), np.float32)
    sheet[60:200, 20:120] = (.1, .1, .1)
    compare.write(root/'sheet.png', sheet)
    view = dict(angle=0, box=[20, 60, 120, 200], top_mm=640, bottom_mm=500)
    plan = dict(sheet='sheet.png', parts=[dict(name='Skirt / 裾', views=[view, dict(view, angle=90)])])
    (root/'sheet.json').write_text(json.dumps(plan), encoding='utf-8')
    base = [file, '--visible-avatar', '--body-group', 'Figure', '--garment-group', 'Outfit', '--plan', root/'sheet.json',
            '--height', '140', '--samples', '1']
    invoke(compare.main, *base, '--out-dir', root/'sheet')
    made = json.loads((root/'sheet'/'compare.json').read_text(encoding='utf-8'))
    assert [p['name'] for p in made['parts']] == ['Skirt / 裾'] and made['parts'][0]['views'] == 2
    picture = compare.pixels(root/'sheet'/made['parts'][0]['picture'])
    assert picture.shape[:2] == (140*3+12, 100*2+6), picture.shape
    assert np.allclose(picture[70, 50, :3], .1, atol=.02), 'The sheet row changed'
    shape = compare.pixels(root/'sheet'/'renders'/'01-01-shape.png')[:, :, 3] > .5
    # 1 px is 1 mm here. The skirt is 70 mm wide in radius at the top and wider below.
    assert abs(shape[2].sum()-100) < 8 and shape[-3].sum() == 100, (shape[2].sum(), shape[-3].sum())
    view['box'] = [20, 60, 900, 200]
    (root/'wrong.json').write_text(json.dumps(plan), encoding='utf-8')
    try:
        compare.read_plan(root/'wrong.json')
    except ValueError as error:
        assert 'outside' in str(error)
    else:
        raise AssertionError('A box outside the sheet was accepted')

    invoke(bend.main, file, '--visible-avatar', '--body-group', 'Figure', '--garment-group', 'Outfit', '--poses', 'elbows-90', 'sit',
           '--piece', 'Patch', '--no-render', '--save', '--out-dir', root/'bend')
    moved = json.loads((root/'bend'/'bend.json').read_text(encoding='utf-8'))
    assert moved['columns'] == ['rest', 'elbows-90', 'sit'], moved['columns']
    assert moved['follow'] == {'Sleeve': 'body', 'Skirt': 'soft', 'Cuff': 'body', 'Patch': 'piece'}, moved['follow']
    assert moved['poses']['rest']['body_crossings'] == 0
    assert all(abs(p['stretch_p99']-1) < .02 for p in moved['poses']['rest']['pieces'].values())
    assert moved['poses']['elbows-90']['pieces']['Sleeve']['stretch_p99'] > 1.05
    assert abs(moved['poses']['sit']['pieces']['Sleeve']['stretch_p99']-1) < .02
    assert file.read_bytes() == before
    atelier.open_model(root/'bend'/'bent.blend')
    rig = next(o for o in bpy.context.scene.objects if o.type == 'ARMATURE')
    for o in bpy.context.scene.objects:
        if o.type == 'MESH':
            for v in o.data.vertices:
                assert 0 < len([g for g in v.groups if g.weight > 1e-4]) <= 4 and abs(sum(g.weight for g in v.groups)-1) < 1e-3, o.name
    patch = bpy.data.objects['Bend | Patch']
    assert len({tuple(round(g.weight, 4) for g in v.groups) for v in patch.data.vertices}) == 1
    bend.pose(rig, bend.POSES['elbows-90'])
    hand = rig.pose.bones['hand.L'].head
    assert hand.y < -.08, hand


if __name__ == '__main__':
    check()
