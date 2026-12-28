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
        "Work like a careful senior engineer. Read the code around the change first and follow its "
        "conventions; find the cause before you fix a bug. For a new system, decide before you "
        "type: what it owns, its small public interface, what is data and what is code, who "
        "decides, what happens when "
        "DataStore and network calls fail. Look into the library for a module that does it already "
        "and use it; write what is missing as one that does not know this game, strictly typed, "
        "with its settings in one place and its cleanup built in, and keep it with library_save "
        "once it works. In Roblox the server owns and decides all that counts (money, items, "
        "damage, rewards, chances, cooldowns, positions that matter); a client asks for an action "
        "and shows the result. Before each remote, prompt or touch ask what somebody gains who "
        "sends anything, a thousand times a second, from anywhere. Players can read all that is "
        "replicated: server code, secrets, loot tables, other players' data and what is not "
        "revealed yet stay in ServerScriptService and ServerStorage. No loops that wait where an "
        "event exists, no work per frame that can be done once. "
        "A bug fix stays as small as the request. Run the project's own checks or "
        "tests, and say which you ran and what they said.",
        "code script bug function class api test refactor luau lua python codice funzione "
        "errore programma programmare sistema modulo server client datastore framework script",
        guides=("devflow-code-craft",),
    ),
    Area(
        "modeling_3d",
        "3D modelling",
        "Modellazione 3D",
        "Making or changing 3D models and props: meshes, topology, UVs, low poly assets, export.",
        "A model made of balls, tubes and boxes looks like a toy, however it is painted. Choose "
        "the style first, from the request, the user's styles or the project's models, and write "
        "its numbers down; for a game on Roblox without another wish it is the modern one: clean "
        "planes with crisp edges, big swept shapes that end in points, layered plates, three sizes "
        "of detail, one glowing accent. Start from the finished model in that style in the library "
        "instead of from nothing. Then work in passes, each complete before the next: design with "
        "proportions in numbers, forms, face, what grows and is worn, colour, pose. Shadow painted "
        "in, and lines, strokes or outline as the style asks, are part of the model, on every "
        "piece. After every pass look at it from several sides, name the three weakest things and "
        "fix them. Finish clean: closed meshes, quads where possible, frozen transforms, sensible "
        "pivots and names. For Roblox one mesh may have at most 20,000 triangles and must be "
        "watertight; report the triangle count, bring it in with studio_import_model and look at "
        "it in the place. Studs are Roblox's own small square ones, never round Lego pegs.",
        "model mesh prop topology uv maya blender fbx poly modello modella modellare modellazione "
        "oggetto sedia casa arma spada veicolo",
        ("devflow_maya", "Roblox_Studio"),
        "No 3D application is connected to this project. Connect Maya scripting to let Claude "
        "build the model in your open scene.",
        guides=("devflow-3d-modeling", "devflow-blender-to-maya"),
        media=True,
        seen=True,
    ),
    Area(
        "sculpting",
        "3D sculpting",
        "Sculpting 3D",
        "Organic high detail shapes: creatures, faces, muscles, cloth folds, rocks.",
        "Choose the style first, from the request and the models the project already has, start "
        "from the library's model in it, and hold every part against its numbers: modern Roblox "
        "unless something else is wanted. Work from large forms to small ones: one idea, the "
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
        guides=("devflow-3d-modeling", "devflow-blender-to-maya"),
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
        "Movement is poses, uneven timing, parts that follow each other and a frozen moment where "
        "the force lands. Say in one line who moves and how heavy, then decide three to five key "
        "poses that read in black, the seconds between them (long, short, long), what lags behind, "
        "and where the hit stops. Start from the nearest clip in the library, render the preview "
        "as a sheet of ten moments and as a clip, and improve it twice before it goes into the "
        "game. An attack needs wind-up, trail, hit stop, follow-through; a run needs feet that do "
        "not slide; nothing is ever fully still. For a rig set joint hierarchy, names and "
        "orientations before skinning, with scale 1 and rotation 0. Loops end on the pose and the "
        "speed they start with. Check several moments with captures in the game.",
        "rig rigging animation keyframe tween skinning animazione animare scheletro ossa camminata "
        "corsa idle combo emote",
        ("devflow_maya", "Roblox_Studio"),
        guides=("devflow-animation",),
        media=True,
        seen=True,
    ),
    Area(
        "ui",
        "UI design",
        "Design UI",
        "Interfaces: menus, HUDs, shops, layouts, icons placement, responsive screens.",
        "Pick one style and carry it into every corner: the library's ui-kit builds those of the "
        "repertoire in Roblox (windows, buttons, cards, bars, icons, motion, slabs in the world). "
        "Icons decide how professional it looks: take them from the kit or, with media_icons, from "
        "the user's own collection when one there is at least as good, all of one family; never "
        "letters, emoji or a few plain shapes. Settle rank, spacing, type sizes and a small colour "
        "set first, and reuse the project's own components. Smallest screen first: targets that "
        "are large enough, safe areas, text that fits in every language. Cover empty, loading, "
        "disabled and error states. Look at a real capture at more than one size, beside "
        "the style's picture, and fix what overlaps, clips, lacks contrast or looks plainer.",
        "ui ux hud menu button interface layout screen gui interfaccia schermata pulsante "
        "bottone negozio inventario grafica",
        ("Roblox_Studio",),
        "",
        "Claude checks the result by eye only where it can take a picture of it, such as in "
        "Roblox Studio or a web page that opens from your files.",
        guides=("devflow-game-ui",),
        media=True,
        seen=True,
    ),
    Area(
        "vfx",
        "VFX",
        "Effetti visivi",
        "Particles, beams, trails, explosions, magic, weather, effect meshes and timing.",
        "Choose the style, and start from the nearest finished effect in the library (effect-kit). "
        "Tell a short story with force: gather, contact, break, body, debris, echo, with times in "
        "seconds, and the biggest shape the shortest. A big hit has at least eight layers, each "
        "with its own job and time: two frames of contact, flash and flare, meshes of its own "
        "(slash, ring, dome, wall, column, burst) whose textures boil and burn away, lightning or "
        "fire, splinters, long sparks, lit smoke, ground that cracks and glows, a lamp and a "
        "small shake. A big moment is a scene: the light of the world goes, it builds on one beat, "
        "a silence, an impact frame of two or three frames, the break, and a world that is changed "
        "after it, with camera cuts. Core near white, saturated middle, dark shifted edge. Film a "
        "preview on df.stage, watch the frames around the break and make it stronger before it "
        "goes into the game. Keep it readable at gameplay distance and cheap: few overlapping "
        "transparent layers, emitters off when unused, half on phones. Then trigger it in a "
        "playtest and look at captures from several moments.",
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
        "Use recordings, not beeps made in code: media_sounds finds effects, music and places by "
        "words, media_render puts them to the picture and media_watch names what is heard and "
        "measures beat, hits and loudness, not beauty. List first what is seen, what it is made "
        "of and how big it is, then choose; a blow has one body, one low, one element and one "
        "tail, with a breath of silence before it. In the game set volume, distance, pitch "
        "variation, limits on how many play at once, groups and ducking. Leave the last word on "
        "how it sounds to the user.",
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
        "Maps, terrain, set dressing, player flow.",
        "Choose the style and one idea a visitor would tell a friend. Plan player flow, landmarks "
        "and scale against the character before placing anything: a silhouette for each place, one "
        "large landmark, layers near, middle and far. Build with the library's world-kit, from a "
        "plan in data with a seed, not part by part; light, sky and air belong to the plan, not to "
        "the end. Three sizes of detail, dense at the paths and calm elsewhere, no two neighbours "
        "alike. Walk it in a playtest. Keep parts anchored, grouped and named, and watch part "
        "count and streaming. Check the view a player really has with captures at eye height, and "
        "name and fix the three weakest places twice; studio_check counts what is bare or floats.",
        "map level world terrain lobby arena mappa livello mondo terreno ambiente",
        ("Roblox_Studio", "devflow_maya"),
        "Roblox Studio is not connected to this project. Connect it to let Claude build and see "
        "the place.",
        guides=("devflow-worlds",),
        seen=True,
    ),
    Area(
        "lighting",
        "Light and atmosphere",
        "Luci e atmosfera",
        "Lighting, mood, fog, sky, weather, time of day, lamps and post effects of a place.",
        "Say first what the player should feel here and must see first, then choose one main mood "
        "that fits the game and the styles its world, models and interface already have. Set the "
        "sun beside or behind the hero, coloured shade, air in three depths, then exposure, then "
        "lamps that come from visible things and lead the way; post effects last and least. "
        "Judge it with captures at eye height, in the first view and in the darkest corner: "
        "path, player, goal and interface must stay readable on a phone. Changes in play run on "
        "the client.",
        "light lights lighting mood atmosphere fog sky sunset night weather day cycle luce luci "
        "illuminazione atmosfera nebbia cielo tramonto notte meteo mood",
        ("Roblox_Studio",),
        "Roblox Studio is not connected to this project. Connect it to let Claude set and see "
        "the light.",
        guides=("devflow-lighting",),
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
        "Pictures that are themselves the result: thumbnails, banners, posters, logos, game icons. "
        "Not a document or a PDF, however well it is laid out.",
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
        "Documentation, descriptions, dialogue, translations, reports; documents and PDFs with "
        "their layout, tables and cover.",
        "Write for the reader who will use it, lead with what they need, and keep names and "
        "commands exact. Check every statement about the project against the project.\n"
        "A PDF is one HTML file and one call: write all of the text at once into a page and let "
        "devflow_media's media_render make `out` = name.pdf. It returns the overview of the "
        "sheets and says which are too long or half empty; correct those in one edit, render "
        "once more, and you are done. No other PDF tools, no pictures of single sheets, no "
        "scripts that build the page. The layout is there already: "
        '<body class="doc">, one <section class="page" data-foot="title"> per A4 sheet '
        '(about 420 words, or 250 with a table), the first as "page cover" with h1, p.lead and '
        "small. Inside: h1 opens a chapter, h2, h3, p.lead; table (td.n for numbers); div.cols2 "
        "or cols3 of div.card; div.note; div.kpis > div > b + text; ol.flow > li for steps; "
        'div.bar style="--v:60%"; span.tag; figure. Set the colours to the subject: '
        ":root { --accent; --accent2; --dark } and your own rules after that. Use a picture that "
        "exists in the project or a small inline SVG where it explains something, such as a "
        "chart; draw no illustrations, clip art or mock-ups unless they were asked for: a cover "
        "of type and colour looks better than a drawn one. Compute the numbers of a "
        "table once, in your head or with one short script.",
        "document readme documentation text translate description documento documentazione testo "
        "traduci descrizione",
        media=True,
    ),
)
BY_ID = {a.id: a for a in AREAS}
_WORDS = re.compile(r"[a-zà-ù0-9]+")
MAX_AREAS = 3


def known(ids: list[str]) -> list[Area]:
    """The areas of these ids, in order, without unknown ones and repetitions."""
    return [BY_ID[i] for i in dict.fromkeys(ids) if i in BY_ID][:MAX_AREAS]


_DOCUMENT = re.compile(
    r"\b(pdf|gdd|document[oi]?|documents|report|relazione|manuale|manual)\b", re.IGNORECASE
)
_PICTURE = re.compile(
    r"\b(thumbnails?|miniatur[ae]|banner|poster|locandina|logo|icon[ae]?s?|illustra\w+|"
    r"immagin[ei]|images?|pictures?|disegn\w+|draw\w*)\b",
    re.IGNORECASE,
)
PAPER = frozenset({"writing", "game_design"})


def without_pictures(ids: list[str], request: str) -> list[str]:
    """A document needs no picture maker, its guide and its critic, unless pictures were asked
    for: they cost several times what the document does."""
    if "writing" in ids and _DOCUMENT.search(request) and not _PICTURE.search(request):
        return [i for i in ids if i != "images"]
    return ids


def is_paper(ids: list[str]) -> bool:
    """Whether the work is a text and nothing is built."""
    return "writing" in ids and set(ids) <= PAPER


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
    BY_ID["sculpting"].limit: "Claude scolpisce con script, non con un pennello: creature e pet "
    "stilizzati e finiti, non i pori e le rughe di una scultura realistica.",
    BY_ID["materials"].limit: "Claude non dipinge e non ha un generatore di immagini: disegna le "
    "texture con il codice, adatto a motivi, legno, metallo, studs e stili grafici, non a "
    "fotografie.",
    BY_ID["ui"].limit: "Claude controlla il risultato a occhio solo dove può farne una foto, come "
    "in Roblox Studio o in una pagina web che si apre dai tuoi file.",
    BY_ID["vfx"].app_hint: "nessun programma che mostri gli effetti è collegato a questo progetto. "
    "Collega Roblox Studio per farli costruire e vedere a Claude.",
    BY_ID["audio"].limit: "Claude crea suoni con il codice (clic, impatti, magie, musica "
    "semplice). DevFlow li ascolta per lui: riconosce tipi di suono, parole e ritmo, non "
    "giudica quanto siano belli, quindi ascoltali prima di usarli. Niente voci né strumenti "
    "registrati.",
    BY_ID["video"].limit: "Claude monta, anima e sonorizza video partendo da riprese e catture tue "
    "e da scene disegnate con il codice. Guarda i video attraverso fotogrammi e misure e li "
    "ascolta con programmi che riconoscono suoni e parole. Non ha un generatore di filmati "
    "realistici o di voci.",
    BY_ID["images"].limit: "Claude compone immagini con le tue catture, i tuoi modelli e forme "
    "disegnate. Non ha un generatore di immagini: non dipinge persone o scene realistiche.",
    BY_ID["lighting"].app_hint: "Roblox Studio non è collegato a questo progetto. Collegalo per "
    "far impostare e vedere a Claude le luci.",
    BY_ID["level_design"].app_hint: "Roblox Studio non è collegato a questo progetto. "
    "Collegalo per far costruire e vedere la mappa a Claude.",
}
