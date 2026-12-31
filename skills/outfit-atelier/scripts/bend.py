"""Bend a dressed body with bones, to see where the clothes break. Nothing is written into the source file.

    bend.py wear.blend --body-group Avatar --garment-group Outfit --out-dir NEW --soft "Skirt tier 1" --piece Pearl

The test starts from the body as the file shows it. A body standing on heels (rig.py --heel) stays on them, and every
turn below is added to that pose. --from-rest goes back to the rest position first.
Bones: the armature the body already uses, or --joints joints.json, or the built-in JOINTS below
(those of the bundled female body, 812 mm to the base of the neck).
joints.json holds world mm: {"hips": {"parent": null, "head": [0,6,556], "tail": [0,-3,606]}, ...}. Names ending in .L are
mirrored to .R. The poses need upperArm, lowerArm, upperLeg, lowerLeg, spine and chest.
Clothes take their weights from the nearest skin. A piece can carry a custom property follow = body | soft | piece:
soft spreads the weights for skirts and other hanging cloth, piece keeps buckles and beads rigid.
This is a test of shape and weights. There is no cloth movement, and the final weights belong to the app's own rig."""
import argparse
import json
from pathlib import Path
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
from atelier import (SURFACES, add_group, awake, evaluated, fit_report, fresh, group, mm, open_model, record, save_draft,
                     select_parts, visible_avatar)
from compare import pixels, write
from lookbook import prepare_scene
from rig import fit_all, turn, turned_bones

JOINTS = {
    'hips': (None, (0, 6, 556), (0, -3, 606)), 'spine': ('hips', (0, -3, 606), (0, -8, 660)),
    'chest': ('spine', (0, -8, 660), (0, 2, 726)), 'upperChest': ('chest', (0, 2, 726), (0, 14, 812)),
    'neck': ('upperChest', (0, 14, 812), (0, 13, 852)),
    'shoulder.L': ('upperChest', (13, 10, 797), (76, 18, 793)), 'upperArm.L': ('shoulder.L', (76, 18, 793), (212, 21, 788)),
    'lowerArm.L': ('upperArm.L', (212, 21, 788), (340, 13, 793)), 'hand.L': ('lowerArm.L', (340, 13, 793), (375, 10, 792)),
    'upperLeg.L': ('hips', (46, 8, 543), (43, 2, 306)), 'lowerLeg.L': ('upperLeg.L', (43, 2, 306), (41, 17, 60)),
    'foot.L': ('lowerLeg.L', (41, 17, 60), (44, -48, 10)), 'toes.L': ('foot.L', (44, -48, 10), (45, -88, 6))}
# World-axis turns in degrees, parents first. .L turns are mirrored for .R unless .R is listed.
# A bone the avatar does not have is left out, so a rig without fingers can still be tested.
FINGERS = [(f+part+'.L', 'Y', turn) for f in ('index', 'middle', 'ring', 'little')
           for part, turn in (('Proximal', 62), ('Intermediate', 78), ('Distal', 48))]
POSES = {
    'arms-down': [('shoulder.L', 'Y', 8), ('upperArm.L', 'Y', 58)],
    'elbows-90': [('upperArm.L', 'Y', 25), ('lowerArm.L', 'Z', -90)],
    'arms-up': [('shoulder.L', 'Y', -10), ('upperArm.L', 'Y', -45)],
    'step': [('upperLeg.L', 'X', -40), ('lowerLeg.L', 'X', 35), ('upperLeg.R', 'X', 20), ('lowerLeg.R', 'X', 15)],
    'sit': [('upperLeg.L', 'X', -85), ('lowerLeg.L', 'X', 88)],
    'twist': [('spine', 'Z', 14), ('chest', 'Z', 14)],
    # Standing, and the widest moment of walking and trotting, read off a motion.
    # The trot follows na-bey/gait-motion (MIT), see THIRD_PARTY_NOTICES.md.
    'stand': [('shoulder.L', 'Y', 6), ('upperArm.L', 'X', 2), ('upperArm.L', 'Y', 62), ('upperArm.L', 'Z', 2),
              ('lowerArm.L', 'X', -14), ('lowerArm.L', 'Y', 3), ('lowerArm.L', 'Z', -6)],
    'walk': [('hips', 'Y', 4), ('hips', 'Z', -5), ('spine', 'Y', -3), ('spine', 'Z', 4), ('chest', 'Z', 2),
              ('neck', 'X', -2), ('neck', 'Z', -2), ('shoulder.L', 'Y', 5), ('upperArm.L', 'X', 32),
              ('upperArm.L', 'Y', 59), ('upperArm.L', 'Z', 30), ('lowerArm.L', 'X', -20), ('lowerArm.L', 'Y', 5),
              ('lowerArm.L', 'Z', -8), ('hand.L', 'X', -2), ('hand.L', 'Y', -16), ('shoulder.R', 'Y', -5),
              ('upperArm.R', 'Y', -63), ('upperArm.R', 'Z', 4), ('lowerArm.R', 'X', -26), ('lowerArm.R', 'Y', -3),
              ('lowerArm.R', 'Z', 12), ('hand.R', 'X', -5), ('hand.R', 'Y', 13), ('hand.R', 'Z', -8),
              ('upperLeg.L', 'X', -36), ('upperLeg.L', 'Y', -5), ('upperLeg.L', 'Z', -3), ('lowerLeg.L', 'X', 44),
              ('lowerLeg.L', 'Y', -7), ('foot.L', 'X', -14), ('foot.L', 'Y', 6), ('foot.L', 'Z', 4),
              ('upperLeg.R', 'X', -6), ('upperLeg.R', 'Y', -8), ('upperLeg.R', 'Z', 10), ('lowerLeg.R', 'X', 13),
              ('foot.R', 'X', -10), ('foot.R', 'Y', 4)],
    'trot': [('hips', 'X', 4), ('hips', 'Y', 2), ('hips', 'Z', -3), ('spine', 'Z', 3), ('chest', 'X', 4),
              ('neck', 'X', -8), ('shoulder.L', 'Y', 5), ('upperArm.L', 'X', 46), ('upperArm.L', 'Y', 49),
              ('upperArm.L', 'Z', 46), ('lowerArm.L', 'X', -94), ('lowerArm.L', 'Y', -6), ('lowerArm.L', 'Z', -37),
              ('hand.L', 'X', -6), ('hand.L', 'Y', -4), ('hand.L', 'Z', 14), ('shoulder.R', 'Y', -5),
              ('upperArm.R', 'X', 39), ('upperArm.R', 'Y', -53), ('upperArm.R', 'Z', -37), ('lowerArm.R', 'X', -96),
              ('lowerArm.R', 'Y', 8), ('lowerArm.R', 'Z', 39), ('hand.R', 'X', -6), ('hand.R', 'Z', -15),
              ('upperLeg.L', 'X', -52), ('upperLeg.L', 'Y', -2), ('upperLeg.L', 'Z', -4), ('lowerLeg.L', 'X', 64),
              ('lowerLeg.L', 'Y', -10), ('lowerLeg.L', 'Z', -2), ('foot.L', 'X', -19), ('foot.L', 'Y', 6),
              ('foot.L', 'Z', 3), ('upperLeg.R', 'X', -23), ('upperLeg.R', 'Y', -5), ('upperLeg.R', 'Z', 10),
              ('lowerLeg.R', 'X', 46), ('lowerLeg.R', 'Y', 3), ('lowerLeg.R', 'Z', 5), ('foot.R', 'X', -10),
              ('foot.R', 'Y', 3), ('foot.R', 'Z', -2), ('toes.R', 'X', -19)],
    'arms-forward': [('shoulder.L', 'Z', -8), ('upperArm.L', 'Z', -74)],
    'hands-to-chest': [('shoulder.L', 'Y', 6), ('upperArm.L', 'Y', 58), ('upperArm.L', 'X', -18), ('lowerArm.L', 'X', -112),
                       ('lowerArm.L', 'Z', -58)],
    'leg-up': [('upperLeg.L', 'X', -80), ('lowerLeg.L', 'X', 70), ('upperLeg.R', 'X', 0),
               ('lowerLeg.R', 'X', 0)],
    'squat': [('hips', 'X', 18), ('spine', 'X', 8), ('chest', 'X', 6), ('upperLeg.L', 'X', -112), ('upperLeg.L', 'Z', 14),
              ('lowerLeg.L', 'X', 128), ('foot.L', 'X', -34)],
    'bow': [('hips', 'X', 30), ('spine', 'X', 18), ('chest', 'X', 18), ('upperLeg.L', 'X', -30)],
    'lean-back': [('spine', 'X', -12), ('chest', 'X', -12)],
    'side-bend': [('spine', 'Y', 13), ('chest', 'Y', 13)],
    'fists': [('upperArm.L', 'Y', 40), *FINGERS, ('thumbProximal.L', 'Z', 30), ('thumbDistal.L', 'Z', 40)]}
LABELS = {'rest': '腕を水平', 'arms-down': '腕を下ろす', 'elbows-90': 'ひじ90度', 'arms-up': '腕を上げる', 'step': '一歩前へ',
          'sit': '座る', 'twist': 'ひねる', 'stand': '立つ', 'walk': '歩く', 'trot': '小走り',
          'arms-forward': '腕を前へ', 'hands-to-chest': '手を胸の前へ', 'leg-up': '片脚を上げる', 'squat': 'しゃがむ',
          'bow': '前かがみ', 'lean-back': '後ろへ反る', 'side-bend': '横へ曲げる', 'fists': '手を握る'}
NEEDED = {'upperArm', 'lowerArm', 'upperLeg', 'lowerLeg'}


def options():
    p = argparse.ArgumentParser(prog='bend.py')
    p.add_argument('file', type=Path)
    p.add_argument('--garment-group', required=True)
    p.add_argument('--body', action='append', default=[])
    p.add_argument('--body-group', action='append', default=[])
    p.add_argument('--visible-avatar', action='store_true')
    p.add_argument('--joints', type=Path)
    p.add_argument('--from-rest', action='store_true',
                   help='Start from the rest position of the bones, not from the pose the file shows')
    p.add_argument('--soft', action='append', default=[], metavar='OBJECT')
    p.add_argument('--piece', action='append', default=[], metavar='OBJECT')
    p.add_argument('--poses', nargs='+', choices=list(POSES), default=list(POSES))
    p.add_argument('--out-dir', type=Path, required=True)
    p.add_argument('--save', action='store_true', help='Also write bent.blend with the bones and weights')
    p.add_argument('--no-render', action='store_true')
    p.add_argument('--size', type=int, default=360)
    p.add_argument('--samples', type=int, default=6)
    p.add_argument('--gpu', choices=['OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI'])
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if args.visible_avatar and args.body:
        p.error('Scope --visible-avatar with --body-group or use explicit --body selections.')
    if not 64 <= args.size <= 2048 or args.samples < 1:
        p.error('Choose a size from 64 to 2048 and at least one sample.')
    return args


def flat_copy(o, coll):
    """Plain mesh of what is visible now, in world space, without keys or modifiers."""
    with awake([o]):
        dg = bpy.context.evaluated_depsgraph_get()
        ev = o.evaluated_get(dg)
        mesh = bpy.data.meshes.new_from_object(ev, preserve_all_data_layers=True, depsgraph=dg)
        mesh.transform(ev.matrix_world)
    copy = bpy.data.objects.new('Bend | '+o.name, mesh)
    coll.objects.link(copy)
    return copy


def joint_table(path):
    if path is None:
        return {k: dict(parent=v[0], head=v[1], tail=v[2]) for k, v in JOINTS.items()}
    table = json.loads(path.read_text(encoding='utf-8-sig'))
    for name, row in table.items():
        if row.get('parent') is not None and row['parent'] not in table:
            raise ValueError(f"{name}: unknown parent {row['parent']!r}")
        if np.asarray([row['head'], row['tail']], float).shape != (2, 3) or np.allclose(row['head'], row['tail']):
            raise ValueError(f'{name}: head and tail need three different coordinates in mm.')
    return table


def make_rig(table, coll):
    table = dict(table)
    flip = lambda n: n[:-2]+'.R' if n and n.endswith('.L') else n
    for name, row in list(table.items()):
        if name.endswith('.L') and flip(name) not in table:
            table[flip(name)] = dict(parent=flip(row['parent']), head=[-row['head'][0], *row['head'][1:]],
                                     tail=[-row['tail'][0], *row['tail'][1:]])
    rig = bpy.data.objects.new('Bend | Bones', bpy.data.armatures.new('Bend | Bones'))
    coll.objects.link(rig)
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    bones = {n: rig.data.edit_bones.new(n) for n in table}
    for n, row in table.items():
        bones[n].head, bones[n].tail = Vector(row['head'])/mm(), Vector(row['tail'])/mm()
        if row['parent']:
            bones[n].parent = bones[row['parent']]
    bpy.ops.object.mode_set(mode='OBJECT')
    return rig


def read_weights(o, names):
    at = {g.index: names.index(g.name) for g in o.vertex_groups if g.name in names}
    w = np.zeros((len(o.data.vertices), len(names)))
    for v in o.data.vertices:
        for g in v.groups:
            if g.group in at:
                w[v.index, at[g.group]] = g.weight
    return w


def by_distance(points, segments):
    """Weights from the distance to each bone. A fallback when Blender cannot solve the skin."""
    a, b = segments[:, 0], segments[:, 1]
    d = b-a
    t = np.clip(np.einsum('pbk,bk->pb', points[:, None]-a[None], d)/np.maximum((d*d).sum(1), 1e-9), 0, 1)
    far = np.linalg.norm(points[:, None]-(a[None]+t[:, :, None]*d[None]), axis=2)
    return 1/np.maximum(far, 1e-3)**6


def tidy(w):
    """At most four bones on a point, adding up to one."""
    if w.shape[1] > 4:
        low = np.sort(w, axis=1)[:, -4][:, None]
        w = np.where(w >= low, w, 0)
    return w/np.maximum(w.sum(1, keepdims=True), 1e-12)


def put_weights(o, w, names):
    o.vertex_groups.clear()
    for j, n in enumerate(names):
        g = o.vertex_groups.new(name=n)
        for i in np.flatnonzero(w[:, j] > 1e-4):
            g.add([int(i)], float(w[i, j]), 'REPLACE')


def skin_body(bodies, rig, names):
    segments = np.array([[(rig.matrix_world@rig.data.bones[n].head_local)[:],
                          (rig.matrix_world@rig.data.bones[n].tail_local)[:]] for n in names])
    solved = True
    bpy.ops.object.select_all(action='DESELECT')
    for o in bodies:
        o.select_set(True)
    rig.select_set(True)
    bpy.context.view_layer.objects.active = rig
    try:
        bpy.ops.object.parent_set(type='ARMATURE_AUTO')
    except RuntimeError as error:
        print('Automatic weights:', error)
    result = []
    for o in bodies:
        w = read_weights(o, names)
        bad = w.sum(1) < .05
        if bad.any():
            solved = solved and bad.mean() < .02
            p = np.array([v.co[:] for v in o.data.vertices])
            w[bad] = by_distance(p[bad], segments)
        o.parent = None
        o.modifiers.clear()
        w = tidy(w)
        put_weights(o, w, names)
        result.append(w)
    return result, solved


class Nearest:
    """Skin weights at the closest point of the body."""
    def __init__(self, bodies, weights):
        self.points, self.tris, self.w, n = [], [], np.vstack(weights), 0
        for o in bodies:
            p, f, _ = evaluated(o)
            self.points.append(p)
            self.tris.append(f+n)
            n += len(p)
        self.points, self.tris = np.vstack(self.points), np.vstack(self.tris)
        self.tree = BVHTree.FromPolygons(self.points.tolist(), self.tris.tolist(), all_triangles=True)

    def take(self, points):
        out = np.zeros((len(points), self.w.shape[1]))
        for i, q in enumerate(points.tolist()):
            at, _, face, _ = self.tree.find_nearest(q)
            ids = self.tris[face]
            a, b, c = self.points[ids]
            m = np.array([b-a, c-a]).T
            u, v = np.linalg.lstsq(m, np.array(at)-a, rcond=None)[0]
            out[i] = np.clip([1-u-v, u, v], 0, 1) @ self.w[ids]
        return tidy(out)


def soften(mesh, w, rounds=40):
    e = np.array([x.vertices[:] for x in mesh.edges])
    count = np.maximum(np.bincount(e.ravel(), minlength=len(w)), 1)[:, None]
    for _ in range(rounds):
        s = np.zeros_like(w)
        np.add.at(s, e[:, 0], w[e[:, 1]])
        np.add.at(s, e[:, 1], w[e[:, 0]])
        w = .5*w+.5*s/count
    return tidy(w)


def off_fingers(rig, w, names):
    """A sleeve that ends over the hand moves with the hand. Only a piece that is largely on the fingers is a glove."""
    to = {}
    for j, n in enumerate(names):
        up = rig.data.bones[n].parent
        while up and not up.name.startswith('hand.'):
            up = up.parent
        if up and up.name in names:
            to[j] = names.index(up.name)
    if not to or (w[:, list(to)].sum(1) > .5).mean() > .25:
        return w
    w = w.copy()
    for j, hand in to.items():
        w[:, hand] += w[:, j]
        w[:, j] = 0
    return w


def pose(rig, turns):
    for b in rig.pose.bones:
        b.matrix_basis = Matrix.Identity(4)
    bpy.context.view_layer.update()
    given = {t[0] for t in turns}
    todo = []
    for name, axis, angle in turns:
        todo.append((name, axis, angle))
        other = name[:-2]+'.R'
        if name.endswith('.L') and other not in given:
            todo.append((other, axis, angle if axis == 'X' else -angle))
    for name, axis, angle in todo:
        if name in rig.pose.bones:
            turn(rig, name, axis, angle)


def settle(rig):
    """Make the shown pose the rest position of the loaded copy, so that every test pose starts from it."""
    if rig.library or rig.data.library:
        raise ValueError('Make the linked bones local in a copy first.')
    rig.hide_set(False)
    rig.hide_viewport = False
    bpy.context.view_layer.objects.active = rig
    bpy.ops.object.mode_set(mode='POSE')
    bpy.ops.pose.armature_apply(selected=False)
    bpy.ops.object.mode_set(mode='OBJECT')
    for b in rig.data.bones:
        if 'made' in b:         # the joints of the flat stance no longer apply
            del b['made']


def sunk(points, tree, skip=()):
    """Indices of points below the skin, and the deepest one in mm. Far points are ignored.

    Beside a crease such as the toes, the nearest face can point the wrong way. Points that already read as sunk
    in the fitted pose are therefore skipped."""
    worst, found, skip = 0., [], set(skip)
    for i, q in enumerate(points.tolist()):
        if i in skip:
            continue
        at, normal, _, far = tree.find_nearest(q, 25)
        if at is None or (Vector(q)-at).dot(normal) >= -.5:
            continue
        found.append(i)
        worst = max(worst, far)
    return found, round(worst, 2)


def main():
    args = options()
    out = fresh(args.out_dir)
    scene = open_model(args.file)
    fit_all()       # bones of a body of this kit go to the joints of its present shape
    clothing = [o for o in group(args.garment_group).all_objects if o.type in SURFACES]
    sources = [o for o in (visible_avatar(args.body_group, clothing) if args.visible_avatar
                           else select_parts(args.body, args.body_group)) if o.type in SURFACES]
    if not clothing or set(clothing) & set(sources):
        raise ValueError('Name separate body and garment surfaces.')
    names = {o.name for o in clothing}
    wrong = set(args.soft+args.piece)-names
    if wrong or set(args.soft) & set(args.piece):
        raise ValueError(f'Check --soft and --piece. Unknown or doubled: {sorted(wrong) or sorted(set(args.soft) & set(args.piece))}')
    own = next((m.object for o in sources for m in o.modifiers if m.type == 'ARMATURE' and m.object), None)
    if own and args.joints:
        raise ValueError('The body already has bones. Leave out --joints.')
    stance = turned_bones(own) if own and not args.from_rest else {}
    if own and not stance:
        own.data.pose_position = 'REST'
        bpy.context.view_layer.update()
    if stance:
        print('Starting from the pose in the file. Degrees from rest:', stance)
    body_coll, wear_coll = add_group('Bend Body'), add_group('Bend Outfit')
    follow = {o.name: 'soft' if o.name in args.soft else 'piece' if o.name in args.piece else str(o.get('follow', 'body'))
              for o in clothing}
    if set(follow.values())-{'body', 'soft', 'piece'}:
        raise ValueError('follow must be body, soft or piece.')
    bodies = [flat_copy(o, body_coll) for o in sources]
    wear = {o.name: flat_copy(o, wear_coll) for o in clothing}
    if own:
        rig, solved = own, True
        kept, action = any('made' in b for b in rig.data.bones), None
        if stance:
            settle(rig)
        rig.data.pose_position = 'POSE'
        if kept and rig.animation_data:
            # Keep the handles and the poses on the time line of the kit's own rig for --save.
            action = rig.animation_data.action or bpy.data.actions.get(rig.get('put_away_action', ''))
            rig.animation_data.action = None
            for b in rig.pose.bones:
                for c in b.constraints:
                    c.enabled = False
        else:
            rig.animation_data_clear()
        bones = [b.name for b in rig.data.bones if b.use_deform]
        weights = [tidy(read_weights(o, bones)) for o in bodies]
        if any((w.sum(1) < .5).any() for w in weights):
            raise ValueError('Some body points have no weights for the deforming bones of its armature.')
    else:
        rig = make_rig(joint_table(args.joints), scene.collection)
        bones = [b.name for b in rig.data.bones]
        weights, solved = skin_body(bodies, rig, bones)
    lacking = [n+s for n in NEEDED for s in ('.L', '.R') if n+s not in rig.pose.bones]
    lacking += [n for n in ('spine', 'chest') if n not in rig.pose.bones]
    if lacking:
        raise ValueError(f'The poses need these bone names: {sorted(lacking)}')
    pose(rig, [])
    near = Nearest(bodies, weights)
    for name, o in wear.items():
        p, _, _ = evaluated(o)
        w = off_fingers(rig, near.take(p), bones)
        if follow[name] == 'soft':
            w = soften(o.data, w)
        elif follow[name] == 'piece':
            w = tidy(np.repeat(w.mean(0, keepdims=True), len(w), axis=0))
        put_weights(o, w, bones)
    for o in [*bodies, *wear.values()]:
        if own:
            o.modifiers.clear()
        o.modifiers.new('Bones', 'ARMATURE').object = rig
    for o in [*clothing, *sources]:
        o.hide_render = True
    edges = {n: np.array([e.vertices[:] for e in o.data.edges]) for n, o in wear.items()}
    length = lambda p, e: np.linalg.norm(p[e[:, 0]]-p[e[:, 1]], axis=1)
    rest = {n: length(evaluated(o)[0], edges[n]) for n, o in wear.items()}
    out.mkdir()
    render = None
    if not args.no_render:
        low, high = near.points.min(0), near.points.max(0)
        reach = max(high-low)*1.4
        view = argparse.Namespace(body=[], body_group=['Bend Body'], visible_avatar=False, wardrobe=None,
            garment_group='Bend Outfit', hide=[], size=(args.size, args.size), gpu=args.gpu, elevation=6.,
            target_mm=tuple((low+high)/2+[0, 0, high[2]*.09]), span_mm=reach, samples=args.samples)
        render = prepare_scene(scene, view)
        (out/'renders').mkdir()
    report, pictures, unsure = {}, [], {}
    for key in ['rest', *args.poses]:
        pose(rig, POSES.get(key, []))
        fit = fit_report(bodies, list(wear.values()))
        hits = {}
        for c in fit['contacts']:
            k = c['garment'].removeprefix('Bend | ')
            hits[k] = hits.get(k, 0)+c['triangle_pairs']
        verts, tris, n = [], [], 0
        for o in bodies:
            p, f, _ = evaluated(o)
            verts.append(p); tris.append(f+n); n += len(p)
        skin = BVHTree.FromPolygons(np.vstack(verts).tolist(), np.vstack(tris).tolist(), all_triangles=True)
        rows = {}
        for name, o in wear.items():
            p, _, _ = evaluated(o)
            # A sheet cannot get below the skin without crossing it somewhere.
            found, deep = sunk(p, skin, unsure.get(name, ()))
            if key == 'rest' and not hits.get(name):
                unsure[name] = found
            if not hits.get(name):
                found, deep = [], 0.
            keep = rest[name] > .3
            ratio = length(p, edges[name])[keep]/rest[name][keep]
            rows[name] = dict(body_crossings=hits.get(name, 0), points_below_skin=len(found), deepest_mm=deep,
                              stretch_p99=round(float(np.percentile(ratio, 99)), 2) if keep.any() else 1.)
        report[key] = dict(body_crossings=fit['triangle_pairs'], pieces=dict(
            sorted(rows.items(), key=lambda x: (-x[1]['deepest_mm'], -x[1]['body_crossings']))))
        worst = [f"{k} {v['deepest_mm']} mm" for k, v in report[key]['pieces'].items() if v['deepest_mm'] > 1][:5]
        print(f"{key}: {fit['triangle_pairs']} crossings with the body. Deepest: {', '.join(worst) or 'none over 1 mm'}")
        if render:
            column = []
            for angle in (25, 115):
                file = out/'renders'/f'{key}-{angle}.png'
                render(angle, file)
                column.append(pixels(file)[:, :, :3])
            pictures.append(np.vstack(column))
    if pictures:
        write(out/'bend.png', np.hstack(pictures))
    pose(rig, [])
    record(out/'bend.json', dict(bones='body armature' if own else str(args.joints or 'built-in joints'), automatic_weights=solved,
        start='pose in the file' if stance else 'rest position' if own else 'mesh as it is', turned_at_start=stance,
        follow=follow, columns=list(report), poses=report,
        note='Shape and weight test in fixed poses. No cloth movement. Final weights belong to the target rig.'))
    if args.save:
        keep = {rig, *bodies, *wear.values()}
        for o in list(bpy.data.objects):
            if o not in keep:
                bpy.data.objects.remove(o)
        for o in keep:
            o.hide_render = False
        if own and kept:
            for b in rig.pose.bones:
                for c in b.constraints:
                    c.enabled = True
            rig.animation_data_create().action = action
            scene.frame_set(scene.frame_start)
        save_draft(out/'bent.blend', portable=True)


if __name__ == '__main__':
    main()
