// Bitbratz.cpp - Bitbratz: a bit / sample-rate crusher with a ladder filter, a pick-triggered stutter and a 6-step
// sequencer, an insert effect for standalone MPCs, modelled on the Ottobit Jr. pedal. Every knob holds the pedal's own
// MIDI CC value.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/bitbratz_engine.h, the parameter list and CC map in src/bitbratz_params.h, the defaults /
// settings map / factory programs in src/bitbratz_map.h (all shared with the tests). This file resolves the tempo
// (the MPC's while it plays, else the tapped one, else the TEMPO knob), feeds the engine and formats the values.
//
// Threads: built the MoodRing 0.1.3 way. Bitbratz never calls the host (the exception: a short report after a preset pick, see gc_preset_report.h), never writes its own parameters and starts no
// threads. prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a
// flag and the engine is reset at the start of the next block, on the audio thread. TAP acts on any change of its
// parameter (each touch flips it), so nothing has to reset it.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output, so there is no MIDI code. The parameter values are
// the pedal's CC values; docs/CC-MAP.md shows how to drive the real pedal from an MPC MIDI track.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "bitbratz_engine.h"
#include "bitbratz_map.h"
#include "bitbratz_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <string>
#include <vector>

using namespace bb;

class Bitbratz : public mpc::Plugin
{
public:
    Bitbratz() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, int idx) { addParam(floatParam(id, name, 0.0f, 127.0f, kDef[idx], "", 0)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int idx) { addParam(choiceParam(id, name, std::move(c), (int)kDef[idx])); };
        auto sw = [&](const char* id, const char* name, int idx) { addParam(boolParam(id, name, kDef[idx] >= 0.5f)); };
        knob("level", "Level", kLevel);
        // pedal face
        knob("samplerate", "Sample Rate", kSampleRate);
        knob("stutter", "Stutter", kStutter);
        { Param p = boolParam("tap", "Tap", false); p.automatable = false; addParam(p); }
        knob("filter", "Filter", kFilter);
        knob("sequencer", "Sequencer", kSequencer);
        knob("bits", "Bits", kBits);
        knob("seqmult", "Seq Mult", kSeqMult);
        tri("seqtype", "Seq Type", { "Pitch", "Rate", "Filter" }, kSeqType);
        sw("engage", "Engage", kEngage);
        // the ALT layer
        knob("step1", "Step 1", kStep1);
        knob("step2", "Step 2", kStep2);
        knob("step3", "Step 3", kStep3);
        knob("step4", "Step 4", kStep4);
        knob("step5", "Step 5", kStep5);
        knob("step6", "Step 6", kStep6);
        sw("hold", "Hold", kHold);
        // ours
        knob("mix", "Mix", kMix);
        knob("tempo", "Tempo", kTempo);
        sw("sync", "Sync", kSync);
        // BENT page: circuit bends on the converter board. Plugin-only (no pedal CC); inert while Bend is down.
        knob("b_bitflip", "Bit Flip", kBBitFlip);   // stray bits on a data line: crackle and crunch
        knob("b_skip", "Addr Skip", kBSkip);        // a stuck address line: the stutter playhead jumps between slices
        knob("b_drift", "Drift", kBDrift);          // finger on the clock crystal: the sample clock wanders
        knob("b_starve", "Starve", kBStarve);       // starved supply: fewer bits, sag, noise
        knob("b_leak", "Leak", kBLeak);             // output bodged back to the input
        knob("b_hum", "Hum", kBHum);                // body contact: mains hum
        tri("b_ram", "RAM", { "16 bit", "12 bit", "8 bit" }, kBRam);   // word size of the stutter memory
        addParam(boolParam("b_bend", "Bend", false));                   // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Bitbratz: parameter count mismatch");
        addPrograms();
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();

        const int n = ctx.numFrames;
        float v[kNumParams];
        for (int i = 0; i < kNumParams; ++i) v[i] = param(i).toPlain(getNormalised(i));
        btb::Settings s = toSettings(v);

        // TAP: each touch flips the parameter; two taps within 2 s set the tempo
        tapAge_ += (double)n / fs_;
        const float t = getNormalised(kTap);
        if (t != lastTap_)
        {
            lastTap_ = t;
            if (tapAge_ > 0.1 && tapAge_ < 2.0) tapBpm_ = std::clamp(60.0 / tapAge_, 23.4, 600.0);
            tapAge_ = 0.0;
        }
        const float tempoV = v[kTempo];
        if (tempoV != lastTempo_) { lastTempo_ = tempoV; tapBpm_ = 0.0; }   // moving the TEMPO knob wins over an old tap

        double bpm = s.bpm;
        if (tapBpm_ > 0.0) bpm = tapBpm_;
        if (v[kSync] >= 0.5f && ctx.transport.playing && ctx.transport.tempoValid) bpm = std::clamp(ctx.transport.bpm, 20.0, 400.0);
        s.bpm = bpm;
        lastBpm_.store((float)bpm, std::memory_order_relaxed);

        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        switch (index)
        {
            case kLevel:
            {
                const float g = btb::levelGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kSampleRate:
            {
                const float f = btb::srHz(v);
                if (f >= 1000.0f) std::snprintf(buf, sizeof buf, "%.1f kHz", (double)f * 0.001); else std::snprintf(buf, sizeof buf, "%.0f Hz", (double)f);
                out = buf; return true;
            }
            case kBits:
                std::snprintf(buf, sizeof buf, "%.1f bit", (double)btb::bitsOf(v)); out = buf; return true;
            case kFilter:
            {
                if (btb::filterBypass(v)) { out = "Open"; return true; }
                const float f = btb::filterHz(v);
                if (f >= 1000.0f) std::snprintf(buf, sizeof buf, "%.1f kHz", (double)f * 0.001); else std::snprintf(buf, sizeof buf, "%.0f Hz", (double)f);
                out = buf; return true;
            }
            case kStutter:
            {
                const btb::StutSel s = btb::stutterOf(v);
                if (s.mode == 0) { out = "Off"; return true; }
                if (s.mode == 2) { out = "Random"; return true; }
                std::snprintf(buf, sizeof buf, "%s x%d", s.speed > 1.5f ? "2x" : (s.speed < 0.75f ? "1/2" : "1x"), s.count);
                out = buf; return true;
            }
            case kSequencer:
            {
                const int m = btb::playOf(v);
                if (m == 0) out = "Off"; else if (m < 0) out = "Loop";
                else { std::snprintf(buf, sizeof buf, "%d pass", m); out = buf; }
                return true;
            }
            case kSeqMult:
                std::snprintf(buf, sizeof buf, "x%d", btb::multOf(v)); out = buf; return true;
            case kStep1: case kStep2: case kStep3: case kStep4: case kStep5: case kStep6:
            {
                const btb::StepVal sv = btb::stepOf(v, getInt(kSeqType));
                if (sv.kind == 0) out = "Skip";
                else if (sv.kind == 1) out = "Mute";
                else if (getInt(kSeqType) == 0) { std::snprintf(buf, sizeof buf, sv.semis == 0 ? "Dry" : "%+d st", sv.semis); out = buf; }
                else { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(sv.pct * 100.0f)); out = buf; }
                return true;
            }
            case kMix:
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 127.0f * 100.0f)); out = buf; return true;
            case kTempo:
            {
                const double b = lastBpm_.load(std::memory_order_relaxed);
                std::snprintf(buf, sizeof buf, "%.0f BPM", (double)btb::bpmOfCC(v));
                (void)b; out = buf; return true;
            }
            case kBBitFlip: case kBSkip: case kBDrift: case kBStarve: case kBLeak: case kBHum:
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(v / 127.0f * 100.0f)); out = buf; return true;
            case kTap: out = ""; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }

private:
    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Bitbratz";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('B', 't', 'b', 'r');   // == "uid" in plugin.json
        i.version = 1030;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;
        i.wantsMidi = false;
        i.tailSamples = 0;
        return i;
    }

    void audioReset()
    {
        engine_.reset();
        tapBpm_ = 0.0; tapAge_ = 1e9;
        lastTap_ = getNormalised(kTap);
        lastTempo_ = -1.0f;
    }

    void addPrograms()
    {
        for (const ProgDef& pd : programs())
        {
            std::vector<float> v((size_t)numParams());
            for (int i = 0; i < numParams(); ++i) v[(size_t)i] = param(i).def;
            for (const KV& x : pd.kv) v[(size_t)x.p] = x.v;
            addProgram(pd.name, v);
        }
    }

    btb::Engine engine_;
    double fs_ = 48000.0;
    double tapBpm_ = 0.0, tapAge_ = 1e9;
    float lastTap_ = 0.0f, lastTempo_ = -1.0f;
    std::atomic<float> lastBpm_{ 120.0f };
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
};

GC_PLUGIN_ENTRY(Bitbratz)
