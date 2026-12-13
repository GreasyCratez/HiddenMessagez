// HiddenMessagez.cpp - Hidden Messagez: a chaotic reverser for standalone MPCs (an effect; stereo in, stereo out).
//
// SPDX-License-Identifier: MIT
//
// Inspired by Freakshow Industries' Backmask (chaotic reverser): our own design, nothing copied.
//
// The DSP lives in src/hm_engine.h (shared with the tests), the parameter list in src/hm_params.h. This file turns the
// parameters into the engine's controls once per block and holds the value text and the factory programs.
//
// Parameters (frozen order, see hm_params.h):
//   Level                    output gain, 0 dB at the default (parameter 0: harmless, the host nudges it on every load)
//   Size  Chaos  Mix         column 1: chunk length (50 ms - 2 s, or a note division with Sync), how often a chunk goes
//                            wrong (random length / pitch jump / skip / forward), dry-wet
//   Feedback  Tone  Smear    column 2: the tail fed back into the recording, LP below centre / HP above, crossfade length
//   Reverse  Jump            how often a plain chunk is reversed, the largest chaos pitch jump (semitones)
//   Chaos Mode               latching: every chunk rolls every kind of chaos
//   Sync                     Size picks a note division of the MPC's tempo (free running when the host gives no tempo)
//   Engage                   the footswitch (appended in 0.2.0): Off = true bypass (dry) through a 5 ms ramp
//   BENT: Xtal Rot Addr Stick Ghost Howl RAM, and Bend (the master; Off = the stock effect, bit for bit)
//
// No threads, no host calls (except the report after a preset pick, gc_preset_report.h), no allocation in process(); the effect reports no latency (a reverse chunk is built from
// audio that has already arrived). The MPC gives effects no MIDI, so there is no MIDI code.

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "hm_engine.h"
#include "hm_params.h"

#include <atomic>
#include <cmath>
#include <cstdio>
#include <memory>
#include <string>
#include <vector>

using namespace hmp;

class HiddenMessagez : public mpc::Plugin
{
public:
    HiddenMessagez() : mpc::Plugin(makeInfo()), engine_(new hidden::Engine())
    {
        using namespace mpc;
        addParam(floatParam("level", "Level", -48.0f, 6.0f, 0.0f, "dB", 1));
        addParam(logParam("size", "Size", kSizeMin, kSizeMax, 400.0f, "ms", 0));
        addParam(floatParam("chaos", "Chaos", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("mix", "Mix", 0.0f, 100.0f, 50.0f, "%", 0));
        addParam(floatParam("feedback", "Feedback", 0.0f, 100.0f, 25.0f, "%", 0));
        addParam(floatParam("tone", "Tone", -100.0f, 100.0f, 0.0f, "", 0));
        addParam(floatParam("smear", "Smear", 0.0f, 100.0f, 30.0f, "%", 0));
        addParam(floatParam("reverse", "Reverse", 0.0f, 100.0f, 100.0f, "%", 0));
        addParam(intParam("jump", "Jump", 0, 12, 12, "st"));
        addParam(boolParam("chaosmode", "Chaos Mode", false));
        addParam(boolParam("sync", "Sync", false));
        // BENT page: circuit bends, plugin-only; every one is inert while Bend is down
        addParam(floatParam("b_xtal", "Xtal", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_rot", "Rot", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_addr", "Addr XOR", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_stick", "Stick", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_ghost", "Ghosts", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(floatParam("b_howl", "Howl", 0.0f, 100.0f, 0.0f, "%", 0));
        addParam(choiceParam("b_ram", "RAM", { "16", "12", "8" }, 0));
        addParam(boolParam("b_bend", "Bend", false));
        addParam(boolParam("engage", "Engage", true));
        addParam(choiceParam("b_patch", "Patch", { "Norm", "Ping", "Ring" }, 0));
        if (numParams() != kNumParams) mpc::log("Hidden Messagez: parameter count mismatch");
        addPrograms();
    }

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo info;
        info.name = "Hidden Messagez";
        info.vendor = "GreasyCratez";
        info.uniqueId = MPC_FOURCC('H', 'd', 'M', 's');
        info.version = 3010;
        info.isInstrument = false;
        info.numInputs = 2;
        info.numOutputs = 2;
        return info;
    }

    void prepare(double sampleRate, int maxBlockSize) override
    {
        (void)maxBlockSize;
        if (sampleRate != preparedSr_) { preparedSr_ = sampleRate; wantPrepare_.store(true, std::memory_order_release); }
        wantReset_.store(true, std::memory_order_release);
    }
    void reset() override { wantReset_.store(true, std::memory_order_release); }

    // Value text: Size shows the note division while Sync is on, Tone shows which filter is in the path.
    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[48];
        if (index == kSize)
        {
            if (getBool(kSync)) { out = kDivName[divisionOf(param(kSize).toNormalised(v))]; return true; }
            if (v >= 1000.0f) std::snprintf(buf, sizeof(buf), "%.2f s", (double)(v / 1000.0f));
            else std::snprintf(buf, sizeof(buf), "%d ms", (int)std::lround(v));
            out = buf;
            return true;
        }
        if (index == kLevel)
        {
            std::snprintf(buf, sizeof(buf), "%+.1f dB", (double)v);
            out = buf;
            return true;
        }
        if (index == kTone)
        {
            const int t = (int)std::lround(v);
            if (t == 0) out = "Flat";
            else { std::snprintf(buf, sizeof(buf), "%s %d%%", t < 0 ? "LP" : "HP", t < 0 ? -t : t); out = buf; }
            return true;
        }
        return false;
    }

    void process(mpc::ProcessContext& ctx) override
    {
        hidden::Engine& e = *engine_;
        const int n = ctx.numFrames;
        if (wantPrepare_.exchange(false, std::memory_order_acq_rel)) { sr_ = (float)(preparedSr_ > 0 ? preparedSr_ : 48000.0); e.prepare(sr_); }
        if (wantReset_.exchange(false, std::memory_order_acq_rel)) e.reset();

        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        const float* inL = (ctx.inputs && ctx.numInputs > 0) ? ctx.inputs[0] : nullptr;
        const float* inR = (ctx.inputs && ctx.numInputs > 1) ? ctx.inputs[1] : inL;

        hidden::Controls c;
        c.level = std::pow(10.0f, get(kLevel) * 0.05f);
        c.sizeMs = get(kSize);
        if (getBool(kSync) && ctx.transport.tempoValid && ctx.transport.bpm >= 20.0)
        {
            const float ms = kDivBeats[divisionOf(getNormalised(kSize))] * 60000.0f / (float)ctx.transport.bpm;
            c.sizeMs = std::min(kSizeMax, std::max(kSizeMin, ms));
        }
        c.chaos = get(kChaos) * 0.01f;
        c.chaosMode = getBool(kChaosMode);
        c.mix = get(kMix) * 0.01f;
        c.feedback = get(kFeedback) * 0.01f;
        c.tone = get(kTone) * 0.01f;
        c.smear = get(kSmear) * 0.01f;
        c.reverse = get(kReverse) * 0.01f;
        c.jumpSemis = (float)getInt(kJump);
        c.bend = getBool(kBend);
        c.engage = getBool(kEngage);
        if (c.bend)
        {
            c.bXtal = get(kBXtal) * 0.01f; c.bRot = get(kBRot) * 0.01f; c.bAddr = get(kBAddr) * 0.01f;
            c.bStick = get(kBStick) * 0.01f; c.bGhost = get(kBGhost) * 0.01f; c.bHowl = get(kBHowl) * 0.01f;
            c.bRam = getInt(kBRam);
            c.bPatch = std::min(2, std::max(0, getInt(kBPatch)));
        }
        e.process(inL, inR, outL, outR, n, c);
    }

private:
    void addPrograms()
    {
        std::vector<float> base((size_t)kNumParams);
        for (int i = 0; i < kNumParams; ++i) base[(size_t)i] = param(i).def;
        auto prog = [&](const char* name, std::initializer_list<std::pair<int, float>> v) {
            std::vector<float> p = base;
            for (auto& kv : v) p[(size_t)kv.first] = kv.second;
            addProgram(name, p);
        };
        prog("Init", {});
        prog("Backwards Dream", { { kSize, 600 }, { kSmear, 60 }, { kFeedback, 30 }, { kTone, -40 }, { kMix, 55 } });
        prog("Seance", { { kSize, 1200 }, { kChaos, 25 }, { kFeedback, 45 }, { kSmear, 55 }, { kTone, -35 }, { kMix, 45 } });
        prog("Stutter Bin", { { kSize, 80 }, { kChaos, 30 }, { kFeedback, 20 }, { kSmear, 0 }, { kMix, 60 } });
        prog("Quarter Reverse", { { kSync, 1 }, { kSize, sizeForDivision(5) }, { kSmear, 25 }, { kFeedback, 15 }, { kMix, 70 } });
        prog("Tape Flip", { { kSync, 1 }, { kSize, sizeForDivision(3) }, { kChaos, 15 }, { kJump, 5 }, { kMix, 60 }, { kSmear, 15 } });
        prog("Full Chaos", { { kChaosMode, 1 }, { kSize, 300 }, { kFeedback, 35 }, { kMix, 65 }, { kSmear, 20 } });
        prog("Slow Ghosts", { { kSize, 2000 }, { kSmear, 100 }, { kFeedback, 60 }, { kTone, -55 }, { kMix, 40 } });
        prog("Skipping Spirit", { { kSize, 150 }, { kChaos, 70 }, { kJump, 0 }, { kReverse, 50 }, { kSmear, 10 }, { kMix, 60 } });
        prog("Glitch Choir", { { kSync, 1 }, { kSize, sizeForDivision(1) }, { kChaos, 50 }, { kJump, 7 }, { kFeedback, 50 }, { kTone, 35 }, { kMix, 55 } });
        prog("Bent: Slipped Clock", { { kBend, 1 }, { kBXtal, 60 }, { kSize, 500 }, { kMix, 60 }, { kSmear, 40 } });
        prog("Bent: Rotten Bits", { { kBend, 1 }, { kBRot, 55 }, { kBRam, 2 }, { kSize, 250 }, { kChaos, 30 }, { kMix, 55 } });
        prog("Bent: Howl Round", { { kBend, 1 }, { kBHowl, 60 }, { kBGhost, 50 }, { kSize, 700 }, { kFeedback, 50 }, { kMix, 50 } });
        prog("Bent: Crossed Wires", { { kBend, 1 }, { kBPatch, 1 }, { kFeedback, 65 }, { kSize, 350 }, { kSmear, 40 }, { kMix, 55 } });
    }

    std::unique_ptr<hidden::Engine> engine_;
    std::atomic<bool> wantPrepare_{ true }, wantReset_{ true };
    double preparedSr_ = 48000.0;
    float sr_ = 48000.0f;
};

GC_PLUGIN_ENTRY(HiddenMessagez)
