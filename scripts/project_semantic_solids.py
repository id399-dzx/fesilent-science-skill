"""Project opaque parametric solids into full editable Illustrator face paths."""

from itertools import combinations
import math

import numpy as np

EPS = 1e-8


def vector(value, dimension):
    if (not isinstance(value, list) or len(value) != dimension
            or any(type(v) not in (int, float) or not -1e6 <= v <= 1e6 for v in value)):
        raise ValueError(f"Expected {dimension} finite coordinates")
    return np.array(value, dtype=float)


def number(value, label, *, minimum=0, maximum=1e6, zero=False):
    if (type(value) not in (int, float) or not minimum <= value <= maximum
            or (value == 0 and not zero)):
        raise ValueError(f"Invalid {label}: {value}")
    return float(value)


def unit(value):
    length = np.linalg.norm(value)
    if not math.isfinite(length) or length < EPS:
        raise ValueError("Projection axes must be nonzero and nonparallel")
    return value / length


def cross2(a, b):
    return a[0] * b[1] - a[1] * b[0]


def signed_area(poly):
    return sum(cross2(a, b) for a, b in zip(poly, poly[1:] + poly[:1])) / 2


def overlap(subject, clip):
    """Intersect two convex screen polygons for depth testing only."""
    orientation = 1 if signed_area(clip) > 0 else -1
    for a, b in zip(clip, clip[1:] + clip[:1]):
        if not subject:
            break
        output = []
        start = subject[-1]
        d0 = orientation * cross2(b - a, start - a)
        for end in subject:
            d1 = orientation * cross2(b - a, end - a)
            if (d0 >= 0) != (d1 >= 0):
                output.append(start + (end - start) * (d0 / (d0 - d1)))
            if d1 >= 0:
                output.append(end)
            start, d0 = end, d1
        subject = output
    return subject


def profile(solid, length, half_width):
    """Return a full cap outline and convex tiles used only for depth checks."""
    if solid["kind"] == "cuboid":
        box = [(0, -half_width), (length, -half_width), (length, half_width), (0, half_width)]
        return box, [box]
    if solid["kind"] != "arrow":
        raise ValueError("Solid kind must be cuboid or arrow")
    head_length = number(solid["head_length"], "head_length")
    head = number(solid["head_width"], "head_width") / 2
    shaft = length - head_length
    if shaft <= 0 or head <= half_width:
        raise ValueError("Arrow head must be shorter than the arrow and wider than its shaft")
    turn = number(solid.get("turn_degrees", 0), "turn_degrees", minimum=-150, maximum=150, zero=True)
    theta = math.radians(turn)
    curvature = theta / shaft
    if abs(curvature) * head >= 1:
        raise ValueError("Arrow bend radius must exceed half the head width")

    def at(t, lateral):
        angle = theta * t
        x = shaft * t if not curvature else math.sin(angle) / curvature
        y = 0 if not curvature else 2 * math.sin(angle / 2) ** 2 / curvature
        return (x - lateral * math.sin(angle), y + lateral * math.cos(angle))

    steps = max(1, math.ceil(abs(turn) / 5))
    lower = [at(i / steps, -half_width) for i in range(steps + 1)]
    upper = [at(i / steps, half_width) for i in range(steps + 1)]
    end = at(1, 0)
    tip = (end[0] + head_length * math.cos(theta), end[1] + head_length * math.sin(theta))
    triangle = [at(1, -head), tip, at(1, head)]
    tiles = [[lower[i], lower[i + 1], upper[i + 1], upper[i]] for i in range(steps)]
    return lower + triangle + upper[::-1], tiles + [triangle]


def visible_faces(solid, project, eye_in_view, light, ambient, perspective):
    length = number(solid["length"], "length")
    width = number(solid["width"], "width")
    half_thickness = number(solid["thickness"], "thickness") / 2
    origin = vector(solid["origin"], 3)
    axis = unit(vector(solid["axis"], 3))
    side = unit(np.cross(vector(solid.get("normal", [0, 0, 1]), 3), axis))
    normal = np.cross(axis, side)
    outline, tiles = profile(solid, length, width / 2)

    def world(point, z):
        return origin + point[0] * axis + point[1] * side + z * normal

    low = [world(point, -half_thickness) for point in outline]
    high = [world(point, half_thickness) for point in outline]
    # Validate the entire model against the near plane, including hidden faces.
    for point in low + high:
        project(point)
    faces = []
    for name, z, cap, outward in (("bottom", -half_thickness, low, -normal),
                                    ("top", half_thickness, high, normal)):
        faces.append((name, cap, [[world(p, z) for p in tile] for tile in tiles], outward))
    for i, a in enumerate(low):
        j = (i + 1) % len(low)
        quad = [a, low[j], high[j], high[i]]
        faces.append((f"side_{i:02d}", quad, [quad], unit(np.cross(low[j] - a, normal))))

    for name, polygon, pieces, outward in faces:
        view = eye_in_view(polygon[0], perspective)
        if np.dot(outward, view) > EPS:
            screen = [project(p) for p in polygon]
            if abs(signed_area(screen)) > EPS:
                shade = ambient + (1 - ambient) * max(0., float(np.dot(outward, light)))
                yield dict(name=name, polygon=screen, tiles=[[project(p) for p in tile] for tile in pieces],
                           point=polygon[0], normal=outward, shade=shade)


def face_order(faces, ray):
    """Order opaque faces by depth on overlapping projected regions."""
    ahead = [set() for _ in faces]
    for a, b in combinations(range(len(faces)), 2):
        left, right = faces[a], faces[b]
        direction = set()
        for tile_a in left["tiles"]:
            for tile_b in right["tiles"]:
                common = overlap(tile_a, tile_b)
                if len(common) < 3 or abs(signed_area(common)) < 1e-7:
                    continue
                for point in common:
                    origin, axis = ray(point)
                    da, db = (np.dot(f["point"] - origin, f["normal"]) / np.dot(axis, f["normal"])
                              for f in (left, right))
                    if abs(da - db) > EPS:
                        direction.add(da > db)
        if len(direction) > 1:
            raise ValueError("Projected faces intersect and require local clipping")
        if direction:
            behind, in_front = (a, b) if direction.pop() else (b, a)
            ahead[in_front].add(behind)
    remaining, ordered = set(range(len(faces))), []
    while remaining:
        ready = next((i for i in sorted(remaining) if not ahead[i] & remaining), None)
        if ready is None:
            raise ValueError("Projected faces require an impossible depth order")
        ordered.append(faces[ready])
        remaining.remove(ready)
    return ordered


def project_solids(spec, *, validate_id, validate_color, strict):
    strict(spec, {"camera", "lighting", "solids"}, "projection")
    camera, lighting, solids = spec["camera"], spec["lighting"], spec["solids"]
    strict(camera, {"eye", "target", "up", "center", "scale", "kind", "near"}, "camera")
    strict(lighting, {"direction", "ambient"}, "lighting")
    eye = vector(camera["eye"], 3)
    forward = unit(vector(camera["target"], 3) - eye)
    right = unit(np.cross(forward, vector(camera.get("up", [0, 0, 1]), 3)))
    down = np.cross(forward, right)
    center = vector(camera["center"], 2)
    scale = number(camera["scale"], "camera.scale")
    near = number(camera.get("near", .01), "camera.near")
    kind = camera.get("kind", "orthographic")
    if kind not in ("orthographic", "perspective"):
        raise ValueError("camera.kind must be orthographic or perspective")
    perspective = kind == "perspective"
    light = unit(vector(lighting["direction"], 3))
    ambient = number(lighting.get("ambient", .45), "lighting.ambient", maximum=1, zero=True)
    if not isinstance(solids, list) or not solids:
        raise ValueError("projection.solids must be a nonempty array")

    def project(point):
        delta = point - eye
        depth = float(np.dot(delta, forward))
        if not math.isfinite(depth) or depth <= near:
            raise ValueError("Projection solid intersects or is behind the camera near plane")
        factor = scale / depth if perspective else scale
        return center + factor * np.array([np.dot(delta, right), np.dot(delta, down)])

    def ray(point):
        x, y = (point - center) / scale
        offset = x * right + y * down
        return (eye, forward + offset) if perspective else (eye + offset, forward)

    objects = []
    seen = set()
    for solid in solids:
        strict(solid, {"id", "kind", "origin", "axis", "normal", "length", "width",
                       "thickness", "head_length", "head_width", "turn_degrees", "fill", "paint_order"}, "solid")
        ident = validate_id(solid["id"], "solid.id")
        if ident in seen:
            raise ValueError(f"Duplicate solid ID: {ident}")
        seen.add(ident)
        start = solid["paint_order"]
        if type(start) is not int:
            raise ValueError("solid.paint_order must be an integer")
        color = validate_color(solid["fill"], "solid.fill")
        faces = list(visible_faces(solid, project, lambda p, persp: eye - p if persp else -forward,
                                   light, ambient, perspective))
        if not faces:
            raise ValueError(f"No visible projected faces for {ident}")
        for index, face in enumerate(face_order(faces, ray)):
            path = [dict(cmd="M" if i == 0 else "L", x=float(p[0]), y=float(p[1]))
                    for i, p in enumerate(face["polygon"])]
            rgb = "#" + "".join(f"{round(int(color[i:i + 2], 16) * face['shade']):02X}" for i in (1, 3, 5))
            objects.append(dict(id=f"{ident}.{face['name']}", semantic_id=ident,
                                role="base_fill", closed=True, path=path + [{"cmd": "Z"}],
                                fill=rgb, stroke="none", paint_order=start + index,
                                physical_group_safety=True,
                                provenance={"method": "parametric-projection", "solid_id": ident,
                                            "face": face["name"]}))
    return objects
