"""Render orthographic fitting views of a fixed pose without saving the input file."""
import argparse
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path
sys.dont_write_bytecode = True
sys.path.insert(0,str(Path(__file__).resolve().parent))

import bpy
import numpy as np
from mathutils import Matrix, Vector
from atelier import SURFACES, append_group, awake, fresh, group, mm, open_model, select_parts, visible_avatar


def get_args():
    p = argparse.ArgumentParser(prog='lookbook.py')
    p.add_argument('file')
    p.add_argument('--garment-group')
    p.add_argument('--visible-avatar', action='store_true',
                   help='Show the visible wearer, optionally scoped by --body-group')
    p.add_argument('--wardrobe', type=Path, help='Append this wardrobe .blend for the render only')
    p.add_argument('--body', action='append', default=[])
    p.add_argument('--body-group', action='append', default=[])
    p.add_argument('--hide', action='append', default=[], help='Exclude this collection from renders')
    p.add_argument('--out-dir', type=Path, required=True)
    p.add_argument('--size', nargs=2, type=int, default=[1280,1280], metavar=('W','H'))
    p.add_argument('--samples', type=int, default=12)
    p.add_argument('--angles', nargs='+', type=float, default=[0.,90.,180.,270.])
    p.add_argument('--target-mm', nargs=3, type=float)
    p.add_argument('--span-mm', type=float, help='Length of the longer frame edge in world mm')
    p.add_argument('--elevation', type=float, default=0.)
    p.add_argument('--frame', type=int)
    p.add_argument('--gpu', choices=['OPTIX','CUDA','HIP','METAL','ONEAPI'])
    p.add_argument('--frames', type=int, default=0, help='Optional number of turntable frames')
    p.add_argument('--fps', type=int, default=30)
    args = p.parse_args(sys.argv[sys.argv.index('--')+1:])
    if args.visible_avatar and args.body:
        p.error('Scope --visible-avatar with --body-group or use explicit --body selections.')
    if not args.garment_group and (args.wardrobe or args.hide or not args.visible_avatar):
        p.error('Specify --garment-group, or use --visible-avatar alone for a pre-fitting view.')
    if min(*args.size, args.fps, args.samples)<=0 or args.frames<0:
        p.error('Size, FPS and samples must be positive. Frame count cannot be negative.')
    if args.frames and (min(args.size)<4 or any(x%2 for x in args.size)):
        p.error('Use even dimensions for H.264.')
    if args.frames and not shutil.which('ffmpeg'):
        p.error('Install or locate FFmpeg for a video, or omit --frames for stills.')
    return args


def prepare_scene(sc,args):
    ward = group(args.garment_group) if args.garment_group and not args.wardrobe else None
    if args.visible_avatar:
        body = visible_avatar(args.body_group, ward.all_objects if ward else ())
    else:
        body = select_parts(args.body,args.body_group) if (args.body or args.body_group) else []
    if args.wardrobe:
        ward = append_group(args.wardrobe, args.garment_group)
    chosen = set(ward.all_objects) if ward else set()
    chosen.update(body)
    children = list(ward.children_recursive) if ward else []
    for n in args.hide:
        # After appending to a dressed character, Blender renames duplicate subcollections.
        exact = [c for c in children if c.name==n]
        matching = exact or [c for c in children if re.fullmatch(re.escape(n)+r'\.\d{3,}',c.name)]
        if len(matching) != 1:
            raise ValueError(f"Choose one child collection under {ward.name}: {n!r}; "
                             f"available: {[c.name for c in children]}")
        print('Hiding garment group',matching[0].name,flush=True)
        chosen.difference_update(matching[0].all_objects)
    bbox, drawn = [], []
    for o in list(sc.objects):
        if o not in chosen or o.type in {'LIGHT','CAMERA'}:
            o.hide_render = True
        elif not o.hide_render and (o.type in SURFACES or o.type == 'CURVES'):
            drawn.append(o)
    with awake(drawn):       # a piece can be off in the viewport and still be rendered
        dg = bpy.context.evaluated_depsgraph_get()
        for o in drawn:
            ev = o.evaluated_get(dg)
            if any(tuple(v) != (-1., -1., -1.) for v in ev.bound_box):
                bbox.extend(ev.matrix_world @ Vector(v) for v in ev.bound_box)
    if not bbox:
        raise ValueError("No renderable surface in the chosen view.")
    pts = np.asarray(bbox)
    center = (pts.min(0)+pts.max(0))/2
    if args.target_mm:
        center = np.array(args.target_mm)/mm()
    delta = pts-center
    radius = np.linalg.norm(delta,axis=1).max()
    if not radius>0:
        raise ValueError('Empty model bounds.')
    w,h = args.size
    # Keep one magnification throughout the orbit. In a T pose a bounding sphere wastes
    # large margins at the wrists and feet, so use horizontal and vertical support instead.
    elevation = math.radians(args.elevation)
    radial = np.linalg.norm(delta[:,:2],axis=1)
    vertical = abs(delta[:,2]*math.cos(elevation)) + radial*abs(math.sin(elevation))
    auto_span = 2.15 * max(w,h) * max(radial.max()/w, vertical.max()/h)
    span = args.span_mm/mm() if args.span_mm is not None else auto_span
    if span<=0:
        raise ValueError("Choose a positive scene span.")
    sc.render.engine = 'CYCLES'
    sc.cycles.device = 'CPU'
    if args.gpu:
        pref = bpy.context.preferences.addons['cycles'].preferences
        pref.compute_device_type = args.gpu
        pref.get_devices_for_type(args.gpu)
        for d in pref.devices:
            d.use = d.type == args.gpu
        if not any(d.use for d in pref.devices):
            raise ValueError('No matching GPU. Omit --gpu for CPU rendering.')
        sc.cycles.device = 'GPU'
    sc.cycles.samples = args.samples
    sc.cycles.max_bounces = 4
    sc.cycles.use_denoising = True
    sc.cycles.use_animated_seed = False
    sc.render.use_persistent_data = True
    sc.render.resolution_percentage = 100
    sc.render.resolution_x,sc.render.resolution_y = w,h
    sc.render.pixel_aspect_x = sc.render.pixel_aspect_y = 1
    sc.render.use_border = False
    sc.render.use_file_extension = True
    sc.render.use_multiview = False
    sc.render.use_compositing = False
    sc.render.use_sequencer = False
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = 'PNG'
    sc.render.image_settings.color_mode = 'RGB'
    sc.render.image_settings.color_depth = '8'
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.look = 'AgX - Medium High Contrast'
    sc.view_settings.exposure = 0.
    sc.view_settings.gamma = 1.
    world = bpy.data.worlds.new('Fitting studio')
    sc.world = world
    if world.node_tree is None:
        world.use_nodes = True
    tree = world.node_tree
    bg = next(n for n in tree.nodes if n.type=='BACKGROUND')
    bg.inputs[0].default_value = (.78,.78,.91,1.)
    bg.inputs[1].default_value = .48
    back = tree.nodes.new('ShaderNodeBackground')
    back.inputs[0].default_value = (.85,.82,.97,1.)
    back.inputs[1].default_value = 2.10
    mix = tree.nodes.new('ShaderNodeMixShader')
    tree.links.new(tree.nodes.new('ShaderNodeLightPath').outputs['Is Camera Ray'],mix.inputs[0])
    tree.links.new(bg.outputs[0],mix.inputs[1])
    tree.links.new(back.outputs[0],mix.inputs[2])
    tree.links.new(mix.outputs[0],next(n for n in tree.nodes if n.type=='OUTPUT_WORLD').inputs[0])
    data = bpy.data.cameras.new('Fit')
    data.type = 'ORTHO'
    data.ortho_scale = span
    data.clip_start = max(radius*.001, 1e-5)
    data.clip_end = max(radius*20., 10.)
    cam = bpy.data.objects.new('Fit',data)
    sc.collection.objects.link(cam)
    sc.camera = cam
    target = Vector(center)
    h = math.radians(args.elevation)
    rig = [(cam, Vector((0,-5.*math.cos(h),5.*math.sin(h)))*radius)]
    for pos,power,size,c in [((-1.5,-2.3,1.75),29,2.05,(1.,.84,.78)),
                            ((1.6,-1.8,.50),15,1.95,(.84,.89,1.)),
                            ((1.55,.93,1.70),26,1.75,(1.,.73,.85)),
                            ((-1.6,.38,.25),12,1.40,(.83,.86,1.))]:
        light = bpy.data.lights.new('Softbox','AREA')
        light.energy = power * (2.*radius)**2
        light.shape = 'DISK'
        light.size = size*radius
        light.color = c
        ob = bpy.data.objects.new(light.name,light)
        sc.collection.objects.link(ob)
        rig.append((ob,Vector(pos)*radius))
    def render(degrees,path):
        rotation = Matrix.Rotation(math.radians(degrees),3,'Z')
        for obj,rel in rig:
            obj.location = target + rotation @ rel
            obj.rotation_euler = (target-obj.location).to_track_quat('-Z','Y').to_euler()
        sc.render.filepath = str(fresh(path))
        result = bpy.ops.render.render(write_still=True)
        if 'FINISHED' not in result or not path.is_file():
            raise RuntimeError(f"Render failed: {path}")
    return render


def main():
    args = get_args()
    out = fresh(args.out_dir)
    sc = open_model(args.file)
    if args.frame is not None:
        sc.frame_set(args.frame)
    render = prepare_scene(sc,args)
    out.mkdir()
    names = {0:'front',90:'left',180:'back',270:'right'}
    for i,angle in enumerate(args.angles):
        name = names.get(angle%360, f'angle-{angle:g}')
        render(angle, out/f'{i+1:02d}-{name}.png')
    if args.frames:
        frames = out/'frames'
        frames.mkdir()
        for i in range(args.frames):
            render(360.*i/args.frames,frames/f'{i:05d}.png')
        subprocess.run([shutil.which('ffmpeg'),'-v','error','-nostdin','-n','-xerror',
                        '-framerate',str(args.fps),'-start_number','0','-i',str(frames/'%05d.png'),
                        '-frames:v',str(args.frames),'-c:v','libx264','-crf','16',
                        '-pix_fmt','yuv420p','-movflags','+faststart','-an',
                        str(out/'turntable.mp4')], check=True)


if __name__=='__main__':
    main()
