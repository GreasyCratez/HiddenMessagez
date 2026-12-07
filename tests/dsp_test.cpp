// dsp_test.cpp - offline tests of the Hidden Messagez engine (src/hm_engine.h): the reverse itself, the chunk rate, the
// pitch of a chaos jump, chaos spread, bit-identical Bend Off, long feedback runs, a random-parameter stress run.
// SPDX-License-Identifier: MIT
#include "hm_engine.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <vector>

static int g_fail = 0;
#define CHECK(cond, ...) do { if (!(cond)) { ++g_fail; std::printf("FAIL: "); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)
static const float SR = 48000.0f;

static hidden::Controls base()
{
    hidden::Controls c;
    c.sizeMs = 100; c.chaos = 0; c.mix = 1; c.feedback = 0; c.tone = 0; c.smear = 0; c.reverse = 1; c.jumpSemis = 12; c.level = 1;
    return c;
}

// render `n` samples of `in` in blocks of varying size
static std::vector<float> run(hidden::Engine& e, const std::vector<float>& in, const hidden::Controls& c)
{
    std::vector<float> out(in.size()), tmp(in.size());
    size_t i = 0; int step = 0;
    static const int sizes[] = { 128, 64, 512, 32, 256, 100, 480 };
    while (i < in.size())
    {
        size_t m = std::min((size_t)sizes[step++ % 7], in.size() - i);
        std::vector<float> bi(in.begin() + (long)i, in.begin() + (long)(i + m));
        e.process(bi.data(), bi.data(), out.data() + i, tmp.data() + i, (int)m, c);
        i += m;
    }
    return out;
}

static void testReverse()
{
    hidden::Engine e; e.prepare(SR);
    std::vector<float> in((size_t)(6 * SR));
    for (size_t n = 0; n < in.size(); ++n) in[n] = 1e-6f * (float)n;
    hidden::Controls c = base();
    std::vector<float> out = run(e, in, c);
    const size_t a = (size_t)(2 * SR), b = (size_t)(5 * SR);
    int runs = 0, neg = 0, tot = 0; bool inRun = false;
    for (size_t n = a; n < b; ++n)
    {
        const float d = out[n] - out[n - 1];
        if (d > 1e-5f) { if (!inRun) ++runs; inRun = true; }
        else { inRun = false; ++tot; if (d < 0) ++neg; }
    }
    const double hop = 0.100 - 0.002;     // chunk minus the 2 ms fade
    std::printf("reverse: %d chunk seams in 3 s (expected %.1f), %.2f%% of the other samples fall\n", runs, 3.0 / hop, 100.0 * neg / tot);
    CHECK(runs >= 29 && runs <= 32, "chunk rate: %d seams in 3 s", runs);
    CHECK((double)neg / tot > 0.99, "a rising ramp must come out falling inside a chunk (%.3f)", (double)neg / tot);
}

static double freqOf(const std::vector<float>& x, size_t a, size_t b)
{
    int cross = 0; size_t first = 0, last = 0;
    for (size_t n = a + 1; n < b; ++n)
        if (x[n - 1] < 0.0f && x[n] >= 0.0f) { if (!cross) first = n; last = n; ++cross; }
    if (cross < 3) return 0.0;
    return (double)(cross - 1) * SR / (double)(last - first);
}

static void testPitch()
{
    for (double rate : { 2.0, 0.5, 1.0 })
    {
        hidden::Engine e; e.prepare(SR);
        std::vector<float> in((size_t)(2 * SR));
        for (size_t n = 0; n < in.size(); ++n) in[n] = 0.4f * std::sin(6.2831853f * 440.0f * (float)n / SR);
        hidden::Controls c = base(); c.sizeMs = 2000;
        std::vector<float> first(in.begin(), in.begin() + (long)SR);
        run(e, first, c);
        e.spawn(0.5 * SR, rate, -1, 100.0);
        std::vector<float> rest(in.begin() + (long)SR, in.end());
        std::vector<float> out = run(e, rest, c);
        const double hz = freqOf(out, (size_t)(0.02 * SR), (size_t)(0.5 * SR / rate * 0.9));
        std::printf("pitch: rate %.1f -> %.1f Hz (expected %.1f)\n", rate, hz, 440.0 * rate);
        CHECK(std::fabs(hz / (440.0 * rate) - 1.0) < 0.02, "rate %.1f measured %.1f Hz", rate, hz);
    }
}

// seams of a rising ramp: the spread of the gaps between them
static void seamGaps(const hidden::Controls& c, std::vector<double>& gaps)
{
    hidden::Engine e; e.prepare(SR);
    std::vector<float> in((size_t)(20 * SR));
    for (size_t n = 0; n < in.size(); ++n) in[n] = 1e-6f * (float)n;
    std::vector<float> out = run(e, in, c);
    bool inRun = false; size_t last = 0;
    for (size_t n = (size_t)(2 * SR); n < out.size(); ++n)
    {
        const float d = out[n] - out[n - 1];
        if (d > 1e-5f) { if (!inRun && (!last || (double)(n - last) / SR > 0.04)) { if (last) gaps.push_back((double)(n - last) / SR); last = n; } inRun = true; }
        else inRun = false;
    }
}

static void testChaos()
{
    hidden::Controls c = base(); c.smear = 0.3f; c.sizeMs = 200;
      std::vector<double> g0, g1, g2;
    seamGaps(c, g0);
    c.chaos = 0.8f; seamGaps(c, g1);
    c.chaos = 0.0f; c.chaosMode = true; seamGaps(c, g2);
    auto spread = [](const std::vector<double>& g) { double lo = 1e9, hi = 0; for (double x : g) { lo = std::min(lo, x); hi = std::max(hi, x); } return g.empty() ? 0.0 : hi - lo; };
    std::printf("chaos: spread of chunk gaps  off %.3f s, 80%% %.3f s, mode %.3f s\n", spread(g0), spread(g1), spread(g2));
    CHECK(spread(g0) < 0.01, "no chaos but the chunks differ (%.3f)", spread(g0));
    CHECK(spread(g1) > 0.04, "Chaos 80%% did not vary the chunks (%.3f)", spread(g1));
    CHECK(spread(g2) > 0.08, "Chaos Mode did not vary the chunks (%.3f)", spread(g2));
}

static void testBendOff()
{
    hidden::Rng r(77);
    int cases = 0, bad = 0;
    for (int k = 0; k < 6; ++k)
    {
        hidden::Controls a = base();
        a.sizeMs = 60 + 300 * r.uni(); a.chaos = r.uni(); a.chaosMode = (k % 3) == 2; a.mix = r.uni(); a.feedback = r.uni();
        a.tone = r.uni() * 2 - 1; a.smear = r.uni(); a.reverse = r.uni(); a.jumpSemis = (float)(int)(r.uni() * 12.9f);
        hidden::Controls b = a;
        a.bend = false;
        a.bXtal = r.uni(); a.bRot = r.uni(); a.bAddr = r.uni(); a.bStick = r.uni(); a.bGhost = r.uni(); a.bHowl = r.uni(); a.bRam = k % 3; a.bPatch = 1 + k % 2;     // Patch must be inert too
        b.bend = false;
        std::vector<float> in((size_t)(4 * SR));
        for (size_t n = 0; n < in.size(); ++n) in[n] = 0.3f * std::sin(0.05f * (float)n) + 0.2f * (r.uni() - 0.5f);
        hidden::Engine ea, eb; ea.prepare(SR); eb.prepare(SR);
        std::vector<float> oa = run(ea, in, a), ob = run(eb, in, b);
        ++cases;
        if (std::memcmp(oa.data(), ob.data(), oa.size() * sizeof(float)) != 0) ++bad;
    }
    std::printf("bend off: %d / %d renders bit-identical\n", cases - bad, cases);
    CHECK(bad == 0, "Bend Off changed the sound in %d of %d renders", bad, cases);
    // and Bend On really does something
    hidden::Controls a = base(), b = base(); a.bend = true; a.bXtal = 0.8f; a.bRot = 0.5f;
    std::vector<float> in((size_t)(2 * SR));
    for (size_t n = 0; n < in.size(); ++n) in[n] = 0.3f * std::sin(0.05f * (float)n);
    hidden::Engine ea, eb; ea.prepare(SR); eb.prepare(SR);
    CHECK(std::memcmp(run(ea, in, a).data(), run(eb, in, b).data(), in.size() * sizeof(float)) != 0, "bends have no effect");
}

static void testLongFeedback()
{
    for (int mode = 0; mode < 5; ++mode)      // 3 = every bend + Patch Ping, 4 = every bend + Patch Ring
    {
        hidden::Controls c = base();
        c.mix = 0.5f; c.feedback = 1.0f; c.sizeMs = mode == 0 ? 90.0f : 700.0f; c.smear = 0.5f;
        if (mode >= 2) { c.bend = true; c.bHowl = 1.0f; c.bGhost = 1.0f; c.chaosMode = true; }
        if (mode >= 3) { c.bXtal = 1.0f; c.bRot = 1.0f; c.bAddr = 1.0f; c.bStick = 1.0f; c.bRam = 2; c.bPatch = mode - 2; c.feedback = 1.0f; }
        hidden::Engine e; e.prepare(SR);
        std::vector<float> in((size_t)(10 * SR));
        float peak = 0.0f; bool finite = true; double dc = 0.0; size_t cnt = 0;
        for (int rep = 0; rep < 6; ++rep)                       // 60 s of steady input
        {
            for (size_t n = 0; n < in.size(); ++n) in[n] = 0.3f * std::sin(6.2831853f * 220.0f * (float)(n + rep * in.size()) / SR) + 0.05f;
            std::vector<float> out = run(e, in, c);
            for (size_t n = 0; n < out.size(); ++n)
            {
                if (!std::isfinite(out[n])) finite = false;
                peak = std::max(peak, std::fabs(out[n]));
                if (rep >= 4) { dc += out[n]; ++cnt; }
            }
        }
        std::printf("long feedback (mode %d): peak %.2f, mean of the last 20 s %.3f\n", mode, peak, dc / (double)cnt);
        CHECK(finite, "feedback run %d went non-finite", mode);
        CHECK(peak < 2.0f, "feedback run %d reached %.2f", mode, peak);
        CHECK(std::fabs(dc / (double)cnt) < 0.3, "feedback run %d piled up DC (%.3f)", mode, dc / (double)cnt);
    }
}

// stereo render with different left and right input
static std::vector<float> runStereo(const hidden::Controls& c, int patch, std::vector<float>* outR = nullptr)
{
    hidden::Controls cc = c; cc.bPatch = patch;
    hidden::Engine e; e.prepare(SR);
    const size_t N = (size_t)(3 * SR);
    std::vector<float> l(N), r(N), ol(N), orr(N);
    for (size_t n = 0; n < N; ++n) { l[n] = 0.4f * std::sin(0.05f * (float)n); r[n] = (n % 20000 < 4000) ? 0.0f : 0.3f * std::sin(0.013f * (float)n); }
    for (size_t i = 0; i < N; i += 128) e.process(l.data() + i, r.data() + i, ol.data() + i, orr.data() + i, (int)std::min((size_t)128, N - i), cc);
    if (outR) *outR = orr;
    return ol;
}

static double diffRms(const std::vector<float>& a, const std::vector<float>& b)
{
    double s = 0; for (size_t i = 0; i < a.size(); ++i) s += (double)(a[i] - b[i]) * (a[i] - b[i]);
    return std::sqrt(s / (double)a.size());
}

static void testPatch()
{
    hidden::Controls c = base();
    c.mix = 0.7f; c.feedback = 0.8f; c.sizeMs = 120; c.bend = true;       // all bend knobs at 0
    std::vector<float> r0, r1, r2;
    const std::vector<float> l0 = runStereo(c, 0, &r0), l1 = runStereo(c, 1, &r1), l2 = runStereo(c, 2, &r2);
    const double dPing = diffRms(l0, l1) + diffRms(r0, r1), dRing = diffRms(l0, l2) + diffRms(r0, r2);
    std::printf("patch: rms difference from Norm  Ping %.3f, Ring %.3f\n", dPing, dRing);
    CHECK(dPing > 0.02, "Patch Ping sounds like Norm (%.4f)", dPing);
    CHECK(dRing > 0.02, "Patch Ring sounds like Norm (%.4f)", dRing);
    // Bend off: Patch is inert (bit for bit)
    hidden::Controls off = c; off.bend = false;
    std::vector<float> o0, o1, o2;
    const std::vector<float> p0 = runStereo(off, 0, &o0), p1 = runStereo(off, 1, &o1), p2 = runStereo(off, 2, &o2);
    CHECK(!std::memcmp(p0.data(), p1.data(), p0.size() * 4) && !std::memcmp(o0.data(), o1.data(), o0.size() * 4), "Bend Off + Patch Ping changed the sound");
    CHECK(!std::memcmp(p0.data(), p2.data(), p0.size() * 4) && !std::memcmp(o0.data(), o2.data(), o0.size() * 4), "Bend Off + Patch Ring changed the sound");
    // Ring level is comparable to Norm on a normal signal
    double e0 = 0, e2 = 0; for (size_t i = 0; i < l0.size(); ++i) { e0 += (double)l0[i] * l0[i]; e2 += (double)l2[i] * l2[i]; }
    std::printf("patch: Ring / Norm level %.2f\n", std::sqrt(e2 / e0));
    CHECK(std::sqrt(e2 / e0) > 0.25 && std::sqrt(e2 / e0) < 2.0, "Ring level far from Norm (%.2f)", std::sqrt(e2 / e0));

    // switching the patch every few hundred samples for 6 s, hot input, every bend up
    hidden::Engine e; e.prepare(SR);
    hidden::Controls h = base(); h.mix = 0.5f; h.feedback = 1.0f; h.sizeMs = 90; h.chaosMode = true; h.bend = true;
    h.bXtal = h.bRot = h.bAddr = h.bStick = h.bGhost = h.bHowl = 1.0f; h.bRam = 2;
    hidden::Rng r(99);
    float peak = 0; bool finite = true; int sw = 0;
    std::vector<float> in(256), ol(256), orr(256);
    for (int blk = 0; blk < (int)(6 * SR / 256); ++blk)
    {
        if (blk % 2 == 0) { h.bPatch = (int)(r.uni() * 2.99f); ++sw; }
        for (auto& x : in) x = 0.9f * (r.uni() * 2 - 1);
        e.process(in.data(), in.data(), ol.data(), orr.data(), 256, h);
        for (int i = 0; i < 256; ++i) { if (!std::isfinite(ol[(size_t)i]) || !std::isfinite(orr[(size_t)i])) finite = false; peak = std::max(peak, std::max(std::fabs(ol[(size_t)i]), std::fabs(orr[(size_t)i]))); }
    }
    std::printf("patch: %d switches in 6 s, peak %.2f\n", sw, peak);
    CHECK(finite, "patch switching went non-finite");
    CHECK(peak < 2.0f, "patch switching reached %.2f", peak);
}

static void testStress()
{
    hidden::Rng r(4242);
    hidden::Engine e; e.prepare(SR);
    float peak = 0.0f; bool finite = true;
    hidden::Controls c = base();
    for (int blk = 0; blk < (int)(20 * SR / 128); ++blk)
    {
        if (blk % 3 == 0)
        {
            c.sizeMs = 50 + 1950 * r.uni(); c.chaos = r.uni(); c.chaosMode = r.uni() < 0.3f; c.mix = r.uni(); c.feedback = r.uni();
            c.tone = r.uni() * 2 - 1; c.smear = r.uni(); c.reverse = r.uni(); c.jumpSemis = (float)(int)(r.uni() * 12.9f);
            c.level = 0.5f + r.uni(); c.bend = r.uni() < 0.6f; c.bXtal = r.uni(); c.bRot = r.uni(); c.bAddr = r.uni();
            c.bStick = r.uni(); c.bGhost = r.uni(); c.bHowl = r.uni(); c.bRam = (int)(r.uni() * 2.99f); c.bPatch = (int)(r.uni() * 2.99f);
        }
        const int n = 32 + (int)(r.uni() * 480);
        std::vector<float> in((size_t)n), ol((size_t)n), orr((size_t)n);
        for (int i = 0; i < n; ++i) in[(size_t)i] = 0.4f * (r.uni() * 2 - 1) * (r.uni() < 0.5f ? 1.0f : 0.1f);
        e.process(in.data(), in.data(), ol.data(), orr.data(), n, c);
        for (int i = 0; i < n; ++i) { if (!std::isfinite(ol[(size_t)i]) || !std::isfinite(orr[(size_t)i])) finite = false; peak = std::max(peak, std::max(std::fabs(ol[(size_t)i]), std::fabs(orr[(size_t)i]))); }
    }
    std::printf("stress: 20 s of random parameters, peak %.2f\n", peak);
    CHECK(finite, "stress run went non-finite");
    CHECK(peak < 6.0f, "stress run reached %.2f", peak);
}

static void testCpu()
{
    hidden::Engine e; e.prepare(SR);
    hidden::Controls c = base();
    c.chaosMode = true; c.mix = 0.6f; c.feedback = 0.5f; c.tone = -0.4f; c.smear = 1.0f; c.sizeMs = 700;
    c.bend = true; c.bXtal = 0.5f; c.bRot = 0.5f; c.bAddr = 0.5f; c.bStick = 0.5f; c.bGhost = 0.5f; c.bHowl = 0.5f; c.bRam = 1;
    std::vector<float> in((size_t)(10 * SR)), o1(in.size()), o2(in.size());
    for (size_t n = 0; n < in.size(); ++n) in[n] = 0.3f * std::sin(0.03f * (float)n);
    const auto t0 = std::chrono::steady_clock::now();
    for (size_t i = 0; i < in.size(); i += 128) e.process(in.data() + i, in.data() + i, o1.data() + i, o2.data() + i, 128, c);
    const double s = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
    std::printf("cpu: 10 s of the heaviest setting in %.3f s = %.2f %% of one PC core\n", s, s / 10.0 * 100.0);
}

int main()
{
    testReverse();
    testPitch();
    testChaos();
    testBendOff();
    testLongFeedback();
    testPatch();
    testStress();
    testCpu();
    std::printf(g_fail ? "\n%d FAILED\n" : "\nall engine tests passed\n", g_fail);
    return g_fail ? 1 : 0;
}
