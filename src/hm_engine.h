// hm_engine.h - the chaotic reverser of Hidden Messagez (no host code in here, so the DSP tests can run it).
//
// SPDX-License-Identifier: MIT
//
// Signal flow, per stereo sample:
//
//   in --+--> [ring buffer, 2.1 s+] <-------------------------------------------+   (write: in + Feedback * fbPath)
//        |          |  read backwards by up to 6 overlapping VOICES                |
//        |          v                                                              |
//        |    voice = one chunk (Size) played in reverse, with smoothstep fades    |
//        |            (Smear = fade length, up to half the chunk: the crossfade)   |
//        |          v                                                              |
//        |     sum --> Tone (LP below centre, HP above) --> wet --> soft clip, DC block --+
//        |                                                    |
//        +--> dry ------------------------------------------(Mix, equal power)--> Level --> out
//
// A new voice starts every (chunk length - fade) samples, reading the newest N samples of the ring backwards, so the
// reverse is always causal and adds no latency. Per voice, with the odds set by Chaos (every voice in Chaos Mode):
//   random length   the chunk is 0.25 .. 1.5 x Size,
//   pitch jump      the read speed is 2^(+-n/12), n = 1..Jump semitones,
//   skip            no voice at all (a hole),
//   forward         the chunk plays forward instead of reversed.
// Reverse sets how often a plain chunk is reversed at all. Chaos Mode rolls every one of those for each chunk.
//
// BENT (all gated on Bend; with Bend down nothing below touches the stock path, bit for bit):
//   Xtal    the play clock sags and wanders (down only)      Rot    bit flips in the samples that are read
//   Addr    address-line XOR: the read jumps in blocks       Stick  the play head sticks and replays 40 ms
//   Ghost   a second head half a speed under each voice      Howl   output wired back to input: more feedback
//   RAM     16 (stock) / 12 / 8 bits of each word written
//   Patch   re-patches the path: Norm = stock; Ping = the feedback path crosses channels (left's return is written into
//           the right ring and the other way round; needs Feedback or Howl > 0); Ring = the live input is patched into
//           the wet VCA (reversed sound x clamped, scaled input; the dry path and the feedback return are untouched)
// The bends have their own random generator, so turning one never changes the stock path's random choices.
//
// Realtime: everything is allocated in prepare(); process() does no allocation, locking or logging.

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <vector>

namespace hidden {

struct Rng
{
    uint32_t s = 0x9E3779B9u;
    explicit Rng(uint32_t seed = 0x9E3779B9u) : s(seed ? seed : 1u) {}
    uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    float uni() { return (float)(next() >> 8) * (1.0f / 16777216.0f); }      // [0, 1)
};

struct Controls
{
    float sizeMs = 400.0f;         // chunk length (already resolved from the knob or the tempo)
    float chaos = 0.0f;            // 0..1
    bool chaosMode = false;
    float mix = 0.5f;              // 0..1
    float feedback = 0.0f;         // 0..1
    float tone = 0.0f;             // -1 (dark) .. 0 (flat) .. +1 (thin)
    float smear = 0.0f;            // 0..1
    float reverse = 1.0f;          // 0..1: how often a plain chunk is reversed
    float jumpSemis = 12.0f;       // largest chaos pitch jump
    float level = 1.0f;            // linear output gain
    bool bend = false;
    float bXtal = 0, bRot = 0, bAddr = 0, bStick = 0, bGhost = 0, bHowl = 0;   // 0..1
    int bRam = 0;                  // 0 = 16 bit (stock), 1 = 12, 2 = 8
    int bPatch = 0;                // 0 = Norm, 1 = Ping (feedback crosses channels), 2 = Ring (input into the wet VCA)
    bool engage = true;            // false = bypass: the dry input, through a 5 ms ramp
};

class Engine
{
public:
    static constexpr int kVoices = 6;

    void prepare(float sr)
    {
        sr_ = sr < 8000.0f ? 8000.0f : sr;
        size_t n = 1024;
        while ((float)n < sr_ * 2.15f) n <<= 1;
        ringL_.assign(n, 0.0f);
        ringR_.assign(n, 0.0f);
        mask_ = (int64_t)n - 1;
        reset();
    }

    void reset()
    {
        std::fill(ringL_.begin(), ringL_.end(), 0.0f);
        std::fill(ringR_.begin(), ringR_.end(), 0.0f);
        for (Voice& v : v_) v.active = false;
        w_ = (int64_t)ringL_.size() * 2;
        spawnIn_ = 1;
        fbL_ = fbR_ = 0.0f;
        dcInL_ = dcInR_ = dcOutL_ = dcOutR_ = 0.0f;
        lpL_ = lpR_ = 0.0f;
        dryG_ = -1.0f;
        eng_ = 1.0f;
        rng_ = Rng(0x1234ABCDu);
        brng_ = Rng(0x5EEDBEEFu);
        wander_ = 0.5f;
    }

    int activeVoices() const { int k = 0; for (const Voice& v : v_) k += v.active ? 1 : 0; return k; }

    // Starts a voice by hand (the tests use it to measure the read speed and direction). Source samples are counted
    // in the ring; the voice lasts srcLen / rate output samples.
    void spawn(double srcLen, double rate, int dir, double fade, float gain = 1.0f)
    {
        startVoice(srcLen, rate, dir, fade, gain, 0, c0_);
    }

    // in/out may be the same buffers.
    void process(const float* inL, const float* inR, float* outL, float* outR, int n, const Controls& c)
    {
        if (ringL_.empty()) { for (int i = 0; i < n; ++i) { outL[i] = inL ? inL[i] : 0.0f; outR[i] = inR ? inR[i] : (inL ? inL[i] : 0.0f); } return; }
        c0_ = c;
        const bool bend = c.bend;
        const float mixC = clampf(c.mix, 0.0f, 1.0f);
        float dryT = 1.0f, wetT = 0.0f;
        if (mixC > 0.0f) { const float a = mixC * 1.5707963f; dryT = std::cos(a); wetT = std::sin(a); }
        if (mixC >= 1.0f) { dryT = 0.0f; wetT = 1.0f; }
        if (dryG_ < 0.0f) { dryG_ = dryT; wetG_ = wetT; levG_ = c.level; }
        const float dStep = (dryT - dryG_) / (float)n, wStep = (wetT - wetG_) / (float)n, lStep = (c.level - levG_) / (float)n;

        // Tone: one pole low pass below centre, high pass above; flat in the middle (exactly bypassed)
        const float tone = clampf(c.tone, -1.0f, 1.0f);
        const bool toneLp = tone < -0.01f, toneHp = tone > 0.01f;
        float toneA = 0.0f;
        if (toneLp) toneA = 1.0f - std::exp(-6.2831853f * (400.0f * std::pow(50.0f, 1.0f + tone)) / sr_);
        if (toneHp) toneA = 1.0f - std::exp(-6.2831853f * (20.0f * std::pow(200.0f, tone)) / sr_);

        float fb = clampf(c.feedback, 0.0f, 1.0f) * 0.95f;
        float xtalMul = 1.0f, rotThr = 0.0f, ghostG = 0.0f, stickP = 0.0f;
        int ramBits = 0;
        if (bend)
        {
            fb += clampf(c.bHowl, 0.0f, 1.0f) * 0.28f;
            wander_ += 0.04f * (brng_.uni() * 2.0f - 1.0f);
            wander_ = clampf(wander_, 0.0f, 1.0f);
            xtalMul = 1.0f - 0.45f * clampf(c.bXtal, 0.0f, 1.0f) * (0.45f + 0.55f * wander_);
            rotThr = clampf(c.bRot, 0.0f, 1.0f); rotThr = rotThr * rotThr * 600.0f;
            ghostG = clampf(c.bGhost, 0.0f, 1.0f) * 0.6f;
            stickP = clampf(c.bStick, 0.0f, 1.0f) * 0.55f;
            ramBits = c.bRam == 1 ? 12 : (c.bRam >= 2 ? 8 : 0);
        }
        const float engT = c.engage ? 1.0f : 0.0f, engStep = 1.0f / (0.005f * sr_);
        const float ramScale = ramBits ? (float)(1 << (ramBits - 1)) : 0.0f;
        const bool patchPing = bend && c.bPatch == 1, patchRing = bend && c.bPatch == 2;
        const float howlLimit = (bend && c.bHowl > 0.0f) ? 1.0f : 0.0f;

        for (int i = 0; i < n; ++i)
        {
            float dl = inL ? inL[i] : 0.0f;
            float dr = inR ? inR[i] : dl;
            if (!(dl > -8.0f && dl < 8.0f)) dl = 0.0f;                 // NaN / runaway guard
            if (!(dr > -8.0f && dr < 8.0f)) dr = 0.0f;

            // ---- record: input plus the feedback path
            float xl = patchPing ? dl + fb * fbR_ : dl + fb * fbL_;     // Ping: the return crosses (the other channel's previous-sample return)
            float xr = patchPing ? dr + fb * fbL_ : dr + fb * fbR_;
            if (ramBits)
            {
                xl = std::floor(xl * ramScale + 0.5f) / ramScale;
                xr = std::floor(xr * ramScale + 0.5f) / ramScale;
            }
            const int64_t wi = w_ & mask_;
            ringL_[(size_t)wi] = xl;
            ringR_[(size_t)wi] = xr;

            // ---- new voice
            if (--spawnIn_ <= 0) scheduleVoice(c);

            // ---- play
            float wl = 0.0f, wr = 0.0f;
            for (Voice& v : v_)
            {
                if (!v.active) continue;
                const float age = (float)v.age;
                float g = std::min(age * v.invFade, ((float)v.len - age) * v.invFade);
                if (g >= 1.0f) g = 1.0f;
                if (g < 0.0f) g = 0.0f;
                const float win = g * g * (3.0f - 2.0f * g) * v.gain;

                double p = v.pos;
                if (v.dir < 0 && p > (double)w_) p = (double)w_;
                int64_t ip = (int64_t)p;
                float fr = (float)(p - (double)ip);
                float l, r;
                read(ip, fr, v.xorMask, l, r);
                if (bend)
                {
                    if (rotThr > 0.0f && (brng_.next() & 0xFFFFu) < (uint32_t)rotThr) { l = flipBit(l, brng_.next()); r = flipBit(r, brng_.next()); }
                    if (v.ghost)
                    {
                        double p2 = v.pos2;
                        int64_t i2 = (int64_t)p2;
                        float l2, r2;
                        read(i2, (float)(p2 - (double)i2), 0u, l2, r2);
                        l += l2 * ghostG; r += r2 * ghostG;
                        v.pos2 += (double)v.dir * v.rate * 0.5 * (double)xtalMul;
                    }
                }
                wl += l * win; wr += r * win;
                v.pos = p + (double)v.dir * v.rate * (double)xtalMul;
                if (bend && --v.grainLeft <= 0)
                {
                    v.grainLeft = (int)(0.04f * sr_);
                    if (brng_.uni() < stickP) v.pos -= (double)v.dir * v.rate * (double)v.grainLeft;      // replay the last 40 ms
                }
                // keep the head inside what the ring still holds
                const double lo = (double)(w_ - (int64_t)ringL_.size() + 64);
                if (v.pos < lo) v.pos = lo;
                if (++v.age >= v.len) v.active = false;
            }

            // ---- tone, then the feedback path (soft clip, DC block)
            if (toneLp) { lpL_ += toneA * (wl - lpL_); lpR_ += toneA * (wr - lpR_); wl = lpL_; wr = lpR_; }
            else if (toneHp) { lpL_ += toneA * (wl - lpL_); lpR_ += toneA * (wr - lpR_); wl -= lpL_; wr -= lpR_; }
            if (howlLimit > 0.0f) { wl = wl / (1.0f + 0.6f * std::fabs(wl)); wr = wr / (1.0f + 0.6f * std::fabs(wr)); }
            {
                const float cl = wl / (1.0f + std::fabs(wl)), cr = wr / (1.0f + std::fabs(wr));
                const float yl = cl - dcInL_ + 0.9975f * dcOutL_ + 1e-20f;
                const float yr = cr - dcInR_ + 0.9975f * dcOutR_ + 1e-20f;
                dcInL_ = cl; dcInR_ = cr; dcOutL_ = yl; dcOutR_ = yr;
                fbL_ = yl; fbR_ = yr;
            }

            dryG_ += dStep; wetG_ += wStep; levG_ += lStep;
            float wOutL = wl, wOutR = wr;
            if (patchRing)       // the live input as the wet VCA: clamped to +-1 after a x3 scale (a 0.3 signal averages about 0.6)
            {
                wOutL = wl * clampf(dl * 3.0f, -1.0f, 1.0f);
                wOutR = wr * clampf(dr * 3.0f, -1.0f, 1.0f);
            }
            float ol = (dl * dryG_ + wOutL * wetG_) * levG_;
            float orr = (dr * dryG_ + wOutR * wetG_) * levG_;
            if (eng_ < engT) eng_ = std::min(engT, eng_ + engStep); else if (eng_ > engT) eng_ = std::max(engT, eng_ - engStep);
            if (eng_ < 1.0f) { ol = dl + (ol - dl) * eng_; orr = dr + (orr - dr) * eng_; }
            outL[i] = ol;
            outR[i] = orr;
            ++w_;
        }
        dryG_ = dryT; wetG_ = wetT; levG_ = c.level;
    }

private:
    struct Voice
    {
        bool active = false, ghost = false;
        int dir = -1;
        double pos = 0, pos2 = 0, rate = 1;
        int age = 0, len = 0, grainLeft = 0;
        float invFade = 1, gain = 1;
        uint32_t xorMask = 0;
    };

    static float clampf(float x, float a, float b) { return x < a ? a : (x > b ? b : x); }

    static float flipBit(float s, uint32_t rnd)
    {
        int q = (int)(clampf(s, -1.0f, 1.0f) * 32767.0f);
        q ^= 1 << (6 + (int)((rnd >> 16) % 9u));
        return (float)q * (1.0f / 32767.0f);
    }

    void read(int64_t ip, float fr, uint32_t xorMask, float& l, float& r) const
    {
        const int64_t a = ((ip ^ (int64_t)xorMask) & mask_), b = (((ip + 1) ^ (int64_t)xorMask) & mask_);
        l = ringL_[(size_t)a] + fr * (ringL_[(size_t)b] - ringL_[(size_t)a]);
        r = ringR_[(size_t)a] + fr * (ringR_[(size_t)b] - ringR_[(size_t)a]);
    }

    // Decides what the next chunk is (stock random choices come from rng_ only), starts it, and sets the next start.
    void scheduleVoice(const Controls& c)
    {
        const double maxLen = (double)ringL_.size() - 2.0 * 0.05 * (double)sr_ - 64.0;
        double len = (double)c.sizeMs * 0.001 * (double)sr_;
        double rate = 1.0;
        int dir = -1;
        bool skip = false;
        // plain chunk: reversed with probability Reverse
        if (rng_.uni() >= clampf(c.reverse, 0.0f, 1.0f)) dir = 1;
        const float p = c.chaosMode ? 1.0f : clampf(c.chaos, 0.0f, 1.0f);
        if (rng_.uni() < p)
        {
            bool dLen = false, dPitch = false, dFwd = false;
            if (c.chaosMode)
            {
                dLen = rng_.uni() < 0.6f; dPitch = rng_.uni() < 0.6f; dFwd = rng_.uni() < 0.35f; skip = rng_.uni() < 0.12f;
            }
            else
            {
                const float k = rng_.uni();
                if (k < 0.3f) dLen = true; else if (k < 0.6f) dPitch = true; else if (k < 0.75f) skip = true; else dFwd = true;
            }
            if (dLen) len *= 0.25 + 1.25 * (double)rng_.uni();
            if (dPitch && c.jumpSemis >= 1.0f)
            {
                const int span = (int)(c.jumpSemis + 0.5f);
                int st = 1 + (int)(rng_.next() % (uint32_t)span);
                if (rng_.next() & 1u) st = -st;
                rate = std::exp2((double)st / 12.0);
            }
            if (dFwd) dir = 1;
        }
        len = std::min(std::max(len, (double)(0.03 * sr_)), maxLen);
        const double outLen = len / rate;
        const double fade = std::min(std::max(0.002 * (double)sr_, (double)clampf(c.smear, 0.0f, 1.0f) * 0.5 * outLen), 0.5 * outLen);
        uint32_t xorMask = 0;
        if (c.bend && c.bAddr > 0.0f && brng_.uni() < c.bAddr * 0.8f) xorMask = 1u << (7 + (int)(brng_.next() % 6u));
        if (!skip) startVoice(len, rate, dir, fade, 1.0f, xorMask, c);
        spawnIn_ = std::max(32, (int)(outLen - fade));
    }

    void startVoice(double srcLen, double rate, int dir, double fade, float gain, uint32_t xorMask, const Controls& c)
    {
        Voice* slot = nullptr;
        for (Voice& v : v_) if (!v.active) { slot = &v; break; }
        if (!slot)
        {
            slot = &v_[0];
            for (Voice& v : v_) if (v.age > slot->age) slot = &v;
        }
        Voice& v = *slot;
        v.active = true;
        v.dir = dir;
        v.rate = rate;
        v.pos = dir < 0 ? (double)w_ : (double)w_ - srcLen;
        v.pos2 = v.pos;
        v.ghost = c.bend && c.bGhost > 0.0f;
        v.len = std::max(16, (int)(srcLen / rate));
        v.age = 0;
        v.grainLeft = (int)(0.04f * sr_);
        v.invFade = (float)(1.0 / std::max(8.0, fade));
        v.gain = gain;
        v.xorMask = xorMask;
    }

    float sr_ = 48000.0f;
    std::vector<float> ringL_, ringR_;
    int64_t mask_ = 0, w_ = 0;
    Voice v_[kVoices];
    int spawnIn_ = 1;
    float fbL_ = 0, fbR_ = 0, dcInL_ = 0, dcInR_ = 0, dcOutL_ = 0, dcOutR_ = 0, lpL_ = 0, lpR_ = 0;
    float dryG_ = -1.0f, wetG_ = 0.0f, levG_ = 1.0f;
    float wander_ = 0.5f;
    float eng_ = 1.0f;
    Rng rng_, brng_;
    Controls c0_;
};

}  // namespace hidden
