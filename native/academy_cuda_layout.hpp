#pragma once

#ifdef __CUDACC__
#define DF_ACADEMY_HOST_DEVICE __host__ __device__
#else
#define DF_ACADEMY_HOST_DEVICE
#endif

namespace df::academy::gpu {

inline constexpr unsigned inputs = 88, outputs = 16, window = 60, legacyOutputs = 11;
inline constexpr unsigned tile = 16, threads = 256;

struct Layout {
    unsigned width, gates, wh, bi, bh, out, bias, count;

    DF_ACADEMY_HOST_DEVICE constexpr explicit Layout(unsigned hidden)
        : width(hidden), gates(3 * hidden), wh(gates * inputs), bi(wh + gates * hidden),
          bh(bi + gates), out(bh + gates), bias(out + outputs * hidden), count(bias + outputs) {}
};

DF_ACADEMY_HOST_DEVICE inline float lossWeight(unsigned tick, unsigned channel, float target, bool expand) {
    constexpr float weights[outputs]{2, 3, 4, 1, 3, 1, 1, 1, 1, 1, 1, 4, 5, 1, 1, 4};
    const float warmup = .15f + .85f * static_cast<float>(tick) / (window - 1);
    float weight = warmup * weights[channel];
    if (expand && channel < legacyOutputs) weight *= 8;
    float coefficient = weight / outputs;
    if (channel == 11 || channel == 12) {
        const float rare = target < 0 ? 0 : target > 1 ? 1 : target;
        coefficient += weight * rare;
        if (channel == 11) coefficient += 15.f * weight * rare;
    }
    if (channel == 13 || channel == 14) {
        const float response = target - .5f;
        coefficient += .25f * weight * (response < 0 ? -response : response);
    }
    if (!expand && (channel == 7 || channel == 8)) coefficient += .25f * target;
    return coefficient / window;
}

} // namespace df::academy::gpu

#undef DF_ACADEMY_HOST_DEVICE
