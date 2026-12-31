"""Keep the bones of a body on its joints when the shape sliders change.

    rig.py body.blend --out NEW.blend          write a copy whose bones fit the present shape
    rig.py body.blend --heel 32 --platform 24 --out HEELS.blend     the same body standing on high heels

A shape key moves the skin but not the bones. Every joint therefore remembers where it was in the body as made
(bone property "made"), and takes the movement of the skin around it. Bones without that property are left alone,
so the rig of any other avatar is not touched. Pictures, weights and poses stay as they are.

A body can also say itself how far each slider moves each joint: the bone data keep a JSON text "joint_moves",
{shape key: {bone: [head x, y, z, tail x, y, z]}} in metres at value 1. Only the other keys are then read off the skin.

--heel only turns the bones foot and toes and lifts the rig. The mesh and its shape keys are not changed."""
import argparse
import json
import math
from pathlib import Path
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from mathutils import Matrix, Vector

SECTORS, NEAR = 8, 11       # a joint is carried by the nearest points of the skin on every side of the bone


def coords(points):
    a = np.empty(len(points)*3, np.float32)
    points.foreach_get('co', a)
    return a.reshape(-1, 3).astype(float)


def shape(ob, known=()):
    """The body as made and with its sliders, both without bones and modifiers. `known` sliders are left out."""
    keys = ob.data.shape_keys
    made = coords(keys.reference_key.data) if keys else coords(ob.data.vertices)
    if not keys:
        return made, made
    now = made.copy()
    parts = {k.name: coords(k.data) for k in keys.key_blocks if not k.mute and abs(k.value) > 1e-7}
    for k in keys.key_blocks:
        if k.name not in parts or k == keys.reference_key or k.name in known:
            continue
        step = parts[k.name]-coords(k.relative_key.data)
        if k.vertex_group and k.vertex_group in ob.vertex_groups:
            step *= weights(ob, [k.vertex_group])
        now += k.value*step
    return made, now


def weights(ob, names):
    at = {ob.vertex_groups[n].index: j for j, n in enumerate(names) if n in ob.vertex_groups}
    w = np.zeros((len(ob.data.vertices), len(names)))
    for v in ob.data.vertices:
        for g in v.groups:
            if g.group in at:
                w[v.index, at[g.group]] = g.weight
    return w


def carried(joint, along, points, moved, able):
    """How far the skin around a joint takes it.

    Only stretching along the bone is fitted, so growing thicker all round does not move the joint. Points that go
    their own way, such as a belly in front, count less and less: the joint stays with most of the skin around it."""
    along = along/np.linalg.norm(along)
    side = np.cross(along, [1., 0, 0] if abs(along[0]) < .7 else [0, 0, 1.])
    side /= np.linalg.norm(side)
    out = points-joint
    far = np.where(able, np.linalg.norm(out, axis=1), np.inf)
    turn = np.arctan2(out @ np.cross(along, side), out @ side)
    sector = np.floor((turn/(2*np.pi)+.5)*SECTORS).astype(int) % SECTORS
    order = np.argsort(far)
    near = np.concatenate([order[sector[order] == k][:NEAR] for k in range(SECTORS)])
    near = near[np.isfinite(far[near])]
    size = max(far[near].max(), 1e-9)
    d = (points[near]-joint)/size
    w = np.sqrt((1-(far[near]/size)**2).clip(0)+.05)[:, None]
    a, y = np.hstack([np.ones((len(near), 1)), d @ along[:, None]]), moved[near]
    if np.abs(y).max() < 1e-7:
        return np.zeros(3)
    keep = np.diag([0, .05])*np.sqrt(len(near))
    trust = np.ones((len(near), 1))
    for _ in range(25):
        k = w*np.sqrt(trust)
        fit = np.linalg.lstsq(np.vstack([a*k, keep*np.sqrt(trust.mean())]), np.vstack([y*k, np.zeros((2, 3))]), rcond=None)[0]
        off = np.linalg.norm(a @ fit-y, axis=1)[:, None]
        trust = 1/(off+2e-4)
        trust /= trust.max()
    return fit[0]


def body_of(rig):
    """The skinned surface with the most points."""
    skins = [o for o in bpy.data.objects if o.type == 'MESH'
             and any(m.type == 'ARMATURE' and m.object == rig for m in o.modifiers)
             and any(b.name in o.vertex_groups for b in rig.data.bones)]
    keyed = [o for o in skins if o.data.shape_keys]
    return max(keyed or skins, key=lambda o: len(o.data.vertices), default=None)


def fit_bones(rig, body=None):
    """Move the bones that remember their place. Returns the longest way in mm, or None for a foreign rig."""
    if rig.library or rig.data.library or not any('made' in b for b in rig.data.bones):
        return None
    body = body or body_of(rig)
    if body is None:
        return None
    bpy.context.view_layer.update()       # linked sliders get their values here
    table = json.loads(rig.data.get('joint_moves', '{}'))
    made, now = shape(body, table)
    moved = now-made
    keys = body.data.shape_keys
    told = {}
    for k in keys.key_blocks if keys else ():
        if k.name in table and not k.mute and abs(k.value) > 1e-7:
            for name, step in table[k.name].items():
                told[name] = told.get(name, 0.)+k.value*np.array(step, float).reshape(2, 3)
    none = np.zeros((2, 3))
    bust = [g.name for g in body.vertex_groups if g.name in list(rig.data.get('not_for_joints', []))]
    able = weights(body, bust).max(1) <= 0 if bust else np.ones(len(made), bool)
    places = {}
    for b in rig.data.bones:
        if 'made' in b:
            old = np.array(b['made'], float).reshape(3, 3)       # head, tail, direction of the bone's z axis
            by = b.get('goes_with')                              # a pole goes with the joint it belongs to
            if by:
                j = np.array(rig.data.bones[by]['made'], float).reshape(3, 3)
                step = carried(j[0], j[1]-j[0], made, moved, able)+told.get(by, none)[0]
                places[b.name] = (old[0]+step, old[1]+step, old)
            else:
                way = old[1]-old[0]
                head, tail = (old[i]+carried(old[i], way, made, moved, able)+told.get(b.name, none)[i] for i in (0, 1))
                places[b.name] = (head, tail, old)
    # the end of one bone and the start of the next stay one point
    most = 0.
    view = bpy.context.view_layer
    before = view.objects.active
    hidden = rig.hide_get(), rig.hide_viewport
    rig.hide_set(False); rig.hide_viewport = False
    view.objects.active = rig
    bpy.ops.object.mode_set(mode='EDIT')
    try:
        for name, (head, tail, old) in places.items():
            e = rig.data.edit_bones[name]
            most = max(most, float(np.linalg.norm(head-old[0])))
            e.use_connect = False
            e.head, e.tail = Vector(head), Vector(tail)
            turn = Vector(old[1]-old[0]).rotation_difference(Vector(tail-head))
            e.align_roll(turn @ Vector(old[2]))
    finally:
        bpy.ops.object.mode_set(mode='OBJECT')
    rig.hide_set(hidden[0]); rig.hide_viewport = hidden[1]
    view.objects.active = before
    view.update()
    return most*1000


def fit_all():
    """For every rig in the file that was made for this. Used before saving a shape and before bending."""
    out = {}
    for o in list(bpy.context.scene.objects):
        if o.type == 'ARMATURE':
            far = fit_bones(o)
            if far is not None:
                out[o.name] = round(far, 2)
    return out


def turned(rig, name, spin):
    """Turn one bone in its parent's frame. spin is a 3x3 matrix in the axes of the armature."""
    b = rig.pose.bones[name]
    m = b.bone.matrix_local.to_3x3()
    b.rotation_mode = 'QUATERNION'
    b.rotation_quaternion = (m.inverted() @ Matrix(spin) @ m).to_quaternion()


def turn(rig, name, axis, degrees):
    """Turn a bone about a world axis through its head, on top of its present pose."""
    b = rig.pose.bones[name]
    at = Matrix.Translation(b.head)
    b.matrix = at @ Matrix.Rotation(math.radians(degrees), 4, axis) @ at.inverted() @ b.matrix
    bpy.context.view_layer.update()


def turned_bones(rig):
    """Bones that the file shows away from their rest position, in degrees. Empty at rest."""
    from atelier import mm
    if rig.data.pose_position == 'REST':
        return {}
    bpy.context.view_layer.update()
    skin = {b for b in rig.data.bones if b.use_deform}
    skin.update(up for b in list(skin) for up in b.parent_recursive)
    size, found = rig.matrix_world.median_scale*mm(), {}
    for b in rig.pose.bones:
        if b.bone in skin:
            made, now, up = b.bone.matrix_local, b.matrix, b.parent
            if up:
                made, now = up.bone.matrix_local.inverted() @ made, up.matrix.inverted() @ now
            gap = made.inverted() @ now
            angle = math.degrees(gap.to_quaternion().angle) % 360
            angle = min(angle, 360-angle)
            if angle > .5 or gap.translation.length*size > .5:
                found[b.name] = round(angle, 1)
    return found


def foot_marks(rig):
    """Where the feet are, in world mm, to build shoes on. Front is -Y."""
    from atelier import evaluated, mm
    p, marks = evaluated(body_of(rig))[0], {}
    for side in 'LR':
        ankle, ball = (np.array(rig.matrix_world @ rig.pose.bones[n+side].head, float)*mm() for n in ('foot.', 'toes.'))
        foot = p[(p[:, 0]*np.sign(ankle[0]) > 0) & (p[:, 2] < ankle[2])]
        # The sole slopes on heels, so the seat of the heel is read over its last 20 mm.
        back, front = foot[foot[:, 1] > max(ankle[1], foot[:, 1].max()-20)], foot[foot[:, 1] < ball[1]]
        if not len(back) or not len(front):
            raise ValueError('No heel or toes were found around the foot bones. The front must be -Y and the floor Z=0.')
        marks[side] = dict(ankle=ankle.round(1).tolist(), ball=ball.round(1).tolist(),
                           heel=back[back[:, 2].argmin()].round(1).tolist(), back_y=round(float(foot[:, 1].max()), 1),
                           toe_y=round(float(foot[:, 1].min()), 1), toe_bottom=round(float(front[:, 2].min()), 1),
                           inner_outer_x=[round(float(v), 1) for v in (foot[:, 0].min(), foot[:, 0].max())])
    return marks


def on_heels(rig, degrees, platform=0.):
    """Point the feet down, keep the toes level, and put the lowest skin at `platform` mm above the floor.

    Returns how far the body went up in mm, and the visible parts that did not go with it."""
    from atelier import SURFACES, evaluated, mm, visible_avatar
    if {'foot.L', 'foot.R', 'toes.L', 'toes.R'} & set(turned_bones(rig)):
        raise ValueError('The feet are already turned. Start from the body with flat feet.')
    if rig.animation_data and rig.animation_data.action:
        # Its keys would put the feet flat again. bend.py --save brings it back.
        action = rig.animation_data.action
        action.use_fake_user = True
        rig['put_away_action'] = action.name
        rig.animation_data.action = None
    if rig.data.pose_position == 'REST':
        for b in rig.pose.bones:
            b.matrix_basis = Matrix.Identity(4)
        rig.data.pose_position = 'POSE'
    bpy.context.view_layer.update()
    way = lambda n: (lambda v: math.degrees(math.atan2(v.z, -v.y)))(rig.pose.bones[n].tail-rig.pose.bones[n].head)
    parts = [o for o in visible_avatar() if o.type in SURFACES]
    height = lambda: {o.name: float(evaluated(o)[0][:, 2].max()) for o in parts}
    before, old = height(), {n: way(n) for n in ('foot.L', 'foot.R', 'toes.L', 'toes.R')}
    for side in 'LR':
        turn(rig, 'foot.'+side, 'X', degrees)
        turn(rig, 'toes.'+side, 'X', -degrees)
    if any(abs(old[n]-way(n)-(degrees if n[0] == 'f' else 0)) > 1 for n in old):
        raise ValueError('The feet did not turn as asked. Switch off IK or other constraints on foot and toes first.')
    body = body_of(rig)
    up = platform-float(evaluated(body)[0][:, 2].min())
    rig.matrix_world = Matrix.Translation((0, 0, up/mm())) @ rig.matrix_world
    bpy.context.view_layer.update()
    if abs(float(evaluated(body)[0][:, 2].min())-platform) > .05:
        raise ValueError('The body does not follow its bones.')
    after = height()
    return up, [n for n in before if up > 1 and abs(after[n]-before[n]) < .01]


def main():
    from atelier import open_model, save_draft
    p = argparse.ArgumentParser(prog='rig.py')
    p.add_argument('file', type=Path)
    p.add_argument('--out', type=Path, required=True)
    p.add_argument('--heel', type=float, metavar='DEGREES', help='Stand on high heels: how far the feet point down')
    p.add_argument('--platform', type=float, default=0., metavar='MM', help='With --heel: height of the skin under the toes')
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if args.heel is None and args.platform:
        p.error('Use --platform together with --heel.')
    if args.heel is not None and not (0 < args.heel <= 60 and 0 <= args.platform <= 200):
        p.error('Choose a heel angle up to 60 degrees and a platform from 0 to 200 mm.')
    open_model(args.file)
    done = fit_all()
    if args.heel is None:
        if not done:
            raise ValueError('No bones here remember their joints. Only bodies of this kit can be fitted.')
        save_draft(args.out, portable=True)
        print(f'Bones fitted. Longest way in mm: {done}')
        return
    need = {'foot.L', 'foot.R', 'toes.L', 'toes.R'}
    rigs = [o for o in bpy.context.scene.objects if o.type == 'ARMATURE' and need <= set(o.pose.bones.keys()) and body_of(o)]
    if len(rigs) != 1:
        raise ValueError(f'--heel needs one body with the bones {sorted(need)}. Found: {[o.name for o in rigs]}')
    up, left = on_heels(rigs[0], args.heel, args.platform)
    marks = foot_marks(rigs[0])
    save_draft(args.out, portable=True)
    print(f'On heels: feet {args.heel:g} degrees down, body {up:.1f} mm higher. World mm:')
    for side, row in marks.items():
        print(f'  {side}: ' + ', '.join(f'{k} {v}' for k, v in row.items()))
    if left:
        print('These visible parts did not go up with the body. Attach them to the bones in a copy:', left)


if __name__ == '__main__':
    main()
