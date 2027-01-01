#pragma once

namespace df::pilot::gpu {

inline constexpr int inputCount = 6, firstWidth = 40, secondWidth = 32, outputCount = 3;
inline constexpr int firstWeights = 0, firstBias = firstWeights + inputCount * firstWidth;
inline constexpr int secondWeights = firstBias + firstWidth, secondBias = secondWeights + firstWidth * secondWidth;
inline constexpr int outputWeights = secondBias + secondWidth, outputBias = outputWeights + secondWidth * outputCount;
inline constexpr int parameterCount = outputBias + outputCount;
inline constexpr int forwardThreads = 64, parameterThreads = 32, sampleThreads = 8;

struct Example {
    float input[inputCount];
    float target[outputCount];
};

struct BatchRow {
    float h[firstWidth], k[secondWidth], error[outputCount], dk[secondWidth], dh[firstWidth];
};

} // namespace df::pilot::gpu
