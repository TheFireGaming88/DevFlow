---
name: devflow-watching
description: Watch and listen to a video or a sound with DevFlow's media_watch - what the user sent, a reference to learn from, or your own finished work. Load it whenever a video or sound file has to be understood, described, copied in style or judged.
---

# Watching and listening

`media_watch` is your sight and hearing for anything that moves or sounds. It gives you frames from
the moments where something happens, and on one time line: movement, cuts, loudness, beat, names of
the sounds, spoken words. You read these as somebody who was there: put picture and sound of the
same second together before you conclude anything.

Files of the project by their name, files the user attached by the full path from the request.
Another place on the computer: copy the file into the project first.

## How to watch

1. **Once whole**: `media_watch {file}`. Say to yourself in two sentences what happens and what it
   wants from the viewer.
2. **Then where it matters**, with `start` and `end`:
   - the first 2 s with 9 frames: the hook;
   - 0.5 to 1 s around the strongest movement with 8 to 12 frames: how a movement is built
     (wind-up, hit, settling), how an effect grows and dies;
   - each cut that feels special, 0.3 s on both sides: what connects the shots.
3. More than two minutes: whole first, then piece by piece, at most 60 s each.

## Reading what you get

- `movement` and `loudness` are lines of marks over the same time: where both jump is a hit; loud
  and still is tension; movement without sound is often a missing effect.
- `beat` marked *loose* is a guess: use it only if the sounds that start agree with it.
- `sounds start at`: low is a drum or an impact, high a hat, a click, a sparkle.
- Names of sounds have a probability. Under 50 percent say "probably". The list knows 527 kinds and
  no games: a roar from a synthesizer may come back as "Vehicle".
- Words come from speech recognition: names and slang can be wrong. Quote them as heard.
- You do not hear beauty: melody, mood and quality of a voice stay with the user. Say what you know
  and how, never that something "sounds great".

## A video as a reference

Write down what can be reused, not what is copied: length and number of shots, the kind of hook and
when it is answered, seconds between changes, tempo and which cuts fall on it, colours, size and
movement of words, how effects are layered. Then make your own with these numbers. Do not take over
somebody's characters, music or pictures without the user's right to them.

## A recording of a game or a bug

Say when it happens (to a tenth of a second), what is seen just before, at and after it, and what
is heard. Then look for the cause in the code or the scene; the recording shows the symptom only.

## Your own work

Watch every finished video, animation and effect like this. Lines that begin with `WEAK` are to be
fixed or explained. Movement that looks right in single frames is judged only with a dense strip of
frames.
