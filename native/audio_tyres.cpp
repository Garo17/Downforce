#include "audio_tyres.hpp"

#include <algorithm>
#include <cmath>
#include <numbers>

namespace df {
namespace {

constexpr float tau = 2 * std::numbers::pi_v<float>;
constexpr int rate = audioSampleRate / 2;
static_assert(rate == 24000 && audioBlockFrames % 2 == 0);
double unit(double value) { return std::clamp(value, 0., 1.); }

} // namespace

TyreSound tyreSound(std::size_t corner, const TyreInput& w, bool cockpit) {
    constexpr double rubberHz[]{914, 948, 758, 786};
    if (!(w.load > 0) || !std::isfinite(w.speed + w.load + w.lateral + w.longitudinal
        + w.brake + w.water + w.wear)) return {};
    const double speed = std::abs(w.speed);
    const double load = std::min(1.65, std::sqrt(w.load / 1500));
    const double demand = w.speed < 0 ? -w.longitudinal : w.longitudinal;
    const double lock = w.brake > .02 ? unit((-demand - .98) * 4.5) : 0;
    const double spin = corner >= 2 ? unit((demand - 1) * 2) : 0;
    // Combined demand warns before either axis alone saturates. Only a lock,
    // driven wheelspin or high lateral demand excites the stronger resonance.
    const double slip = std::hypot(w.lateral, std::min(.9, std::abs(w.longitudinal)));
    const double scrub = std::max(unit((slip - .52) * 1.75), spin);
    const double squeal = std::max({unit((std::abs(w.lateral) - .84) * 1.85), lock, spin});
    const double level = std::max(unit(speed / 4), spin) * load * (1 - .65 * unit(w.water))
        * (w.aquaplaning ? .25 : 1.) * (w.offRoad ? .065 : 1.);
    const double rotation = (speed * (1 - lock) + 14 * spin)
        / (2 * std::numbers::pi * (corner < 2 ? .306 : .344));
    double tread = .56 + .16 * load + .27 * unit(speed / 45) + .16 * (lock + spin)
        + .18 * squeal + .09 * unit(w.wear);
    if (cockpit) tread = .65 + .21 * tread;
    return {float(rotation), float(rubberHz[corner] * tread), float(level * scrub), float(level * squeal)};
}

float TyreVoice::Corner::noise() {
    seed ^= seed << 13;
    seed ^= seed >> 17;
    seed ^= seed << 5;
    // Unit variance, independent of engine noise and simulation randomness.
    return (float(seed >> 8) * (2.f / 16777216.f) - 1) * 1.7320508f;
}

bool TyreVoice::render(const TyreSounds& targets, unsigned identity, bool cockpit, bool stereo,
                       std::span<float> output) {
    constexpr int samples = audioBlockFrames / 2;
    const float width = stereo ? .68f : 0.f;
    bool audible = false;
    for (unsigned j = 0; j < targets.size(); ++j) {
        auto& w = wheels_[j];
        const auto& next = targets[j];
        const auto old = w.last;
        w.last = next;
        if (old.scrub == 0 && old.squeal == 0 && next.scrub == 0 && next.squeal == 0) continue;
        audible = true;
        if (!w.seed) {
            w.seed = 0x9e3779b9u * (4 * identity + j + 1);
            w.hub = w.noise();
            w.tread = w.noise();
        }
        const bool switching = cockpit_ != cockpit && (old.scrub || old.squeal);
        const float left = j % 2 ? 1 - width : 1, right = j % 2 ? 1 : 1 - width;
        for (int k = 0; k < samples; ++k) {
            const float fade = float(k + 1) / samples;
            const auto ramp = [fade](float a, float b) { return a + (b - a) * fade; };
            const float scrub = ramp(old.scrub, next.scrub), slip = ramp(old.squeal, next.squeal);
            const auto advance = [&](float& phase, float from, float to) {
                // A stopped hub is a valid old frequency during brake release.
                phase += (tau / rate) * (old.treadHz > 0 ? ramp(from, to) : to);
                if (phase >= tau) phase -= tau;
            };
            advance(w.hub, old.hubHz, next.hubHz);
            advance(w.tread, old.treadHz, next.treadHz);

            // Original 0.19, 1.4 and 5.6 ms moving averages at 24 kHz.
            const float white = w.noise();
            const auto band = [&](double& sum, unsigned length, float scale) {
                sum += double(white) - w.history[(w.cursor - length) & 255];
                return float(sum) * scale;
            };
            const float bass = band(w.longSum, 134, 1 / std::sqrt(134.f));
            const float middle = band(w.midSum, 34, 1 / std::sqrt(34.f));
            const float mid = middle - .42f * bass;
            const float fine = band(w.shortSum, 5, 1 / std::sqrt(5.f)) - .34f * middle;
            w.history[w.cursor++ & 255] = white;

            float inside = 0, outside = 0;
            if (cockpit || switching) {
                const float scuff = std::sin(w.tread) * (.8f * bass + .6f * mid);
                const float chatter = bass * std::cos(2 * w.tread + .32f * mid + .42f * std::sin(3 * w.hub));
                inside = scrub * (.037f * mid + .018f * fine + .016f * scuff)
                    + slip * (.077f * scuff + .065f * chatter + .024f * fine);
            }
            if (!cockpit || switching) {
                const float tone = w.tread + .25f * bass + .18f * mid + .42f * std::sin(2 * w.hub);
                const float shriek = std::sin(tone) + .28f * std::sin(2 * tone + .54f * mid);
                outside = scrub * (.039f * mid + .020f * fine + .014f * shriek)
                    + slip * (.142f * shriek + .021f * fine);
            }
            const float blend = switching ? (cockpit ? fade : 1 - fade) : float(cockpit);
            const float value = (.7f + .35f * width) * (outside + blend * (inside - outside));
            const float between = .5f * (w.end + value);
            w.end = value;
            output[k * 4] += left * between;
            output[k * 4 + 1] += right * between;
            output[k * 4 + 2] += left * value;
            output[k * 4 + 3] += right * value;
        }
    }
    cockpit_ = cockpit;
    return audible;
}

} // namespace df
