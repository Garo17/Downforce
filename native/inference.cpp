#include "inference.hpp"

#include <algorithm>
#include <array>
#if defined(__SSE2__) || defined(_M_X64)
#include <emmintrin.h>
#endif

namespace df::inference {

// Grid checkpoints are input-major. Skip inactive neurons and accumulate
// across adjacent outputs without transposing or changing the stored model.
void product(std::span<const float> input, std::span<const float> weights,
             std::span<const float> bias, float* __restrict output, bool relu)
{
    const auto cols = bias.size();
    std::fill_n(output, cols, 0.f);
    const auto* row = weights.data();
    for (float factor : input) {
        if (factor != 0.f) {
            for (std::size_t k = 0; k < cols; ++k) output[k] += factor * row[k];
        }
        row += cols;
    }
    for (std::size_t k = 0; k < cols; ++k) {
        const float value = output[k] + bias[k];
        output[k] = relu ? std::max(0.f, value) : value;
    }
}

// Saved races depend on the original eight-lane reduction order. Keep
// both SIMD accumulators, the final pairs and the scalar tail in order.
static float orderedDot(const float* row, std::span<const float> input)
{
#pragma clang fp reassociate(off) contract(off)
    std::size_t j = 0;
    float sum = 0.f;
#if defined(__SSE2__) || defined(_M_X64)
    auto a = _mm_setzero_ps(), b = _mm_setzero_ps();
    for (; j + 8 <= input.size(); j += 8) {
        a += _mm_loadu_ps(row+j) * _mm_loadu_ps(input.data()+j);
        b += _mm_loadu_ps(row+j+4) * _mm_loadu_ps(input.data()+j+4);
    }
    alignas(16) std::array<float,4> sums{};
    _mm_store_ps(sums.data(),a+b);
    sum = (sums[0]+sums[1])+(sums[2]+sums[3]);
#endif
    for (; j < input.size(); ++j) sum += row[j] * input[j];
    return sum;
}

static float dot(const float* row, std::span<const float> input)
{
    // Expose the memory and observation widths to the loop unroller.
    if (input.size() == 128) return orderedDot(row, input.first<128>());
    if (input.size() == 126) return orderedDot(row, input.first<126>());
    return orderedDot(row, input);
}

void matrix(std::span<const float> weights, std::span<const float> input,
            std::span<const float> bias, std::span<float> output, bool relu)
{
#pragma clang fp reassociate(off) contract(off)
    for (std::size_t i = 0; i < output.size(); ++i) {
        const float value = dot(weights.data() + i * input.size(), input) + (bias.empty() ? 0.f : bias[i]);
        output[i] = relu ? std::max(0.f, value) : value;
    }
}

void addInputs(std::span<const float> weights, std::span<const float> input, std::span<float> output)
{
#pragma clang fp reassociate(off) contract(off)
    for (std::size_t i = 0; i < output.size(); ++i)
        output[i] += dot(weights.data() + i * input.size(), input);
}

} // namespace df::inference
