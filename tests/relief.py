"""Run in a factory-startup Blender background process, from an empty output directory.

Every way a normal map can be missing or wrong, on small generated swatches."""
from pathlib import Path
import sys

sys.dont_write_bytecode = True
SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "outfit-atelier" / "scripts"
sys.path.insert(0, str(SCRIPTS))

import bpy
import numpy as np

from atelier import add_group, picture_stem, record, relief_report, save_draft, slope_audit
from pattern import cloth_pictures, fabric, no_relief, panel, relief_picture


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def refused(call, word):
    try:
        call()
    except (ValueError, FileExistsError) as error:
        require(word in str(error), f"Unexpected reason: {error}")
    else:
        raise RuntimeError(f"Accepted a wrong input: {word}")


here = Path.cwd() / "relief fixtures"
if '--beside' in sys.argv:
    # A second, separate run: put the right swatches next to the example's mannequin and drop its dress.
    from atelier import append_group, group, open_model
    open_model(sys.argv[-1])
    for o in list(group("Outfit").all_objects):
        bpy.data.objects.remove(o)
    dress = group("Outfit")
    for child in list(dress.children_recursive):
        bpy.data.collections.remove(child)
    bpy.data.collections.remove(dress)
    append_group(here/"right.blend", "Outfit").name = "Swatches"
    for o in group("Swatches").all_objects:
        o.location.x += .6
        o.data = o.data.copy()
        o.data.transform(o.matrix_basis)
        o.matrix_basis.identity()
    save_draft(Path.cwd()/"knit.blend", portable=True)
    sys.exit(0)
here.mkdir()
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.scene.unit_settings.system = 'METRIC'
for name, expected in {"Knit.png": ("knit", False), "Knit-Color.png": ("knit", False), "Knit-Normal.png": ("knit", True),
                       "Knit-Normal": ("knit", True), "Knit-normal.png.001": ("knit", True), "Knit_BaseColor.jpg": ("knit", False),
                       "Abnormal.png": ("abnormal", False)}.items():
    require(picture_stem(name) == expected, f"Name pairing: {name}")

# A round boss on a 64 mm square: its upper side must be greener, its right side redder.
y, x = np.mgrid[0:64, 0:64] - 31.5
relief_picture(here/"Boss-Normal.png", 3*np.exp(-(x*x+y*y)/200), (64, 64))
boss = bpy.data.images.load(str(here/"Boss-Normal.png"))
boss.colorspace_settings.name = 'Non-Color'
a = np.empty(64*64*4, np.float32)
boss.pixels.foreach_get(a)
a = a.reshape(64, 64, 4)[::-1]          # first row is now the top
require(a[20, 32, 1] > .53 > .47 > a[43, 32, 1], "Green must point up")
require(a[32, 43, 0] > .53 > .47 > a[32, 20, 0], "Red must point right")
require(abs(a[0, 0, 0]-.5) < .01 and a[0, 0, 2] > .99, "Flat cloth must stay flat")
require(slope_audit(boss)[2] is None, "Too gentle to tell the direction")

u, v = np.meshgrid(np.arange(128)*2*np.pi/128, np.arange(128)*2*np.pi/128)
stitches = .35*np.cos(4*u+1.2*np.sin(4*v))*(1+.4*np.sin(4*v))


def color(name, value=(.6, .3, .3, 1)):
    img = bpy.data.images.new(name, 32, 32)
    img.pixels.foreach_set(np.tile(np.float32(value), 32*32))
    img.file_format = 'PNG'
    img.save(filepath=str(here/name))
    bpy.data.images.remove(img)
    return here/name


color("Blank.png")
for stem in ("Knit", "Denim", "Tweed", "Twill", "Rib", "Lace"):
    color(stem+".png")
    relief_picture(here/(stem+"-Normal.png"), stitches, (40, 40))
knit = bpy.data.images.load(str(here/"Knit-Normal.png"))
knit.colorspace_settings.name = 'Non-Color'
require(slope_audit(knit)[2] > .9, "Heights were not recognised")
# Threads three pixels wide vanish when the picture is shrunk. One embroidered corner is not a flat picture either.
fine = np.tile(.02*np.cos(np.arange(2049)*2*np.pi/3), (64, 1))
corner = np.zeros((512, 512))
corner[:64, :64] = stitches[:64, :64]
for name, heights, share, flat in [("Fine", fine, .6, False), ("Corner", corner, .01, False), ("Blank", np.zeros((64, 64)), 0, True)]:
    relief_picture(here/(name+"-Normal.png"), heights, (40, 40*heights.shape[0]/heights.shape[1]))
    img = bpy.data.images.load(str(here/(name+"-Normal.png")))
    img.colorspace_settings.name = 'Non-Color'
    seen = slope_audit(img)
    require(seen[1] >= share and (seen[1] < .005) == flat, f"{name}: {seen}")
refused(lambda: relief_picture(here/"Knit-Normal.png", stitches, (40, 40)), "new output path")
refused(lambda: relief_picture(here/"Bumps.png", stitches, (40, 40)), "Name it after")
refused(lambda: cloth_pictures(fabric("Mixed", "884444"), here/"Knit.png", here/"Rib-Normal.png"), "Name it after")
refused(lambda: no_relief(fabric("Blank", "884444"), " "), "Write the reason")

outfit = add_group("Outfit")
place = 0


def swatch(mat):
    global place
    place += 1
    z, w = np.mgrid[0:3, 0:4]*20.
    panel(outfit, "Swatch "+mat.name, np.stack([w+place*80, np.zeros_like(w), z], -1), mat, closed=False)
    return mat


def dressed(name, stem, **options):
    return swatch(cloth_pictures(fabric(name, "884444"), here/(stem+".png"), here/(stem+"-Normal.png"), **options))


def node(mat, kind, which=0):
    return [n for n in mat.node_tree.nodes if n.type == kind][which]


def shot(mat, normal):
    return next(n for n in mat.node_tree.nodes if n.type == 'TEX_IMAGE' and picture_stem(n.image.name)[1] is normal)


def private(mat, name):
    """Give the normal map its own image, so one wrong swatch does not affect the others."""
    n = shot(mat, True)
    n.image = n.image.copy()
    n.image.name = name
    return n


dressed("Good knit", "Knit", repeat=(6, 6))
swatch(fabric("Satin", "223355", smooth="plain satin"))
save_draft(here/"right.blend")
right = relief_report(list(outfit.all_objects))
require((right['materials'], right['pictures'], right['smooth'], right['to_fix'], right['to_look']) == (2, 1, 1, 0, 0), str(right))

swatch(fabric("Forgotten", "445566"))
only = swatch(fabric("Blender only", "445566"))
bump, noise = (only.node_tree.nodes.new(k) for k in ('ShaderNodeBump', 'ShaderNodeTexNoise'))
only.node_tree.links.new(noise.outputs[0], bump.inputs['Height'])
only.node_tree.links.new(bump.outputs['Normal'], node(only, 'BSDF_PRINCIPLED').inputs['Normal'])
private(dressed("Coloured normal", "Denim"), "Denim-Normal.png").image.colorspace_settings.name = 'sRGB'
private(dressed("Odd name", "Tweed"), "bumps_final.png")
twill = dressed("Other repeat", "Twill")
alone = twill.node_tree.nodes.new('ShaderNodeMapping')
alone.inputs['Scale'].default_value = (9, 9, 1)
twill.node_tree.links.new(alone.outputs['Vector'], shot(twill, True).inputs['Vector'])
bare = dressed("No colour", "Rib")
bare.node_tree.nodes.remove(shot(bare, False))
lost = private(dressed("Lost file", "Rib"), "Rib-Normal.png")
lost.image.filepath = "//not here/Rib-Normal.png"
upside = private(dressed("Upside down", "Lace"), "Lace-Normal.png")
flipped = np.empty(128*128*4, np.float32)
upside.image.pixels.foreach_get(flipped)
flipped[1::4] = 1-flipped[1::4]
upside.image.pixels.foreach_set(flipped)
upside.image.pack()
dressed("Nothing on it", "Blank")
no_relief(swatch(fabric("Raw denim", "334466")), "cannot be seen")
kept = dressed("Kept as it was", "Twill", repeat=(3, 3))
kept.node_tree.links.remove(shot(kept, True).inputs['Vector'].links[0])
no_relief(kept, "unchanged part of an earlier outfit")
group_only = swatch(fabric("Toon group", "884444"))
tree = bpy.data.node_groups.new("Toon", 'ShaderNodeTree')
for socket in ("Color", "NormalmapTexture"):
    tree.interface.new_socket(socket, in_out='INPUT', socket_type='NodeSocketColor')
tree.interface.new_socket("Surface", in_out='OUTPUT', socket_type='NodeSocketShader')
nodes = group_only.node_tree.nodes
nodes.remove(node(group_only, 'BSDF_PRINCIPLED'))
toon = nodes.new('ShaderNodeGroup')
toon.node_tree = tree
for stem, socket, space in [("Knit.png", "Color", 'sRGB'), ("Knit-Normal.png", "NormalmapTexture", 'Non-Color')]:
    n = nodes.new('ShaderNodeTexImage')
    n.image = bpy.data.images.load(str(here/stem), check_existing=True)
    n.image.colorspace_settings.name = space
    group_only.node_tree.links.new(n.outputs['Color'], toon.inputs[socket])
group_only.node_tree.links.new(toon.outputs[0], node(group_only, 'OUTPUT_MATERIAL').inputs['Surface'])
# An unused slot and an unconnected picture are not part of what is seen.
first = next(iter(outfit.objects))
first.data.materials.append(fabric("Unused slot", "ffffff"))

bpy.context.view_layer.update()
report = relief_report(list(outfit.all_objects))
found = {k: (p['status'], p['fix'], p['look']) for k, p in report['parts'].items()}
expected = {
    "Good knit": ('picture', [], []), "Satin": ('smooth', [], []), "Toon group": ('picture', [], []),
    "Forgotten": ('undecided', ['undecided'], []), "Blender only": ('undecided', ['bump_only'], []),
    "Coloured normal": ('picture', ['color_space'], []), "Odd name": ('picture', ['name'], []),
    "Other repeat": ('picture', ['layout'], []), "No colour": ('picture', ['no_color_picture'], []),
    "Lost file": ('picture', ['missing'], []), "Nothing on it": ('picture', ['flat'], []), "Upside down": ('picture', [], ['green_down']),
    "Raw denim": ('smooth', [], ['sounds_textured']), "Kept as it was": ('picture', [], ['layout']),
}
for name in sorted(set(found) | set(expected)):
    require(found.get(name) == expected.get(name), f"{name}: {found.get(name)} instead of {expected.get(name)}")
require(report['to_fix'] == 8 and list(report['parts'])[0] in expected and list(report['parts'].values())[0]['fix'], "Order")
record(here/"wrong.json", report)
print("OK: relief pictures, names, repeats, colour space, direction and recorded reasons")
