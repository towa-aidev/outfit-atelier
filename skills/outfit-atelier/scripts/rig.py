"""Keep the bones of a body on its joints when the shape sliders change.

    rig.py body.blend --out NEW.blend          write a copy whose bones fit the present shape

A shape key moves the skin but not the bones. Every joint therefore remembers where it was in the body as made
(bone property "made"), and takes the movement of the skin around it. Bones without that property are left alone,
so the rig of any other avatar is not touched. Pictures, weights and poses stay as they are."""
import argparse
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


def shape(ob):
    """The body as made and with its sliders, both without bones and modifiers."""
    keys = ob.data.shape_keys
    made = coords(keys.reference_key.data) if keys else coords(ob.data.vertices)
    if not keys:
        return made, made
    now = made.copy()
    parts = {k.name: coords(k.data) for k in keys.key_blocks if not k.mute and abs(k.value) > 1e-7}
    for k in keys.key_blocks:
        if k.name not in parts or k == keys.reference_key:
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
    made, now = shape(body)
    moved = now-made
    bust = [g.name for g in body.vertex_groups if g.name in list(rig.data.get('not_for_joints', []))]
    able = weights(body, bust).max(1) <= 0 if bust else np.ones(len(made), bool)
    places = {}
    for b in rig.data.bones:
        if 'made' in b:
            old = np.array(b['made'], float).reshape(3, 3)       # head, tail, direction of the bone's z axis
            by = b.get('goes_with')                              # a pole goes with the joint it belongs to
            if by:
                j = np.array(rig.data.bones[by]['made'], float).reshape(3, 3)
                step = carried(j[0], j[1]-j[0], made, moved, able)
                places[b.name] = (old[0]+step, old[1]+step, old)
            else:
                way = old[1]-old[0]
                places[b.name] = (old[0]+carried(old[0], way, made, moved, able), old[1]+carried(old[1], way, made, moved, able), old)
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


def main():
    from atelier import open_model, save_draft
    p = argparse.ArgumentParser(prog='rig.py')
    p.add_argument('file', type=Path)
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    open_model(args.file)
    done = fit_all()
    if not done:
        raise ValueError('No bones here remember their joints. Only bodies of this kit can be fitted.')
    save_draft(args.out, portable=True)
    print(f'Bones fitted. Longest way in mm: {done}')


if __name__ == '__main__':
    main()
