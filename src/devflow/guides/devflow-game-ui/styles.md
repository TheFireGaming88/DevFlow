# The styles in numbers

Units of the 1280 x 720 board, colours from light to dark. Theme and scene (`Scenes.show`) have the name of the section.
Read one section. Ink = dark outline outside, line = bright line inside, foot = dark band below, pitch = stud to stud.

## studs
Corner 0 everywhere. Ink 3 `#05060d`, line 2.5, foot 6 (buttons, title bar), pitch 24 on panels and cards, 15 in buttons,
studs at 40 % on plates and 26 % on the body. Streaks lean back (`\`), 14 %. Title bar 64 high, `#05d8ff` to `#0a80ff`, line
`#1fe4ff`, stands 10 wider than the body `#0f3446` to `#2f5b68`. Close: square 44, `#ff2f63` to `#c80024`, white X. Letters
Montserrat Heavy white, outline 10.5 %, depth 5 %. Side tiles 80, 42 % see-through, icon 78 %, word on the lower edge; badge a
red square 26, SALE! yellow and tilted. Offers: orange `#ffb21a #f45e00`, red, pink `#ff74e4 #b40c88`, lime `#a8ff30 #36c800`,
rays behind the art, line of the same colour lighter. Cards of an index: dark, line in the rarity, rarity above, name and
gain below. Money without a back bar, 44 high, gradient. Calls: `button, iconButton, offer {items, prices}, offer {was, best,
tag, onGift}, tabs, card {top, rate, unknown}, boosts, currency {prefix}`. Faults: round corners, large or round studs,
pale colours, studs left out on buttons, thin letters.

## glossy-simulator
Corner 20, ink 4 `#1b1546`, line 2.5 nearly white, foot 9. White panel `#ffffff` to `#c3e1ff`; plates in candy colours: blue
`#7fe0ff #0f8df2`, lime `#c2ff6a #30c216`, yellow `#fff07a #ffa400`, pink `#ff93dc #ee1f8c`, violet `#d3b0ff #8142f0`. Gloss: upper half
lighter with an edge, two drops upper left. Title in a pink pill 76 high on the upper edge, the icon breaks out of it.
Close 56 round, red. Badge round. Bars and money as pills. No studs, no halftone. Faults: square corners, dark panels, studs.

## neon-glass
Upper right and lower left corner cut by 22. Glass `#1c0f33` to `#0f0820`, 88 % covering, edge 2 `#e0b0ff` to `#a43bff`, glow 26.
Fields inside (`plate role = "well"`) `#0b0418` with a line `#5a2a9c`. Ribbon title -2 degrees, two stars. Cards: colour of the
rarity upper left falling to near black, bright line, a soft light behind the art. Page of the picked thing right: stage with
rays, name 28, rarity word, two lines of text, bars 16, skills 62, one lime button `#8be800`. Close: red diamond.
Faults: glow on every card, a second lime button.

## studded-slab
A thing in the map: `World.shop`. Body 1.2 studs thick `#23262f`, plates 0.3, price plates 0.2 in front of them, 70 units a stud.
No ink on plates, bevel 14. Header `#4ac8ec #0a6f9a` wider than the body, close 2.2 studs square above the corner. Plates
gold, violet, orange; prices `#1fb34a`; studs 32 to 54 apart. Letters: outline 12 %, depth 13 %. Turn it 15 to 25 degrees from the
first view, so that thickness shows. Faults: flat plates, seen straight from the front.

## editorial-slant
Sheets `#f7f7f8` and `#26262b`, one block `#0a9fe0`, one rule `#ff5a1f` 5 to 6 high. No outline; shadow 9 soft, 5 down. Oswald
SemiBold: 74 and 92 for the first sheet, 50 for fields, notes 23. `ui:field` makes a sheet: word, note, pale flat sign at 18 % cut
by the edge, tag over the corner. Widths differ, gaps 16. One picture in colour. All in `World.panel`, yaw 15, pitch -4,
world blurred and darker behind. Faults: equal tiles, round corners, a second hot colour.

## torn-ink
Brush stroke of `ink.png` (`plate texture = "torn"`), `#0a1330` to `#050a18`, blue rim. Life: bar 22 high `#e2fbff #4fb4dc`, number 74
Titillium Heavy italic, `/100` thin. Skills as diamonds 76 with keys below. Hit numbers 84, red, -8 degrees; combo ice blue.
The enemy's bar above on a small stroke, `#ff6a86 #d81a44`. Nothing else has colour. Faults: panels behind the HUD, round bars.

## pixel-fantasy
One pixel is 3 units in frames; icons come from `icons-pixel`, `ResampleMode` Pixelated, movement 20 steps a second. Bronze
`#4a3833 #7d5f51 #ab8c6e #e2d2a4` on `#1a181b`. Titles GrenzeGotisch 46 to 76, text PressStart2P 15 to 20, numbers `#e2d2a4`. Slots
104, gap 18, count lower right, picked: bright frame outside. Bars `#a82a34 #2a62a8 #2a8a56`. Faults: icons in colour style, smooth
gradients, mixed pixel sizes.

## anime-store
Full screen `#4a12d8 #8a35ff #c46aff` at 62 degrees, stars, halftone, a bolt left, clouds in two opposite corners. `ui:pack`: leaning card,
white edge 4, ink 4 `#1b0733`, glow, rays and three things as art, name on a white tab above the edge, time, lime price button over the
lower edge. The first pack 1.35 times as large. Title 92 Montserrat Heavy italic, pink gradient, -6 degrees.
Faults: packs of equal size, one small icon in an empty card, dark ground.

## anime-index
Window `#3a1026` to `#1c0814`, edge `#ff7a9c`, ribbon title +3 degrees. Rows of five by rarity, best above: dark card, line and word in the
rarity, rays, stars on the best; missing ones as black shapes before a faint light. Bar of what is found and its bonus at the foot.
Editions as `ui:tabs` right, hotbar 80 below. Faults: cards without order, bright cards on a bright window.

## cosmic-profile
Frame leans 26, edge 4 `#e8a0ff` to `#8a2bff`, glow 24, ground `#1a0b30`. Ribbon with two great thin stars. Left the character
(ViewportFrame) or the emblem of the rank with rays, name 44 below; right `ui:meter` rows, each moved 9 left to follow the lean,
gold bars, gold numbers. Three buttons below, the good one largest. FredokaOne. Faults: upright inner panels, more than four stars.

## A new style
Fix in this order: corner, ink, lean, texture, two fonts, ground and accent, how it opens. Write them as `Themes.like(nearest, {...})`.
Show one window, one card and one button first. Clean modern: `editorial-slant`, corner 10, Montserrat, no texture.
Hologram: `neon-glass`, cyan `#5ae8ff`, 40 % glass. Parchment: `pixel-fantasy`, paper `#e8d5a8`.
