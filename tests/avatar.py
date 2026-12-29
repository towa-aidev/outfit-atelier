"""Blender regression fixtures for a single supplied avatar. Run via tests/smoke.py."""
import json
import sys
from pathlib import Path

import bpy
import numpy as np

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'skills' / 'outfit-atelier' / 'scripts'))
import atelier
import lookbook
import outfit


def part(name, collection, sections, dx=0):
    points = [(dx+x*w, y*w, z) for z, w in sections
              for x, y in ((-1,-1), (1,-1), (1,1), (-1,1))]
    faces = [(3,2,1,0), tuple(range(len(points)-4, len(points)))]
    for j in range(len(sections)-1):
        for i in range(4):
            u, v = 4*j+i, 4*j+(i+1)%4
            faces.append((u, v, v+4, u+4))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj


def invoke(fn, *args):
    old = sys.argv
    try:
        sys.argv = ['test', '--', *map(str, args)]
        return fn()
    finally:
        sys.argv = old


def check():
    root = Path.cwd() / 'avatar fixtures'
    root.mkdir()
    torso = [(0,.18), (1.25,.16), (1.34,.046), (1.42,.046)]
    head = [(1.47,.10), (1.64,.10)]
    lock = [(1.29,.008), (1.57,.008)]
    for mode in ('body', 'unified', 'parts', 'variants'):
        bpy.ops.wm.read_factory_settings(use_empty=True)
        avatar = atelier.add_group('A')
        part('p0', avatar, torso + head if mode == 'unified' else torso)
        part('trim', atelier.add_group('Coat'), [(1.35,.028),(1.395,.028)], .115)
        expected, touching, manual = {'p0'}, set(), {}
        scope = ['--visible-avatar']
        if mode in ('parts', 'variants'):
            child = atelier.add_group('B', avatar)
            part('p1', child, head)
            part('p2', child, lock, .11)
            part('p3', child, [(1.38,.006),(1.49,.006)], .125)
            expected.update(('p1','p2','p3'))
            touching = {'p2','p3'}
        if mode == 'variants':
            scope += ['--body-group', 'A']
            part('hidden', child, lock, .12).hide_viewport = True
            part('off', child, lock, .12).hide_render = True
            alt = atelier.add_group('C', child)
            alt.hide_render = True
            part('inactive', alt, lock, .12)
            part('unrelated', atelier.add_group('D'), lock, .12)
            for name, depth in [('guide', 0.), ('braid', .003)]:
                curve = bpy.data.curves.new(name, 'CURVE')
                curve.dimensions = '3D'
                curve.bevel_depth = depth
                line = curve.splines.new('POLY')
                line.points.add(1)
                for point, (z, _) in zip(line.points, lock):
                    point.co = (.10, .01, z, 1.)
                child.objects.link(bpy.data.objects.new(name, curve))
            expected.add('braid')
            touching.add('braid')
            manual['guide'] = 'NO_TRIANGLES'
            strands = bpy.data.hair_curves.new('strands')
            strands.add_curves([2])
            for point, (z, _) in zip(strands.points, lock):
                point.position = (.115, -.021, z)
                point.radius = .002
            child.objects.link(bpy.data.objects.new('strands', strands))
            manual['strands'] = 'CURVES'
        bpy.context.view_layer.update()
        src = atelier.save_draft(root / (mode + '.blend'))
        snapshot = src.read_bytes()
        measure = root / (mode + '.npz')
        invoke(outfit.main, 'measure', src, '--body', 'p0', '--out', measure)
        with np.load(measure) as data:
            assert data['objects'].tolist() == ['p0']
            if mode != 'unified':
                assert np.isclose(data['p'][:,2].max(), 1420)
        report = root / (mode + '.json')
        clothing = ['--garment-group', 'Coat']
        invoke(outfit.main, 'fit', src, *scope, *clothing, '--report', report)
        audit = json.loads(report.read_text(encoding='utf-8'))
        assert set(audit['body']) == expected, audit['body'].keys()
        assert {x['body'] for x in audit['contacts']} == touching, audit['contacts']
        assert audit['visual_only'] == manual, audit['visual_only']
        wearer = expected | set(manual)
        before = ['--visible-avatar', '--body-group', 'A']
        for options, shown in [(scope + clothing, wearer | {'trim'}),
                               (clothing, {'trim'}), (before, wearer)]:
            scene = atelier.open_model(src)
            args = invoke(lookbook.get_args, src, *options, '--out-dir', root/'views')
            lookbook.prepare_scene(scene, args)
            actual = {o.name for o in scene.objects
                      if o.type in atelier.SURFACES | {'CURVES'} and not o.hide_render}
            assert actual == shown, (mode, actual, shown)
        if mode == 'parts':
            invoke(outfit.main, 'export', src, '--body-group', 'A', *clothing,
                   '--out-dir', root/'copies', '--stem', 'Fitted')
            for file, names in [('Fitted', expected | {'trim'}), ('Fitted-Outfit', {'trim'})]:
                scene = atelier.open_model(root/'copies'/(file+'.blend'))
                assert set(scene.objects.keys()) == names, scene.objects.keys()
        assert src.read_bytes() == snapshot


if __name__ == '__main__':
    check()
