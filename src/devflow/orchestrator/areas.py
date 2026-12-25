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
    guides: tuple[str, ...] = ()  # DevFlow's own for it, in devflow/guides
    media: bool = False  # the work can use devflow_media: pictures, video, sound
    seen: bool = False  # the result is looked at, so a critic looks at it too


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
        "A model made of balls, tubes and boxes looks like a toy, however it is painted. Choose "
        "the style first and write its numbers down; for a game on Roblox without another wish it "
        "is the modern one: clean planes with crisp edges, big swept shapes that end in points, "
        "layered plates, three sizes of detail, one glowing accent. Then work in passes, each "
        "complete before the next: design with proportions in numbers, forms, face, what grows "
        "and is worn, colour with a light line on every edge, pose. After every pass look at it "
        "from several sides, name the three weakest things and fix them. Detail is dense where "
        "the eye goes and calm elsewhere. Finish clean: closed meshes, quads where possible, "
        "frozen transforms, sensible pivots and names. For Roblox one mesh may have at most "
        "20,000 triangles and must be watertight; report the triangle count.",
        "model mesh prop topology uv maya blender fbx poly modello modella modellare modellazione "
        "oggetto sedia casa arma spada veicolo",
        ("devflow_maya", "Roblox_Studio"),
        "No 3D application is connected to this project. Connect Maya scripting to let Claude "
        "build the model in your open scene.",
        guides=("devflow-3d-modeling",),
        media=True,
        seen=True,
    ),
    Area(
        "sculpting",
        "3D sculpting",
        "Sculpting 3D",
        "Organic high detail shapes: creatures, faces, muscles, cloth folds, rocks.",
        "Choose the style first, from the request and the models the project already has, and "
        "hold every part against its numbers: modern Roblox unless something else is wanted, cute "
        "or realistic only when asked. Work from large forms to small ones: one idea, the "
        "direction everything sweeps in, proportions; then head, chest and limbs as forms with a "
        "top, a side and an under plane, thick and thin in turn, never balls or even tubes; then "
        "horns, mane, claws, wings and armour as blades and plates in layers, in sizes that "
        "differ. The face decides: a heavy brow over the eye. Then paint: a gradient on every "
        "piece, light on every edge, one glowing accent; then a pose. Compare from the same "
        "angle after each stage and fix the weakest three things.",
        "sculpt sculpting organic creature muscle face scolpire scultura creatura muscoli volto "
        "organico",
        ("devflow_maya",),
        "No 3D application is connected to this project. Connect Maya scripting to let Claude "
        "work in your open scene.",
        "Claude sculpts with scripts, not with a brush: finished stylised creatures and pets, "
        "not the pores and wrinkles of a realistic sculpture.",
        guides=("devflow-3d-modeling",),
        seen=True,
    ),
    Area(
        "materials",
        "Textures and materials",
        "Texture e materiali",
        "Surfaces: colour gradients and palettes, PBR materials, texture setup, shading, baking.",
        "Colour a model with shapes.paint: gradients of three or four steps that shift in hue on "
        "every piece, darker hollows, a light line on the edges, roughness and metal by layer, one "
        "accent. Decide what the surface is made of and how worn "
        "it is before setting values. Keep "
        "metalness at 0 or 1 except in transitions, and vary roughness. A texture you draw with "
        "media_render must tile without a visible seam and hold up at the distance it is seen "
        "from: look at it repeated two by two. Check the material under more than one light "
        "with a capture. Roblox takes textures up to 4096 by 4096 "
        "pixels and only OpenGL tangent space normal maps; use the smallest size that holds up.",
        "texture material shader pbr roughness normal materiale materiali superficie",
        ("devflow_maya", "Roblox_Studio"),
        "",
        "Claude does not paint and has no image generator: it draws textures with code, which "
        "suits gradients, patterns, wood, metal, studs and stylised looks, not photographs.",
        guides=("devflow-3d-modeling", "devflow-image-design"),
        media=True,
        seen=True,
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
        seen=True,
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
        "Claude checks the result by eye only where it can take a picture of it, such as in "
        "Roblox Studio or a web page that opens from your files.",
        media=True,
        seen=True,
    ),
    Area(
        "vfx",
        "VFX",
        "Effetti visivi",
        "Particles, beams, trails, explosions, magic, weather, effect meshes and timing.",
        "Tell a short story with force: gather, contact, break, body, debris, echo, with times in "
        "seconds, and the biggest shape the shortest. A big hit has at least eight layers, each "
        "with its own job and time: two frames of contact, flash and flare, meshes of its own "
        "(slash, ring, dome, wall, column, burst) whose textures boil and burn away, lightning or "
        "fire, splinters, long sparks, lit smoke, ground that cracks and glows, a lamp and a "
        "small shake. Core near white, saturated middle, dark shifted edge. Film a preview on "
        "df.stage, watch the frames around the break and make it stronger before it goes into the "
        "game. Keep it readable at gameplay distance and cheap: few overlapping transparent "
        "layers, emitters off when unused, half on phones. Then trigger it in a playtest and look "
        "at captures from several moments.",
        "vfx particle effect explosion trail beam magic smoke fire effetto effetti particelle "
        "esplosione fumo fuoco magia scia",
        ("Roblox_Studio", "devflow_maya"),
        "No application that shows effects is connected to this project. Connect Roblox Studio "
        "to let Claude build and see them.",
        guides=("devflow-vfx",),
        media=True,
        seen=True,
    ),
    Area(
        "audio",
        "Sound and SFX",
        "Suoni ed effetti sonori",
        "Sound effects, music, mixing, audio code.",
        "You can make sound with code through media_render and listen with media_watch: it "
        "names what is heard and measures beat, hits and loudness, not beauty. Build an effect "
        "from a before, a hit, a body and an after, each layer in a range of its own (crack, "
        "weight, sub, character, room), never a lone beep; vary repeated ones, and check that it "
        "is recognised as what it should be. In the game set volume, distance, pitch variation, "
        "limits on how many play at once, groups and ducking. Say which sounds a recording would "
        "do better, and leave the last word on how it sounds to the user.",
        "sound sfx audio music mixing suono suoni musica effetto sonoro volume",
        ("Roblox_Studio",),
        "",
        "Claude makes sounds with code (clicks, impacts, magic, simple music). DevFlow listens "
        "for it: it recognises kinds of sound, words and rhythm, but does not judge how good it "
        "sounds, so listen before you use them. No voices and no recorded instruments.",
        guides=("devflow-sound-design",),
        media=True,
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
        seen=True,
    ),
    Area(
        "video",
        "Video direction",
        "Regia video",
        "Making videos: trailers, teasers, short clips, intros, montage, motion graphics.",
        "You are the director: decide first who watches, where, for how long, and the one thing "
        "they should feel or do at the end. The hook comes before everything: write down five "
        "really different ones, choose the one that stops a stranger with the sound off within "
        "the first second, and build and watch those first three seconds before the rest. A "
        "hook is a promise: raise it shot by shot, turn it, and keep it with the biggest moment "
        "of the video, then ask for one thing. Every shot has a reason for the viewer to stay "
        "for the next. Use the user's own footage, captures and pictures before drawn scenes, "
        "and cut on movement or on the beat. Watch the finished file with media_watch and fix "
        "what is weak before you answer.",
        "video trailer teaser clip montage montaggio intro outro reel reels short shorts tiktok "
        "youtube filmato regia regista spot cinematic",
        (),
        "",
        "Claude cuts, animates and scores videos from your footage, captures and its own drawn "
        "scenes. It watches videos through frames and measurements and hears them through "
        "programs that recognise sounds and words. It has no generator for realistic film or "
        "voices.",
        guides=("devflow-video-director", "devflow-watching"),
        media=True,
        seen=True,
    ),
    Area(
        "images",
        "Images and thumbnails",
        "Immagini e miniature",
        "Pictures to be looked at: thumbnails, covers, banners, posters, logos, game icons.",
        "Decide what a stranger must understand in one second, and build the picture around that "
        "one subject. Use the real thing in it, such as a capture of the game or a render of the "
        "model, cut out, large and well lit. Few words, huge, with strong contrast. Make two or "
        "three clearly different compositions small, compare them at the size they are seen at, "
        "and finish the best. Look at the final file before you answer.",
        "thumbnail miniatura miniature copertina cover banner logo poster locandina immagine "
        "immagini image picture icon icona",
        (),
        "",
        "Claude composes images from your captures, models and drawn shapes. It has no image "
        "generator: it does not paint realistic people or scenes.",
        guides=("devflow-image-design",),
        media=True,
        seen=True,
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
    BY_ID["materials"].limit: "Claude non dipinge e non ha un generatore di immagini: disegna le "
    "texture con il codice, adatto a motivi, legno, metallo, studs e stili grafici, non a "
    "fotografie.",
    BY_ID["ui"].limit: "Claude controlla il risultato a occhio solo dove può farne una foto, come "
    "in Roblox Studio o in una pagina web che si apre dai tuoi file.",
    BY_ID["vfx"].app_hint: "nessun programma che mostri gli effetti è collegato a questo progetto. "
    "Collega Roblox Studio per farli costruire e vedere a Claude.",
    BY_ID["audio"].limit: "Claude crea suoni con il codice (clic, impatti, magie, musica semplice) "
    "ma non può sentirli: ascoltali prima di usarli. Niente voci né strumenti registrati.",
    BY_ID["video"].limit: "Claude monta, anima e sonorizza video partendo da riprese e catture tue "
    "e da scene disegnate con il codice. Non ha un generatore di filmati realistici o di voci, e "
    "non può sentire l'audio.",
    BY_ID["images"].limit: "Claude compone immagini con le tue catture, i tuoi modelli e forme "
    "disegnate. Non ha un generatore di immagini: non dipinge persone o scene realistiche.",
    BY_ID["level_design"].app_hint: "Roblox Studio non è collegato a questo progetto. "
    "Collegalo per far costruire e vedere la mappa a Claude.",
}
