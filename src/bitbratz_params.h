// bitbratz_params.h - Bitbratz parameter list and its map onto the Ottobit Jr.'s MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN (saved projects, the skin and Q-Links depend on it). Only ever append.
//
// Every knob parameter holds the pedal's own MIDI value (0..127), so a plugin value is the CC value the real pedal
// wants (Ottobit Jr. manual, section 10). kCC is that map; it is printed in docs/CC-MAP.md.

#pragma once

namespace bb {

enum P
{
    kLevel,                                         // ours: wet level trim (parameter 0 is nudged by the host on load)
    // --- pedal face: one column per vertical strip -------------------------------------------------------------
    kSampleRate, kStutter, kTap,                    // left strip:   SAMPLE RATE, STUTTER, TAP footswitch
    kFilter, kSequencer,                            // centre strip: FILTER, SEQUENCER (play mode)
    kBits, kSeqMult, kSeqType, kEngage,             // right strip:  BITS, SEQUENCER MULT, type switch, BYPASS footswitch
    // --- the ALT layer: the six step values (under the knobs: 1 SR, 2 Filter, 3 Bits, 4 Stutter, 5 Seq, 6 Mult) ---
    kStep1, kStep2, kStep3, kStep4, kStep5, kStep6,
    kHold,                                          // stutter hold ("hold TAP") as its own latching key
    // --- ours -------------------------------------------------------------------------------------------------
    kMix, kTempo, kSync,
    // --- BENT page (appended): circuit bends on the converter board, all inert while Bend is down ----------------
    kBBitFlip, kBSkip, kBDrift, kBStarve, kBLeak, kBHum, kBRam, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC).
constexpr int kCC[kNumParams] = {
    -1,
    16, 19, 28,
    17, 20,
    18, 21, 29, 14,
    22, 23, 24, 25, 26, 27,
    31,
    -1, 15, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace bb
