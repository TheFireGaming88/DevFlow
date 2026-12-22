"""The areas of work DevFlow tells apart, and how it asks for each to be done.

An area decides which published skills are looked for, what the model is told about
working and checking in that field, and which application should be connected. Limits
are stated as they are: a skill or an instruction does not give a model abilities it
does not have (spec 5.7).

Roblox figures: https://create.roblox.com/docs/art/modeling/specifications,
.../texture-specifications and .../effects/particle-emitters (read 2026-12-22).
"""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Area:
    id: str
    title: str
    title_it: str
    about: str  # what belongs here, for the model that sorts requests
    how: str  # told to the model that does the work
    words: str  # English and Italian words for the fallback without a model
    apps: tuple[str, ...] = ()  # MCP servers that make the work possible here
    app_hint: str = ""  # told to the user when none of them is connected
    limit: str = ""  # told to the user: what this area cannot do yet


AREAS: tuple[Area, ...] = (
    Area(
        "programming",
        "Programming",
        "Programmazione",
        "Code of any kind: gameplay scripts, Luau, tools, back end, bugs, refactoring, tests.",
        "Read the code around the change first and follow its conventions. Find the cause "
        "before you fix a bug. Keep the change as small as the request. Run the project's own "
        "checks or tests, and say which you ran and what they said. In Roblox, the server "
        "decides: never trust values sent by a client, and expect DataStore and network calls "
        "to fail.",
        "code script bug function class api test refactor luau lua python codice funzione "
        "errore programma programmare sistema modulo server client datastore",
    ),
    Area(
        "modeling_3d",
        "3D modelling",
        "Modellazione 3D",
        "Making or changing 3D models and props: meshes, topology, UVs, low poly assets, export.",
        "State the units and the real size, then block out the big shapes before details. Look "
        "at the result from several sides with a viewport capture after each stage and correct "
        "what looks wrong; do not trust numbers alone. Keep clean topology: quads where "
        "possible, no faces with more than four sides, no holes, no doubled vertices, normals "
        "outward. Name every object, freeze transforms, put pivots where the object rests or "
        "turns, delete construction history at the end, and give it UVs. For Roblox one mesh "
        "may have at most 20,000 triangles and must be watertight; report the triangle count.",
        "model mesh prop topology uv maya blender fbx poly modello modella modellare modellazione "
        "oggetto sedia casa arma spada veicolo",
        ("devflow_maya", "Roblox_Studio"),
        "No 3D application is connected to this project. Connect Maya scripting to let Claude "
        "build the model in your open scene.",
    ),
    Area(
        "sculpting",
        "3D sculpting",
        "Sculpting 3D",
        "Organic high detail shapes: creatures, faces, muscles, cloth folds, rocks.",
        "Work from large forms to small ones: proportions first, then secondary forms, then "
        "surface detail with displacement, noise or deformers. Compare with the reference from "
        "the same angle with a viewport capture after each stage. Say plainly how close the "
        "result is and what still needs a hand in a sculpting tool.",
        "sculpt sculpting organic creature muscle face scolpire scultura creatura muscoli volto "
        "organico",
        ("devflow_maya",),
        "No 3D application is connected to this project. Connect Maya scripting to let Claude "
        "work in your open scene.",
        "Claude shapes geometry with scripts, not with brush strokes: expect a solid base mesh "
        "with broad forms, not finished artistic detail.",
    ),
    Area(
        "materials",
        "Textures and materials",
        "Texture e materiali",
        "Surfaces: PBR materials, texture setup, shading, baking.",
        "Decide what the surface is made of and how worn it is before setting values. Keep "
        "metalness at 0 or 1 except in transitions, and vary roughness. Check the material "
        "under more than one light with a capture. Roblox takes textures up to 4096 by 4096 "
        "pixels and only OpenGL tangent space normal maps; use the smallest size that holds up.",
        "texture material shader pbr roughness normal materiale materiali superficie",
        ("devflow_maya", "Roblox_Studio"),
        "",
        "Claude does not paint or generate images: textures come from procedural nodes, code or "
        "files you have.",
    ),
    Area(
        "animation",
        "Rigging and animation",
        "Rig e animazione",
        "Skeletons, skinning, keyframes, tweens, animation controllers.",
        "Set the joint hierarchy, names and orientations before skinning, with scale 1 and "
        "rotation 0. Block key poses first, then timing, then easing and overlap. Check poses "
        "at several frames with captures, not only the first one. Loops must start and end on "
        "the same pose.",
        "rig rigging animation keyframe tween skinning animazione animare scheletro ossa camminata",
        ("devflow_maya", "Roblox_Studio"),
    ),
    Area(
        "ui",
        "UI design",
        "Design UI",
        "Interfaces: menus, HUDs, shops, layouts, icons placement, responsive screens.",
        "Settle hierarchy, spacing scale, type sizes and a small colour set before building, "
        "and reuse the project's own components. Design for the smallest screen first: sizes in "
        "scale with limits, touch targets that are large enough, safe areas, and text that "
        "stays readable. Cover empty, loading, disabled and error states. Look at a real "
        "capture at more than one size and fix what overlaps, clips or lacks contrast.",
        "ui ux hud menu button interface layout screen gui interfaccia schermata pulsante "
        "bottone negozio inventario grafica",
        ("Roblox_Studio",),
        "",
        "Claude checks the result by eye only where it can take a picture of it, such as through "
        "Roblox Studio.",
    ),
    Area(
        "vfx",
        "VFX",
        "Effetti visivi",
        "Particles, beams, trails, explosions, magic, weather, effect meshes and timing.",
        "Break the effect into parts: anticipation, main burst, secondary pieces, fade. Give "
        "each its own emitter, mesh or light, and tune timing before colour. Keep it readable "
        "at gameplay distance and cheap: few overlapping transparent layers, emitters off when "
        "unused, a low rate for mobile. In Roblox a particle lives at most 20 seconds, and "
        "flipbook textures use a 2x2, 4x4 or 8x8 grid. Trigger the effect in a playtest and "
        "look at captures from several moments.",
        "vfx particle effect explosion trail beam magic smoke fire effetto effetti particelle "
        "esplosione fumo fuoco magia scia",
        ("Roblox_Studio", "devflow_maya"),
        "No application that shows effects is connected to this project. Connect Roblox Studio "
        "to let Claude build and see them.",
    ),
    Area(
        "audio",
        "Sound and SFX",
        "Suoni ed effetti sonori",
        "Sound effects, music, mixing, audio code.",
        "You cannot hear or create sound. Do what code can do: find where sounds belong, set "
        "volume, distance, pitch variation, limits on how many play at once, groups and "
        "ducking, and list exactly which sounds are needed with length and character. Never "
        "say how something sounds.",
        "sound sfx audio music mixing suono suoni musica effetto sonoro volume",
        ("Roblox_Studio",),
        "",
        "Claude cannot create or hear audio. It can set up how sounds play and list the ones "
        "you need, or place sounds you already have.",
    ),
    Area(
        "level_design",
        "Level and world building",
        "Mappe e mondi",
        "Maps, terrain, lighting of a place, set dressing, player flow.",
        "Plan player flow, landmarks and scale against the character before placing anything. "
        "Block out with simple parts, walk it in a playtest, then dress it. Keep parts "
        "anchored, grouped and named, reuse assets, and watch part count and streaming. Check "
        "the view a player really has with captures at eye height.",
        "map level world terrain lighting lobby arena mappa livello mondo terreno illuminazione "
        "ambiente",
        ("Roblox_Studio", "devflow_maya"),
        "Roblox Studio is not connected to this project. Connect it to let Claude build and see "
        "the place.",
    ),
    Area(
        "game_design",
        "Game design",
        "Game design",
        "Rules, economy, progression, balance, monetisation, documents about the game.",
        "Name the player, the core loop and the goal of the change first. Put numbers in a "
        "table that can be tuned in one place, and show how they play out over time with a "
        "small calculation. Say which assumptions need a playtest.",
        "economy balance progression quest loop monetization design economia bilanciamento "
        "progressione missioni ricompense gioco idea",
    ),
    Area(
        "writing",
        "Writing and documents",
        "Testi e documenti",
        "Documentation, descriptions, dialogue, translations, reports.",
        "Write for the reader who will use it, lead with what they need, and keep names and "
        "commands exact. Check every statement about the project against the project.",
        "document readme documentation text translate description documento documentazione testo "
        "traduci descrizione",
    ),
)
BY_ID = {a.id: a for a in AREAS}
_WORDS = re.compile(r"[a-zà-ù0-9]+")
MAX_AREAS = 3


def known(ids: list[str]) -> list[Area]:
    """The areas of these ids, in order, without unknown ones and repetitions."""
    return [BY_ID[i] for i in dict.fromkeys(ids) if i in BY_ID][:MAX_AREAS]


def guess(text: str) -> list[str]:
    """The likely areas by plain words, for when no model can sort the request."""
    said = set(_WORDS.findall(text.lower()))
    counts = {a.id: len(said & set(a.words.split())) for a in AREAS}
    best = sorted((i for i, n in counts.items() if n), key=lambda i: -counts[i])
    return best[:2]


def programs_note(programs: list[str]) -> str:
    """What an unnamed game or model is most likely for, on this user's computer."""
    note = f"This user works with {' and '.join(programs)}."
    if "Roblox Studio" in programs:
        note += (
            " Where neither the request nor the project says which engine a game is for, "
            "take it to be a Roblox game."
        )
    if "Maya" in programs:
        note += " They make 3D models in Maya, unless the request names another program."
    return f"{note} Work that is neither a game nor a model, such as a web site, needs neither."


def section(areas: list[Area], programs: list[str] | None = None) -> str | None:
    """What the model that does the work is told about working in these areas."""
    if not areas:
        return None
    parts = [f"## {a.title}\n\n{a.how}" for a in areas]
    if programs:
        parts.insert(0, programs_note(programs))
    return "\n\n".join(["# How to work on this", *parts])


def notices(areas: list[Area], connected: set[str], *, italian: bool = False) -> list[str]:
    """What the user should know before the work: missing applications and limits."""
    out: list[str] = []
    for area in areas:
        title = area.title_it if italian else area.title
        if area.app_hint and not connected & set(area.apps):
            out.append(
                f"{title}: {_IT.get(area.app_hint, area.app_hint) if italian else area.app_hint}"
            )
        if area.limit:
            out.append(f"{title}: {_IT.get(area.limit, area.limit) if italian else area.limit}")
    return out


_IT = {
    BY_ID["modeling_3d"].app_hint: "nessun programma 3D è collegato a questo progetto. Collega "
    "lo scripting di Maya per far costruire il modello a Claude nella tua scena aperta.",
    BY_ID["sculpting"].app_hint: "nessun programma 3D è collegato a questo progetto. Collega lo "
    "scripting di Maya per far lavorare Claude nella tua scena aperta.",
    BY_ID["sculpting"].limit: "Claude modella la geometria con script, non a pennellate: "
    "aspettati una buona mesh di base con le forme principali, non il dettaglio artistico finito.",
    BY_ID["materials"].limit: "Claude non dipinge e non genera immagini: le texture nascono "
    "da nodi procedurali, codice o file che hai già.",
    BY_ID["ui"].limit: "Claude controlla il risultato a occhio solo dove può farne una foto, per "
    "esempio tramite Roblox Studio.",
    BY_ID["vfx"].app_hint: "nessun programma che mostri gli effetti è collegato a questo progetto. "
    "Collega Roblox Studio per farli costruire e vedere a Claude.",
    BY_ID["audio"].limit: "Claude non può creare né ascoltare audio. Può impostare come suonano i "
    "suoni ed elencare quelli che servono, oppure inserire quelli che hai già.",
    BY_ID["level_design"].app_hint: "Roblox Studio non è collegato a questo progetto. "
    "Collegalo per far costruire e vedere la mappa a Claude.",
}
