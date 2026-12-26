# The styles in numbers

Units of the 1280 x 720 board. Colours from light to dark. Page: the kit's `pages/<name>.html`; theme: the same
name. Read one section.

## glossy-simulator
Corner 7, ink `#17111f` 4, edge 3, foot 6. Plates in full colours: red header `#ec2b5c`, green `#5cc21f`, orange
`#ff8a1f`, pink, blue `#2f9bff`; window `#3b3550`. Studs 32 apart at 28 %, gloss bands 20 % leaning 24 degrees.
Montserrat Heavy white, outline 12 %. Icon of the window breaks out of the header by 15 %, turned -8. Side
buttons 84 square in two columns, word on the lower edge, red dot 26. Offers grow in steps: x2, arrow, x4 in gold.
Faults: pastel colours, thin ink, icons without ink.

## neon-glass
Corner 3 with the upper right and lower left cut by 22 and a notch in the right side. Glass `#1c0f33` to `#0f0820`, 88 %
covering. Edge 2 in `#e0b0ff` to `#a43bff` with a glow of 26. Ribbon header leaning -2 degrees with a swallow
tail, four-pointed stars at two corners. Cards: rarity colour above, black below, diagonal shine. One lime
button `#8be800` with a dark green outline; everything else stays violet. Close: red diamond, 45 degrees.
Faults: glow on every card, blue and pink in equal parts.

## studded-slab
No corners, no ink on plates: bevels of 14 instead (above +62 % white, left +40 %, right -36 %, below -50 %).
Embossed square studs 40 to 54 apart, 44 % of the cell. Header teal `#12a9d6`, plates gold, violet, orange, body
`#23262f`, price plates `#1fb34a`. Letters cast: outline 12 %, body 13 % downwards. In the world 1.2 studs thick, turned
20 degrees, blue light on the thin side, reflection or shadow below. Stickers with 7 units of ink stand 3 in front.
Faults: flat plates, round studs, letters without body.

## editorial-slant
Sheets `#f7f7f8` and `#26262b`, one block `#0a9fe0`, one rule `#ff5a1f` 6 high under the title. No outline;
shadow 5 down, blur 9. Oswald SemiBold: title 56 to 90, sub line 22 grey, very tight above, much air beside. The
sign of each section as a ghost icon at 13 %, cut by the edge. Fine halftone in the lower right corner. Badges
as small strips over the edges: green time, orange free, red warning. Whole board in `World.panel`: yaw 15,
pitch -4. Sheets differ in width, gaps are 28 or 0. Faults: equal tiles, round corners, more than one hot rule.

## torn-ink
A brush stroke `#050a18` with rough edge, short thick thorns that lean with the stroke, single flakes, faint blue
rim; broken circles in gold at 30 %. Bars 26 high, sharp ends, ice `#8ff0ff` that glows, black rest. Diamonds for
skills. Titillium: number Heavy italic large, unit thin and small (`HP 76 /100`). Damage as black shape with
white number. Free in the air, no panel behind; enemy bar above in `#ff3a5c`.
Faults: long thin spikes, round bars, a second colour besides ice and the enemy's red.

## pixel-fantasy
One pixel of the art is 3 or 4 units everywhere, also in icons and movement (20 steps a second). Bronze `#4a3833
#7d5f51 #ab8c6e #e2d2a4` on `#1a181b`; frames one pixel, corners in steps, a small crown in the middle of the
upper edge, rules that fade in whole pixels. Bars five pixels high with a slanted end: `#a82a34 #2a62a8 #2a8a56`.
Title blackletter (picture, or GrenzeGotisch), text PressStart2P 15. `ResampleMode` Pixelated.
Faults: mixed pixel sizes, smooth gradients, bright gold.

## anime-store
Full screen in violet `#7a2bff` to `#a464ff`, four-pointed stars pressed in, a bolt that splits the left third, cream
clouds with violet swirls in two opposite corners. Cards lean 5 degrees, white edge 4, ink `#1b0733`, rays and halftone
inside; the first is half as large again and glows. Name on a white tab above the card, italic Montserrat Heavy with a
gradient. Lime price button below, not inside. Title 62 and more, turned -6, pink.
Faults: cards in equal size, clouds without ink, dark ground.

## anime-index
Window `#3a1026` to `#1c0814`, edge `#ff7a9c`, header a torn ribbon turned +3, halftone in it. Cards by rarity in rows
of five: figure cut at the chest, rarity word small above, name below, lock for what is missing. Bar of what is
found at the foot with the bonus in words. Buttons for the editions at the right (plain, gold, diamond, cursed).
A new card comes alone: rays, card 1.6 times as large, then flies to its place.
Faults: cards without order, figures of different scale.

## cosmic-profile
Frame that leans 26 with neon edge 4 `#e8a0ff` to `#8a2bff`, glow 24, ground `#1a0b30`. Header in two pieces with a white
slash between, great four-pointed stars (180 units) over its ends. FredokaOne, outline 10 %. Bars of chrome: grey to
white with a gold filling, number in gold above the end. Buttons in the foot, the good one largest and green.
Faults: stars with thick arms, upright inner panels.

## A new style
Fix in this order: corner shape, ink (width, colour), lean, texture, two fonts, ground and accent, how it opens. Write them as
`Themes.like(nearest, {...})`. Show one window, one card and one button first, then the rest. Clean modern look: from
`editorial-slant` with corner 10, Montserrat, no texture. Hologram: from `neon-glass`, cyan `#5ae8ff`, 40 % glass,
hairlines. Parchment: from `pixel-fantasy` with `#e8d5a8` paper and smooth frames.
