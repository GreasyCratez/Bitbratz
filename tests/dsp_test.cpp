// dsp_test.cpp - Bitbratz engine tests and measurements (no framework). Exit code 0 = all pass.
#include "bitbratz_engine.h"
#include "bitbratz_map.h"

#include <chrono>
#include <cstdio>
#include <vector>

using namespace bb;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL: "); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)
static const float FS = 48000.0f;

static btb::Settings init() { float v[kNumParams]; for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i]; return toSettings(v); }

// "clean" settings: everything transparent so a test sees one effect only
static btb::Settings clean()
{
    btb::Settings s = init();
    s.sampleRate = 127; s.bits = 127; s.filter = 127; s.stutter = 0; s.sequencer = 0; s.mix = 127; s.level = 64; s.bpm = 120.0;
    return s;
}

static std::vector<float> run(btb::Engine& e, const btb::Settings& s, const std::vector<float>& in, int blk = 128)
{
    std::vector<float> out(in.size());
    std::vector<float> o2(in.size());
    for (size_t p = 0; p < in.size(); p += (size_t)blk)
    {
        const int n = (int)std::min((size_t)blk, in.size() - p);
        e.set(s);
        e.process(&in[p], &in[p], &out[p], &o2[p], n);
    }
    return out;
}
static std::vector<float> sine(double f, double sec, float a = 0.5f)
{
    std::vector<float> v((size_t)(sec * FS));
    for (size_t i = 0; i < v.size(); ++i) v[i] = a * (float)std::sin(2.0 * 3.14159265358979 * f * (double)i / FS);
    return v;
}
static double rms(const std::vector<float>& v, size_t a, size_t b)
{
    double s = 0; for (size_t i = a; i < b; ++i) s += (double)v[i] * v[i];
    return std::sqrt(s / (double)(b - a));
}
static bool finite(const std::vector<float>& v, float lim = 1.0001f)
{
    for (float x : v) if (!std::isfinite(x) || std::fabs(x) > lim) return false;
    return true;
}
static std::vector<float> noise(double sec, float a = 0.4f)
{
    btb::Rng r(77); std::vector<float> v((size_t)(sec * FS)); for (auto& x : v) x = a * r.next(); return v;
}
static std::vector<float> saw(double f, double sec, float a = 0.4f)
{
    std::vector<float> v((size_t)(sec * FS));
    double ph = 0;
    for (size_t i = 0; i < v.size(); ++i)
    {
        const double env = std::exp(-(double)i / FS * 1.5);
        v[i] = a * (float)env * (float)(2.0 * ph - 1.0); ph += f / FS; if (ph >= 1.0) ph -= 1.0;
    }
    return v;
}

int main()
{
    // ---- knob maps against the manual's factory values -------------------------------------------------------
    CHECK(std::fabs(btb::srHz(63) - 11930.0f) < 0.02f * 11930.0f, "srHz(63) = %.0f", btb::srHz(63));
    CHECK(btb::srHz(127) == 48000.0f && btb::srHz(0) == 48.0f, "sr range");
    CHECK(std::fabs(btb::bitsOf(58) - 8.0f) < 0.3f && btb::bitsOf(0) == 1.0f && btb::bitsOf(127) == 24.0f, "bits map %.2f", btb::bitsOf(58));
    CHECK(std::fabs(btb::filterHz(63) - 1926.2f) < 0.03f * 1926.2f && std::fabs(btb::filterHz(0) - 96.0f) < 1.0f, "filter map %.0f", btb::filterHz(63));
    CHECK(std::fabs(btb::bpmOfCC(42) - 143.0f) < 0.03f * 143.0f && btb::bpmOfCC(0) < 24.0f && btb::bpmOfCC(127) > 5900.0f, "tempo map %.1f", btb::bpmOfCC(42));
    CHECK(btb::multOf(0) == 1 && btb::multOf(1) == 2 && btb::multOf(19) == 2 && btb::multOf(20) == 4 && btb::multOf(50) == 8 && btb::multOf(127) == 128, "mult map");
    CHECK(btb::playOf(0) == 0 && btb::playOf(4) == 1 && btb::playOf(59) == 2 && btb::playOf(100) == 8 && btb::playOf(127) == -1, "play map");
    {
        const btb::StutSel a = btb::stutterOf(1), b = btb::stutterOf(46), c = btb::stutterOf(121), d = btb::stutterOf(127), z = btb::stutterOf(0);
        CHECK(a.mode == 1 && a.speed == 1.0f && a.count == 1, "stutter 1");
        CHECK(btb::stutterOf(45).count == 16 && btb::stutterOf(45).speed == 1.0f, "stutter 45");
        CHECK(b.speed == 2.0f && b.count == 1, "stutter 46");
        CHECK(c.speed == 0.5f && c.count == 16 && btb::stutterOf(126).count == 16, "stutter 121");
        CHECK(d.mode == 2 && z.mode == 0, "stutter random/off");
        CHECK(btb::stutterOf(29).count == 6 && btb::stutterOf(64).speed == 2.0f && btb::stutterOf(64).count == 4, "stutter table");
    }
    {   // step table
        CHECK(btb::stepOf(0, 0).kind == 0 && btb::stepOf(127, 0).kind == 1, "skip/mute");
        CHECK(btb::stepOf(1, 0).semis == -12 && btb::stepOf(12, 0).semis == -12 && btb::stepOf(13, 0).semis == -11, "step -12");
        CHECK(btb::stepOf(63, 0).semis == 0 && btb::stepOf(58, 0).semis == 0 && btb::stepOf(73, 0).semis == 0, "step 0");
        CHECK(btb::stepOf(126, 0).semis == 12 && btb::stepOf(119, 0).semis == 12 && btb::stepOf(118, 0).semis == 11, "step +12");
        CHECK(btb::stepOf(38, 0).semis == -5 && btb::stepOf(26, 0).semis == -8 && btb::stepOf(102, 0).semis == 7, "factory steps");
        CHECK(std::fabs(btb::stepOf(126, 1).pct - 1.0f) < 1e-6f && std::fabs(btb::stepOf(1, 2).pct) < 1e-6f, "pct steps");
    }

    // ---- sample rate: held-sample rate = knob rate -------------------------------------------------------------
    for (float v : { 30.0f, 63.0f, 90.0f })
    {
        btb::Engine e; btb::Settings s = clean(); s.sampleRate = v;
        const auto o = run(e, s, noise(1.0));
        int changes = 0; for (size_t i = 1; i < o.size(); ++i) if (o[i] != o[i - 1]) ++changes;
        const double want = btb::srHz(v);
        std::printf("MEASURE sample rate knob %.0f: want %.0f Hz, measured %d Hz\n", v, want, changes);
        CHECK(std::fabs(changes - want) < 0.01 * want + 2, "sample rate %.0f vs %d", want, changes);
    }
    // ---- bit depth: SNR of a 0.5 FS sine against 6.02 b - 4.3 dB (the fitted sine is removed, so the 8 Hz DC block does not count)
    for (float v : { 30.0f, 58.0f, 90.0f })
    {
        btb::Engine e; btb::Settings s = clean(); s.bits = v;
        const auto in = sine(997.0, 1.0, 0.5f); const auto o = run(e, s, in);
        double cs = 0, cc = 0, ss = 0, sc = 0;
        for (size_t i = 4000; i < in.size(); ++i)
        {
            const double a = 2.0 * 3.14159265358979 * 997.0 * (double)i / FS;
            cs += o[i] * std::sin(a); cc += o[i] * std::cos(a); ss += std::sin(a) * std::sin(a); sc += std::cos(a) * std::cos(a);
        }
        const double A = cs / ss, B = cc / sc;
        double sig = 0, err = 0;
        for (size_t i = 4000; i < in.size(); ++i)
        {
            const double a = 2.0 * 3.14159265358979 * 997.0 * (double)i / FS;
            const double f = A * std::sin(a) + B * std::cos(a); sig += f * f; const double d = o[i] - f; err += d * d;
        }
        const double snr = 10.0 * std::log10(sig / err), bits = btb::bitsOf(v), want = 6.02 * bits - 4.3;
        std::printf("MEASURE bits knob %.0f: %.2f bits, SNR %.1f dB (theory %.1f dB)\n", v, bits, snr, want);
        CHECK(std::fabs(snr - want) < 3.0 || (bits < 4.0 && std::fabs(snr - want) < 8.0), "snr %.1f vs %.1f", snr, want);
    }
    {   // silence stays silent (the mid-rise quantiser's half-step DC is blocked)
        btb::Engine e; btb::Settings s = init(); s.bits = 30;
        const auto o = run(e, s, std::vector<float>((size_t)(2 * FS), 0.0f));
        CHECK(rms(o, 48000, o.size()) < 1e-6, "silent input leaves %.2e", rms(o, 48000, o.size()));
    }
    // ---- filter response --------------------------------------------------------------------------------------
    for (float v : { 63.0f, 90.0f })
    {
        btb::Settings s = clean(); s.filter = v;
        const double fc = btb::filterHz(v);
        double f3 = 0, prev = 1.0;
        for (double f = 100.0; f < 20000.0; f *= 1.04)
        {
            btb::Engine e; const auto in = sine(f, 0.25, 0.5f); const auto o = run(e, s, in);
            const double g = rms(o, 6000, o.size()) / rms(in, 6000, in.size());
            if (g < 0.7071 && prev >= 0.7071 && f3 == 0) f3 = f;
            prev = g;
        }
        btb::Engine e1; const auto in1 = sine(fc * 4.0, 0.25, 0.5f); const auto o1 = run(e1, s, in1);
        const double at4 = 20.0 * std::log10(rms(o1, 6000, o1.size()) / rms(in1, 6000, in1.size()));
        std::printf("MEASURE filter knob %.0f: knob cutoff %.0f Hz, -3 dB point %.0f Hz, at 4x cutoff %.1f dB\n", v, fc, f3, at4);
        CHECK(f3 > 0.3 * fc && f3 < 1.2 * fc, "filter -3 dB %.0f vs %.0f", f3, fc);
        CHECK(at4 < -25.0, "filter slope %.1f dB", at4);
    }
    {   // filter open = transparent
        btb::Engine e; btb::Settings s = clean(); const auto in = sine(5000, 0.3); const auto o = run(e, s, in);
        double d = 0; for (size_t i = 6000; i < in.size(); ++i) d = std::max(d, (double)std::fabs(o[i] - in[i]));
        CHECK(d < 1e-6, "all-open chain not transparent: %g", d);
    }

    // ---- sequencer step timing at 120 BPM ----------------------------------------------------------------------
    for (float mult : { 0.0f, 10.0f, 30.0f })
    {
        btb::Engine e; btb::Settings s = clean(); s.sequencer = 127; s.seqMult = mult; s.seqType = 1; s.bpm = 120.0;
        for (int k = 0; k < 6; ++k) s.step[k] = 0;
        s.step[0] = 127; s.step[1] = 126;                    // step 1 muted, step 2 plays (rate seq at 100 %)
        const int m = btb::multOf(mult);
        const auto o = run(e, s, sine(300.0, 4.0, 0.5f));
        // envelope edges (rising) -> period of the 2-step cycle = 2 * 0.5 s / m
        std::vector<double> rises; bool hi = false;
        for (size_t i = 4800; i + 48 < o.size(); i += 48)
        {
            double r = 0; for (size_t k = 0; k < 48; ++k) r += (double)o[i + k] * o[i + k];
            const bool h = r / 48.0 > 0.01;
            if (h && !hi) rises.push_back((double)i / FS);
            hi = h;
        }
        double per = rises.size() > 2 ? (rises.back() - rises[1]) / (double)(rises.size() - 2) : 0.0;
        const double want = 2.0 * 0.5 / m;
        std::printf("MEASURE sequencer x%d at 120 BPM: step %.1f ms, cycle %.1f ms (want %.1f ms)\n", m, want * 500.0, per * 1000.0, want * 1000.0);
        CHECK(std::fabs(per - want) < 0.03 * want + 0.002, "seq cycle %.4f vs %.4f", per, want);
    }
    // ---- skipped steps take no time ------------------------------------------------------------------------------
    {
        btb::Engine e; btb::Settings s = clean(); s.sequencer = 127; s.seqMult = 20; s.seqType = 1;
        for (int k = 0; k < 6; ++k) s.step[k] = 0;
        s.step[3] = 126;
        const auto o = run(e, s, sine(300.0, 2.0, 0.5f));
        CHECK(rms(o, 24000, 96000) > 0.3, "one playing step among skips must stay audible: %.3f", rms(o, 24000, 96000));
    }
    // ---- pitch steps: cents ------------------------------------------------------------------------------------
    for (int st : { -12, -5, 7, 12, 0 + 100, 0 + 101 })
    {
        const double base = st >= 100 ? 196.0 : 440.0; if (st >= 100) st = st == 100 ? -7 : 12;
        btb::Engine e; btb::Settings s = clean(); s.sequencer = 127; s.seqType = 0; s.seqMult = 0;
        for (int k = 0; k < 6; ++k) s.step[k] = 0;
        // value for st: pick the middle of its range
        static const int cc[25] = { 6, 14, 18, 22, 26, 30, 34, 38, 43, 47, 51, 55, 65, 75, 79, 84, 88, 92, 96, 100, 104, 108, 112, 116, 122 };
        s.step[0] = (float)cc[st + 12];
        s.bpm = 60.0 * 8;                                    // a long step: 125 ms... use x1 at 480 BPM; one step only so it loops on itself
        const auto o = run(e, s, sine(base, 2.0, 0.5f));
        // mean frequency by the phase advance of the output demodulated at the wanted pitch (amplitude weighted)
        const double want0 = base * std::pow(2.0, st / 12.0);
        double sre = 0, sim = 0, pr = 0, pi_ = 0, l1r = 0, l1i = 0, l2r = 0, l2i = 0;
        for (size_t i = 24000; i < 90000; ++i)
        {
            const double a = 2.0 * 3.14159265358979 * want0 * (double)i / FS;
            const double xr = o[i] * std::cos(a), xi = -o[i] * std::sin(a);
            const double k = 0.012;                                   // 2-pole low-pass (about 90 Hz) removes the image term
            l1r += k * (xr - l1r); l1i += k * (xi - l1i); l2r += k * (l1r - l2r); l2i += k * (l1i - l2i);
            const double zr = l2r, zi = l2i;
            if (i > 30000) { sre += zr * pr + zi * pi_; sim += zi * pr - zr * pi_; }
            pr = zr; pi_ = zi;
        }
        // the image term at -(f+fe) averages out; the wanted term advances by (f - fe) per sample
        const double f = want0 + std::atan2(sim, sre) * FS / (2.0 * 3.14159265358979);
        const double want = want0;
        const double cents = 1200.0 * std::log2(f / want);
        std::printf("MEASURE pitch step %+d on %.0f Hz: %.1f Hz, want %.1f Hz, error %.1f cents\n", st, base, f, want, cents);
        CHECK(std::fabs(cents) < 50.0, "pitch %+d error %.1f cents", st, cents);
    }

    // ---- stutter: repeat period, count, hold ------------------------------------------------------------------
    auto burst = [&](double sec, double at, double len) {
        std::vector<float> v((size_t)(sec * FS), 0.0f);
        btb::Rng r(5);
        for (size_t i = 0; i < (size_t)(len * FS); ++i)
        {
            const float w = std::sin(3.14159f * (float)i / (float)(len * FS));
            v[(size_t)(at * FS) + i] = 0.5f * w * r.next();
        }
        return v;
    };
    for (float sv : { 1.0f, 18.0f, 46.0f, 87.0f })
    {
        btb::Engine e; btb::Settings s = clean(); s.stutter = sv; s.bpm = 120.0;   // snippet = 125 ms
        const auto in = burst(4.0, 0.5, 0.010);
        const auto o = run(e, s, in);
        const btb::StutSel ss = btb::stutterOf(sv);
        // find burst starts in the output (energy over 5 ms windows)
        std::vector<double> starts; bool hi = false; double last = -1;
        for (size_t i = 0; i + 240 < o.size(); i += 48)
        {
            double r = 0; for (size_t k = 0; k < 240; ++k) r += (double)o[i + k] * o[i + k];
            const bool h = r / 240.0 > 1e-4;
            if (h && !hi && (double)i / FS - last > 0.02) { starts.push_back((double)i / FS); last = (double)i / FS; }
            hi = h;
        }
        const double period = 0.125 / ss.speed;
        std::printf("MEASURE stutter %.0f (%s x%d): %zu events, first gap %.1f ms (want %.1f ms)\n", sv,
                    ss.speed > 1.5f ? "2x" : ss.speed < 0.75f ? "1/2" : "1x", ss.count, starts.size(),
                    starts.size() > 2 ? (starts[2] - starts[1]) * 1000.0 : 0.0, period * 1000.0);
        CHECK((int)starts.size() == 1 + ss.count, "stutter %.0f events %zu vs %d", sv, starts.size(), 1 + ss.count);
        if (ss.count > 1 && starts.size() > 2) CHECK(std::fabs((starts[2] - starts[1]) - period) < 0.004, "stutter period %.4f vs %.4f", starts[2] - starts[1], period);
        if (starts.size() > 1) CHECK(std::fabs((starts[1] - starts[0]) - 0.125) < 0.004, "stutter first repeat at %.4f", starts[1] - starts[0]);
    }
    {   // hold: repeats until released
        btb::Engine e; btb::Settings s = clean(); s.stutter = 1; s.bpm = 120.0; s.hold = true;
        const auto o = run(e, s, burst(6.0, 0.5, 0.010));
        int ev = 0; bool hi = false;
        for (size_t i = 0; i + 240 < o.size(); i += 48)
        {
            double r = 0; for (size_t k = 0; k < 240; ++k) r += (double)o[i + k] * o[i + k];
            const bool h = r / 240.0 > 1e-4; if (h && !hi) ++ev; hi = h;
        }
        std::printf("MEASURE hold: %d repeats in 5.5 s (125 ms snippet)\n", ev);
        CHECK(ev > 40, "hold repeats %d", ev);
        // release: back to silence within 20 ms
        btb::Engine e2; btb::Settings s2 = s; auto in = burst(3.0, 0.5, 0.010);
        std::vector<float> a(in.begin(), in.begin() + 96000), b(in.begin() + 96000, in.end());
        run(e2, s2, a); s2.hold = false; const auto ob = run(e2, s2, b);
        CHECK(rms(ob, 4800, ob.size()) < 1e-4, "hold release leaves energy %.5f", rms(ob, 4800, ob.size()));
    }
    for (float sv : { 1.0f, 18.0f, 87.0f })   // (46 has already finished by 0.7 s: nothing to catch)
    {   // hold pressed WHILE the stutter is already playing, then released: it must let go (it used to stick on)
        btb::Engine e; btb::Settings s = clean(); s.stutter = sv; s.bpm = 120.0; s.hold = false;
        const auto in = burst(6.0, 0.5, 0.010);
        auto seg = [&](double a, double b) { return std::vector<float>(in.begin() + (long)(a * FS), in.begin() + (long)(b * FS)); };
        run(e, s, seg(0.0, 0.7));                           // snippet armed / first repeat playing
        s.hold = true;  const auto oh = run(e, s, seg(0.7, 2.5));
        s.hold = false; const auto orel = run(e, s, seg(2.5, 6.0));
        const double during = rms(oh, 48000, oh.size()), after = rms(orel, 4800, orel.size());
        std::printf("MEASURE hold mid-play, stutter %.0f: rms while held %.4f, after release %.6f\n", sv, during, after);
        CHECK(during > 1e-3, "hold mid-play (stutter %.0f) did not keep repeating (%.5f)", sv, during);
        CHECK(after < 1e-4, "hold mid-play (stutter %.0f) stuck on after release (%.5f)", sv, after);
    }
    {   // click-free stutter in and out: a sine gated in
        btb::Engine e; btb::Settings s = clean(); s.stutter = 18; s.bpm = 120.0;
        std::vector<float> in((size_t)(3 * FS), 0.0f);
        for (size_t i = 0; i < (size_t)(0.4 * FS); ++i) in[24000 + i] = 0.5f * std::sin(2.0f * 3.14159f * 220.0f * (float)i / FS) * std::min(1.0f, (float)i / 48.0f);
        const auto o = run(e, s, in);
        double md = 0; for (size_t i = 1; i < o.size(); ++i) md = std::max(md, (double)std::fabs(o[i] - o[i - 1]));
        const double sineMax = 2.0 * 3.14159 * 220.0 / FS * 0.5;
        std::printf("MEASURE stutter click check: max sample step %.4f (sine alone %.4f)\n", md, sineMax);
        CHECK(md < 0.12, "stutter click %.4f", md);
    }

    // ---- bypass / mix exactness, level match --------------------------------------------------------------------
    {
        btb::Engine e; btb::Settings s = init(); s.engage = false; const auto in = saw(110, 1.0);
        const auto o = run(e, s, in);
        CHECK(std::memcmp(o.data() + 4800, in.data() + 4800, (in.size() - 4800) * 4) == 0, "engage off is not bit-exact dry");
        btb::Engine e2; btb::Settings s2 = init(); s2.mix = 0; const auto o2 = run(e2, s2, in);
        CHECK(std::memcmp(o2.data() + 4800, in.data() + 4800, (in.size() - 4800) * 4) == 0, "mix 0 is not bit-exact dry");
    }
    {
        btb::Engine e; const btb::Settings s = init(); const auto in = saw(110, 2.0, 0.5f);
        const auto o = run(e, s, in);
        const double d = 20.0 * std::log10(rms(o, 4800, 60000) / rms(in, 4800, 60000));
        std::printf("MEASURE Init level vs bypass on a plucked saw: %+.2f dB\n", d);
        CHECK(std::fabs(d) < 1.0, "Init level %+.2f dB", d);
    }

    // ---- bend off bit-identical -----------------------------------------------------------------------------------
    {
        btb::Engine e1, e2; btb::Settings a = init(), b = init();
        a.stutter = 30; b.stutter = 30; b.bBitFlip = 100; b.bSkip = 100; b.bDrift = 100; b.bStarve = 100; b.bLeak = 100; b.bHum = 100; b.bRam = 2;
        a.bend = b.bend = false;
        const auto in = noise(3.0, 0.3f);
        const auto o1 = run(e1, a, in), o2 = run(e2, b, in);
        CHECK(std::memcmp(o1.data(), o2.data(), o1.size() * 4) == 0, "Bend Off is not bit-identical");
        btb::Engine e3; b.bend = true; const auto o3 = run(e3, b, in);
        CHECK(std::memcmp(o1.data(), o3.data(), o1.size() * 4) != 0, "Bend On changes nothing");
        CHECK(finite(o3), "bent output not finite / over full scale");
    }

    // ---- every program ----------------------------------------------------------------------------------------------
    {
        int np = 0;
        for (const ProgDef& pd : programs())
        {
            float v[kNumParams]; for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i];
            for (const KV& x : pd.kv) v[x.p] = x.v;
            btb::Settings s = toSettings(v); s.bpm = 120.0;
            btb::Engine e;
            std::vector<float> in = saw(110, 3.0, 0.5f);
            for (size_t i = 0; i < in.size(); ++i) in[i] += 0.0f;
            // re-pluck every 0.5 s so detectors fire
            std::vector<float> src((size_t)(4 * FS));
            for (int k = 0; k < 8; ++k) { const auto sw = saw(110 * (k % 2 ? 1.5 : 1.0), 0.5, 0.5f); std::copy(sw.begin(), sw.end(), src.begin() + (size_t)(k * 0.5 * FS)); }
            const auto o = run(e, s, src);
            const double r = rms(o, 24000, o.size());
            CHECK(finite(o), "program %s not finite / over full scale", pd.name);
            CHECK(r > 0.005, "program %s is silent (%.5f)", pd.name, r);
            ++np;
        }
        std::printf("MEASURE %d programs rendered finite, under full scale, not silent\n", np);
    }

    // ---- stress ------------------------------------------------------------------------------------------------------
    {
        btb::Rng r(1234);
        for (int run_ = 0; run_ < 4; ++run_)
        {
            btb::Engine e; std::vector<float> in((size_t)(25 * FS)); btb::Rng rn(run_ + 3);
            for (size_t i = 0; i < in.size(); ++i) in[i] = 0.5f * rn.next() * (((i / 6000) % 3) ? 0.2f : 1.0f);
            std::vector<float> out(in.size());
            for (size_t p = 0; p < in.size(); p += 64)
            {
                float v[kNumParams]; for (int i = 0; i < kNumParams; ++i) v[i] = kDef[i];
                for (int k : { (int)kSampleRate, (int)kStutter, (int)kFilter, (int)kSequencer, (int)kBits, (int)kSeqMult, (int)kStep1, (int)kStep2, (int)kStep3, (int)kStep4, (int)kStep5, (int)kStep6, (int)kTempo, (int)kBBitFlip, (int)kBSkip, (int)kBDrift, (int)kBStarve, (int)kBLeak, (int)kBHum })
                    if (r.uni() < 0.02f) v[k] = std::floor(r.uni() * 127.99f);
                v[kSeqType] = (float)(int)(r.uni() * 2.99f); v[kHold] = r.uni() < 0.2f; v[kBend] = r.uni() < 0.5f; v[kBRam] = (float)(int)(r.uni() * 2.99f);
                v[kEngage] = r.uni() < 0.9f;
                btb::Settings s = toSettings(v);
                e.set(s);
                static float o2[64];
                e.process(&in[p], &in[p], &out[p], o2, 64);
            }
            CHECK(finite(out), "stress run %d not finite / over full scale", run_);
        }
        std::printf("MEASURE 4 x 25 s random-parameter stress finite\n");
    }

    // ---- CPU ---------------------------------------------------------------------------------------------------------
    {
        btb::Engine e; btb::Settings s = init(); s.sequencer = 127; s.seqType = 0; s.seqMult = 40; s.stutter = 30;
        const auto in = noise(10.0, 0.3f);
        const auto t0 = std::chrono::steady_clock::now();
        run(e, s, in);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("MEASURE CPU (PC): %.2f %% of one core (pitch seq + stutter + crush)\n", sec / 10.0 * 100.0);
    }
    std::printf(fails ? "\n%d FAILURES\n" : "\nALL PASS\n", fails);
    return fails ? 1 : 0;
}
