"""Set the fitted outfit beside a design sheet at the same direction and scale, part by part.

    compare.py wear.blend --plan sheet.json --visible-avatar --garment-group Outfit --out-dir NEW

sheet.json (paths are relative to it, boxes are pixels in the sheet, heights are world mm on the model):
    {"sheet": "sheet.png",
     "parts": [{"name": "Shoes", "views": [
        {"angle": 0,  "box": [370, 1720, 720, 1860], "top_mm": 60, "bottom_mm": -9, "center_mm": [0, -20]}]}]}
angle: 0 front, 90 the wearer's left, 180 back, 270 right. top_mm and bottom_mm are the heights on the model that match
the upper and lower edge of the box. center_mm is the model point (x, y) shown in the middle of the box, [0, 0] if omitted.
Each picture has the sheet on top, the model below it, and the sheet with the model's outline drawn over it."""
import argparse
import json
from pathlib import Path
import re
import sys
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from atelier import fresh, mm, open_model, record
from lookbook import prepare_scene

LIMIT = 24


def pixels(path):
    """RGBA rows from the top, 0–1, as stored in the file."""
    img = bpy.data.images.load(str(path), check_existing=False)
    try:
        img.colorspace_settings.name = 'Non-Color'
        w, h = img.size
        if not w or not h or w*h > 120_000_000:
            raise ValueError(f"Cannot read this picture: {path}")
        a = np.empty(w*h*img.channels, np.float32)
        img.pixels.foreach_get(a)
        a = a.reshape(h, w, img.channels)[::-1]
        if img.channels < 3:
            a = np.repeat(a[:, :, :1], 3, axis=2)
        if a.shape[2] == 3:
            a = np.dstack([a, np.ones((h, w), np.float32)])
        return a.copy()
    finally:
        bpy.data.images.remove(img)


def write(path, rgb):
    h, w = rgb.shape[:2]
    img = bpy.data.images.new(path.name, w, h, alpha=False)
    try:
        a = np.ones((h, w, 4), np.float32)
        a[:, :, :3] = np.clip(rgb[:, :, :3], 0, 1)
        img.colorspace_settings.name = 'Non-Color'
        img.pixels.foreach_set(a[::-1].ravel())
        img.file_format = 'PNG'
        img.save(filepath=str(fresh(path)))
    finally:
        bpy.data.images.remove(img)


def resize(a, w, h):
    """Bilinear, averaging first when the picture shrinks a lot."""
    k = max(1, min(a.shape[0]//h, a.shape[1]//w))
    if k > 1:
        a = a[:a.shape[0]//k*k, :a.shape[1]//k*k].reshape(a.shape[0]//k, k, a.shape[1]//k, k, -1).mean(axis=(1, 3))
    y = np.clip((np.arange(h)+.5)*a.shape[0]/h-.5, 0, a.shape[0]-1)
    x = np.clip((np.arange(w)+.5)*a.shape[1]/w-.5, 0, a.shape[1]-1)
    y0, x0 = y.astype(int), x.astype(int)
    y1, x1 = np.minimum(y0+1, a.shape[0]-1), np.minimum(x0+1, a.shape[1]-1)
    fy, fx = (y-y0)[:, None, None], (x-x0)[None, :, None]
    return ((a[y0][:, x0]*(1-fx)+a[y0][:, x1]*fx)*(1-fy)+(a[y1][:, x0]*(1-fx)+a[y1][:, x1]*fx)*fy).astype(np.float32)


def outline(alpha, width):
    """Pixels just outside and on the edge of the model."""
    solid = np.pad(alpha > .5, width)
    grown, shrunk = solid.copy(), solid.copy()
    for axis in (0, 1):
        for d in range(1, width+1):
            for s in (-d, d):
                grown |= np.roll(solid, s, axis)
                shrunk &= np.roll(solid, s, axis)
    return (grown & ~shrunk)[width:-width, width:-width]


def read_plan(path):
    path = Path(path).resolve(strict=True)
    plan = json.loads(path.read_text(encoding='utf-8-sig'))
    parts = plan.get('parts')
    if not isinstance(parts, list) or not parts:
        raise ValueError('List at least one part with its views in the plan.')
    sheet = pixels((path.parent/plan['sheet']).resolve(strict=True))
    total = 0
    for part in parts:
        if not str(part.get('name', '')).strip() or not part.get('views'):
            raise ValueError('Every part needs a name and at least one view.')
        for v in part['views']:
            total += 1
            x0, y0, x1, y1 = box = [int(round(float(n))) for n in v['box']]
            if not (0 <= x0 < x1 <= sheet.shape[1] and 0 <= y0 < y1 <= sheet.shape[0]) or min(x1-x0, y1-y0) < 16:
                raise ValueError(f"{part['name']}: box {box} is outside the {sheet.shape[1]} x {sheet.shape[0]} sheet or too small.")
            if not float(v['top_mm']) > float(v['bottom_mm']):
                raise ValueError(f"{part['name']}: top_mm must be above bottom_mm.")
            v['box'] = box
    if total > LIMIT:
        raise ValueError(f'Use at most {LIMIT} views in one plan.')
    return sheet, parts


def drawing_parts(path):
    """Use the studio's own view axes, centre and scale for a body request."""
    path = path.resolve(strict=True)
    drawings = json.loads(path.read_text(encoding='utf-8-sig'))
    if not isinstance(drawings, list) or not 1 <= len(drawings) <= 2:
        raise ValueError('Choose one front and/or side drawing.')
    for drawing in drawings:
        front = drawing['direction'] == 'front'
        sheet = pixels((path.parent/drawing['path']).resolve(strict=True))
        if drawing['pose']['flipped']:
            sheet = sheet[:, ::-1]
        height, width = sheet.shape[:2]
        x, y, z = drawing['centerMm']
        half = drawing['heightMm']/2
        if not np.isfinite([x, y, z, half]).all() or half <= 0:
            raise ValueError('Invalid drawing placement.')
        view = dict(angle=0 if front else 90, box=[0, 0, width, height],
                    center_mm=[x, y], top_mm=z+half, bottom_mm=z-half)
        yield sheet, dict(name='正面' if front else '側面', views=[view])


def main():
    p = argparse.ArgumentParser(prog='compare.py')
    p.add_argument('file', type=Path)
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--plan', type=Path)
    source.add_argument('--drawings', type=Path, help='Front/side placements from a studio body request')
    p.add_argument('--garment-group')
    p.add_argument('--body-group', action='append', default=[])
    p.add_argument('--visible-avatar', action='store_true')
    p.add_argument('--out-dir', type=Path, required=True)
    p.add_argument('--height', type=int, default=540, help='Pixel height of one row')
    p.add_argument('--samples', type=int, default=8)
    p.add_argument('--gpu', choices=['OPTIX', 'CUDA', 'HIP', 'METAL', 'ONEAPI'])
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if not 64 <= args.height <= 2048 or args.samples < 1:
        p.error('Choose a row height from 64 to 2048 and at least one sample.')
    if args.drawings:
        if not args.visible_avatar or args.garment_group:
            p.error('Use --visible-avatar alone with --drawings.')
        items = drawing_parts(args.drawings)
    else:
        if not args.garment_group:
            p.error('Specify --garment-group with --plan.')
        sheet, parts = read_plan(args.plan)
        items = ((sheet, part) for part in parts)
    out = fresh(args.out_dir)
    out.mkdir()
    raw = out/'renders'
    raw.mkdir()
    done = []
    for i, (sheet, part) in enumerate(items, 1):
        columns = []
        for j, v in enumerate(part['views'], 1):
            x0, y0, x1, y1 = v['box']
            h = args.height
            aspect = (x1-x0)/(y1-y0)
            if args.drawings:
                # Bound panoramic uploads without stretching the body horizontally.
                h = min(h, max(1, int(2048/aspect)))
                w = round(h*aspect)
                if not 4 <= w <= 2048 or h < 4:
                    raise ValueError('Drawing aspect ratio is outside the comparison range.')
            else:
                w = max(32, round(h*aspect))
            tall = float(v['top_mm'])-float(v['bottom_mm'])
            cx, cy = v.get('center_mm', (0, 0))
            options = argparse.Namespace(body=[], body_group=args.body_group, visible_avatar=args.visible_avatar,
                wardrobe=None, garment_group=args.garment_group, hide=[], size=(w, h), gpu=args.gpu, elevation=0.,
                target_mm=(cx, cy, (float(v['top_mm'])+float(v['bottom_mm']))/2), span_mm=tall*max(w, h)/h, samples=args.samples)
            scene = open_model(args.file)
            render = prepare_scene(scene, options)
            stem = f'{i:02d}-{j:02d}'
            render(float(v['angle']), raw/(stem+'.png'))
            # The same camera once more, for the silhouette only.
            scene.render.film_transparent = True
            scene.render.image_settings.color_mode = 'RGBA'
            scene.cycles.samples = 1
            scene.cycles.use_denoising = False
            render(float(v['angle']), raw/(stem+'-shape.png'))
            scaled = resize(sheet[y0:y1, x0:x1], w, h)
            drawn = scaled[:, :, :3]
            if args.drawings:
                drawn = drawn*scaled[:, :, 3:] + (1-scaled[:, :, 3:])
            model = pixels(raw/(stem+'.png'))[:, :, :3]
            edge = outline(pixels(raw/(stem+'-shape.png'))[:, :, 3], max(1, h//360))
            over = drawn*.55+.45
            over[edge] = (.0, .45, .85)
            gap = np.ones((6, w, 3), np.float32)
            columns.append(np.vstack([drawn, gap, model, gap, over]))
        gap = np.ones((columns[0].shape[0], 6, 3), np.float32)
        safe = re.sub(r'[^\w-]+', '-', part['name'].strip()).strip('-') or 'part'
        name = f'{i:02d}-{safe}.png'
        write(out/name, np.hstack([x for c in columns for x in (c, gap)][:-1]))
        done.append(dict(name=part['name'], picture=name, views=len(columns)))
    record(out/'compare.json', dict(parts=done, rows=['sheet', 'model', 'model outline on the sheet']))
    print(f"Compare {len(done)} parts by eye: {out}")


if __name__ == '__main__':
    main()
