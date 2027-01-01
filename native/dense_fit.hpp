#pragma once

#include "research_rng.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <numeric>
#include <span>
#if defined(_M_X64) || defined(__SSE2__)
#include <emmintrin.h>
#endif

namespace df::fitting {
using Stream = research::EvolutionStream;

template<std::size_t Rows, std::size_t Cols>
struct Layer {
    std::array<float, Rows * Cols> weights{};
    std::array<float, Cols> bias{};

    void initialize(Stream& random) {
        const double spread = std::sqrt(1. / Rows);
        for (auto& weight : weights) weight = static_cast<float>(random.normal(0., spread));
    }
};

template<std::size_t N>
void addScaled(float* output, const float* row, float scale) {
    std::size_t i = 0;
#if defined(_M_X64) || defined(__SSE2__)
    const auto factor = _mm_set1_ps(scale);
    for (; i + 4 <= N; i += 4) {
        const auto product = _mm_mul_ps(_mm_loadu_ps(row + i), factor);
        _mm_storeu_ps(output + i, _mm_add_ps(_mm_loadu_ps(output + i), product));
    }
#endif
    for (; i < N; ++i) output[i] += row[i] * scale;
}

template<std::size_t N>
float dot(const float* row, const std::array<float, N>& input) {
    std::size_t i = 0;
    float sum = 0;
#if defined(_M_X64) || defined(__SSE2__)
    auto accum = _mm_setzero_ps();
    for (; i + 4 <= N; i += 4)
        accum = _mm_add_ps(accum, _mm_mul_ps(_mm_loadu_ps(row + i), _mm_loadu_ps(input.data() + i)));
    std::array<float, 4> lanes;
    _mm_storeu_ps(lanes.data(), accum);
    sum = (lanes[0] + lanes[1]) + (lanes[2] + lanes[3]);
#endif
    for (; i < N; ++i) sum += row[i] * input[i];
    return sum;
}

template<bool Relu, std::size_t Rows, std::size_t Cols>
std::array<float, Cols> forward(const Layer<Rows, Cols>& layer, const std::array<float, Rows>& input) {
    std::array<float, Cols> output{};
    for (std::size_t i = 0; i < Rows; ++i)
        if (input[i] != 0) addScaled<Cols>(output.data(), layer.weights.data() + i * Cols, input[i]);
    for (std::size_t j = 0; j < Cols; ++j) {
        output[j] += layer.bias[j];
        if constexpr (Relu) output[j] = std::max(0.f, output[j]);
    }
    return output;
}

template<std::size_t Rows, std::size_t Cols>
void accumulate(Layer<Rows, Cols>& gradient, const std::array<float, Rows>& input,
                const std::array<float, Cols>& delta) {
    for (std::size_t i = 0; i < Rows; ++i)
        if (input[i] != 0) addScaled<Cols>(gradient.weights.data() + i * Cols, delta.data(), input[i]);
    addScaled<Cols>(gradient.bias.data(), delta.data(), 1);
}

template<std::size_t Rows, std::size_t Cols>
std::array<float, Rows> propagate(const Layer<Rows, Cols>& layer, const std::array<float, Rows>& input,
                                  const std::array<float, Cols>& delta, Layer<Rows, Cols>& gradient) {
    std::array<float, Rows> back{};
    for (std::size_t i = 0; i < Rows; ++i) {
        if (input[i] <= 0) continue;
        back[i] = dot(layer.weights.data() + i * Cols, delta);
        addScaled<Cols>(gradient.weights.data() + i * Cols, delta.data(), input[i]);
    }
    addScaled<Cols>(gradient.bias.data(), delta.data(), 1);
    return back;
}

inline void shuffle(std::span<unsigned> order, Stream& random) {
    std::iota(order.begin(), order.end(), 0u);
    for (auto i = order.size(); i > 1; --i)
        std::swap(order[i - 1], order[random.interval(static_cast<unsigned>(i - 1))]);
}
} // namespace df::fitting
