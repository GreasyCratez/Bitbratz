// bitbratz_map.h - parameter defaults, plain values -> engine Settings and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.

#pragma once

#include "bitbratz_engine.h"
#include "bitbratz_params.h"

#include <cmath>
#include <initializer_list>

namespace bb {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1).
constexpr float kDef[kNumParams] = {
    64,                          // Level
    56, 0, 0,                    // Sample Rate, Stutter (off), Tap
    110, 0,                      // Filter, Sequencer (off)
    58, 50, 0, 1,                // Bits (8), Seq Mult (x8), Seq Type (pitch), Engage on
    38, 26, 3, 102, 87, 63,      // the factory preset's six steps
    0,                           // Hold
    127, 42, 1,                  // Mix (all wet), Tempo (factory 143 BPM), Sync
    0, 0, 0, 0, 0, 0, 0, 0,      // BENT
};

inline btb::Settings toSettings(const float* v)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    btb::Settings s;
    s.level = v[kLevel]; s.sampleRate = v[kSampleRate]; s.stutter = v[kStutter]; s.filter = v[kFilter];
    s.sequencer = v[kSequencer]; s.bits = v[kBits]; s.seqMult = v[kSeqMult]; s.mix = v[kMix];
    s.seqType = std::clamp(i(kSeqType), 0, 2);
    for (int k = 0; k < btb::kSteps; ++k) s.step[k] = v[kStep1 + k];
    s.engage = v[kEngage] >= 0.5f; s.hold = v[kHold] >= 0.5f;
    s.bpm = btb::bpmOfCC(v[kTempo]);
    s.bend = v[kBend] >= 0.5f;
    s.bBitFlip = v[kBBitFlip]; s.bSkip = v[kBSkip]; s.bDrift = v[kBDrift]; s.bStarve = v[kBStarve]; s.bLeak = v[kBLeak];
    s.bHum = v[kBHum]; s.bRam = std::clamp(i(kBRam), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Pitch step values (CC): -12 = 6, -7 = 30, -5 = 38, 0 = 63, +3 = 84, +4 = 88, +5 = 92, +7 = 100, +12 = 122.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Lo-Fi Crunch", { { kSampleRate, 44 }, { kBits, 46 }, { kFilter, 96 } } },
        { "Arcade Climb", { { kSequencer, 127 }, { kSeqMult, 30 }, { kSeqType, 0 }, { kSampleRate, 100 }, { kBits, 100 }, { kFilter, 127 },
                            { kStep1, 63 }, { kStep2, 92 }, { kStep3, 100 }, { kStep4, 122 }, { kStep5, 100 }, { kStep6, 92 } } },
        { "Video Game Out", { { kSequencer, 127 }, { kSeqMult, 50 }, { kSeqType, 1 }, { kSampleRate, 70 }, { kBits, 52 }, { kFilter, 118 },
                              { kStep1, 126 }, { kStep2, 60 }, { kStep3, 90 }, { kStep4, 30 }, { kStep5, 110 }, { kStep6, 8 } } },
        { "Max Stutter", { { kStutter, 3 }, { kSampleRate, 90 }, { kBits, 80 }, { kFilter, 127 }, { kSeqMult, 0 } } },
        { "Half-Speed Mud", { { kStutter, 96 }, { kSampleRate, 50 }, { kBits, 54 }, { kFilter, 90 } } },
        { "Double Time", { { kStutter, 72 }, { kSampleRate, 76 }, { kBits, 70 }, { kFilter, 122 }, { kLevel, 55 } } },
        { "Random Glitch", { { kStutter, 127 }, { kSampleRate, 60 }, { kBits, 60 }, { kFilter, 112 }, { kLevel, 55 } } },
        { "Ring Mod Seq", { { kSequencer, 127 }, { kSeqMult, 127 }, { kSeqType, 1 }, { kSampleRate, 110 }, { kBits, 90 }, { kFilter, 127 },
                            { kStep1, 126 }, { kStep2, 20 }, { kStep3, 126 }, { kStep4, 40 }, { kStep5, 126 }, { kStep6, 60 } } },
        { "Filter Chop", { { kSequencer, 127 }, { kSeqMult, 40 }, { kSeqType, 2 }, { kSampleRate, 100 }, { kBits, 100 }, { kFilter, 96 },
                           { kStep1, 126 }, { kStep2, 30 }, { kStep3, 80 }, { kStep4, 10 }, { kStep5, 126 }, { kStep6, 50 } } },
        { "Gate Rhythm", { { kSequencer, 127 }, { kSeqMult, 40 }, { kSeqType, 1 }, { kSampleRate, 120 }, { kBits, 110 }, { kFilter, 127 },
                           { kStep1, 126 }, { kStep2, 127 }, { kStep3, 126 }, { kStep4, 127 }, { kStep5, 126 }, { kStep6, 0 } } },
        { "Pick Octaves", { { kSequencer, 20 }, { kSeqMult, 40 }, { kSeqType, 0 }, { kSampleRate, 110 }, { kBits, 100 }, { kFilter, 127 },
                            { kStep1, 63 }, { kStep2, 6 }, { kStep3, 122 }, { kStep4, 0 }, { kStep5, 0 }, { kStep6, 0 } } },
        { "Tiny Speaker", { { kSampleRate, 34 }, { kBits, 40 }, { kFilter, 80 } } },
        { "Nine Bit Bass", { { kSampleRate, 60 }, { kBits, 70 }, { kFilter, 70 }, { kLevel, 70 } } },
        { "Bent: Bit Rot", { { kSampleRate, 70 }, { kBits, 70 }, { kBend, 1 }, { kBBitFlip, 80 }, { kBRam, 2 }, { kLevel, 31 } } },
        { "Bent: Scrambled Slices", { { kStutter, 40 }, { kBend, 1 }, { kBSkip, 110 }, { kSampleRate, 90 }, { kLevel, 55 } } },
        { "Bent: Feedback Loop", { { kBend, 1 }, { kBLeak, 90 }, { kSampleRate, 80 }, { kBits, 70 }, { kLevel, 50 } } },
        { "Bent: Wobbly Crystal", { { kBend, 1 }, { kBDrift, 100 }, { kSampleRate, 50 }, { kBits, 80 } } },
        { "Bent: Starved Converter", { { kBend, 1 }, { kBStarve, 96 }, { kBHum, 70 }, { kSampleRate, 90 }, { kBits, 90 } } },
    };
    return p;
}

}  // namespace bb
