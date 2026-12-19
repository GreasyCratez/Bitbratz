# Bitbratz

![Bitbratz](docs/screenshots/bitbratz.png)

A bit and sample-rate crusher for the MPC with a ladder low-pass, a pick-triggered stutter and a six-step sequencer
that steps pitch, sample rate or filter, modelled on the Meris Ottobit Jr. pedal. Effect, stereo in / out. Every knob
holds the pedal's own MIDI CC value (see `docs/CC-MAP.md`). BENT page: GC-45.

Requires MPC OS 3.10.1 or later with External plugins enabled (Preferences, Enhancements (Beta), Enable Enhancements and
External Plugin Support). It also runs on the MPC Sample as Knob FX (firmware 1.4.0 or later; MIDI Config, Dev
Enhancements (Beta), Custom Plug-In Support), installed through the microSD card.

## Controls

PEDAL page (the pedal and its control deck): **Sample Rate** (48 Hz to 48 kHz), **Filter** (ladder low-pass 96 Hz to 24 kHz, fully up = open),
**Bits** (1 to 24), **Stutter** (off, three speeds x seven repeat counts, random), **Sequencer** (off, 1, 2, 4, 8 passes,
loop), **Seq Mult** (x1 to x128), the type switch (**Pitch / Filter / Rate** sequence), **Tap** (tap tempo), **Hold**
(freezes the stutter), **Engage** (bypass). HIDDEN page (the same pedal, the deck shows): the six sequencer **steps** (0 = skip, 127 = mute; pitch -12 to
+12 semitones, otherwise 0 to 100 % of the knob). OURS column: **Level**, **Mix** (100 % = the pedal's Kill Dry),
**Tempo**, **Sync MPC**.

## Q-Links (Key 61, vertical columns)

| Tab | A | B | C | D |
|---|---|---|---|---|
| PEDAL | Sample Rate, Stutter, Hold, Tap | Filter, Sequencer | Bits, Seq Mult, Seq Type, Engage | Level, Mix, Tempo, Sync |
| HIDDEN | Step 1, Step 4 | Step 2, Step 5 | Step 3, Step 6 | Level, Mix, Tempo, Sync |
| BENT | Bit Flip, Addr Skip, Drift, Starve | Leak, Hum, RAM, Bend | | |

## MPC Sample (Knob FX)

| Knob | Normal | SHIFT |
|---|---|---|
| 1 | Sample Rate | Filter |
| 2 | Bits | Stutter |
| 3 | Mix | Sequencer |

Program 0 on the MPC Sample: engaged, Sample Rate about 9 kHz, Bits 8, Filter 12.5 kHz, Stutter and Sequencer off,
Mix 100 %. Sequencer steps and the rest stay at the factory preset values (steps -5, -8, skip, +7, +4, dry; pitch type; x8).

## Programs

Init, Lo-Fi Crunch, Arcade Climb, Video Game Out, Max Stutter, Half-Speed Mud, Double Time, Random Glitch, Ring Mod Seq,
Filter Chop, Gate Rhythm, Pick Octaves, Tiny Speaker, Nine Bit Bass, and five "Bent:" programs (19 in all).

## How it works, and what is measured

See `docs/DESIGN.md` (sources, every "our reading, the manual gives no number") and `docs/CC-MAP.md`. Measured offline
by `tests/dsp_test.cpp`: held sample rate equals the knob to 1 Hz; bit-depth SNR follows 6.02 b - 4.3 dB; sequencer steps
500 / 250 / 125 ms at 120 BPM and x1 / x2 / x4; stutter repeat at 125 ms with the exact repeat counts; pitch steps within
about 50 cents on pure tones (a delay-line shifter's limit); Init within 0.1 dB of bypass; Bend Off bit-identical; every
program finite, under full scale and not silent; 4 x 25 s random-parameter stress finite.

## CPU and memory

About 0.3 % of one PC core with the pitch sequencer, stutter and crush all running (PC figure; the MPC is slower and
has not been measured). Memory about 1.1 MB per instance, allocated once in the constructor. Nothing is allocated,
locked, logged or read from disk in `process()`.

## Not implemented / honest notes

- The pedal's 16 preset memories, the expression-pedal morph and MIDI itself (the MPC gives effects no MIDI) are not
  modelled; programs and projects take the preset role. The ALT button is the HIDDEN function key.
- No tape stop: the Ottobit Jr. has none.
- The stutter length (one 1/16 note) and the pick-attack start of a finite sequencer run are our reading.
- Pitch steps use a two-tap delay-line shifter: on pure tones the mean pitch can be off by up to about 50 cents.

## Look

Skin 0.2.0 (3D face, 2026-12-18): the pedal is a path-traced 3D object lying on a butcher-block desk: a gloss black
die-cast box with rounded corners and side jacks, six black knobs with spun-aluminium tops and white triangle pointers,
printed tick rings and stop legends, the chunky BIT / BRATZ block name with our pixel crate, a row of 8-bit glyphs
(pacifier, record, skull, heart, bolt), amber lamps, two chrome footswitches and our Greasy.wtf mark between them.
Beside it, a black control deck carries the four Q-Link columns with names and live values (on HIDDEN: the six steps and
OURS). The sequencer steps are now on the HIDDEN page only. BENT page unchanged. No maker name, logo or product name
anywhere. The plates are baked with Blender (`tools/render_pedal.py`) and checked in, so building needs no Blender.

## Status

0.2.0 (2026-12-18): skin only (3D face); built and tested offline; tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-19.

0.1.2 (2026-12-10): skin only: the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Built and tested offline 2026-12-10 (validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged), released on GitHub 2026-12-10; tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.

0.1.0 built and tested offline 2026-12-08 (python tools/build_all.py: DSP tests, validator 0 errors / 0 warnings,
native + arm32 + arm64, host_sim PASS; desktop snapshot looked at); installed on the MPC Key 61 2026-12-08.

0.1.1 (skin only; built and tested offline 2026-12-08, validator 0 errors / 0 warnings, host_sim PASS; installed on the MPC Key 61 2026-12-08, app restarted).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code; Jura, Barlow Semi Condensed and Sedgwick Ave (OFL)
are used for the skin art (licences in tools/fonts).

## Changes

* **0.2.0** (2026-12-18): Skin only: the pedal is now a 3D object on a wooden desk with a control deck beside it; the sequencer steps moved to the HIDDEN page. Sound, parameters and Q-Links unchanged.
* **0.1.4** (2026-12-14): the Greasy.wtf mark replaces the old logo on the panel; refreshed screenshot. Sound and parameters unchanged.
* **0.1.3** (2026-12-12): Picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.2** (2026-12-10): The status LED now glows when the pedal is on and stays dark when it is off, so the
  footswitch's state reads at a glance on the MPC screen. Skin only: sound, parameters and Q-Links unchanged.
* **0.1.1** (2026-12-09): First release: pedal face, hidden page with the six sequencer steps, MPC tempo sync, BENT page.
