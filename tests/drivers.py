"""Build a small synthetic mesh and use Blender to evaluate the slider combinations."""
import json
from pathlib import Path
import sys

import bpy

if not bpy.app.background:
    raise RuntimeError("Use a fresh background Blender.")
sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "studio"))
from body import controls, evaluated, preview

bpy.ops.wm.read_factory_settings(use_empty=True)
directory = Path(sys.argv[sys.argv.index("--") + 1])
scene = bpy.context.scene
scene.unit_settings.system = 'METRIC'
mesh = bpy.data.meshes.new('Sample')
mesh.from_pydata([(-.1, 0., 0.), (.1, 0., 0.), (.1, 0., .4), (-.1, 0., .4)], [], [(0, 1, 2, 3)])
ob = bpy.data.objects.new('Form', mesh)
scene.collection.objects.link(ob)
ob.location = (.05, -.02, .1)
ob.rotation_euler.z = .3
ob.scale = (1.4, .8, 1.2)
mask = ob.vertex_groups.new(name='Weights')
mask.add([2], .4, 'REPLACE')
mask.add([3], .8, 'REPLACE')


def make(label, z=0):
    result = ob.shape_key_add(name=label, from_mix=False)
    result.slider_min = -1.0
    for idx in (2, 3):
        result.data[idx].co.z += z
    return result


def drive(out, kind, sources, expression=None):
    curve = out.driver_add('value')
    driver = curve.driver
    driver.type = kind
    for name, key in sources.items():
        var = driver.variables.new()
        var.name = name
        var.type = 'SINGLE_PROP'
        target = var.targets[0]
        target.id_type = 'KEY'
        target.id = key.id_data
        target.data_path = key.path_from_id('value')
    if expression is not None:
        driver.expression = expression
    return curve


make('Basis')
width = make('01 Width')
tilt = make('02 Tilt', .024)
height = make('03 Height', .046)
unsupported = make('04 Unsupported', .035)
width.value = .135
tilt.value = -.4
height.value = .33
widen = make('Widen')
widen.data[2].co.x += .08
widen.data[3].co.x -= .08
widen.vertex_group = mask.name
path = drive(widen, 'AVERAGE', {'w': width})
for modifier in list(path.modifiers):
    path.modifiers.remove(modifier)
for x, y in [(-1, -.91), (-.35, -.43), (.1, .16), (.7, .55), (1, .93)]:
    knot = path.keyframe_points.insert(x, y)
    knot.interpolation = 'BEZIER'
    knot.handle_left_type = knot.handle_right_type = 'AUTO_CLAMPED'
path.update()
correct = make('Correction', .023)
correct.relative_key = tilt
correct.data[2].co.y += .019
drive(correct, 'SCRIPTED', {'a': widen, 'b': tilt}, 'max(-0.8, min(0.7, a * 0.85 + abs(b)))')
drive(make('Mean', .045), 'AVERAGE', {'a': correct, 'b': width})
# The whole unsupported branch should stay in Blender, even its direct displacement.
drive(make('Untranslated', -.027), 'SCRIPTED', {'w': unsupported}, 'w if w > 0 else 0.0')
bpy.context.view_layer.update()
objects = [ob]
info, live = controls(objects)
scan = preview(objects, directory, info, live)
scan['keys'] = info
cases = []
defaults = {k: key.value for k, key in live.items()}
settings = [{}] + [{'0': x, '1': y, '2': .45 * (x-y)} for x in (-1, -.61, -.35, -.03, .1, .5, .7, .93, 1)
                   for y in (-1, -.5, .23, 0, 1)] + [{'0': .4}, {'1': .63}, {'2': -.9}, {}]
for values in settings:
    for i, key in live.items():
        key.value = values.get(i, defaults[i])
    bpy.context.view_layer.update()
    pts = evaluated(ob, bpy.context.evaluated_depsgraph_get())[0]
    cases.append([values, pts.reshape(-1).tolist()])
with (directory / 'expected.json').open('x', encoding='utf-8') as out:
    json.dump({'scan': scan, 'cases': cases}, out, allow_nan=False)
