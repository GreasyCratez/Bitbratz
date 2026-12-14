// bitbratz_engine.h - Bitbratz DSP: a stereo bit / sample-rate crusher with a ladder low-pass, a pick-triggered
// stutter and a 6-step sequencer, modelled on the Meris Ottobit Jr. Numbers and behaviour only; every choice the
// manual leaves open is listed in docs/DESIGN.md.
//
// SPDX-License-Identifier: MIT
//
// Header-only and free of the plugin framework so tests/dsp_test.cpp can drive it directly. Knob values are the
// pedal's MIDI values (0..127 floats), so a value here equals the CC value on the pedal.
//
// Signal path (our reading of the manual's order):
//
//   in -> input ring -> pick-attack detector (fast / slow envelopes)
//      -> STUTTER (on an attack: record one snippet = a 1/16 note of the tempo, play it back N times at 1x, 2x or 1/2
//                  speed, forward or reversed; HOLD repeats it until released)
//      -> PITCH (two-tap delay-line shifter, only while the sequencer is on a pitch step)
//      -> SAMPLE RATE (sample-and-hold, 48 Hz .. 48 kHz, the knob's map is a fit to the manual's 12 o'clock value)
//      -> BITS (mid-rise quantiser, 1 .. 24 bits, fractional depths)
//      -> FILTER (4-pole ladder-style low-pass, 96 Hz .. 24 kHz; the top of the knob is bypass)
//      -> SEQUENCER gain (mute steps) -> LEVEL -> MIX / ENGAGE against the dry signal
//
//   SEQUENCER: 6 steps; each step modifies one thing, chosen by the type switch: pitch (-12 .. +12 semitones),
//   sample rate (0 .. 100 % of the knob) or filter cutoff (0 .. 100 % of the knob); a step value of 0 skips the step,
//   127 mutes it. Step length = one quarter note / MULT (x1 .. x128 of the tempo), played Off / 1 / 2 / 4 / 8 passes
//   (started by a pick attack) or continuously.
//
// BENT page: circuit bends on the converter board (BIT FLIP, ADDR SKIP, CLOCK DRIFT, STARVE, LEAK, HUM, RAM word
// size). All of them are skipped while Bend is down (the stock crusher, bit for bit) and draw from their own generator.
//
// Memory per instance: 65536 + 36000 stereo float frames plus an 8192 delay line = about 1.1 MB.
// Realtime: nothing is allocated, locked or logged after construction.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace btb {

constexpr float kPi = 3.14159265358979f;
constexpr int kRing = 65536;            // input ring (frames)
constexpr int kRingMask = kRing - 1;
constexpr int kSnipCap = 36000;         // stutter snippet buffer (frames): up to 0.35 s at 96 kHz
constexpr int kPD = 8192;               // pitch shifter delay line
constexpr int kPDMask = kPD - 1;
constexpr int kSteps = 6;

inline float clamp127(float v) { return std::clamp(v, 0.0f, 127.0f); }

struct Rng
{
    uint32_t s = 0x9E3779B9u;
    explicit Rng(uint32_t seed = 0x9E3779B9u) : s(seed ? seed : 1u) {}
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 8388608.0f) - 1.0f; }   // -1..1
    float uni() { return 0.5f * next() + 0.5f; }
};

inline float softClip(float x)
{
    if (x > -0.25f && x < 0.25f) return x * (1.0f - 0.2963f * x * x);
    x = std::clamp(x, -3.0f, 3.0f);
    return x * (27.0f + x * x) / (27.0f + 9.0f * x * x);
}
inline float flush0(float x) { return std::fabs(x) < 1e-18f ? 0.0f : x; }
inline float limiter(float x)    // identity below 0.9, then a smooth knee that never reaches 1
{
    const float a = std::fabs(x);
    if (a <= 0.9f) return x;
    const float t = (a - 0.9f) * 10.0f;
    const float y = 0.9f + 0.1f * (t / (1.0f + t));
    return x < 0.0f ? -y : y;
}
inline float psin(float ph)      // parabolic sine, ph in [0,1)
{
    const float x = 2.0f * ph - 1.0f;
    return 4.0f * x * (1.0f - std::fabs(x));
}

// ---------------------------------------------------------------------------------------------------------------
// Knob maps (the CC value -> what it does). Pure functions so the skin, the tests and the plugin agree.
// ---------------------------------------------------------------------------------------------------------------
// SAMPLE RATE: 48 Hz .. 48 kHz. Fit: f = 48 kHz * (v/127)^2 reproduces the manual's factory value (CC 63 = 11930 Hz).
inline float srHz(float v) { const float n = clamp127(v) / 127.0f; return std::max(48.0f, 48000.0f * n * n); }
// BITS: 1 .. 24 bits. Fit: 1 + 23 * (v/127)^1.5 reproduces the manual's factory value (CC 58 = 8 bits).
inline float bitsOf(float v) { const float n = clamp127(v) / 127.0f; return 1.0f + 23.0f * n * std::sqrt(n); }
// FILTER: 96 Hz .. 24 kHz. Fit: 96 * 250^(n^0.87) reproduces the manual's factory value (CC 63 = 1926 Hz). 127 = bypass.
inline float filterHz(float v) { const float n = clamp127(v) / 127.0f; return 96.0f * std::pow(250.0f, std::pow(n, 0.87f)); }
inline bool filterBypass(float v) { return v >= 126.5f; }
// TEMPO CC 15: 23.4 .. 6000 BPM, logarithmic. The manual's factory tempo (CC 42 = 143 BPM) is within 2.5 %.
inline float bpmOfCC(float v) { return 23.4f * std::pow(6000.0f / 23.4f, clamp127(v) / 127.0f); }
// SEQUENCER MULT CC 21: x1, x2, x4 ... x128 (the manual's ranges)
inline int multIndex(float v) { const int i = (int)std::lround(clamp127(v)); return i <= 0 ? 0 : i <= 19 ? 1 : i <= 39 ? 2 : i <= 59 ? 3 : i <= 79 ? 4 : i <= 99 ? 5 : i <= 119 ? 6 : 7; }
inline int multOf(float v) { return 1 << multIndex(v); }
// SEQUENCER (play mode) CC 20: 0 = off, 1 / 2 / 4 / 8 passes, -1 = continuous
inline int playOf(float v)
{
    const int i = (int)std::lround(clamp127(v));
    return i <= 3 ? 0 : i <= 32 ? 1 : i <= 59 ? 2 : i <= 87 ? 4 : i <= 115 ? 8 : -1;
}

// STUTTER CC 19: 23 positions: off, 3 speeds x 7 repeat counts, random
struct StutSel { int mode = 0; float speed = 1.0f; int count = 1; };   // mode 0 off, 1 fixed, 2 random
inline StutSel stutterOf(float v)
{
    static const int upper[22] = { 0, 11, 17, 22, 28, 34, 40, 45, 51, 57, 63, 68, 74, 80, 86, 91, 97, 103, 109, 114, 120, 126 };
    static const int counts[7] = { 1, 2, 3, 4, 6, 8, 16 };
    StutSel r;
    const int i = (int)std::lround(clamp127(v));
    if (i <= 0) return r;
    if (i >= 127) { r.mode = 2; return r; }
    int k = 1;
    while (k < 21 && upper[k] < i) ++k;
    const int idx = k - 1;
    r.mode = 1;
    r.speed = (idx / 7) == 0 ? 1.0f : (idx / 7) == 1 ? 2.0f : 0.5f;
    r.count = counts[idx % 7];
    return r;
}

// STEP value (CC 22-27): 0 = skip, 127 = mute, otherwise a pitch step (-12 .. +12) or a percentage
struct StepVal { int kind = 0; int semis = 0; float pct = 1.0f; };   // kind 0 skip, 1 mute, 2 value
inline StepVal stepOf(float v, int type)
{
    static const int upper[25] = { 12, 16, 20, 24, 28, 32, 36, 40, 45, 49, 53, 57, 73, 77, 81, 86, 90, 94, 98, 102, 106, 110, 114, 118, 126 };
    StepVal r;
    const int i = (int)std::lround(clamp127(v));
    if (i <= 0) return r;
    r.kind = 1;
    if (i >= 127) return r;
    r.kind = 2;
    if (type == 0)
    {
        int k = 0;
        while (k < 24 && upper[k] < i) ++k;
        r.semis = k - 12;
    }
    else r.pct = (float)(i - 1) / 125.0f;
    return r;
}

inline float levelGain(float v) { v = clamp127(v); return v <= 64.0f ? std::pow(v / 64.0f, 1.6f) : 1.0f + (v - 64.0f) / 63.0f; }

// ---------------------------------------------------------------------------------------------------------------
struct Settings
{
    float level = 64, sampleRate = 56, stutter = 0, filter = 110, sequencer = 0, bits = 58, seqMult = 50, mix = 127;
    int seqType = 0;                 // 0 pitch, 1 sample rate, 2 filter
    float step[kSteps] = { 38, 26, 3, 102, 87, 63 };
    bool engage = true, hold = false;
    double bpm = 120.0;              // already resolved by the plugin (MPC tempo, or the TEMPO knob)
    bool bend = false;
    float bBitFlip = 0, bSkip = 0, bDrift = 0, bStarve = 0, bLeak = 0, bHum = 0;
    int bRam = 0;                    // 0 = 16 bit (stock), 1 = 12 bit, 2 = 8 bit
};

class Engine
{
public:
    Engine()
    {
        for (int c = 0; c < 2; ++c)
        {
            ring_[c].assign(kRing, 0.0f);
            snip_[c].assign(kSnipCap, 0.0f);
            dl_[c].assign(kPD, 0.0f);
        }
        for (int k = -12; k <= 12; ++k) ratioTab_[k + 12] = std::pow(2.0f, (float)k / 12.0f);
        prepare(48000.0f);
        reset();
    }

    void prepare(float fs)
    {
        fs_ = fs > 8000.0f ? fs : 48000.0f;
        kFA_ = 1.0f - std::exp(-1.0f / (0.0008f * fs_)); kFR_ = 1.0f - std::exp(-1.0f / (0.012f * fs_));
        kSA_ = 1.0f - std::exp(-1.0f / (0.060f * fs_)); kSR_ = 1.0f - std::exp(-1.0f / (0.200f * fs_));
        pre_ = (int)(0.002f * fs_);
        fadeSnip_ = (int)(0.001f * fs_);
        refractory_ = (int)(0.05f * fs_);
        pitchD_ = std::min(0.08f * fs_, (float)(kPD - 8));
        kEg_ = 1.0f - std::exp(-1.0f / (0.005f * fs_));
        kSg_ = 1.0f - std::exp(-1.0f / (0.001f * fs_));
        kSgOut_ = 1.0f - std::exp(-1.0f / (0.002f * fs_));
        humInc_ = 50.0f / fs_;
        kDc_ = 1.0f - 2.0f * kPi * 8.0f / fs_;
    }

    void reset()
    {
        for (int c = 0; c < 2; ++c)
        {
            std::fill(ring_[c].begin(), ring_[c].end(), 0.0f);
            std::fill(snip_[c].begin(), snip_[c].end(), 0.0f);
            std::fill(dl_[c].begin(), dl_[c].end(), 0.0f);
            hold_[c] = 0.0f; dcX_[c] = dcY_[c] = 0.0f;
            for (int k = 0; k < 4; ++k) lp_[c][k] = 0.0f;
        }
        rw_ = 0; wp_ = 0; phase_ = 0.0f;
        fast_ = slow_ = 0.0f; cool_ = 0;
        stState_ = 0; stGain_ = 0.0f; stPos_ = 0.0; stWait_ = 0; stLen_ = 1; stPass_ = 0; stInf_ = false; stByHold_ = false;
        stSpeed_ = 1.0f; stRev_ = false; stCount_ = 1;
        running_ = false; sIdx_ = 0; sPh_ = 0.0; passes_ = 0; curKind_ = 0; curSemis_ = 0; curPct_ = 1.0f;
        acc_ = 0.0f; egS_ = 1.0f; lvlS_ = 1.0f; mixS_ = 1.0f; fMix_ = 0.0f; pm_ = 0.0f; ratioS_ = 1.0f; gainS_ = 1.0f;
        srS_ = 48000.0f; gS_ = 1.0f; gT_ = 1.0f; srT_ = 48000.0f; ratioT_ = 1.0f; pmT_ = 0.0f; gainT_ = 1.0f;
        started_ = false;
        fbL_ = fbR_ = 0.0f; drift_ = driftTgt_ = 0.0f; driftCnt_ = 0; flipMask_ = 0; flipCnt_ = 0; humPh_ = 0.0f;
        rng_ = Rng(0x2545F491u); bendRng_ = Rng(0x6C8E9CF5u);
        holdFlag_ = false;
    }

    // Per block, before process().
    void set(const Settings& s)
    {
        s_ = s;
        s_.level = clamp127(s.level); s_.sampleRate = clamp127(s.sampleRate); s_.stutter = clamp127(s.stutter);
        s_.filter = clamp127(s.filter); s_.sequencer = clamp127(s.sequencer); s_.bits = clamp127(s.bits);
        s_.seqMult = clamp127(s.seqMult); s_.mix = clamp127(s.mix);
        s_.seqType = std::clamp(s.seqType, 0, 2);
        s_.bpm = std::clamp(s.bpm, 20.0, 6000.0);
        for (int k = 0; k < kSteps; ++k) s_.step[k] = clamp127(s.step[k]);
        s_.bBitFlip = clamp127(s.bBitFlip); s_.bSkip = clamp127(s.bSkip); s_.bDrift = clamp127(s.bDrift);
        s_.bStarve = clamp127(s.bStarve); s_.bLeak = clamp127(s.bLeak); s_.bHum = clamp127(s.bHum);
        s_.bRam = std::clamp(s.bRam, 0, 2);

        srBase_ = std::min(srHz(s_.sampleRate), fs_);
        srBypass_ = srBase_ >= 0.98f * fs_;
        bitsBase_ = bitsOf(s_.bits);
        filtBase_ = filterHz(s_.filter);
        fbypassT_ = filterBypass(s_.filter) ? 1.0f : 0.0f;
        stSel_ = stutterOf(s_.stutter);
        playMode_ = playOf(s_.sequencer);
        stepLen_ = std::max(0.5, (double)fs_ * 60.0 / (s_.bpm * (double)multOf(s_.seqMult)));
        for (int k = 0; k < kSteps; ++k) sv_[k] = stepOf(s_.step[k], s_.seqType);
        const double beatSec = 60.0 / s_.bpm;
        L_ = std::clamp((int)(beatSec * 0.25 * fs_), (int)(0.008f * fs_), std::min((int)(0.35f * fs_), kSnipCap - 8));
        lvl_ = levelGain(s_.level);
        mixT_ = s_.mix / 127.0f;
        egT_ = s_.engage ? 1.0f : 0.0f;
        const float tau = (float)std::clamp(stepLen_ / fs_ * 0.12, 0.0002, 0.003);
        kSlew_ = 1.0f - std::exp(-1.0f / (tau * fs_));
        thr_ = 0.005f;
        leakG_ = 0.75f * s_.bLeak / 127.0f;
        humG_ = 0.07f * s_.bHum / 127.0f;

        // sequencer start / stop from the play mode
        const bool anyStep = sv_[0].kind || sv_[1].kind || sv_[2].kind || sv_[3].kind || sv_[4].kind || sv_[5].kind;
        if (playMode_ == 0 || !anyStep) { if (running_) stopSeq(); }
        else if (playMode_ < 0 && !running_) startSeq(-1);
        if (playMode_ != lastPlay_) { lastPlay_ = playMode_; if (playMode_ > 0 && running_) stopSeq(); }
        refreshTargets();
        holdFlag_ = s_.hold;
    }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        const bool bend = s_.bend;
        const float fs = fs_;
        const float invFs = 1.0f / fs;
        const float qL = std::pow(2.0f, std::max(0.0f, bitsBase_ - (bend ? 5.0f * s_.bStarve / 127.0f : 0.0f) - 1.0f));
        const bool quantOn = (bitsBase_ - (bend ? 5.0f * s_.bStarve / 127.0f : 0.0f)) < 23.5f;
        for (int i = 0; i < n; ++i)
        {
            const float dryL = inL[i], dryR = inR[i];
            float cl = dryL, cr = dryR;
            // --- bends on the input (LEAK, HUM) ---
            if (bend && s_.bLeak > 0.0f) { cl += leakG_ * softClip(fbL_); cr += leakG_ * softClip(fbR_); }
            if (bend && s_.bHum > 0.0f)
            {
                humPh_ += humInc_; if (humPh_ >= 1.0f) humPh_ -= 1.0f;
                float h2 = humPh_ * 3.0f; h2 -= (float)(int)h2;
                const float h = humG_ * (psin(humPh_) + 0.4f * psin(h2));
                cl += h; cr += h;
            }
            ring_[0][rw_] = cl; ring_[1][rw_] = cr;
            rw_ = (rw_ + 1) & kRingMask;

            // --- pick-attack detector ---
            const float a = std::fabs(0.5f * (cl + cr));
            const float slowPrev = slow_;
            fast_ += (a > fast_ ? kFA_ : kFR_) * (a - fast_);
            slow_ += (a > slow_ ? kSA_ : kSR_) * (a - slow_);
            fast_ = flush0(fast_); slow_ = flush0(slow_);
            bool onset = false;
            if (cool_ > 0) --cool_;
            else if (fast_ > thr_ && fast_ > 2.2f * slowPrev) { onset = true; cool_ = refractory_; }

            // --- stutter ---
            float sl = cl, sr = cr;
            stutterTick(onset, sl, sr);

            // --- sequencer ---
            seqTick(onset);
            ratioS_ += (ratioT_ - ratioS_) * kSlew_;
            pm_ += (pmT_ - pm_) * kSlew_;
            gainS_ += (gainT_ - gainS_) * kSlew_;
            srS_ += (srT_ - srS_) * kSlew_;
            gS_ += (gT_ - gS_) * kSlew_;
            fMix_ += (fbypassT_ - fMix_) * kEg_; if (std::fabs(fMix_ - fbypassT_) < 1e-5f) fMix_ = fbypassT_;

            // --- pitch ---
            dl_[0][wp_] = sl; dl_[1][wp_] = sr;
            float pl = sl, pr = sr;
            if (pm_ > 1e-4f || pmT_ > 0.0f)
            {
                phase_ += (1.0f - ratioS_) / pitchD_;
                phase_ -= std::floor(phase_);
                float ph2 = phase_ + 0.5f; ph2 -= std::floor(ph2);
                float q = phase_ + 0.25f; q -= std::floor(q);
                const float w1 = 0.5f - 0.5f * psin(q);
                const float d1 = phase_ * pitchD_, d2 = ph2 * pitchD_;
                float t1l, t1r, t2l, t2r;
                tap(d1, t1l, t1r); tap(d2, t2l, t2r);
                const float shL = t1l * w1 + t2l * (1.0f - w1), shR = t1r * w1 + t2r * (1.0f - w1);
                pl = sl + (shL - sl) * pm_; pr = sr + (shR - sr) * pm_;
            }
            wp_ = (wp_ + 1) & kPDMask;

            // --- sample rate (sample and hold) ---
            float rate = srS_;
            if (bend && s_.bDrift > 0.0f) { driftTick(); rate *= 1.0f + 0.15f * (s_.bDrift / 127.0f) * drift_; }
            float ql = pl, qr = pr;
            if (!(srBypass_ && std::fabs(srT_ - srBase_) < 1.0f && !running_))
            {
                acc_ += std::min(rate, fs) * invFs;
                if (acc_ >= 1.0f) { acc_ -= 1.0f; if (acc_ > 1.0f) acc_ = 0.0f; hold_[0] = pl; hold_[1] = pr; }
                ql = hold_[0]; qr = hold_[1];
            }

            // --- bits ---
            if (quantOn)
            {
                ql = (std::floor(ql * qL) + 0.5f) / qL; qr = (std::floor(qr * qL) + 0.5f) / qL;
                // the mid-rise quantiser leaves half a step of DC on silence: a 8 Hz high-pass takes it out
                const float yl = ql - dcX_[0] + kDc_ * dcY_[0], yr = qr - dcX_[1] + kDc_ * dcY_[1];
                dcX_[0] = ql; dcX_[1] = qr; dcY_[0] = flush0(yl); dcY_[1] = flush0(yr);
                ql = yl; qr = yr;
            }

            // --- ladder low-pass ---
            float fl = ql, fr = qr;
            {
                const float g = gS_, G = g / (1.0f + g);
                for (int c = 0; c < 2; ++c)
                {
                    float x = c == 0 ? ql : qr;
                    for (int k = 0; k < 4; ++k)
                    {
                        const float v = (x - lp_[c][k]) * G;
                        const float y = v + lp_[c][k];
                        lp_[c][k] = flush0(y + v);
                        x = y;
                    }
                    (c == 0 ? fl : fr) = x;
                }
                if (fMix_ >= 0.99999f) { fl = ql; fr = qr; }
                else { fl += (ql - fl) * fMix_; fr += (qr - fr) * fMix_; }
            }
            float wetL = fl * gainS_, wetR = fr * gainS_;

            // --- bends on the wet signal ---
            if (bend)
            {
                if (s_.bStarve > 0.0f) { wetL = starve(wetL); wetR = starve(wetR); }
                if (s_.bBitFlip > 0.0f)
                {
                    if (--flipCnt_ <= 0)
                    {
                        flipCnt_ = 256 + (int)(bendRng_.uni() * 1792.0f);
                        flipMask_ = 0;
                        const int bits = (int)(s_.bBitFlip / 127.0f * 5.0f + bendRng_.uni() * 1.5f);
                        for (int b = 0; b < bits; ++b) flipMask_ |= 1 << (4 + (int)(bendRng_.uni() * 10.99f));
                    }
                    wetL = flip(wetL); wetR = flip(wetR);
                }
                if (s_.bHum > 0.0f) { wetL += 0.5f * humG_ * psin(humPh_); wetR += 0.5f * humG_ * psin(humPh_); }
            }
            fbL_ = flush0(wetL); fbR_ = flush0(wetR);
            wetL = limiter(wetL * lvl_); wetR = limiter(wetR * lvl_);

            // --- mix / engage ---
            lvlS_ = lvl_;
            mixS_ += (mixT_ - mixS_) * kEg_;
            egS_ += (egT_ - egS_) * kEg_;
            if (std::fabs(mixS_ - mixT_) < 1e-5f) mixS_ = mixT_;
            if (std::fabs(egS_ - egT_) < 1e-5f) egS_ = egT_;
            const float wm = mixS_ * egS_;
            outL[i] = dryL * (1.0f - wm) + wetL * wm;
            outR[i] = dryR * (1.0f - wm) + wetR * wm;
        }
    }

    // Read-only view for the tests / screen
    bool seqRunning() const { return running_; }
    int stutterState() const { return stState_; }
    float srSample() const { return srS_; }

private:
    // ----------------------------------------------------------------------------------------------------------
    void tap(float d, float& l, float& r) const
    {
        const float pos = (float)wp_ - d;
        const int i0 = (int)std::floor(pos);
        const float f = pos - (float)i0;
        const int a = i0 & kPDMask, b = (i0 + 1) & kPDMask;
        l = dl_[0][a] + (dl_[0][b] - dl_[0][a]) * f;
        r = dl_[1][a] + (dl_[1][b] - dl_[1][a]) * f;
    }

    static float tanG(float fc, float fs)
    {
        fc = std::clamp(fc, 20.0f, 0.47f * fs);
        return std::tan(kPi * fc / fs);
    }

    // targets of the smoothed modulators from the base knobs and the sequencer's current step
    void refreshTargets()
    {
        float ratio = 1.0f, pm = 0.0f, gain = 1.0f, sr = srBase_, fc = filtBase_;
        if (running_)
        {
            if (curKind_ == 1) gain = 0.0f;
            else if (curKind_ == 2)
            {
                if (s_.seqType == 0) { ratio = ratioTab_[std::clamp(curSemis_, -12, 12) + 12]; pm = curSemis_ != 0 ? 1.0f : 0.0f; }
                else if (s_.seqType == 1) sr = std::max(20.0f, srBase_ * curPct_);
                else fc = std::max(20.0f, filtBase_ * curPct_);
            }
        }
        ratioT_ = ratio; pmT_ = pm; gainT_ = gain; srT_ = std::min(sr, fs_);
        gT_ = tanG(fc, fs_);
        if (!started_) { started_ = true; ratioS_ = ratio; gainS_ = gain; srS_ = srT_; gS_ = gT_; fMix_ = fbypassT_; pm_ = pm; mixS_ = mixT_; egS_ = egT_; }
    }

    int nextStep(int from, bool& wrapped) const    // next non-skipped step after `from`
    {
        wrapped = false;
        int i = from;
        for (int k = 0; k < kSteps; ++k)
        {
            ++i;
            if (i >= kSteps) { i = 0; wrapped = true; }
            if (sv_[i].kind != 0) return i;
        }
        return -1;
    }
    void loadStep()
    {
        curKind_ = sv_[sIdx_].kind; curSemis_ = sv_[sIdx_].semis; curPct_ = sv_[sIdx_].pct;
    }
    void startSeq(int passes)
    {
        int first = -1;
        for (int k = 0; k < kSteps; ++k) if (sv_[k].kind != 0) { first = k; break; }
        if (first < 0) { running_ = false; return; }
        running_ = true; sIdx_ = first; sPh_ = 0.0; passes_ = passes; loadStep();
        refreshTargets();
    }
    void stopSeq() { running_ = false; curKind_ = 0; refreshTargets(); }

    void seqTick(bool onset)
    {
        if (playMode_ > 0 && onset) startSeq(playMode_);
        if (!running_) return;
        sPh_ += 1.0;
        bool changed = false;
        while (sPh_ >= stepLen_ && running_)
        {
            sPh_ -= stepLen_;
            bool wrapped = false;
            const int nx = nextStep(sIdx_, wrapped);
            if (nx < 0) { stopSeq(); return; }
            if (wrapped && passes_ > 0 && --passes_ == 0) { stopSeq(); return; }
            sIdx_ = nx; loadStep(); changed = true;
        }
        if (changed) refreshTargets();
    }

    // ----- stutter ------------------------------------------------------------------------------------------
    void beginSnippet()
    {
        const int L = stLen_;
        int start = (rw_ - L) & kRingMask;
        const float q = s_.bend && s_.bRam > 0 ? (s_.bRam == 1 ? 2048.0f : 128.0f) : 0.0f;
        for (int c = 0; c < 2; ++c)
        {
            const std::vector<float>& rg = ring_[c];
            for (int k = 0; k < L; ++k)
            {
                float v = rg[(size_t)((start + k) & kRingMask)];
                if (q > 0.0f) v = std::floor(v * q + 0.5f) / q;
                snip_[c][(size_t)k] = v;
            }
            const int f = std::min(fadeSnip_, L / 4);
            for (int k = 0; k < f; ++k)
            {
                const float w = std::sin(0.5f * kPi * (float)k / (float)f);
                snip_[c][(size_t)k] *= w; snip_[c][(size_t)(L - 1 - k)] *= w;
            }
        }
        float spd = stSel_.speed; int cnt = stSel_.count; bool rev = false;
        if (stSel_.mode == 2)
        {
            static const float sp[3] = { 1.0f, 2.0f, 0.5f };
            static const int cn[7] = { 1, 2, 3, 4, 6, 8, 16 };
            spd = sp[(int)(rng_.uni() * 2.999f)]; cnt = cn[(int)(rng_.uni() * 6.999f)]; rev = rng_.uni() < 0.5f;
        }
        stSpeed_ = spd; stCount_ = cnt; stRev_ = rev;
        stPos_ = rev ? (double)(L - 1) : 0.0;
        stPass_ = cnt;
        stInf_ = holdFlag_; stByHold_ = holdFlag_;
        stState_ = 2; stEnd_ = false;
    }

    void stutterTick(bool onset, float& sl, float& sr)
    {
        if (stSel_.mode == 0)
        {
            if (stState_ == 1) stState_ = 0;
            if (stState_ == 2) stState_ = 3;          // knob turned to Off while playing: fade out
        }
        if (stState_ == 0)
        {
            if (onset && stSel_.mode != 0)
            {
                stLen_ = L_;
                stWait_ = std::max(1, L_ - pre_);
                stState_ = 1;
            }
        }
        else if (stState_ == 1)
        {
            if (--stWait_ <= 0) beginSnippet();
        }
        if (stState_ == 2)
        {
            // hold pressed / released during playback
            // (mark it as hold-made, or a hold pressed mid-playback is never released: the note stuck on)
            if (holdFlag_) { stInf_ = true; stByHold_ = true; }
            else if (stByHold_ && stInf_) { stInf_ = false; stByHold_ = false; stState_ = 3; }
        }
        if (stState_ == 2 || stState_ == 3)
        {
            stGain_ += ((stState_ == 2 ? 1.0f : 0.0f) - stGain_) * (stState_ == 2 ? kSg_ : kSgOut_);
            const int L = stLen_;
            const int i0 = std::clamp((int)stPos_, 0, L - 1), i1 = std::min(i0 + 1, L - 1);
            const float f = (float)(stPos_ - (double)i0);
            const float pl = snip_[0][(size_t)i0] + (snip_[0][(size_t)i1] - snip_[0][(size_t)i0]) * f;
            const float pr = snip_[1][(size_t)i0] + (snip_[1][(size_t)i1] - snip_[1][(size_t)i0]) * f;
            sl += (pl - sl) * stGain_; sr += (pr - sr) * stGain_;
            if (!stEnd_) stPos_ += stRev_ ? -(double)stSpeed_ : (double)stSpeed_;
            if (!stEnd_ && (stPos_ >= (double)L || stPos_ < 0.0))
            {
                if (stState_ == 2 && !stInf_ && --stPass_ <= 0)
                {   // finished: park on the (silent) snippet edge while the gain fades out
                    stState_ = 3; stEnd_ = true; stPos_ = stRev_ ? 0.0 : (double)(L - 1);
                    return;
                }
                stPos_ = stRev_ ? stPos_ + (double)L : stPos_ - (double)L;
                if (stPos_ < 0.0 || stPos_ >= (double)L) stPos_ = stRev_ ? (double)(L - 1) : 0.0;
                if (s_.bend && s_.bSkip > 0.0f && bendRng_.uni() < 0.6f * s_.bSkip / 127.0f)
                    stPos_ = std::floor(bendRng_.uni() * 8.0f) * ((double)L / 8.0);
            }
            if (stState_ == 3 && stGain_ < 0.001f) { stState_ = 0; stGain_ = 0.0f; }
        }
    }

    // ----- bends ----------------------------------------------------------------------------------------------
    float starve(float x)
    {
        const float a = s_.bStarve / 127.0f;
        x *= 1.0f - 0.35f * a * std::min(1.0f, std::fabs(x) * 2.0f);
        return x + 0.002f * a * bendRng_.next();
    }
    float flip(float x) const
    {
        const int v = (int)std::lround(std::clamp(x, -1.0f, 1.0f) * 32767.0f) ^ flipMask_;
        return (float)std::clamp(v, -32768, 32767) / 32767.0f;
    }
    void driftTick()
    {
        if (--driftCnt_ <= 0) { driftCnt_ = (int)(0.4f * fs_); driftTgt_ = bendRng_.next(); }
        drift_ += (driftTgt_ - drift_) * (1.0f / (0.5f * fs_));
    }

    // ----------------------------------------------------------------------------------------------------------
    Settings s_;
    float fs_ = 48000.0f;
    std::vector<float> ring_[2], snip_[2], dl_[2];
    int rw_ = 0, wp_ = 0;
    float phase_ = 0.0f, pitchD_ = 1680.0f;
    float ratioTab_[25] = {};
    // detector
    float fast_ = 0, slow_ = 0, kFA_ = 0, kFR_ = 0, kSA_ = 0, kSR_ = 0, thr_ = 0.005f;
    int cool_ = 0, refractory_ = 2400, pre_ = 96, fadeSnip_ = 48;
    // stutter
    StutSel stSel_;
    int stState_ = 0;        // 0 idle, 1 recording, 2 playing, 3 fading out
    float stGain_ = 0, stSpeed_ = 1, kSg_ = 0.02f, kSgOut_ = 0.01f;
    double stPos_ = 0;
    int stWait_ = 0, stLen_ = 1, stPass_ = 0, stCount_ = 1, L_ = 6000;
    bool stEnd_ = false, stInf_ = false, stByHold_ = false, stRev_ = false, holdFlag_ = false;
    // sequencer
    StepVal sv_[kSteps];
    bool running_ = false;
    int sIdx_ = 0, passes_ = 0, playMode_ = 0, lastPlay_ = 0, curKind_ = 0, curSemis_ = 0;
    double sPh_ = 0, stepLen_ = 12000;
    float curPct_ = 1.0f;
    // modulators and their smoothing
    float kSlew_ = 0.05f, kEg_ = 0.01f;
    float ratioS_ = 1, ratioT_ = 1, pm_ = 0, pmT_ = 0, gainS_ = 1, gainT_ = 1, srS_ = 48000, srT_ = 48000, gS_ = 1, gT_ = 1;
    float srBase_ = 48000, bitsBase_ = 24, filtBase_ = 24000, fbypassT_ = 1, fMix_ = 0;
    bool srBypass_ = false, started_ = false;
    float acc_ = 0, hold_[2] = { 0, 0 }, lp_[2][4] = {};
    float dcX_[2] = { 0, 0 }, dcY_[2] = { 0, 0 }, kDc_ = 0.999f;
    float lvl_ = 1, lvlS_ = 1, mixT_ = 1, mixS_ = 1, egT_ = 1, egS_ = 1;
    // bends
    float fbL_ = 0, fbR_ = 0, leakG_ = 0, humG_ = 0, humInc_ = 0, humPh_ = 0;
    float drift_ = 0, driftTgt_ = 0; int driftCnt_ = 0;
    int flipMask_ = 0, flipCnt_ = 0;
    Rng rng_{ 0x2545F491u }, bendRng_{ 0x6C8E9CF5u };
};

}  // namespace btb
