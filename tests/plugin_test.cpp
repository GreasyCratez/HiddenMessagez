// plugin_test.cpp - the whole plugin (parameters, value text, programs) rendered offline: every program finite, under
// full scale and not silent, Bend Off bit-identical at the plugin level, random-parameter stress, Size sync.
// SPDX-License-Identifier: MIT
#include "../src/HiddenMessagez.cpp"

#include <chrono>
#include <cstring>

static int g_fail = 0;
#define CHECK(cond, ...) do { if (!(cond)) { ++g_fail; std::printf("FAIL: "); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

// a drum-ish loop: a decaying noise hit and a sine blip every half second (peak 0.4)
static float source(long n, hidden::Rng& r)
{
    const long ph = n % 24000;
    const float t = (float)ph / 48000.0f;
    float v = 0.0f;
    if (ph < 12000) v += 0.3f * std::exp(-t * 18.0f) * (r.uni() * 2.0f - 1.0f);
    if (ph < 24000) v += 0.25f * std::exp(-t * 6.0f) * std::sin(6.2831853f * (110.0f + 110.0f * (float)((n / 24000) % 4)) * t);
    return v;
}

struct Rendered { std::vector<float> l, r; };

static Rendered render(HiddenMessagez& p, double seconds, double inputSeconds, bool tempo, int seed = 1)
{
    hidden::Rng rng((uint32_t)seed);
    Rendered out;
    const long total = (long)(seconds * 48000.0), live = (long)(inputSeconds * 48000.0);
    long n = 0; int step = 0;
    static const int sizes[] = { 128, 256, 64, 512, 32, 100 };
    while (n < total)
    {
        const int m = (int)std::min<long>(sizes[step++ % 6], total - n);
        std::vector<float> a((size_t)m), b((size_t)m);
        for (int i = 0; i < m; ++i) { a[(size_t)i] = (n + i < live) ? source(n + i, rng) : 0.0f; b[(size_t)i] = a[(size_t)i]; }
        float* ch[2] = { a.data(), b.data() };
        mpc::ProcessContext ctx;
        ctx.inputs = ch; ctx.outputs = ch; ctx.numInputs = 2; ctx.numOutputs = 2; ctx.numFrames = m; ctx.sampleRate = 48000.0;
        ctx.transport.valid = tempo; ctx.transport.tempoValid = tempo; ctx.transport.bpm = 120.0;
        p.process(ctx);
        out.l.insert(out.l.end(), a.begin(), a.end());
        out.r.insert(out.r.end(), b.begin(), b.end());
        n += m;
    }
    return out;
}

static double rms(const std::vector<float>& x, size_t a, size_t b)
{
    double s = 0.0;
    for (size_t i = a; i < b && i < x.size(); ++i) s += (double)x[i] * x[i];
    return std::sqrt(s / (double)std::max<size_t>(1, b - a));
}

int main()
{
    // ---- every program
    {
        HiddenMessagez probe;
        std::printf("%d programs, %d parameters\n", probe.numPrograms(), probe.numParams());
        CHECK(probe.numParams() == kNumParams, "parameter count");
        CHECK(probe.numPrograms() >= 11 && probe.numPrograms() <= 15, "program count %d", probe.numPrograms());
        for (int i = 0; i < probe.numPrograms(); ++i)
        {
            HiddenMessagez p; p.prepare(48000.0, 512); p.reset();
            p.setProgram(i);
            const Rendered o = render(p, 8.0, 5.0, true);
            float peak = 0.0f; bool finite = true;
            for (size_t k = 0; k < o.l.size(); ++k)
            {
                if (!std::isfinite(o.l[k]) || !std::isfinite(o.r[k])) finite = false;
                peak = std::max(peak, std::max(std::fabs(o.l[k]), std::fabs(o.r[k])));
            }
            const double body = rms(o.l, 96000, 240000), tail = rms(o.l, 240000, 288000);
            std::printf("  %-22s peak %.2f  body %.4f  tail %.4f\n", probe.programName(i), (double)peak, body, tail);
            CHECK(finite, "program %d is not finite", i);
            CHECK(peak < 1.0f, "program %d reaches %.2f", i, (double)peak);
            CHECK(body > 0.003, "program %d is silent", i);
            // programs with feedback keep ringing after the input stops
            if (p.get(kFeedback) >= 40.0f) CHECK(tail > 0.001, "program %d has no tail", i);
        }
    }
    // ---- Bend Off is bit-identical at the plugin level
    {
        hidden::Rng r(9);
        int bad = 0;
        for (int k = 0; k < 4; ++k)
        {
            HiddenMessagez a, b; a.prepare(48000.0, 512); b.prepare(48000.0, 512); a.reset(); b.reset();
            for (int i = 0; i < kBXtal; ++i)
            {
                const float v = a.param(i).min + r.uni() * (a.param(i).max - a.param(i).min);
                a.set(i, v); b.set(i, v);
            }
            for (int i = kBXtal; i < kBend; ++i) a.set(i, a.param(i).min + r.uni() * (a.param(i).max - a.param(i).min));
            a.set(kBend, 0.0f);
            const Rendered oa = render(a, 4.0, 4.0, k & 1, 3), ob = render(b, 4.0, 4.0, k & 1, 3);
            if (std::memcmp(oa.l.data(), ob.l.data(), oa.l.size() * 4) || std::memcmp(oa.r.data(), ob.r.data(), oa.r.size() * 4)) ++bad;
        }
        std::printf("bend off at plugin level: %d of 4 renders differ\n", bad);
        CHECK(bad == 0, "Bend Off is not bit-identical");
    }
    // ---- stress: random parameters every block for 20 s, through the plugin
    {
        HiddenMessagez p; p.prepare(48000.0, 512); p.reset();
        hidden::Rng r(31337), src(5);
        bool finite = true; float peak = 0.0f; long n = 0;
        while (n < 20 * 48000)
        {
            for (int i = 0; i < kNumParams; ++i) if (r.uni() < 0.1f) p.setNormalised(i, r.uni());
            const int m = 32 + (int)(r.uni() * 480);
            std::vector<float> a((size_t)m), b((size_t)m);
            for (int i = 0; i < m; ++i) { a[(size_t)i] = source(n + i, src); b[(size_t)i] = a[(size_t)i]; }
            float* ch[2] = { a.data(), b.data() };
            mpc::ProcessContext ctx; ctx.inputs = ch; ctx.outputs = ch; ctx.numInputs = 2; ctx.numOutputs = 2; ctx.numFrames = m;
            ctx.transport.tempoValid = (n / 48000) % 3 != 0; ctx.transport.bpm = 60.0 + 100.0 * r.uni();
            p.process(ctx);
            for (int i = 0; i < m; ++i) { if (!std::isfinite(a[(size_t)i]) || !std::isfinite(b[(size_t)i])) finite = false; peak = std::max(peak, std::max(std::fabs(a[(size_t)i]), std::fabs(b[(size_t)i]))); }
            n += m;
        }
        std::printf("plugin stress: 20 s, peak %.2f\n", (double)peak);
        CHECK(finite, "plugin stress went non-finite");
        CHECK(peak < 8.0f, "plugin stress reached %.2f", (double)peak);
    }
    // ---- Size sync: 1/4 at 120 bpm is 500 ms; without a tempo it falls back to the free size
    {
        HiddenMessagez p;
        p.set(kSync, 1.0f); p.set(kSize, sizeForDivision(5));
        std::string t; p.formatValue(kSize, p.get(kSize), t);
        std::printf("sync text: %s\n", t.c_str());
        CHECK(t == "1/4", "sync text is '%s'", t.c_str());
        p.set(kSync, 0.0f); p.set(kSize, 400.0f);
        p.formatValue(kSize, p.get(kSize), t);
        CHECK(t == "400 ms", "free text is '%s'", t.c_str());
        p.set(kTone, -40.0f); p.formatValue(kTone, p.get(kTone), t);
        CHECK(t == "LP 40%", "tone text is '%s'", t.c_str());
    }
    // ---- Engage: Off is the dry input, and the footswitch never clicks
    {
        HiddenMessagez p; p.prepare(48000.0, 512); p.reset();
        p.set(kMix, 100.0f); p.set(kFeedback, 60.0f); p.set(kLevel, 6.0f);
        double maxStep = 0.0, maxDiff = 0.0; float prev = 0.0f; long n = 0;
        for (int blk = 0; blk < 375; ++blk)                      // 4 s, the switch flips every 0.5 s
        {
            const bool on = ((blk * 128) / 24000) % 2 == 0;
            p.set(kEngage, on ? 1.0f : 0.0f);
            std::vector<float> a(128), b(128), dry(128);
            for (int i = 0; i < 128; ++i) { a[(size_t)i] = 0.3f * std::sin(6.2831853f * 1000.0f * (float)(n + i) / 48000.0f); b[(size_t)i] = a[(size_t)i]; dry[(size_t)i] = a[(size_t)i]; }
            float* ch[2] = { a.data(), b.data() };
            mpc::ProcessContext ctx; ctx.inputs = ch; ctx.outputs = ch; ctx.numInputs = 2; ctx.numOutputs = 2; ctx.numFrames = 128;
            p.process(ctx);
            for (int i = 0; i < 128; ++i)
            {
                if (n + i > 0) maxStep = std::max(maxStep, (double)std::fabs(a[(size_t)i] - prev));
                prev = a[(size_t)i];
                if (!on && (blk * 128) % 24000 > 400) maxDiff = std::max(maxDiff, (double)std::fabs(a[(size_t)i] - dry[(size_t)i]));
            }
            n += 128;
        }
        std::printf("engage: bypassed output differs from dry by %.2g, largest sample step %.3f (the sine's own is 0.039)\n", maxDiff, maxStep);
        CHECK(maxDiff < 1e-6, "Engage Off is not dry (%.3g)", maxDiff);
        CHECK(maxStep < 0.12, "the footswitch clicks (step %.3f)", maxStep);
    }
    std::printf(g_fail ? "\n%d FAILED\n" : "\nall plugin tests passed\n", g_fail);
    return g_fail ? 1 : 0;
}
