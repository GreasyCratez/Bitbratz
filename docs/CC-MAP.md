# Bitbratz: MIDI CC map

Every knob parameter holds the Ottobit Jr.'s own MIDI value (0..127), so a number you see here is the number the real
pedal wants (manual v6, section 10). The MPC gives effects no MIDI and drops plugin MIDI output, so this is for people
who drive the real pedal from an MPC MIDI track, or who want to see what a value means. Default pedal channel: set
in the pedal's Global Settings.

| Plugin parameter | Pedal CC | Plugin value | Notes |
|---|---|---|---|
| Engage | 14 | 0 / 1 | CC: 0-63 bypass, 64-127 enable |
| Tempo | 15 | 0..127 | 23.4 .. 6000 BPM (our fit: 23.4 * 256.4^(v/127)); the pedal's factory 143 BPM is CC 42. Used when Sync is off and nothing was tapped |
| Sample Rate | 16 | 0..127 | 48 Hz .. 48 kHz; our fit f = 48 kHz * (v/127)^2 (the manual's 12 o'clock, CC 63, is 11930 Hz) |
| Filter | 17 | 0..127 | 96 Hz .. 24 kHz; 127 = bypassed; our fit 96 * 250^((v/127)^0.87) (CC 63 = 1926 Hz) |
| Bits | 18 | 0..127 | 1 .. 24 bits; our fit 1 + 23 * (v/127)^1.5 (CC 58 = 8 bits) |
| Stutter | 19 | 0..127 | off 0; full 1x 1-11, 2x 12-17, 3x 18-22, 4x 23-28, 6x 29-34, 8x 35-40, 16x 41-45; double 46-86; half 87-126; random 127 |
| Sequencer | 20 | 0..127 | off 0-3, 1x 4-32, 2x 33-59, 4x 60-87, 8x 88-115, infinite 116-127 |
| Seq Mult | 21 | 0..127 | x1 0, x2 1-19, x4 20-39, x8 40-59, x16 60-79, x32 80-99, x64 100-119, x128 120-127 |
| Step 1 - Step 6 | 22 - 27 | 0..127 | 0 skip, 127 mute; pitch: -12 = 1-12 ... 0 = 58-73 ... +12 = 119-126; rate / filter: 1..126 = 0..100 % |
| Tap | 28 | any change | the pedal wants 127 = a tap; every touch of the key counts as one tap |
| Seq Type | 29 | 0 / 1 / 2 | the plugin counts Pitch 0, Rate 1, Filter 2; the pedal: 0-62 pitch, 63 sample rate, 64-127 filter (it transmits 0 / 63 / 127) |
| Hold | 31 | 0 / 1 | CC: 0-63 off, 64-127 on |

Ours (no CC): Level, Mix, Sync, and the eight BENT parameters. CC 4 (expression pedal) and the 16 preset memories are
not modelled (the MPC's programs and projects take the preset role).
