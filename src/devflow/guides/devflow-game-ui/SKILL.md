---
name: devflow-game-ui
description: Design and build game interfaces for Roblox that look commissioned - HUD, shop, inventory, menu, index, profile, buttons, icons, reward scenes, interfaces in 3D space - in ten ready styles (studs, glossy simulator, neon glass, studded slab, editorial slant, torn ink, pixel fantasy, anime store, anime index, cosmic profile) or a new one, with 192 icons, motion, phone, gamepad and access built in. Load it for any UI, HUD, menu, button, icon or ScreenGui work.
---

# Interfaces that look commissioned

What the user sees in Studio must equal the picture of the style. That works only in this order:
**style, pictures uploaded, kit, scene, own words, screenshot beside the picture.**

## 1. Which style

The user's words decide; a picture of theirs decides more. Read it for corners, ink, lean, letters, texture,
light, and take the nearest theme. Learn the style, never copy its art, names or logos.

| Words, game | Theme | Sign |
|---|---|---|
| "studs", "con gli studs", tycoon, brainrot, dig, steal games | `studs` | sharp corners, black ink, bright inner line, small square studs, dark foot |
| "simulator", pets, cute, clicker | `glossy-simulator` | round, wet, candy colours, white panels, no studs |
| shop as an object in the map | `studded-slab` | real thick block, bevels |
| sci-fi, shooter, premium | `neon-glass` | dark glass, cut corners, one lime button |
| gacha, anime shop / collection | `anime-store` / `anime-index` | bolt and leaning packs / torn header, cards by rarity |
| profile, skills, ranks | `cosmic-profile` | leaning neon frame, great stars |
| squad, story, tactics | `editorial-slant` | white and black sheets in perspective |
| boss, duel | `torn-ink` | brush stroke in the air |
| dungeon, medieval, horror | `pixel-fantasy` | bronze pixels, blackletter |

"Studs" and "simulator" are two styles: never studs on glossy, never round corners on studs. One game has one
style. Numbers, colours and faults of a style: its section in `styles.md`. Something else:
`Themes.like(nearest, changes)`.

## 2. Pictures first, then the kit

1. `studio_install_kit(id="ui-kit", into="ReplicatedStorage")`.
2. `studio_upload_images(kit="ui-kit", into="ReplicatedStorage")`: uploads the sheets and writes the ModuleScript `ImageIds`
   beside the kit. Without it `UiKit.new` stops and names the files. **Never go on without them**: no letters, emoji or
   grey boxes in place of icons. If the upload is refused (no key, no permission), say so and wait.
   `draft = true` is only for judging a layout; it shows a red banner and is never handed over.
3. LocalScript: `UiKit.new({ theme = "studs", parent = PlayerGui })`, then `Scenes.show(ui)`: the whole interface of the
   picture. Compare once; then take the scene's code over into the game's own script and change words, prices, icons,
   offers and what the buttons do. Do not rebuild by hand what the kit has.

## 3. Icons

1. The kit's 192: `icons.json` has English and Italian words for each. `ui:icon(parent, "egg-dino", {...})`; an unknown name is an error.
2. Something the kit lacks: `media_icons` searches the user's own collection. Take one only if it is at least as good as
   what you would draw, and only if all icons of the interface look like one set.
3. Otherwise make it like the others: one object, seen slightly from above, tilted 5 to 12 degrees, 3 to 4 tones, light from the
   upper left, soft shade, thin rim light, even outline `#0f1230` of 5 % of the side around the whole, clear ground, 256 px.
   Put it beside `coins` and `chest` and judge. Upload with `studio_upload_images(files=[...])`, use as `image =` or an ImageLabel.

Icons fill 70 to 90 % of their tile and may break its edge. Flat signs belong only to editorial and torn ink. Never emoji.

## 4. Build

Board 1280 x 720 units on every screen; phones show about 600 high, windows shrink and scroll by themselves. Place at edges
(Scale 0, 0.5 or 1 plus offset). Money lower or upper left, menus at the left edge, offers right, hotbar low in the
middle; the middle belongs to the game. Free on phones: lower left (stick), lower right (jump).

- Rank: title, the one thing to decide (half to two thirds of it), text (a third). One `main` button a screen.
- A shop is a row of **different** offers: one with art, rays, tag, old price and gift button; one with what is inside and its
  chances; two small ones cut by the scroll. Not eight equal boxes.
- Green buys, red closes or warns, gold is money. Rarity has six colours of its own.
- Lettering always through `ui:text`: outline and depth come with the style.
- Gap inside a group 8 to 12, between groups 20 to 28. Italian runs 30 % longer: give words a box.
- Prices are decided on the server. In Robux: `utf8.char(0xE002) .. "149"` as the price text.
- Cost: under 150 visible outlines, only visible cards of long lists, `ui:destroy()` when a screen is over.

## 5. Motion and sound

The kit moves everything with springs (window in under 0.6 s, cards 0.03 to 0.08 s apart, press 0.93, number rolls). Add one
great moment: `ui:reward`, `ui:burst`. At rest almost nothing moves. Sounds: recordings of `sound-kit` by event
(`ui-hover`, `ui-click`, `ui-open`...); you call `ui.sound("buy")` when the server has answered, `button:refuse()` when not.

## 6. In the world

`World.shop` slab shop; `World.panel` a menu before the camera, 15 degrees turned, for menus only; `World.bar` over a
head, `MaxDistance` 90; `World.item` a turning model. SurfaceGuis live in PlayerGui with `Adornee`, `LightInfluence` 0.

## 7. What makes an interface look cheap

Grey or one-coloured rounded boxes; no outline on letters; default font; emoji or letters as icons; icons of two families;
equal boxes in even rows; thin ink (under 3 units) or ink of different widths; no foot, line or gradient on buttons;
glow on everything; pastel on pastel; text that touches an edge; empty half of a card; a pale small close button;
windows that cover the whole phone. Any one of these: fix it before you show it.

## 8. End of every UI task

1. Play mode, window open: `screen_capture` at a phone size (about 800 x 360, device emulator) and a desktop size (1280 x 720
   or more).
2. Put the captures beside the picture of the style. Name the three weakest differences, fix them, capture again.
3. Press, hover, disabled, too poor, long name, seven-digit number: seen each?
4. Run `studio_check`: it finds letters or emoji as icons, cut texts and missing pictures. Report only when it is clean.
