"""Fixed scripts of DevFlow's own that run inside Maya: looking things up, reading objects in
full, and putting a downloaded Poly Haven asset into the scene.

Commands and flags: Maya 2027 Technical Documentation, Python command reference
(https://help.autodesk.com/cloudhelp/2027/ENU/Maya-Tech-Docs/CommandsPython/). What
``cmds.help(name)`` returns is not written there; pymel, which Autodesk ships support for,
reads the same text (pymel/internal/cmdcache.py, getCmdInfoBasic).
"""

from __future__ import annotations

# The running Maya answers, so the flags are those of exactly this version and its plug-ins.
HELP = """
import re
docs = "https://help.autodesk.com/cloudhelp/%s/ENU/Maya-Tech-Docs/" % cmds.about(version=True)
types = set(cmds.allNodeTypes() or [])
listed = None

def value(node, attribute, **flag):
    try:
        return cmds.attributeQuery(attribute, type=node, **flag)
    except RuntimeError:  # not every kind of attribute answers every question
        return None

def attributes(node, pattern):
    names = cmds.attributeInfo(type=node, allAttributes=True) or []
    if pattern:
        keep = re.compile(re.escape(pattern).replace("\\\\*", ".*"), re.I)
        names = [n for n in names if keep.search(n)]
    else:
        names = cmds.attributeInfo(type=node, inherited=False) or names
    lines = []
    for name in names:
        if not pattern and value(node, name, listParent=True):
            continue  # one channel of a colour or a vector
        line = "%s %s" % (name, value(node, name, attributeType=True) or "")
        choices = value(node, name, listEnum=True)
        if choices:
            line += " {%s}" % choices[0]
        default = value(node, name, listDefault=True)
        if default is not None:
            line += " = " + ", ".join("%g" % d for d in default)
        if value(node, name, rangeExists=True):
            line += " [%g..%g]" % tuple(value(node, name, range=True))
        lines.append(line)
    more = ["... %d more: ask for %s.*word*" % (len(lines) - 120, node)] if len(lines) > 120 else []
    return "\\n".join(["%s, a node; %sNodes/%s.html" % (node, docs, node), *lines[:120], *more])

out = []
for asked in args["names"][:8]:
    name, _, pattern = asked.partition(".")
    text = None
    if re.fullmatch(r"\\w+", name):
        if not pattern:
            try:
                text = cmds.help(name)
            except RuntimeError:  # no command of this name
                pass
            if text:
                text = "%s\\nWhat they mean: %sCommandsPython/%s.html" % (
                    str(text).strip(), docs, name)
        if name in types:
            text = "\\n\\n".join(t for t in (text, attributes(name, pattern)) if t)
    if not text:
        words = [w for w in re.split(r"[^a-z0-9]+", asked.lower()) if w]
        if listed is None:
            listed = cmds.help("*", list=True) or []
        fits = [sorted(n for n in some if words and all(w in n.lower() for w in words))
                for some in (listed, types)]
        text = "%s: commands: %s; nodes: %s" % (
            asked, *(", ".join(f[:60]) + (" and %d more" % (len(f) - 60) if len(f) > 60 else "")
                     or "none" for f in fits))
        if not any(fits):
            text += ". It may belong to a plug-in that is not loaded; loaded: " + ", ".join(
                sorted(cmds.pluginInfo(query=True, listPlugins=True) or []))
    out.append(text)
result = "\\n\\n".join(out)
"""

DETAIL = """
import os
quiet = ("groupId", "groupParts", "objectSet", "shadingEngine", "dagPose", "displayLayer")
names = cmds.ls(args["pattern"], type="transform", long=True, recursive=True) or []

def short(values):
    return [round(float(v), 4) for v in values]

def of_type(nodes, kind):
    return (cmds.ls(nodes, type=kind) or []) if nodes else []

def pictures(material):
    found = []
    for node in of_type(cmds.listHistory(material), "file"):
        path = cmds.getAttr(node + ".fileTextureName") or ""
        found.append({
            "file": path, "found": os.path.isfile(os.path.expandvars(path)),
            "colour_space": cmds.getAttr(node + ".colorSpace"),
            "into": [p for p in cmds.listConnections(node, source=False, destination=True,
                                                     plugs=True, skipConversionNodes=True) or []
                     if not p.startswith("defaultTextureList")][:4]})
    return found

objects = []
for name in names[:int(args["limit"])]:
    box = cmds.exactWorldBoundingBox(name)
    children = cmds.listRelatives(name, children=True, type="transform", fullPath=True) or []
    entry = {
        "name": name, "type": cmds.nodeType(name),
        "translate": short(cmds.getAttr(name + ".translate")[0]),
        "rotate": short(cmds.getAttr(name + ".rotate")[0]),
        "scale": short(cmds.getAttr(name + ".scale")[0]),
        "pivot_world": short(cmds.xform(name, query=True, worldSpace=True, rotatePivot=True)),
        "world_box": {"min": short(box[:3]), "max": short(box[3:]),
                      "size": short(box[i + 3] - box[i] for i in range(3))},
        "visible": bool(cmds.getAttr(name + ".visibility")),
        "children": [c.rpartition("|")[2] for c in children[:30]],
        "constraints": cmds.listRelatives(name, children=True, type="constraint") or [],
        "own_attributes": (cmds.listAttr(name, userDefined=True) or [])[:20],
    }
    if len(children) > 30:
        entry["children"].append("and %d more" % (len(children) - 30))
    if entry["type"] == "joint":
        entry["joint_orient"] = short(cmds.getAttr(name + ".jointOrient")[0])
    links = cmds.listConnections(name, type="animCurve", connections=True,
                                 source=True, destination=False) or []
    if links:
        times = sorted(set(cmds.keyframe(name, query=True, timeChange=True) or []))
        entry["animation"] = {"attributes": [p.rpartition(".")[2] for p in links[::2]],
                              "keys": len(times), "from": times[0], "to": times[-1]}
    shapes = cmds.listRelatives(name, shapes=True, fullPath=True, noIntermediate=True) or []
    entry["shapes"] = []
    for shape in shapes:
        kind = cmds.nodeType(shape)
        part = {"name": shape.rpartition("|")[2], "type": kind}
        entry["shapes"].append(part)
        if kind != "mesh":
            continue
        counts = cmds.polyEvaluate(shape, vertex=True, edge=True, face=True, triangle=True,
                                   shell=True)
        if isinstance(counts, dict):
            part["counts"] = counts
        part["uv_sets"] = cmds.polyUVSet(shape, query=True, allUVSets=True) or []
        part["smooth_preview"] = bool(cmds.getAttr(shape + ".displaySmoothMesh"))
        history = cmds.listHistory(shape, pruneDagObjects=True) or []
        part["history"] = ["%s (%s)" % (n, cmds.nodeType(n)) for n in history
                           if cmds.nodeType(n) not in quiet][:30]
        for skin in of_type(history, "skinCluster"):
            joints = cmds.skinCluster(skin, query=True, influence=True) or []
            part["skin"] = {"node": skin, "joints": joints[:80], "joint_count": len(joints),
                            "most_per_point": cmds.skinCluster(skin, query=True,
                                                               maximumInfluences=True)}
        for blend in of_type(history, "blendShape"):
            part.setdefault("blend_shapes", {})[blend] = (
                cmds.listAttr(blend + ".weight", multi=True) or [])[:60]
        part["materials"] = []
        for group in dict.fromkeys(cmds.listConnections(shape, type="shadingEngine") or []):
            for material in cmds.listConnections(group + ".surfaceShader") or []:
                part["materials"].append({"name": material, "group": group,
                                          "type": cmds.nodeType(material),
                                          "pictures": pictures(material)})
    objects.append(entry)
result = {"found": len(names), "listed": len(objects), "objects": objects}
"""

# ``args["asset"]`` is what devflow.mcp.polyhaven.fetch downloaded. The materials come from
# shapes.material, so that they look and export like the ones DevFlow paints.
IMPORT = """
import re
asset = args["asset"]
kind, folder = asset["kind"], FOLDER + "/" + asset["folder"] + "/"
name = re.sub(r"\\W", "_", asset["id"])
name = name if name[:1].isalpha() else "ph_" + name

def surface(part):
    files = asset["maps"][part]
    title = "_".join(p for p in (name, part, "mat") if p)
    known = cmds.objExists(title + "SG")
    group = shapes.material(title, "#cccccc", roughness=0.7, **{
        flag: folder + files[key] for flag, key in (
            ("texture", "colour"), ("normal", "normal"), ("rough", "rough"), ("metals", "metal"))
        if key in files})
    if "alpha" in files and not known:
        cut = cmds.shadingNode("file", asTexture=True, isColorManaged=True, name=title + "_alpha")
        cmds.setAttr(cut + ".fileTextureName", folder + files["alpha"], type="string")
        cmds.setAttr(cut + ".ignoreColorSpaceFileRules", True)
        cmds.setAttr(cut + ".colorSpace", "Raw", type="string")
        cmds.connectAttr(cut + ".outColor", title + ".opacity", force=True)
    return group

if kind == "textures":
    group = surface("")
    objects = args.get("objects") or []
    if objects:
        cmds.sets(objects, edit=True, forceElement=group)
    result = {"material": group[:-2], "group": group, "on": objects}
elif kind == "hdris":
    # Arnold's sky dome is what Viewport 2.0 and Arnold both light the scene with.
    if not cmds.pluginInfo("mtoa", query=True, loaded=True):
        cmds.loadPlugin("mtoa", quiet=True)
    light = cmds.shadingNode("aiSkyDomeLight", asLight=True, name=name + "_sky")
    light = (cmds.ls(light, dagObjects=True, type="aiSkyDomeLight") or [light])[0]
    picture = cmds.shadingNode("file", asTexture=True, isColorManaged=True, name=name + "_hdri")
    cmds.setAttr(picture + ".fileTextureName", folder + asset["main"], type="string")
    cmds.connectAttr(picture + ".outColor", light + ".color", force=True)
    result = {"light": light}
else:
    cmds.loadPlugin("fbxmaya", quiet=True)
    new = cmds.file(folder + asset["main"], i=True, type="FBX", ignoreVersion=True,
                    returnNewNodes=True) or []
    meshes = cmds.ls(new, type="mesh", long=True, noIntermediate=True) or []
    owner = {m: cmds.listRelatives(m, parent=True, fullPath=True)[0] for m in meshes}
    # Several levels of detail come together: the finest one Roblox takes stays.
    levels = {}
    for mesh in meshes:
        found = re.search(r"_LOD(\\d+)", owner[mesh])
        levels.setdefault(int(found[1]) if found else -1, []).append(mesh)
    whole, steps = levels.pop(-1, []), sorted(levels)
    count = {m: int(cmds.polyEvaluate(m, triangle=True)) for m in meshes}
    keep = next((s for s in steps if max(count[m] for m in levels[s]) <= args["most"]),
                steps[-1] if steps else None)
    gone = [m for s in steps if s != keep for m in levels[s]]
    kept = whole + (levels[keep] if steps else [])
    left = []
    for group in {g for m in kept for g in cmds.listConnections(m, type="shadingEngine") or []}:
        old = (cmds.listConnections(group + ".surfaceShader") or [""])[0].rpartition(":")[2]
        part = next((p for p in sorted(asset["maps"], key=len, reverse=True) if re.fullmatch(
            re.escape("_".join(x for x in (asset["id"], p) if x)) + r"\\d*", old)), None)
        members = cmds.sets(group, query=True)
        if part is None or not members:
            left.append(old)
        else:
            cmds.sets(members, edit=True, forceElement=surface(part))
    kept = [owner[m] for m in kept]
    if gone:
        cmds.delete([owner[m] for m in gone])
    box = cmds.exactWorldBoundingBox(kept)
    result = {"triangles": {k: count[m] for m, k in owner.items() if k in kept},
              "size": [round(box[i + 3] - box[i], 3) for i in range(3)],
              "level": keep, "material_as_the_file_has_it": left}
"""
