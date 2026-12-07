// hm_params.h - Hidden Messagez's parameter list and value curves.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, Q-Links and the MPC Sample Knob FX mapping depend
// on it). Only ever append.

#pragma once

#include <cmath>

namespace hmp {

enum P
{
    kLevel,                                   // 0: harmless (the host nudges parameter 0 on every load)
    // --- the face: Q-Link column 1 (what you play), column 2 (the tail) -----------------------------------------------
    kSize, kChaos, kMix,
    kFeedback, kTone, kSmear,
    // --- secondary -------------------------------------------------------------------------------------------------
    kReverse, kJump,
    kChaosMode, kSync,
    // --- BENT page: circuit bends, all inert while Bend is down ------------------------------------------------------
    kBXtal, kBRot, kBAddr, kBStick, kBGhost, kBHowl, kBRam, kBend,
    // --- pedal footswitch (0.2.0, appended): Off = true bypass with a 5 ms ramp
    kEngage,
    // --- BENT re-patch selector (0.3.0, appended): Norm / Ping / Ring
    kBPatch,
    kNumParams
};

constexpr float kSizeMin = 50.0f, kSizeMax = 2000.0f;   // ms, free running

// Synced chunk sizes, in beats (quarter notes). The Size knob picks one of them while Sync is on.
constexpr int kDivisions = 10;
constexpr float kDivBeats[kDivisions] = { 0.125f, 0.25f, 0.375f, 0.5f, 0.75f, 1.0f, 1.5f, 2.0f, 3.0f, 4.0f };
static const char* const kDivName[kDivisions] = { "1/32", "1/16", "1/16.", "1/8", "1/8.", "1/4", "1/4.", "1/2", "1/2.", "1 bar" };

// the division the (normalised 0..1) Size knob stands on
inline int divisionOf(float norm)
{
    int i = (int)std::floor(norm * (float)kDivisions);
    return i < 0 ? 0 : (i >= kDivisions ? kDivisions - 1 : i);
}
// the plain (ms) Size value that stands on division i
inline float sizeForDivision(int i)
{
    const float norm = ((float)i + 0.5f) / (float)kDivisions;
    return kSizeMin * std::pow(kSizeMax / kSizeMin, norm);
}

}  // namespace hmp
