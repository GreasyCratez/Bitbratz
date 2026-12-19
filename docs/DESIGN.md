# Bitbratz: design notes

Modelled on the **Meris Ottobit Jr.** (the current Jr.; the full-size Ottobit has more controls and is not modelled).
Numbers and behaviour only; no maker text, artwork or code is used. Version 0.1.0.

## Sources (reference only, kept in `briefs/Bitbratz-ref/`, never shipped)

- Manual v6: `https://meris.us/wp-content/uploads/2017/03/Meris_OttobitJr_FULL_Manual_v6.pdf` (text in `manual.txt`):
  controls (section 1), stutter (3, 4), sequencer (5), tempo (9), MIDI CC tables (10), preset-1 factory values (11).
- Factory preset diagram: `Ottobit-Jr-Factory-Preset-Diagram.pdf` (not needed for numbers).
- Front photo: `photo_front.jpg` (the product's front view, 1776 x 1944, from the maker's product page; the page's
  first image, `arcade_promo.jpg`, is a promotional render and was not used for the face).

## What the manual says, and what we do

| Control | Manual | Ours |
|---|---|---|
| Sample Rate | 48 Hz to 48 kHz; CC 63 = 11930 Hz (sect. 11) | sample-and-hold at `48 kHz * (v/127)^2` (min 48 Hz). A fit to the one data point; measured held rate = wanted rate to 1 Hz |
| Bits | 1 to 24 bits (sect. 1; the spec table says 32 in the toe-up row: we take 24); CC 58 = 8 bits | `1 + 23 * (v/127)^1.5` bits, fractional, mid-rise quantiser, 8 Hz DC block after it (the quantiser leaves half a step of DC on silence). SNR measured against 6.02 b - 4.3 dB |
| Filter | ladder-style low-pass 96 Hz to 24 kHz; CC 63 = 1926.2 Hz; max = bypassed | 4 cascaded TPT one-poles, each at the knob frequency (so the -3 dB point of the 24 dB/oct filter sits at 0.45 x the knob value, as for an un-resonant ladder), `96 * 250^((v/127)^0.87)` Hz; 127 = out of circuit |
| Stutter | 23 positions: off, 3 speeds (full, double, half) x 7 repeat counts (1, 2, 3, 4, 6, 8, 16), random (all of it plus reverse); triggered by pick attacks; CC 19 ranges | exactly those 23 positions on the manual's CC ranges. Attack detector (fast / slow envelope ratio) starts it |
| Stutter hold | hold TAP / external switch / CC 31 freezes the playing snippet, or arms the next one | latching **Hold** key; repeats until released (2 ms fade back to live) |
| Sequencer | 6 steps; types pitch / filter / sample rate; step knob min = skip, max = mute; pitch -12..+12 semitones, dry in the middle; filter and rate as 0..100 % of the front knob | the same. Steps under the knobs: 1 SR, 2 Filter, 3 Bits, 4 Stutter, 5 Seq, 6 Mult |
| Sequencer play | Off / 1 / 2 / 4 / 8 / continuous (CC 20) | the same |
| Sequencer Mult | x1 .. x128 of the tap tempo, CC 21 ranges; tempo range 23.4 to 6000 BPM, "up to 768000 BPM" with x128 | step length = one quarter note / mult, from the same table. Tempo 20 .. 6000 BPM |
| Tap | tap tempo; hold = stutter hold | **Tap** footswitch = tap tempo (two touches within 2 s); hold is its own key |
| Bypass | footswitch; analog dry path | **Engage** footswitch; bit-exact dry when off (5 ms fade) |
| Presets | 16 memories, 4 by footswitch, MIDI PC | not modelled: MPC programs / projects. 19 factory programs |
| Expression | morphs between two complete settings | not modelled |

### Our reading (the manual gives no number)

- **Order of the chain**: stutter, pitch, sample rate, bits, filter. The manual does not state it.
- **Stutter snippet length**: one 1/16 note of the tempo (8 ms to 350 ms). The manual says the knob sets "the play speed
  and length" without a time. At 120 BPM the snippet is 125 ms; repeats play at 1x, 2x or 1/2 speed, so a repeat lasts
  125 / 62.5 / 250 ms. The snippet starts 2 ms before the detected attack and its edges get 1 ms fades.
- **What starts a finite sequencer run** (1, 2, 4, 8 passes): the same pick-attack detector as the stutter. A new
  attack restarts the run. Between runs the sequencer is idle (pitch dry, filter and rate at the knobs).
- **Skipped steps take no time**; a muted step silences the output with a short slew (at most 3 ms, less on very short
  steps).
- **Sample rate / filter steps** act as a percentage of the knob (the manual: "modifier"): rate floor 20 Hz, filter floor 20 Hz.
- **Pitch shifter**: two-tap delay line (80 ms window, Hann crossfade), only in use while a step is not unison.
  Inherent to this class of shifter: the mean pitch of a pure tone is off by up to about 50 cents depending on
  input frequency and window (measured below); music with many partials sounds like the usual grainy shifter.
- **Mix** and **Level** are ours. The pedal's dry path is analog and parallel (its "Kill Dry" removes it): our Mix
  at 100 % is the pedal with Kill Dry; lower values bring the dry signal back.
- **Tempo**: the MPC tempo while the transport plays (Sync on), else the tapped tempo, else the Tempo knob
  (`23.4 * (6000 / 23.4)^(v/127)`; the pedal's factory 143 BPM is CC 42 = 146 BPM by this fit).
- **No tape stop**: the Ottobit Jr. manual has none (the wave brief mentioned one; it belongs to another pedal).
  Not added.

## Measured (tests/dsp_test.cpp, PC)

- Held sample rate vs knob: 2678 / 11811 / 24105 Hz measured for 2678 / 11812 / 24106 Hz wanted.
- Bits: SNR 16.9 / 44.7 / 82.9 dB at 3.64 / 8.10 / 14.72 bits (theory 17.6 / 44.5 / 84.3).
- Filter: knob 63 = 1929 Hz, -3 dB at 865 Hz, 52 dB down at 4x the knob frequency; knob 90: 5747 Hz, -3 dB at 2697 Hz.
- Sequencer step length at 120 BPM: x1 500 ms, x2 250 ms, x4 125 ms (measured to the millisecond).
- Pitch steps (mean frequency by phase advance): +12 on 196 Hz +0.9 cents, +7 on 440 Hz -14.5, +12 on 440 Hz -22.5,
  -5 on 440 Hz +13.2, -12 on 440 Hz +36.4, -7 on 196 Hz -46.2 cents (the shifter's known frequency-dependent error).
- Stutter: first repeat at 125 ms after the attack, repeat period 125 / 62.5 / 250 ms (1x / 2x / 1/2), repeat counts
  exactly as the knob says (1, 3), hold gives 44 repeats in 5.5 s and ends within 20 ms of release.
- Stutter click check on a gated sine: largest sample step 0.0146 (the sine alone: 0.0144).
- Init level against bypass on a plucked saw: -0.06 dB. Engage off and Mix 0: bit-exact dry. Bend Off: bit-identical.
- All 19 programs finite, under full scale, not silent; 4 x 25 s random-parameter stress finite.
- CPU 0.26 % of one PC core (pitch sequencer at x8 + stutter + crush). Memory about 1.1 MB.

## Parameters (order is permanent)

0 Level (ours) / 1 Sample Rate, 2 Stutter, 3 Tap / 4 Filter, 5 Sequencer / 6 Bits, 7 Seq Mult, 8 Seq Type, 9 Engage /
10-15 Step 1-6 / 16 Hold / 17 Mix, 18 Tempo, 19 Sync / 20-27 BENT (Bit Flip, Addr Skip, Drift, Starve, Leak, Hum, RAM,
Bend). Stereo in, stereo out (the pedal is mono / TRS in; the chain runs per channel with shared timing).

## Q-Links (Key 61), vertical columns

PEDAL: A = Sample Rate, Stutter, Hold, Tap / B = Filter, Sequencer / C = Bits, Seq Mult, Seq Type, Engage /
D = Level, Mix, Tempo, Sync (ours). HIDDEN: A = Step 1, Step 4 / B = Step 2, Step 5 / C = Step 3, Step 6 / D as above.
BENT: Bit Flip, Addr Skip, Drift, Starve | Leak, Hum, RAM, Bend.

## MPC Sample (Knob FX)

Normal: Sample Rate, Bits, Mix. SHIFT: Filter, Stutter, Sequencer. Program 0 ("Init") is an engaged crusher
(about 9 kHz, 8 bits, filter at 12.5 kHz) with the stutter and sequencer off, so the six knobs alone play it: turn
Stutter and Sequencer up on SHIFT to wake them (their steps stay at the factory preset values, Seq Type = pitch,
Mult x8). Hold, Tap, Seq Type, Mult and the steps are frozen at program 0's values on that device.

## Photo vs ours (the face, `briefs/Bitbratz-ref/photo_front.jpg`)

Matched: near-square glossy black enclosure with rounded corners; two big knobs (SAMPLE RATE, BITS) and a small one
(FILTER) across the top, each ringed with 11 printed ticks (the horizontal ones longer); three smaller knobs below
(STUTTER, SEQUENCER, SEQUENCER MULT) with their printed stop legends and arrow glyphs; black knurled knobs with a
brushed concentric cap and a white wedge pointer near the rim; the big spaced geometric name block with a small
script mark top right and a thin line under it; a lamp button on the left and a lamp with PITCH SEQ / FILTER SEQ
beside it on the right; two chrome hex footswitches (TAP left, BYPASS right) with white captions under them; white
geometric-sans print (Jura, OFL); our own mark where the maker's logo sits.

Could not match / different on purpose:
- The name is BITBRATZ (Jura Bold, not the maker's lettering) and the Korean line is replaced by GREASYCRATEZ.
- Knobs are smaller relative to the face and the rows are packed tighter: the MPC needs a value readout under every
  knob, which the pedal does not have.
- The left lamp is our HOLD key (the pedal's ALT lamp: ALT = the HIDDEN function key here); the right lamp is three
  touch rows (PITCH SEQ, FILTER SEQ, and RATE SEQ for the "both off" state) instead of one button with two LEDs; a
  small bypass LED sits above BYPASS.
- Knob stop legends follow our own CC maps (the printed positions are computed from the manual's CC ranges), so a few
  sit differently from the photo.
- No gloss reflections beyond a faint diagonal; no photographic knob lighting.
- The STEPS panel (ALT layer) and the OURS column stand beside the face; the pedal has neither.


## Reskin 2026-12-08

Version 0.1.1, skin only (`tools/make_skin.py`). Real pedal (photo in `briefs/Bitbratz-ref`, not shipped) against ours:

| Part | Real | Ours 0.1.1 |
|---|---|---|
| Box | gloss black, blue cast, rounded die-cast corners | gloss black enamel, soft reflection line, clouding, dust, lit rounded edge, contact shadow |
| Knobs | 4 large spun-aluminium cone tops, 2 smaller, black body | same; conic brushed reflection from a table measured on the photo (numbers only), grooves, dimple, glossy body rim; baked into the page, film strip holds only the pointer |
| Pointer / print | white triangle, tick ring, thin condensed legends | same; Barlow Semi Condensed print, ticks 1.5 px, stop legends as printed |
| Wordmark | chunky white block name, script flourish, second-language line | our drawn blocks stacked BIT / BRATZ (pixel-staircase Z) so the wordmark sits wholly between the Q-Link frames of banks A and C, our pixel crate beside BIT, 8-bit glyph row under it |
| Lamps | amber, white-hot centre | same, smaller halo |
| Footswitches | round chrome collar, satin button, rounded hex nut | rendered from a height map, hex nut with cut corners, collar, domed satin button |
| Mark | maker logo | our Greasy.wtf logo |
| Proportions | square-ish box | same, 566 x 620 face plus a slimmer side box for ALT layer and OURS |

Rounds: first draft reviewed, then four look-and-fix passes (paint darker to match the photo's near-black lower half,
hex nut rounder and button bigger, lamp halo reduced, ticks thinner, SEQUENCER MULT legend tightened so its Q-Link
frame does not cut it).

Still differs: the real gloss shows a broad photographic reflection of the room across the face, ours a simple
horizon; the real footswitch nut is a little more worn and irregular; the wordmark is chunkier than the real thin
geometric letter (deliberate); the glyph row replaces the second-language line. Q-Link assignments are
unchanged.

## 3D face (0.2.0, 2026-12-18)

Skin only. The 0.1.x face made solid, by the handbook's 3D route (pedal-3d-process.md, desk-and-margins.md).

- `tools/face_geom.py` positions (measured on the reference photo), `face_paint.py` the flat print and the spun cap
  texture, `desk_wood.py` the desk, `render_pedal.py` the Blender bake. Results are checked in under `tools/chassis/`.
- Re-bake: `python tools/face_paint.py`, `python tools/desk_wood.py`, then
  `blender -b -P tools/render_pedal.py` three times: `-- --parts`, `-- --desk`, and with no argument (`-- --dry` frames,
  `-- --draft` looks). Delete `desk_albedo.png`, `desk_height.png` and any `*_draft.png` from `tools/chassis/` after.
- The pedal keeps its own layout, so the values moved to the control deck beside it: the deck carries the Q-Link columns.
  The pedal's knobs, lamps and footswitches stay live. Its three small sequencer-type lamps are now display only (26 px
  rows are too small to touch); the TYPE keys on the deck choose.
- Layout change: the six step knobs are on the HIDDEN page only (0.1.x showed them on both pages). Q-Links, parameters
  and sound are unchanged.
- The deck's HOLD and SYNC keys are `holdkey_*` / `synckey_*`, not `lamp*`: led_glow would size a halo from the whole key,
  name and all. Their lit picture carries its own halo.
- BENT is unchanged to the eye; its three RAM keys take touches over 48 px instead of 40.
- Against the photo: the pedal is drawn a little squarer in the corners' gloss and the print slightly larger than life
  (12 to 17 face units) so it reads on the MPC screen; side jacks are ours.

