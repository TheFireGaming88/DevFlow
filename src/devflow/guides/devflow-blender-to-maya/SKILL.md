---
name: devflow-blender-to-maya
description: Do in Maya what a Blender tutorial, bpy script or Blender skill describes - every modifier, bmesh call, geometry node, Principled BSDF value, armature, shape key, action and export step with its documented Maya command, and the traps of axes and units. Load it whenever a source talks about Blender and the work happens in Maya.
---

# From Blender to Maya

Keep what is knowledge: proportions, order of work, what to look at, when to stop. Replace what is
mechanics: every `bpy` call, modifier, shortcut and menu. Never carry a Blender name over into a
Maya script and never guess a flag: `maya_help` with the command's name gives the flags of this very
Maya, `maya_help` with `polyMirror.axis` the choices of one attribute. The commands below are in
Autodesk's reference for Maya 2027.

`shapes` is DevFlow's own modelling library, ready in every `maya_run_script`; the table of its
functions is in devflow-3d-modeling. Where a row names it, it is the better way: closed meshes,
UVs, no history left over.

## The four differences that break scripts

| | Blender | Maya |
|---|---|---|
| Up | Z, a model looks along -Y | Y, a model looks along +Z |
| Unit | metres | centimetres, whatever the grid shows |
| Angles | radians in scripts | degrees |
| Edits | modifiers stay live; edit mode or object mode | every command leaves a history node; no modes, parts are named: `Body.f[3]`, `Body.e[0:9]`, `Body.vtx[*]` |

A point `(x, y, z)` of Blender is `(x, z, -y)` in Maya. Sizes `(x, y, z)` become `(x, z, y)`. A turn
about Blender's Z is a turn about Maya's Y with the same sign; about X it stays; about Y it is about
Z with the sign turned. Times 100 only if real metres are meant; for a game model choose a size in
units and stay with it.

```python
def place(p, scale=1.0):  # a place in Blender, as a place in Maya
    return (p[0] * scale, p[2] * scale, -p[1] * scale)
```

## Modifiers and mesh tools

| Blender | Maya | Better with `shapes` |
|---|---|---|
| Bevel | `polyBevel3` on edges | `shapes.box(radius=)`, `crisp` and `edge` of a form or blade |
| Subdivision Surface | `polySmooth`; edge crease: `polyCrease` first | `shapes.cage(sharp=, smooth=2)` |
| Mirror | `polyMirrorFace`, or a copy that is turned and merged | `shapes.mirror(name, new_name)` |
| Array | a loop of `duplicate`, or of `instance` while you still change the first | `shapes.row`, `shapes.chain`, `shapes.bricks` |
| Boolean | `polyCBoolOp`, operation 1 union, 2 difference, 3 intersection | a part of a skin with `"cut": True` |
| Solidify | `polyExtrudeFacet(thickness=)` | `shapes.sheet(thickness)`, `shapes.plate(thickness)` |
| Remesh, voxel | `polyRemesh`: even triangles; quads: `polyRetopo` | `shapes.skin(detail=)` |
| Decimate | `polyReduce(version=1)` | a lower `detail`, `sides` or `smooth` |
| Displace | `textureDeformer`; for good, delete the history | `shapes.roughen(name, amount, size)` |
| Skin on edges | `polyExtrudeFacet(inputCurve=)` | `shapes.skin` with `path` and `radii`, `shapes.tube` |
| Curve (bend along) | `wire`, or build along the path at once | `shapes.tube`, `shapes.form` |
| Simple Deform | `nonLinear(type="bend")`, `twist`, `flare`, `squash`, `sine`, `wave` | |
| Lattice | `lattice(divisions=, objectCentered=True)` | |
| Shrinkwrap | `transferAttributes(transferPositions=1)` | `shapes.trace(name, path, lift)` for lines |
| Smooth, Corrective Smooth | `polyAverageVertex`; on a rig `deltaMush` | |
| Weld, Merge by Distance | `polyMergeVertex(distance=)` | |
| Cloth | the nCloth menu is for a person at the screen | `shapes.sheet` in the pose it should have |
| Edge Split, Auto Smooth | `polySoftEdge(angle=)` | `soft=` of every shape |

| Edit mode and `bmesh` | Maya |
|---|---|
| Extrude; inset | `polyExtrudeFacet(localTranslateZ=)`; the same with `offset=` |
| Loop cut; bridge | `polySplitRing(weight=)`; `polyBridgeEdge(divisions=)` |
| Fill; dissolve edges | `polyCloseBorder`; `polyDelEdge(cleanVertices=True)` |
| Recalculate normals; flip | `polyNormal(normalMode=2)`; `polyNormal(normalMode=0)` |
| Select a loop, by angle | `polySelect(edgeLoop=)`, `polySelectConstraint` |
| Linked faces, selection to edges | `polyListComponentConversion(toEdge=True)` |
| Join; separate loose parts | `shapes.join(name, names)`; `polySeparate` |
| `bm.verts`, `v.co` | `xform("Body.vtx[*]", query=True, worldSpace=True, translation=True)`: one flat list |
| `from_pydata(verts, [], faces)` | `shapes.cage(name, points, faces, smooth=0)` |
| Apply transforms; origin to the base | `makeIdentity(apply=True)`; `shapes.finish(names)` |
| Apply modifiers | `delete(name, constructionHistory=True)` |

A crate with bevelled edges, a hole, and no more triangles than wanted:

```python
crate = cmds.polyCube(name="Crate", width=4, height=3, depth=4)[0]
cmds.select(crate + ".e[*]")
cmds.polySelectConstraint(mode=3, type=0x8000, angle=True, anglebound=(30, 180))
edges = cmds.ls(selection=True, flatten=True)
cmds.polySelectConstraint(mode=0, angle=False)  # left on, it would filter the user's clicks
cmds.polyBevel3(edges, offset=0.12, offsetAsFraction=False, segments=2, chamfer=True)
hole = cmds.polyCylinder(name="Hole", radius=0.7, height=6)[0]
crate = cmds.rename(cmds.polyCBoolOp(crate, hole, operation=2)[0], "Crate_cut")
cmds.polySoftEdge(crate, angle=35)
cmds.delete(crate, constructionHistory=True)
cmds.polyReduce(crate, version=1, termination=2, triangleCount=900, keepQuadsWeight=0.5)
result = cmds.polyEvaluate(crate, triangle=True)
```

Subdivision with a crease, thickness, a ring of copies, and a skin of quads:

```python
cup = cmds.polyCylinder(name="Cup", radius=1, height=2, subdivisionsAxis=8)[0]
cmds.delete(cup + ".f[9]")  # the top
cmds.polyExtrudeFacet(cup + ".f[*]", keepFacesTogether=True, thickness=0.1)
foot = cmds.polyListComponentConversion(cup + ".f[8]", toEdge=True)
cmds.polyCrease(foot, value=2)
cmds.polySmooth(cup, divisions=2)
for i in range(1, 8):  # an Array modifier around an empty
    copy = cmds.duplicate(cup, name="Cup%d" % i)[0]
    cmds.move(6, 0, 0, copy, relative=True)
    cmds.rotate(0, 45 * i, 0, copy, pivot=(0, 0, 0), relative=True)
quads = cmds.polyRetopo("Cup1")[0]
cmds.setAttr(quads + ".targetFaceCount", 600)  # the command documents no flags: set the node
```

Weighted normals, Data Transfer: `transferAttributes(transferNormals=1)` from a smooth copy. Smart UV
Project is `polyAutoProjection`, which `shapes` does by itself; seams are `polyMapCut` on edges, packing
is `polyMultiLayoutUV(layout=2, scale=1, rotateForBestFit=1)`.

## Geometry nodes and collections

Maya has Bifrost and MASH, but their commands belong to plug-ins and are not in the command
reference. A game model needs the finished mesh, so write the graph as a Python loop:

| Node | In a script |
|---|---|
| Distribute Points on Faces, Instance on Points | `shapes.cover(name, surface, at, radius, piece=)` |
| Instances along a curve | `shapes.row(name, surface, path, piece=, count=)`, or `pointOnCurve` in a loop |
| Random Value, Noise Texture | `random.Random(7).uniform(a, b)`: with a seed, so that it stays the same |
| Set Position | `shapes.push`, `shapes.roughen`, `move` on `.vtx[i]` |
| Join Geometry, Realize Instances | `shapes.join(name, names)` |
| Repeat Zone, Group Input | `for`, and the arguments of your function |

```python
import random

pick = random.Random(7)
path = cmds.curve(name="Fence", degree=3, point=[(0, 0, 0), (4, 0, 3), (9, 0, 2), (14, 0, 6)])
posts = []
for i in range(9):
    at = cmds.pointOnCurve(path, parameter=i / 8, turnOnPercentage=True, position=True)
    turn = (pick.uniform(-4, 4), pick.uniform(0, 360), 0)
    posts.append(shapes.box("Post%d" % i, (0.3, 2, 0.3), radius=0.05, at=at, turn=turn))
cmds.delete(path)
result = shapes.join("Fence_posts", posts)
```

Collections are three things in Maya: `group` for what moves together, `sets(names, name=)` for what is
only chosen together, `createDisplayLayer(names, name=)` for showing and hiding. A linked duplicate is an
`instance`; make it a mesh of its own before you export.

## Materials

`shapes.material(name, colour, roughness=, metal=, glow=, texture=, normal=, rough=, metals=)` makes a
`standardSurface` with its pictures connected. By hand:

| Principled BSDF | `standardSurface` | `openPBRSurface` |
|---|---|---|
| Base Color | `baseColor` | `baseColor` |
| Metallic | `metalness` | `baseMetalness` |
| Roughness, IOR | `specularRoughness`, `specularIOR` | the same |
| Transmission | `transmission` | `transmissionWeight` |
| Subsurface | `subsurface` | `subsurfaceWeight` |
| Coat, Sheen | `coat`, `sheen` | `coatWeight`, `fuzzWeight` |
| Emission Color, Strength | `emissionColor`, `emission` | `emissionColor`, `emissionLuminance` in nits |
| Alpha | `opacity`: three numbers | `geometryOpacity`: one |
| Normal | `normalCamera`, through a `bump2d` with `bumpInterp` 1 | the same |

| Shader node | Maya |
|---|---|
| Image Texture, Mapping | `file` and `place2dTexture`; numbers (normal, roughness, metal) with `colorSpace` "Raw" |
| ColorRamp, gradient | `ramp`; or the gradients of `shapes.paint` |
| Noise, Voronoi, Bump, Fresnel | in `shapes.paint` as a grain, cells or strokes that end up in a picture |
| Mix | `blendColors` |
| Vertex Color | `polyColorPerVertex`; Studio's importer reads it unless told to ignore it |

Roblox reads **pictures only**: colour, normal (OpenGL), roughness, metalness. A graph of nodes never
arrives. So what a tutorial does with shader nodes is painted with `shapes.paint` into one picture,
or baked. High to low, as Blender's Bake with "Selected to Active":

```python
cmds.surfaceSampler(
    source="Dragon_high",
    target="Dragon",
    mapOutput="normal",
    fileFormat="png",
    filename=FOLDER + "/textures/dragon_normal",
    mapWidth=1024,
    mapHeight=1024,
    searchOffset=0.2,
    superSampling=1,
)
```

Outlines: Grease Pencil, Line Art, Freestyle and the flipped Solidify all become an inverted hull,
which is geometry and so arrives in the game: `shapes.outline(name, names, width=.03)`. Maya's own
toon lines are drawn by its renderer and stay there.

## Rigs and movement

| Blender | Maya |
|---|---|
| Armature, bones | `joint`: one per bone **head**; the tail is only where the next begins, or a last joint |
| Armature Deform with automatic weights | `skinCluster(joints, mesh, toSelectedBones=True, maximumInfluences=4)` |
| Vertex group and its weights | the weights of one joint: `skinPercent(skin, points, transformValue=[(joint, 1)])` |
| Vertex group only to choose points | `sets(points, name=)` |
| IK constraint, pole | `ikHandle(startJoint=, endEffector=)`, `poleVectorConstraint` |
| Copy Location, Rotation, Transforms | `pointConstraint`, `orientConstraint`, `parentConstraint` |
| Child Of; Damped Track, Track To | `parentConstraint(maintainOffset=True)`; `aimConstraint` |
| Driver | `setDrivenKeyframe`, or `expression` |
| Shape keys | `blendShape(target, mesh)`, then the weight's attribute; Roblox takes joints only |
| Keyframe, F-curve, Cyclic modifier | `setKeyframe`, `keyTangent`, `setInfinity(postInfinite="cycle")` |
| Action, NLA strip | a range of frames, one file per movement |
| Bake Action | `bakeResults(joints, time=(1, 48), simulation=True)` |

```python
cmds.select(clear=True)
hip = cmds.joint(name="Tail1", position=(0, 2, 0))
middle = cmds.joint(name="Tail2", position=(0, 2, -1.5))
tip = cmds.joint(name="Tail3", position=(0, 2, -3))
cmds.joint(hip, edit=True, orientJoint="xyz", secondaryAxisOrient="yup", children=True)
tail = shapes.tube("Tail", [(0, 2, 0), (0, 2, -1.5), (0, 2, -3)], [0.5, 0.35, 0.1])
cmds.skinCluster(hip, middle, tip, tail, toSelectedBones=True, maximumInfluences=4)
for frame, angle in ((1, -25), (13, 25), (25, -25)):  # the last is the first: it can loop
    cmds.setKeyframe(middle, attribute="rotateY", time=frame, value=angle)
cmds.keyTangent(middle, attribute="rotateY", inTangentType="auto", outTangentType="auto")
cmds.playbackOptions(minTime=1, maxTime=25)
```

Then `maya_views` with `frames: 8` shows the movement as one sheet, and `style: "xray"` the joints
inside the body.

## Export for Roblox

FBX, one movement per file, at most 20,000 triangles in one mesh, at most 4 joints on a point. Joints
have a scale of 1. In Studio's importer set Scale Unit to what you built in: Studs is its default, so a
model of 5 units is 5 studs high.

```python
import maya.mel as mel

cmds.loadPlugin("fbxmaya", quiet=True)
cmds.sysFile(FOLDER + "/models", makeDir=True)
cmds.select("Dragon", replace=True)
mel.eval("FBXExportEmbeddedTextures -v true")
mel.eval("FBXExportBakeComplexAnimation -v true")
mel.eval('FBXExport -f "%s/models/dragon.fbx" -s' % FOLDER)
```

## Turning a tutorial or a script into Maya

1. Read all of it and write down, in your own words, **what** each step gives: "a horn that curls one
   and a half turns and thins to a point", not "Ctrl+R, S, 0.8".
2. Sort: form, surface, movement, render. What is only for Blender's renderer (Cycles samples,
   compositor, world nodes, film transparent) falls away; the game or `media_*` tools do that.
3. Turn the numbers first: axes, units, radians. Put them on top of the script as named values.
4. Choose the way for each step: `shapes`, then a command of the tables, then a loop. Look up with
   `maya_help` what you have not used here before.
5. Join steps that exist only because of Blender's modes: select, enter edit mode, extrude, leave.
6. Build in stages and look with `maya_views` after each, beside the picture of the tutorial.

| In a `bpy` script | In Maya |
|---|---|
| `bpy.ops...` needs a selection and a mode | pass the name to the command; it returns what it made |
| `bpy.context.object`, `active_object` | the name the last command returned: keep it in a variable |
| `obj.location`, `.rotation_euler`, `.scale` | `xform(name, worldSpace=True, translation=)`, `rotation=`, `scale=` |
| `bpy.data.objects.new(name, mesh)` | `shapes.cage` or `shapes.make`: they give the object at once |
| `obj.parent = other` | `parent(name, other)`: it stays where it is |
| `math.radians(30)` | `30` |
| `scene.frame_set(12)` | `currentTime(12, edit=True)` |
| delete everything first | **never**: the user's scene is open. Work in a group of your own |

## Traps

- Names change: Maya adds a number when the name is taken, so use what a command returns, and long
  names (`|Dragon|Head`) when two parts share one.
- Commands that make a mesh return `[transform, node]`; take `[0]`. `polyCBoolOp` and `polyUnite`
  give a new object, take no name (`cmds.rename` it) and leave empty groups of the old ones.
- Numbers of faces and edges change with every cut. Choose by place or angle, not by number.
- History makes a scene slow and a later edit surprising: `delete(constructionHistory=True)` before
  you bind a skin, never after, for it takes the skin away as well.
- Freeze transforms before you bind and before you export; negative scales turn faces inside out.
- `polyReduce` without `version=1` is the old, worse way. `polySmooth` makes four times the faces.
- Blender hides back faces only if told; Roblox does it always unless `DoubleSided` is on.
- A skill's Python file that imports `bpy` cannot run in Maya. Read it, then write the Maya script.
