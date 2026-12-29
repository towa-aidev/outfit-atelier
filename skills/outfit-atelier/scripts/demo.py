"""Create a small dress form and a fitted outfit from geometry alone.

Run in a factory-startup Blender background process. See references/run.md.
The dimensions below belong only to this generated example.
"""
import argparse
from pathlib import Path
import sys

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np

from atelier import add_group, fresh, fit_report, record, save_draft, signature
from pattern import Sections, fabric, panel


def lathe(parent, name, profile, mat, *, steps=96, center=(0, 0), transform=None):
    """Sweep elliptical rows, specified as height, X and Y radii in mm."""
    z, x, y = np.array(profile, dtype=float).T[:, :, None]
    angle = np.linspace(-np.pi, np.pi, steps, endpoint=False)
    rows = np.stack((center[0] + x*np.sin(angle), center[1] - y*np.cos(angle),
                     np.broadcast_to(z, (len(z), steps))), axis=-1)
    if transform:
        rows = transform(rows)
    return panel(parent, name, rows, mat)


def dummy():
    base = add_group('Mannequin')
    canvas = fabric('Oatmeal', 'EBDECA', .77)
    brass = fabric('Antique gold', 'D9A861', .30, .72)
    wood = fabric('Walnut', '533736', .44)
    form = lathe(base, 'Form', [
        (328, .1, .1), (328, 130, 88), (331, 141, 96), (346, 148, 103),
        (400, 157, 113), (458, 158, 117), (505, 147, 109),
        (562, 124, 95), (610, 110, 83), (641, 109, 82),
        (680, 117, 88), (739, 138, 101), (780, 147, 112),
        (812, 149, 113), (847, 150, 103), (875, 160, 87),
        (893, 163, 77), (903, 157, 73), (916, 118, 66),
        (932, 67, 57), (944, 55, 48), (969, 52, 46), (993, 53, 46),
        (995, .1, .1)
    ], canvas)
    stand = lathe(base, 'Stand', [
        (0, .2, .2), (0, 130, 130), (7, 132, 132), (14, 128, 128),
        (22, 110, 110), (25, 85, 85), (38, 60, 60), (44, 47, 47),
        (46, 32, 32), (71, 17, 17), (339, 15, 15)
    ], wood)
    neck = lathe(base, 'Post', [
        (988, 52, 46), (991, 56, 49), (998, 56, 49), (1001, 54, 47),
        (1004, 20, 20), (1008, 15, 15), (1016, 14, 14), (1021, 19, 19),
        (1027, 22, 22), (1034, 22, 22), (1041, 17, 17), (1047, 10, 10),
        (1049, .2, .2)
    ], brass)
    foot = lathe(base, 'Ferrule', [
        (12, 131, 131), (15, 130, 130), (17, 126, 126)
    ], brass)
    bpy.context.view_layer.update()
    return [form, stand, neck, foot]


def edged(parent, name, rows, base, accents):
    """Assign materials by rows without extra overlapping fabric."""
    part = panel(parent, name, rows, base)
    for mat, indices in accents:
        part.data.materials.append(mat)
        for face in part.data.polygons:
            if face.index // rows.shape[1] in indices:
                face.material_index = len(part.data.materials)-1
    return part


def sew(form):
    outfit = add_group('Outfit')
    top, skirt, belt = [add_group(n, outfit) for n in ('Top', 'Skirt', 'Belt')]
    satin, metal = 'plain satin', 'metal, no engraving'
    cloth = fabric('Petrol satin', '14545B', .49, smooth=satin)
    pleat = fabric('Deep teal', '113944', .54, smooth=satin)
    navy = fabric('Midnight binding', '102A35', .43, smooth=satin)
    ivory = fabric('Silk thread', 'F7E5BA', .53, smooth='thin thread')
    gold = fabric('Brushed brass', 'F4BF68', .25, .72, smooth=metal)
    cut = Sections.from_objects([form])

    heights = np.array([628, 641, 660, 680, 710, 739, 760, 780, 795, 812,
                        829, 847, 861, 867, 870, 873, 875, 883, 886])
    top_rows = cut.rings(heights, 6, steps=144)
    edged(top, 'Bodice', top_rows, cloth, [(navy, {13, 14, 15, 16}), (gold, {14, 17})])
    collar = cut.rings([945, 947, 951, 963, 965, 968], 4, steps=96)
    edged(top, 'Choker', collar, navy, [(gold, {0, 4})])

    # A longer bell-shaped envelope below the waist. The pleats soften at the belt.
    h = np.unique(np.r_[np.arange(323., 612., 6.), 281, 285, 291, 297, 306, 310,
                        313, 316, 318, 328, 346, 400, 458, 505, 562, 610, 620, 630])
    depth = (630-h)/349
    # Below the hips extend a free hem instead of tracing the bottom of the dummy.
    hips = 458
    samples = cut.rings(h[h >= hips], 7, steps=288)
    rows = np.concatenate((np.repeat(samples[:1], (h < hips).sum(), axis=0), samples))
    a = np.linspace(-np.pi, np.pi, rows.shape[1], endpoint=False)
    folds = 111*depth[:, None]**1.7 + (np.cos(18*a) - .19*np.cos(36*a)) * (15*depth[:, None]**1.17)
    rows[:, :, 0] += folds*np.sin(a)
    rows[:, :, 1] -= folds*np.cos(a)
    rows[:, :, 2] = h[:, None] + 2.8*depth[:, None]**3*np.cos(18*a)
    pick = lambda lo, hi: set(np.flatnonzero((h[:-1] >= lo) & (h[:-1] < hi)))
    bottom = edged(skirt, 'Flared skirt', rows, cloth, [
        (navy, pick(281, 310)), (ivory, pick(291, 297)),
        (gold, pick(281, 285) | pick(306, 310) | pick(316, 318))])
    bottom.data.materials.append(pleat)
    for face in bottom.data.polygons:
        if face.material_index == 0 and (face.index % 16) in (6, 7, 8, 9):
            face.material_index = len(bottom.data.materials)-1

    waist = cut.rings([609, 612, 615, 625, 641, 648, 651, 654], 13, steps=120)
    edged(belt, 'Waist ribbon', waist, navy, [(gold, {0, 6})])
    # Buttons are separate, editable gold meshes. Keep their UV seams at the back.
    for i, z in enumerate([684, 720, 756, 792, 828, 857]):
        y = np.interp(z, heights, top_rows[:, 72, 1])
        lathe(top, f'Button {i+1:02d}',
              [(z+5*np.sin(t), 5*np.cos(t), 3.5*np.cos(t)) for t in np.linspace(-1.55, 1.55, 12)],
              gold, center=(0, y-2), steps=28)
    for name, radius, y, mat in [('Medallion', 17, -98, gold), ('Inlay', 12, -101, cloth)]:
        lathe(belt, name, [(631+radius*np.sin(t), radius*np.cos(t), 4*np.cos(t))
                           for t in np.linspace(-1.56, 1.56, 20)], mat, center=(0, y), steps=48)
    return outfit


def main():
    if not bpy.app.background or bpy.data.filepath:
        raise RuntimeError('Use a fresh Blender background process with --factory-startup.')
    parser = argparse.ArgumentParser(prog='demo.py')
    parser.add_argument('--out-dir', type=Path, required=True)
    parser.add_argument('--render', action='store_true', help='Add an orthographic preview.')
    args = parser.parse_args(sys.argv[sys.argv.index('--')+1:])
    out = fresh(args.out_dir)
    out.mkdir()
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    body = dummy()
    original = signature(body[0])
    group = sew(body[0])
    report = fit_report(body, list(group.all_objects))
    record(out/'fit.json', report)
    if report['triangle_pairs'] or signature(body[0]) != original:
        raise RuntimeError('Check the fit report before using this sample.')
    save_draft(out/'demo.blend', portable=True)
    if args.render:
        from lookbook import prepare_scene
        options = argparse.Namespace(body=[], body_group=['Mannequin'], visible_avatar=False, wardrobe=None,
                                     garment_group='Outfit', hide=[], size=(720, 920), gpu=None,
                                     elevation=6, target_mm=None, span_mm=1160, samples=12)
        prepare_scene(scene, options)(18, out/'preview.png')
    print(f"Demo created at {out}. Intersecting triangle pairs: {report['triangle_pairs']}")


if __name__ == '__main__':
    main()
