"""Make every shape of garments.py in plain cloth on the bundled female body. Run via tests/smoke.py --body.

    blender --background ... --python tests/garments.py -- BODY.blend NEW.blend"""
from pathlib import Path
import sys
sys.dont_write_bytecode = True
# This file shares its name with the module it tests, so the kit's folder has to come first.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills' / 'outfit-atelier' / 'scripts'))

import bpy
import numpy as np
import garments as g
from atelier import add_group, fit_report, joined, layers_report, open_model, relief_report, save_draft
from pattern import fabric
from sew import Skin, face_out, mirror


def main():
    source, target = sys.argv[-2:]
    open_model(source)
    figure = next(o for o in bpy.context.scene.objects if o.type == 'MESH' and o.visible_get())
    body = Skin.of(figure)
    outfit = add_group('Outfit')
    cloth = fabric('Grey calico', '9A9A9A', smooth='plain cloth')
    items = []

    def put(piece, name, turn=False):
        if turn:
            piece.outward(body)
        items.append(piece.build(outfit, name, [cloth, cloth]))
        return items[-1]

    vest, lace, straps = g.camisole(body)
    put(vest, 'Vest')
    strip = put(lace, 'Edge', True)
    for piece, side in zip(straps, 'LR'):
        joined(put(piece, 'Vest strap '+side), 'Vest', strip, reason='sewn')
    top = put(g.top(body, vest.skin()), 'Wrap top')
    yoke, tiers, phases = g.ruffle_skirt(body, tiers=((620, 552, 28, 20, 4), (585, 500, 38, 24, 5)))
    put(yoke, 'Yoke')
    for i, piece in enumerate(tiers):
        put(piece, f'Tier {i+1}')
    assert len(phases) == 2 and len(phases[0]) == 241
    items.append(g.shorts(figure, outfit, cloth))
    upper, piping, sole, laces, heel, knit = g.shoe(body)
    upper.outward(body)
    for side, turn in (('L', lambda k: k), ('R', mirror)):
        put(g.leg_warmer(body, 1 if side == 'L' else -1, top=230.), 'Tube '+side)
        for name, piece in (('Upper', upper), ('Piping', piping), ('Sole', sole), ('Heel', heel), ('Heel knit', knit),
                            ('Strap 1', laces[0]), ('Strap 2', laces[1])):
            ob = put(turn(piece), f'{name} {side}')
            if name in ('Piping', 'Sole', 'Heel'):
                face_out(ob)
    for piece, name in zip(g.choker(body), ('Band', 'Hoop', 'Cap', 'Bead', 'Clasp')):
        put(piece, name)
    chest = body.ray((0, -300, 700), (0, 1, 0))+[0, -14, 0]
    front = Skin.of(top)
    end = g.hang(chest, (0, -1, 0), 8, 50, [front], 2.)
    ribbon, knot = g.bow(chest, (1, 0, 0), (0, 0, 1), (0, -1, 0), 24, 8, [end], obst=[front])
    put(ribbon, 'Ribbon', True)
    face_out(put(knot, 'Knot'))

    fit = fit_report([figure], items)
    assert fit['triangle_pairs'] == 0, fit['contacts']
    for name, item in fit['garments'].items():
        assert item['active_uv'] and not item['degenerate_triangles'], name
    assert relief_report(items)['to_fix'] == 0
    crossing = {frozenset(x['pieces']) for x in layers_report(items)['crossings']}
    for pair in (('Wrap top', 'Vest'), ('Wrap top', 'Yoke'), ('Wrap top', 'Tier 1'), ('Inner shorts', 'Yoke'), ('Tube L', 'Tube R')):
        assert frozenset(pair) not in crossing, pair

    # Another neckline and sleeve from the same function, without a layer below.
    changes = dict(front='closed', neck=((84, 819), (77, 806), (66, 795), (45, 784), (22, 777), (0, 775)),
                   edge=((76, 819), (70, 809), (60, 802), (42, 793), (20, 786), (0, 784)), sleeve=250., cuff=0, elbow=200.)
    tee = g.top(body, **changes).build(add_group('Second'), 'Round neck', [cloth, cloth])
    assert fit_report([figure], [tee])['triangle_pairs'] == 0
    reach = max(abs(v.co.x) for v in tee.data.vertices)
    assert .245 < reach < .26, reach
    # The band closes on itself: hem, neck and two sleeves are the only open loops, each folded once.
    ends = {}
    for face in tee.data.polygons:
        for edge in face.edge_keys:
            ends[edge] = ends.get(edge, 0)+1
    follow = {}
    for a, b in (e for e, n in ends.items() if n == 1):
        follow.setdefault(a, []).append(b)
        follow.setdefault(b, []).append(a)
    loops, seen = 0, set()
    for start in follow:
        if start not in seen:
            loops += 1
            todo = [start]
            while todo:
                v = todo.pop()
                if v not in seen:
                    seen.add(v)
                    todo += follow[v]
    assert loops == 4 and np.all([len(x) == 2 for x in follow.values()]), loops
    try:
        g.top(body, nek=())
    except AssertionError as error:
        assert 'nek' in str(error)
    else:
        raise RuntimeError('A misspelt value was accepted')
    save_draft(target, portable=True)


if __name__ == '__main__':
    main()
