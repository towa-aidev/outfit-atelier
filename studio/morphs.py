"""Export local shape-key dependencies as data. Never copy an executable expression into the viewer."""
import ast
from collections import defaultdict
from graphlib import TopologicalSorter, CycleError
import json
import math
import struct

import bpy
import numpy as np


class Unsupported(Exception):
    """Use Blender on save for this connected component."""


def require(condition):
    if not condition:
        raise Unsupported()


def formula(driver, variables):
    """Translate Blender's simple expressions to a small arithmetic tree, with no code evaluation."""
    if driver.type in {'SUM', 'AVERAGE', 'MIN', 'MAX'}:
        require(0 < len(variables) <= 64)
        return [driver.type.lower(), *variables.values()]
    require(driver.type == 'SCRIPTED' and driver.is_simple_expression and not driver.use_self)
    require(len(driver.expression) <= 2048)
    try:
        tree = ast.parse(driver.expression.strip(), mode='eval')
    except (SyntaxError, ValueError, RecursionError) as exc:
        raise Unsupported() from exc
    require(sum(1 for _ in ast.walk(tree)) <= 512)
    binary = {ast.Add: '+', ast.Sub: '-', ast.Mult: '*', ast.Div: '/', ast.Pow: 'pow'}
    unary = {'abs', 'sqrt', 'sin', 'cos', 'tan', 'floor', 'ceil', 'exp'}

    def translate(node, depth=0):
        require(depth < 48)
        def child(item):
            return translate(item, depth + 1)
        if isinstance(node, ast.Constant):
            require(type(node.value) in (int, float) and abs(node.value) <= 1e30)
            return node.value
        if isinstance(node, ast.Name):
            if node.id == 'pi' and node.id not in variables:
                return math.pi
            require(node.id in variables)
            return variables[node.id]
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd)):
            value = child(node.operand)
            return ['neg', value] if isinstance(node.op, ast.USub) else value
        if isinstance(node, ast.BinOp) and type(node.op) in binary:
            return [binary[type(node.op)], child(node.left), child(node.right)]
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            name, n = node.func.id, len(node.args)
            require((name in unary and n == 1) or (name in {'max', 'min'} and 2 <= n <= 64)
                    or (name == 'pow' and n == 2) or (name == 'clamp' and n in (1, 3)))
            return [name, *(child(x) for x in node.args)]
        raise Unsupported()
    return translate(tree.body)


def fcurve_map(curve):
    """Keep precise handles, extrapolation and interpolation for sub-frame driver values."""
    require(not curve.sampled_points and curve.extrapolation in {'CONSTANT', 'LINEAR'})
    points = curve.keyframe_points
    require(len(points) <= 4096)
    for mod in curve.modifiers:
        if mod.mute:
            continue
        # Some Blender versions add an identity generator to a new empty driver.
        require(not points and mod.type == 'GENERATOR' and mod.mode == 'POLYNOMIAL'
                and not mod.use_additive and list(mod.coefficients) == [0.0, 1.0]
                and not mod.use_restricted_range)
    if not points:
        return None
    result = []
    for p in points:
        require(p.interpolation in {'BEZIER', 'CONSTANT', 'LINEAR'})
        row = [*p.co, *p.handle_left, *p.handle_right]
        require(all(math.isfinite(v) for v in row) and (not result or row[0] > result[-1][0]))
        result.append([*row, p.interpolation])
    linear = curve.extrapolation == 'LINEAR'
    if linear and len(result) > 1 and all(row[0] == row[1] and row[-1] == 'LINEAR' for row in result):
        return None
    return {'points': result, 'linear': linear}


def resolve_key(owner, path):
    if not owner or not path.endswith('.value'):
        return None
    try:
        key = owner.path_resolve(path[:-6])
    except (ValueError, AttributeError, TypeError):
        return None
    return key.as_pointer() if isinstance(key, bpy.types.ShapeKey) else None


def graph(objects, info, live):
    """Collect hidden targets as well as visible controls. Reject unsupported chains as a unit."""
    by_name = {obj.name: obj for obj in objects}
    channels = [(by_name[e['part']], live[e['id']]) for e in info]
    ids = {key.as_pointer(): i for i, (_, key) in enumerate(channels)}
    for obj in objects:
        if obj.type != 'MESH':
            continue
        keys = obj.data.shape_keys
        if not keys or not keys.use_relative or not keys.animation_data:
            continue
        driven = {fc.data_path for fc in keys.animation_data.drivers if not fc.mute}
        for key in list(keys.key_blocks)[1:]:
            if key.path_from_id('value') in driven and key.as_pointer() not in ids:
                ids[key.as_pointer()] = len(channels)
                channels.append((obj, key))

    links, incoming, programs, invalid = defaultdict(set), {}, {}, set()
    for collection in (bpy.data.shape_keys, bpy.data.objects, bpy.data.meshes, bpy.data.armatures):
        for owner in collection:
            if not owner.animation_data:
                continue
            for curve in owner.animation_data.drivers:
                if curve.mute:
                    continue
                out = ids.get(resolve_key(owner, curve.data_path))
                driver = curve.driver
                variables = {}
                for var in driver.variables:
                    if var.type != 'SINGLE_PROP':
                        continue
                    source = var.targets[0]
                    index = ids.get(resolve_key(source.id, source.data_path))
                    if index is not None:
                        variables[var.name] = ['key', index]
                deps = {item[1] for item in variables.values()}
                if out is None:
                    # This control also changes an object, rig or other non-morph property.
                    invalid.update(deps)
                    continue
                for index in deps:
                    links[index].add(out)
                    links[out].add(index)
                try:
                    require(out >= len(info) and out not in incoming and curve.is_valid and driver.is_valid)
                    require(len(variables) == len(driver.variables))
                    incoming[out] = deps
                    key = channels[out][1]
                    programs[out] = dict(id=out, expr=formula(driver, variables), curve=fcurve_map(curve),
                                         low=key.slider_min, high=key.slider_max, inputs=sorted(deps))
                except Unsupported:
                    invalid.add(out)
    seen = set()
    for index in range(len(info)):
        if index in seen:
            continue
        group, stack = set(), [index]
        while stack:
            node = stack.pop()
            if node not in group:
                stack.extend(links[node] - group)
                group.add(node)
        seen.update(group)
        if group & invalid:
            continue
        try:
            order = TopologicalSorter({i: sorted(incoming.get(i, ())) for i in sorted(group)}).static_order()
            rules = [programs[i] for i in order if i >= len(info)]
        except (CycleError, KeyError):
            continue
        yield [(i, *channels[i]) for i in sorted(group)], rules


def packet(index, obj, key, offsets):
    """One sparse basis-relative delta, including an optional vertex group mask."""
    if key.mute:
        return None
    count = len(obj.data.vertices)
    require(obj.name in offsets and obj.data.users == 1 and key.relative_key and not obj.show_only_shape_key)
    require(not any(m.show_viewport and not (m.type == 'ARMATURE' and m.object and m.object.type == 'ARMATURE'
                    and m.object.data.pose_position == 'REST') for m in obj.modifiers))
    offset, evaluated_count, matrix = offsets[obj.name]
    require(count == evaluated_count == len(key.data) == len(key.relative_key.data))
    coords = np.empty((count, 3), dtype=np.float32)
    base = np.empty_like(coords)
    key.data.foreach_get('co', coords.ravel())
    key.relative_key.data.foreach_get('co', base.ravel())
    coords -= base
    if key.vertex_group:
        group = obj.vertex_groups.get(key.vertex_group)
        require(group is not None)
        weights = np.zeros(count, dtype=np.float32)
        for vertex in obj.data.vertices:
            for membership in vertex.groups:
                if membership.group == group.index:
                    weights[vertex.index] = membership.weight
                    break
        coords *= weights[:, None]
    indices = np.flatnonzero(np.any(coords != 0, axis=1))
    if not len(indices):
        return None
    delta = coords[indices] @ matrix.T
    require(np.isfinite(delta).all())
    return (struct.pack('<IIf', index, len(indices), key.value)
            + (indices + offset).astype('<u4').tobytes() + delta.astype('<f4').tobytes())


def write_controls(target, objects, offsets, info, live):
    """BOV2 remains valid for simple models. BOV3 adds a dependency plan before the same packets."""
    rules, chunks, values = [], [], {}
    remaining, work = 64 * 1024 * 1024, 16_000_000
    for group, drivers in graph(objects, info, live):
        cost = sum(len(obj.data.vertices) for _, obj, _ in group)
        if cost > work or len(drivers) > 4096:
            continue
        work -= cost
        try:
            staged, size = [], 0
            for index, obj, key in group:
                data = packet(index, obj, key, offsets)
                if data:
                    size += len(data)
                    require(size <= remaining)
                    staged.append(data)
            require(staged)
        except Unsupported:
            continue
        remaining -= size
        chunks.extend(staged)
        rules.extend(drivers)
        for index, _, key in group:
            if drivers:
                values[index] = key.value
            if index < len(info):
                info[index]['live'] = True
                if drivers:
                    info[index]['linked'] = True
    if rules:
        plan = json.dumps(dict(values=values, rules=rules), separators=(',', ':'), allow_nan=False).encode('ascii')
        plan += b' ' * (-len(plan) % 4)
        at = target.tell()
        target.seek(0)
        target.write(b'BOV3')
        target.seek(at)
        target.write(struct.pack('<I', len(plan)))
        target.write(plan)
    for data in chunks:
        target.write(data)
    return len(rules)
