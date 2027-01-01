#include "pilot_cuda_layout.hpp"

using namespace df::pilot::gpu;

extern "C" __global__ void pilotForward(const float* weights, const Example* examples,
                                         const unsigned* order, unsigned offset, BatchRow* rows, float* losses) {
    const auto sample = offset + blockIdx.x;
    const auto& example = examples[order[sample]];
    auto& row = rows[blockIdx.x];
    const auto j = threadIdx.x;
    __shared__ BatchRow values;

    if (j < firstWidth) {
        float sum = 0;
        for (int i = 0; i < inputCount; ++i) sum += example.input[i] * weights[firstWeights + i * firstWidth + j];
        sum += weights[firstBias + j];
        row.h[j] = values.h[j] = sum < 0 ? 0.f : sum;
    }
    __syncthreads();
    if (j < secondWidth) {
        float sum = 0;
        for (int i = 0; i < firstWidth; ++i) sum += values.h[i] * weights[secondWeights + i * secondWidth + j];
        sum += weights[secondBias + j];
        row.k[j] = values.k[j] = sum < 0 ? 0.f : sum;
    }
    __syncthreads();
    if (j < outputCount) {
        float sum = 0;
        for (int i = 0; i < secondWidth; ++i) sum += values.k[i] * weights[outputWeights + i * outputCount + j];
        const auto error = sum + weights[outputBias + j] - example.target[j];
        row.error[j] = values.error[j] = error;
        if (losses) losses[sample * outputCount + j] = error;
    }
    __syncthreads();
    if (j < secondWidth) {
        float sum = 0;
        for (int i = 0; i < outputCount; ++i) sum += weights[outputWeights + j * outputCount + i] * values.error[i];
        row.dk[j] = values.dk[j] = values.k[j] > 0 ? sum : 0.f;
    }
    __syncthreads();
    if (j < firstWidth) {
        float sum = 0;
        for (int i = 0; i < secondWidth; ++i) sum += weights[secondWeights + j * secondWidth + i] * values.dk[i];
        row.dh[j] = values.h[j] > 0 ? sum : 0.f;
    }
}

template<int Inputs, int Outputs, int WeightOffset, int BiasOffset>
__device__ float gradient(unsigned parameter, const Example* examples, const unsigned* order,
                          const BatchRow* rows, unsigned length,
                          const float (BatchRow::*input)[Inputs], const float (BatchRow::*delta)[Outputs]) {
    const bool bias = parameter >= BiasOffset;
    const auto i = (parameter - WeightOffset) / Outputs;
    const auto j = bias ? parameter - BiasOffset : (parameter - WeightOffset) % Outputs;
    float total = 0;
    for (auto row = threadIdx.y; row < length; row += sampleThreads) {
        const auto activation = bias ? 1.f : input ? (rows[row].*input)[i] : examples[order[row]].input[i];
        total += activation * (rows[row].*delta)[j];
    }
    return total;
}

extern "C" __global__ void pilotAdam(float* weights, float* moment, float* variance, const Example* examples,
                                      const unsigned* order, unsigned offset, const BatchRow* rows,
                                      unsigned length, float rate, float correction) {
    const auto column = threadIdx.x;
    const auto stripe = threadIdx.y;
    const auto parameter = blockIdx.x * parameterThreads + column;
    __shared__ float partial[sampleThreads][parameterThreads];
    float sum = 0;
    if (parameter < secondWeights)
        sum = gradient<inputCount, firstWidth, firstWeights, firstBias>(parameter, examples, order + offset,
                                                                       rows, length, nullptr, &BatchRow::dh);
    else if (parameter < outputWeights)
        sum = gradient<firstWidth, secondWidth, secondWeights, secondBias>(parameter, examples, order + offset,
                                                                          rows, length, &BatchRow::h, &BatchRow::dk);
    else if (parameter < parameterCount)
        sum = gradient<secondWidth, outputCount, outputWeights, outputBias>(parameter, examples, order + offset,
                                                                           rows, length, &BatchRow::k, &BatchRow::error);
    partial[stripe][column] = sum;
    __syncthreads();
    if (stripe == 0 && parameter < parameterCount) {
        for (int i = 1; i < sampleThreads; ++i) sum += partial[i][column];
        const auto g = sum * (1.f / float(length));
        const auto mean = .9f * moment[parameter] + .1f * g;
        const auto var = .999f * variance[parameter] + .001f * g * g;
        moment[parameter] = mean;
        variance[parameter] = var;
        weights[parameter] -= rate * mean / (sqrtf(var * correction) + 1.e-8f);
    }
}
