---
name: devflow-game-ui
description: Design and build game interfaces for Roblox that look commissioned - HUD, shop, inventory, menu, index, profile, buttons, icons, reward scenes, interfaces in 3D space - in nine ready styles (glossy simulator, neon glass, studded slab, editorial slant, torn ink, pixel fantasy, anime store, anime index, cosmic profile) or a new one, with motion, phone, gamepad and access built in. Load it for any UI, HUD, menu, button, icon or ScreenGui work.
---

# Interfaces that look commissioned

An interface looks expensive for four reasons: **one style carried into every corner, clear rank of sizes,
colour with matter in it (light, edge, texture), and motion that answers the hand**. It looks cheap when grey
rounded boxes, emoji and a default font stand in even rows.

**Start from the kit.** `library_get("ui-kit")` brings nine themes, every component, 61 icons, springs and
interfaces in the world. Never build a button, bar or window by hand that the kit has. Details of one style
(angles, strokes, colours, sizes): `styles.md` beside this file; read only the part of your style.

## 1. Choose

| The game is | Take | Its sign |
|---|---|---|
| simulator, tycoon, obby, pets | `glossy-simulator` | thick ink, studs in the colour, gloss |
| same, but as an object in the map | `studded-slab` | real thick block, cast letters |
| anime fighter, gacha | `anime-index`, `anime-store` | halftone, torn header; bolt, leaning cards |
| skills, profile, ranks at night | `cosmic-profile` | broken header, great stars, neon frame |
| shooter, sci-fi, premium shop | `neon-glass` | dark glass, cut corners, one lime button |
| squad, story, tactics | `editorial-slant` | white and ink sheets in perspective |
| boss fight, duel | `torn-ink` | brush stroke in the air, thin light |
| dungeon, medieval, horror | `pixel-fantasy` | bronze pixels, blackletter |

The user names a style, sends a picture or has a game already: that decides. Read the picture for shape of
corners, width of ink, lean, type, texture, light, and take the nearest theme with
`Themes.like(name, changes)`. Learn the style of a reference, never copy its pictures, names or logos. One game
has one style; HUD and shop differ in amount, not in kind.

Then **look before you build**: draw the kit's `pages/<theme>.html` (1440 x 1080, about 2 s in) and compare
your own screen with it at the end.

## 2. Plan in five lines

1. What the player decides on this screen, in one sentence. One **main** button serves it.
2. Rank: title 1, main thing 0.6, text 0.35 to 0.4 of the title size. Three sizes on a screen, four at most.
3. Zones on the 1280 x 720 board: money top left, menus at the left edge, offers right, hotbar low in the
   middle, life beside it. The middle belongs to the game. Free on phones: lower left (stick), lower right (jump).
4. Colours: 60 % base, 30 % second, 10 % accent. Green buys, red closes or warns, gold is money. Rarity has its
   own six colours and nothing else uses them.
5. What moves, and what the great moment is.

Grid: 8 units. Gap inside a group 8 to 12, between groups 20 to 28, edge of the screen 24. Cards in a row are
the same size; the one that matters is larger, not only brighter.

## 3. Depth: eight layers of a good button

From below: glow or shadow, **ink** (dark outline 3 to 5 units), **colour that falls** (22 % lighter above, 24 %
darker below), **texture** (studs, halftone, 15 to 35 %), **gloss** (two or three leaning bands, 14 to 24 %),
**lit edge** (2 to 4 units, lighter above), foot (5 to 7 units, dark), then icon and words with ink and a short
depth downwards. The kit's `plate` does it. Light always comes from above, slightly left. If a layer is not
seen at arm's length, leave it out: flat styles keep only shadow, colour and one texture.

Letters: outline 9 to 12 % of the size, depth 6 to 9 %; deeper only for one title. Never outline text below 14.
Icons fill 60 to 78 % of their tile, carry the same ink as the plate and may break its edge by 10 %.
**No emoji, ever**: the kit has 61 icons; draw missing ones in `pages/icons.js` in the same way.

## 4. Motion

Springs, not tweens: they can be interrupted. `f` swings a second, `z` damping.

| What | How | Numbers |
|---|---|---|
| window opens | pop, drop, slide, roll or wipe, as the theme says | f 2.1 to 2.8, z 0.5 to 0.7; rest under 0.6 s |
| cards follow | one after the other | 0.03 to 0.08 s apart, all in 0.5 s |
| window closes | the same way back, no overshoot | f 3.4, z 1, 0.2 s |
| hover, focus | 1.045, white wash 16 % | f 3.2, z 0.42 |
| press | 0.93 at once, springs back over | f 5, z 0.9, then f 3.2 |
| number changes | rolls 0.6 s, jumps to 1.16 | f 3, z 0.4 |
| bar falls | colour at once, white rest 0.25 s later | f 3.4 and f 2 |
| light runs over | one band across, main button only | 0.55 s, every 3 to 5 s |
| refused | `refuse()`: shakes sideways | 0.35 s, 10 units |
| reward | dark, flash, card from -14 degrees, rays, stars | 0.1, 0.5, 0.3 s; click ends it |
| pixel style | the same in 20 steps a second | z 1, no overshoot |

At rest almost nothing moves: at most one breathing thing on a screen. What the player does a hundred times a
minute (hotbar, hit numbers) is short and still.

**Sound is half of a press.** The kit plays recordings of the library item `sound-kit` by event: `ui-hover`,
`ui-click` (`ui-click-tech` for neon and ink, `ui-click-soft` for paper and pixels), `ui-open`, `ui-close`,
`ui-confirm`, `ui-notify`, `ui-coin`, `ui-tick`, `ui-reward`. You say the rest when the server has answered:
`ui.sound("buy")`, `"equip"`, `"levelup"`, `"rare"`; `button:refuse()` shakes and plays `ui-error`. Upload the .ogg
files that are used and give their ids: `UiKit.new({ sounds = { ["ui-click"] = "rbxassetid://..." } })`; without
an id it is silent. One sound for one act, hover far below press, never a synthesised beep. In a page:
`sounds([[1.2, "ui-click"], [1.3, "ui-buy", { db: -4 }]])` of `draw.js`, at the times of the picture.

## 5. In space

- **Slab** (`World.shop`): parts 1 to 1.2 studs thick, plates 0.3, price plates 0.2 on top; a face is a
  `SurfaceGui` in PlayerGui with `Adornee`, 70 units a stud, `LightInfluence` 0. Turn it 15 to 25 degrees from
  the first view, let thickness show on one side. Studs of real parts: 160 at most.
- **Panel** (`World.panel`): a whole menu that hangs before the camera, 12 to 15 degrees turned, leans 4 degrees
  with the pointer. Good for menus, wrong for what must be read in a fight.
- **Bar over a head** (`World.bar`): name, one bar, `MaxDistance` 90 or less.
- **Turning item** (`World.item`): a `ViewportFrame`; still pictures in lists, one turning in the detail.

## 6. Every screen, every hand

- The kit scales the board, keeps it in `CoreUISafeInsets`, enlarges it on phones, listens to `PreferredInput`.
  Place at edges with Scale 0 or 1 plus an offset, never with 0.37.
- Touch targets 44 pixels or more, 8 between them. Hover never carries information alone: `tooltip` also comes on
  focus and long press.
- Gamepad: first focus on the main button, B closes, bumpers change tabs or slots, focus is a clear ring.
- Contrast 4.5 to 1 for text; state never by colour alone (lock icon, tick, word). Reduced motion and larger text
  of the player's settings are obeyed by the kit; do the same in your own code (`Motion.reduced()`).
- Italian and German run 30 % longer than English: give words a box and let them shrink (the kit does, down to 8),
  test with "Potenziamento leggendario". No text inside pictures. Short verbs: Buy, Equip, Compra, Equipaggia.

## 7. What must be uploaded

Native in the engine: gradients, strokes, corners, gloss, glow (`UIShadow`), bars, text. Needs a picture: icons,
studs, halftone, leaning and cut shapes, ribbons, ink, pixel frames, rays. They are nine PNG files in
`textures/`; the item says which a style needs. You cannot upload without the user's account: build with plain
fallbacks first, show it, then name the two to four files to upload (and the sounds) and where the ids go. Say plainly that
without them leaning, torn and pixel styles are only rectangles in the right colours.
Fonts must be Roblox's own (`Font.new("rbxasset://fonts/families/<Name>.json")`): the kit uses Montserrat,
FredokaOne, Oswald, TitilliumWeb, GrenzeGotisch, PressStart2P. A pixel blackletter does not exist there; make
such a title as a picture.

## 8. Cost

- A `UIStroke` with text or a gradient is dear: under 150 visible. Lists over 40 cards: build the visible ones,
  reuse them.
- `CanvasGroup` only to fade or mask a small group; it takes its own texture and blurs when it is scaled.
- Move `Position`, `UIScale`, `Rotation`, gradient `Offset`; never set the text or a gradient's colours each frame.
- One connection a frame for all movement (Motion has it), none at rest. `ui:destroy()` when the screen is over.
- Prices and purchases are decided on the server; the screen only asks and shows.

## 9. Check, then show

Capture 1280 x 720, 812 x 375 (phone) and 1920 x 1080. Then ask:

1. Squint: is the first thing I see the thing to decide?
2. Is the style in the smallest part too: scroll bar, badge, close button, disabled button?
3. Do all icons share ink, light and size? Does any text touch an edge or an icon?
4. Hover, press, disabled, busy, empty, too poor, sold out: seen each?
5. Long name, seven-digit number, Italian: does it hold?
6. Beside the kit's page of the style: what is weaker? Fix the worst three, capture again.

Common faults: five loud colours with equal weight; glow on everything; grey text on colour; ink of different
widths; gradients from light to dark in different directions; a close button nobody finds; windows that cover the
whole phone; effects that hide the number they celebrate.
