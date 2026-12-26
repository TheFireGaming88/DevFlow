"""A scout walker in the science fiction hard surface style; 5.5 units tall, facing +z.

Runs inside Maya through DevFlow's maya_run_script (``shapes`` and ``FOLDER`` are there).
What makes the style: large calm shells against dense dark mechanics, bevelled edges, panel
gaps, joints that could work, two colours and one signal colour, lights that mean something.
"""

shapes.begin("Walker")  # takes away what the last run of this script left
SHELL, ACCENT, FRAME, LIGHT = "#e9ecf2", "#ff6a1f", "#2a2e3a", "#38d8ff"
SIZE = 1536

# fmt: off
hard = {"smooth": 2, "crisp": 1}
hull = [(0, 1), (0.55, 1), (1, 0.45), (1, -0.35), (0.6, -1), (0, -1)]


def shell(name, sections, outline=hull, **more):
    shapes.form(name, outline, [{"at": p, "size": s, "sharp": True} for p, s in sections], sharp="all", **{**hard, **more})


def drum(name, at, axis, radius, wide, up=(0, 1, 0)):
    """A joint: a bevelled drum with a dark ring and a cap."""
    ring = [(math.sin(i * math.pi / 8), math.cos(i * math.pi / 8)) for i in range(16)]
    a = shapes._unit(axis)
    spots = [(-1, 0.86), (-0.86, 1), (-0.3, 1), (-0.22, 0.88), (0.22, 0.88), (0.3, 1), (0.86, 1), (1, 0.86)]
    shapes.form(name, ring, [{"at": shapes._add(at, a, t * wide / 2), "size": radius * r, "sharp": True} for t, r in spots],
        sharp=(), smooth=1, crisp=1, up=up, whole=True)


# --- body: a wedge of a cockpit with a visor, engine block behind ---
shell("Hull_top", [((0, 4.3, -1.0), (0.7, 0.3)), ((0, 4.42, -0.5), (0.95, 0.46)), ((0, 4.36, 0.4), (0.92, 0.44)), ((0, 4.12, 1.2), (0.55, 0.22)), ((0, 4.04, 1.4), (0.4, 0.1))])
shell("Hull_low", [((0, 3.66, -0.9), (0.6, 0.24)), ((0, 3.6, -0.3), (0.76, 0.3)), ((0, 3.66, 0.6), (0.72, 0.26)), ((0, 3.84, 1.2), (0.42, 0.1))])
shell("Core", [((0, 3.98, -0.95), (0.62, 0.3)), ((0, 3.98, 0.9), (0.66, 0.22)), ((0, 4.0, 1.15), (0.44, 0.12))])
shapes.blade("Visor", [(-0.97, 4.16, 0.5), (-0.62, 4.1, 1.14), (0, 4.07, 1.46), (0.62, 4.1, 1.14), (0.97, 4.16, 0.5)], [0.05, 0.12, 0.14, 0.12, 0.05], 0.4, up=(0, 0.15, 1), edge=0.4, smooth=2, crisp=1)
shell("Engine", [((0, 4.1, -1.75), (0.5, 0.42)), ((0, 4.12, -1.5), (0.6, 0.5)), ((0, 4.12, -0.95), (0.6, 0.46))])
for i, x in enumerate((-0.27, 0.27)):
    ring = [(math.sin(k * math.pi / 8), math.cos(k * math.pi / 8)) for k in range(16)]
    shapes.form("Nozzle%d" % i, ring, [{"at": (x, 4.1, z), "size": r, "sharp": True} for z, r in ((-1.6, 0.17), (-1.78, 0.22), (-1.98, 0.2), (-1.98, 0.15), (-1.82, 0.12))], sharp=(), smooth=1, crisp=1, whole=True)
    shapes.make("Burn%d" % i, shapes.ball_mesh((0.13, 0.13, 0.05), 2), at=(x, 4.1, -1.86))
shell("Fin", [((0, 4.78, -1.0), (0.05, 0.1)), ((0, 5.0, -1.25), (0.045, 0.32)), ((0, 5.3, -1.6), (0.03, 0.12))], up=(0, 1, 0.6))
for i in range(4):
    shell("Vent%d" % i, [((-0.34, 4.86, -0.72 + i * 0.17), (0.05, 0.035)), ((0.34, 4.86, -0.72 + i * 0.17), (0.05, 0.035))], up=(0, 1, 0), smooth=1)
shapes.form("Antenna", hull, [((0.62, 4.75, -0.7), 0.03), ((0.7, 5.5, -1.0), 0.012)], smooth=1)
shapes.make("Beacon", shapes.ball_mesh(0.05, 2), at=(0.7, 5.52, -1.0))

# --- side pods: a turned cannon on the left, a sensor on the right ---
for side, name in ((1, "L"), (-1, "R")):
    drum("Shoulder_" + name, (side * 1.02, 4.12, -0.1), (1, 0, 0), 0.3, 0.42)
    shell("Pod_" + name, [((side * 1.42, 4.1, -0.75), (0.2, 0.24)), ((side * 1.46, 4.12, -0.55), (0.28, 0.34)), ((side * 1.46, 4.12, 0.25), (0.28, 0.34)), ((side * 1.42, 4.08, 0.55), (0.2, 0.22))])
    shell("Panel_" + name, [((side * 1.74, 4.14, -0.5), (0.03, 0.2)), ((side * 1.77, 4.14, -0.35), (0.04, 0.26)), ((side * 1.77, 4.14, 0.1), (0.04, 0.26)), ((side * 1.74, 4.14, 0.25), (0.03, 0.2))])
ring = [(math.sin(k * math.pi / 8), math.cos(k * math.pi / 8)) for k in range(16)]
barrel = ((0.5, 0.17), (0.72, 0.17), (0.74, 0.12), (1.1, 0.12), (1.12, 0.15), (1.2, 0.15), (1.22, 0.11), (1.6, 0.11), (1.62, 0.16), (1.86, 0.16), (1.86, 0.1), (1.7, 0.09))
shapes.form("Barrel", ring, [{"at": (1.42, 4.06, z), "size": r, "sharp": True} for z, r in barrel], sharp=(), smooth=1, crisp=1, whole=True)
shapes.form("Lens_ring", ring, [{"at": (-1.42, 4.08, z), "size": r, "sharp": True} for z, r in ((0.5, 0.2), (0.7, 0.24), (0.78, 0.22), (0.78, 0.17), (0.7, 0.15))], sharp=(), smooth=1, crisp=1, whole=True)
shapes.make("Lens", shapes.ball_mesh((0.155, 0.155, 0.08), 3), at=(-1.42, 4.08, 0.7))

# --- legs: bent back like a bird, with pistons ---
shell("Pelvis", [((-0.6, 3.22, -0.1), (0.24, 0.2)), ((0, 3.2, -0.1), (0.36, 0.26)), ((0.6, 3.22, -0.1), (0.24, 0.2))], up=(0, 1, 0))
drum("Waist", (0, 3.42, -0.1), (0, 1, 0), 0.3, 0.3, up=(0, 0, 1))
drum("Hip_L", (0.78, 3.2, -0.1), (1, 0, 0), 0.34, 0.36)
bone = [(0, 1), (0.8, 0.8), (1, 0), (0.8, -0.8), (0, -1)]
shell("Thigh_frame_L", [((0.84, 3.2, -0.1), (0.13, 0.2)), ((0.88, 2.36, 0.72), (0.11, 0.15))], bone, up=(1, 0, 0), smooth=1)
shell("Thigh_L", [((0.96, 3.24, 0.08), (0.24, 0.24)), ((1.0, 2.98, 0.34), (0.27, 0.32)), ((0.98, 2.6, 0.66), (0.2, 0.22))], up=(1, 0, 0))
drum("Knee_L", (0.88, 2.3, 0.78), (1, 0, 0), 0.24, 0.42)
shell("Shin_frame_L", [((0.88, 2.3, 0.78), (0.11, 0.15)), ((0.92, 0.95, -0.5), (0.09, 0.12))], bone, up=(1, 0, 0), smooth=1)
shell("Shin_L", [((0.96, 2.2, 0.6), (0.19, 0.18)), ((1.0, 1.85, 0.34), (0.24, 0.27)), ((0.99, 1.25, -0.2), (0.16, 0.18))], up=(1, 0, 0))
shapes.form("Piston_L", ring, [((0.88, 3.0, -0.36), 0.075), ((0.9, 2.1, -0.32), 0.075), ((0.9, 2.08, -0.32), 0.04), ((0.92, 1.3, -0.2), 0.04)], sharp=(), smooth=0, whole=True)
drum("Ankle_L", (0.92, 0.9, -0.55), (1, 0, 0), 0.19, 0.36)
shell("Foot_frame_L", [((0.93, 0.9, -0.55), (0.1, 0.13)), ((0.96, 0.3, 0.05), (0.13, 0.13))], bone, up=(1, 0, 0), smooth=1)
foot = [(0, 1), (0.7, 0.8), (1, -0.2), (1, -1), (0, -1)]
shell("Foot_L", [((0.96, 0.2, -0.35), (0.2, 0.14)), ((0.96, 0.24, 0.05), (0.32, 0.22)), ((0.96, 0.18, 0.4), (0.34, 0.16))], foot)
for toe, x in enumerate((0.76, 1.16)):
    shell("Toe%d_L" % toe, [((x, 0.15, 0.36), (0.13, 0.14)), ((x + (x - 0.96) * 0.3, 0.12, 0.78), (0.12, 0.11)), ((x + (x - 0.96) * 0.5, 0.05, 1.0), (0.05, 0.04))], foot)
shell("Heel_L", [((0.96, 0.18, -0.3), (0.1, 0.1)), ((0.96, 0.08, -0.75), (0.06, 0.05))], foot)
for name in [n for n in cmds.ls("*_L", type="transform") if n not in ("Shoulder_L", "Pod_L", "Panel_L")]:
    shapes.mirror(name, name[:-1] + "R")
# fmt: on

line = {"edge": 1, "colour": "#ffffff", "amount": 0.5}
gap = {"hollow": 1.2, "colour": "#141722", "amount": 0.8}
wear = {"spots": 0.7, "cover": 0.24, "soft": 0.4, "colour": "#b9c0d2", "amount": 0.5}


def panel(*lines, wide=0.014):
    return {"strokes": lines, "radius": wide, "taper": 0, "soft": 0.2, "colour": "#3a4052", "mirror": True}


seams = panel(
    [(0.0, 4.88, -0.3), (0.5, 4.86, -0.3), (0.92, 4.62, -0.3), (0.96, 4.2, -0.3)],
    [(0.42, 4.9, -0.3), (0.38, 4.82, 0.4), (0.24, 4.36, 1.2)],
    [(0.93, 4.6, 0.1), (0.6, 4.86, 0.1), (0.42, 4.88, 0.1)],
)
white = [{"colours": ["#b4bccf", SHELL, "#ffffff"]}, wear, {"rough": 0.38}, gap, line]
signal = [{"colours": ["#c23c10", ACCENT, "#ff9a4a"], "each": True}, {"rough": 0.36}, gap, {**line, "colour": "#ffd8b8"}]
frame = [{"colours": ["#171a24", FRAME, "#474d60"], "metal": 0.7, "rough": 0.42}, {**line, "colour": "#8f98b4", "amount": 0.7}]
chevron = {"colour": ACCENT, "at": (0, 4.6, -0.75), "radius": (2, 1, 0.2), "soft": 0.02}
names = shapes.paint(
    {
        "Hull_top": [*white, chevron, seams], "Hull_low": white, "Core": frame, "Engine": frame, "Nozzle?": frame, "Vent?": frame, "Fin": signal, "Antenna": frame,
        "Shoulder_?": frame, "Pod_?": white, "Panel_?": signal, "Barrel": frame, "Lens_ring": frame, "Pelvis": white, "Waist": frame, "Hip_?": frame,
        "*_frame_?": frame, "Thigh_?": white, "Knee_?": [*frame, {"colour": ACCENT, "facing": (1, 0, 0), "amount": 0.9}], "Shin_?": [*white, {"colour": ACCENT, "at": (1, 2.05, 0.5), "radius": (0.6, 0.14, 0.6), "soft": 0.02, "mirror": True}],
        "Piston_?": [{"colour": "#c9d0dd", "metal": 0.9, "rough": 0.25}], "Ankle_?": frame, "Foot_?": white, "Toe*": white, "Heel_?": frame,
        "Visor": {"colours": ["#0a5a9a", LIGHT, "#d8fbff"], "glow": 0.75}, "Burn?": {"colour": "#8ff0ff", "glow": 1}, "Lens": {"colours": ["#0a5a9a", LIGHT], "glow": 0.8}, "Beacon": {"colour": "#ff3b2a", "glow": 1},
    },
    FOLDER + "/walker.png", "Walker", SIZE, shade=0.7, shadow=(0.24, 0.27, 0.4), roughness=0.5, triangles=6000,
)  # fmt: skip
result = shapes.save(names, FOLDER + "/walker.obj")
