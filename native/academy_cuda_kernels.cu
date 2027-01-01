#include "academy_cuda_layout.hpp"

#include <cstddef>

using namespace df::academy::gpu;

extern "C" __global__ void academyGather(const float* sequences, const unsigned* order,
                                           float* x, float* y, unsigned length) {
    constexpr unsigned values = window * (inputs + outputs);
    const unsigned index = blockIdx.x * blockDim.x + threadIdx.x;
    if (index >= length * values) return;
    const unsigned sample = index / values, value = index % values;
    const float number = sequences[order[sample] * static_cast<std::size_t>(values) + value];
    if (value < window * inputs) x[sample * window * inputs + value] = number;
    else y[sample * window * outputs + value - window * inputs] = number;
}

extern "C" __global__ void academyProject(const float* weights, const float* x, float* projection,
                                            unsigned rows, unsigned width) {
    const Layout layout(width);
    const unsigned tx = threadIdx.x, ty = threadIdx.y;
    const unsigned row = blockIdx.y * tile + ty, gate = blockIdx.x * tile + tx;
    __shared__ float input[tile][tile], weight[tile][tile + 1];
    float sum = 0;
    for (unsigned base = 0; base < inputs; base += tile) {
        const unsigned i = base + tx;
        input[ty][tx] = row < rows && i < inputs ? x[row * inputs + i] : 0.f;
        const unsigned loadGate = blockIdx.x * tile + ty;
        weight[tx][ty] = i < inputs ? weights[loadGate * inputs + i] : 0.f;
        __syncthreads();
#pragma unroll
        for (unsigned k = 0; k < tile; ++k) sum += input[ty][k] * weight[k][tx];
        __syncthreads();
    }
    if (row < rows) projection[row * layout.gates + gate] = sum + weights[layout.bi + gate];
}

extern "C" __global__ void academyTranspose(const float* weights, float* transpose, unsigned width) {
    const Layout layout(width);
    const unsigned index = blockIdx.x * blockDim.x + threadIdx.x;
    if (index < layout.gates * width)
        transpose[(index % width) * layout.gates + index / width] = weights[layout.wh + index];
}

namespace {

constexpr unsigned lanes = 8, groups = threads / lanes;

template<unsigned columns>
__device__ float dot(const float* weights, const float* values, unsigned lane) {
    float sum = 0;
#pragma unroll
    for (unsigned i = 0; i < columns; i += lanes) sum += weights[i + lane] * values[i + lane];
#pragma unroll
    for (unsigned offset = lanes / 2; offset; offset /= 2)
        sum += __shfl_down_sync(0xffffffff, sum, offset, lanes);
    return sum;
}

__device__ float sigmoid(float value) {
    return 1.f / (1.f + expf(-fminf(40.f, fmaxf(-40.f, value))));
}

template<unsigned width>
__device__ void recurrent(const float* weights, const float* transpose, const float* projection,
                          const float* y, float* states, float* tape, float* inputDelta,
                          float* recurrentDelta, float* outputDelta, bool expand) {
    constexpr Layout layout(width);
    const unsigned tid = threadIdx.x, lane = tid % lanes, group = tid / lanes;
    const unsigned first = blockIdx.x * window;
    __shared__ float state[width], derivative[width], gates[layout.gates];
    if (tid < width) state[tid] = 0;
    __syncthreads();
    for (unsigned tick = 0; tick < window; ++tick) {
        const unsigned row = first + tick;
        for (unsigned gate = group; gate < layout.gates; gate += groups) {
            const float sum = dot<width>(weights + layout.wh + gate * width, state, lane);
            if (lane == 0) gates[gate] = sum + weights[layout.bh + gate];
        }
        __syncthreads();
        if (tid < width) {
            const auto input = projection + row * layout.gates + tid;
            const float reset = sigmoid(input[0] + gates[tid]);
            const float keep = sigmoid(input[width] + gates[width + tid]);
            const float memory = gates[2 * width + tid];
            const float candidate = tanhf(input[2 * width] + reset * memory);
            const float hidden = candidate + keep * (state[tid] - candidate);
            state[tid] = states[row * width + tid] = hidden;
            auto frame = tape + row * 4 * width + tid;
            frame[0] = reset;
            frame[width] = keep;
            frame[2 * width] = candidate;
            frame[3 * width] = memory;
        }
        __syncthreads();
        if (group < outputs) {
            const float prediction = dot<width>(weights + layout.out + group * width, state, lane);
            if (lane == 0) {
                const float target = y[row * outputs + group];
                const float error = prediction + weights[layout.bias + group] - target;
                outputDelta[row * outputs + group] = 2.f * error * lossWeight(tick, group, target, expand);
            }
        }
        // The next tick reads state, but only writes it after every output
        // warp and gate warp has finished using the current state.
    }

    if (tid < width) derivative[tid] = 0;
    __syncthreads();
    for (unsigned tick = window; tick-- > 0;) {
        const unsigned row = first + tick;
        if (tid < outputs) state[tid] = outputDelta[row * outputs + tid];
        __syncthreads();
        if (tid < width) {
            float dh = derivative[tid];
#pragma unroll
            for (unsigned channel = 0; channel < outputs; ++channel)
                dh += weights[layout.out + channel * width + tid] * state[channel];
            const auto frame = tape + row * 4 * width + tid;
            const float before = tick ? states[(row - 1) * width + tid] : 0.f;
            const float reset = frame[0], keep = frame[width], candidate = frame[2 * width];
            const float newGrad = dh * (1.f - keep) * (1.f - candidate * candidate);
            const float keepGrad = dh * (before - candidate) * keep * (1.f - keep);
            const float resetGrad = newGrad * frame[3 * width] * reset * (1.f - reset);
            auto di = inputDelta + row * layout.gates + tid;
            auto dr = recurrentDelta + row * layout.gates + tid;
            gates[tid] = di[0] = dr[0] = resetGrad;
            gates[width + tid] = di[width] = dr[width] = keepGrad;
            di[2 * width] = newGrad;
            gates[2 * width + tid] = dr[2 * width] = newGrad * reset;
            derivative[tid] = dh * keep;
        }
        __syncthreads();
        for (unsigned i = group; i < width; i += groups) {
            const float sum = dot<layout.gates>(transpose + i * layout.gates, gates, lane);
            if (lane == 0) derivative[i] += sum;
        }
        __syncthreads();
    }
}

} // namespace

extern "C" __global__ void academyRecurrent(const float* weights, const float* transpose, const float* projection,
                                              const float* y, float* states, float* tape, float* inputDelta,
                                              float* recurrentDelta, float* outputDelta, unsigned width, int expand) {
    if (width == 64) recurrent<64>(weights, transpose, projection, y, states, tape, inputDelta, recurrentDelta, outputDelta, expand != 0);
    else recurrent<128>(weights, transpose, projection, y, states, tape, inputDelta, recurrentDelta, outputDelta, expand != 0);
}

extern "C" __global__ void academyGradient(const float* input, const float* delta, float* gradient,
                                             unsigned rows, unsigned columns, unsigned channels,
                                             unsigned weights, unsigned bias, int previousState) {
    const unsigned tx = threadIdx.x, ty = threadIdx.y;
    const unsigned column = blockIdx.x * tile + tx, channel = blockIdx.y * tile + ty;
    const unsigned loadChannel = blockIdx.y * tile + tx;
    __shared__ float inputTile[tile][tile], deltaTile[tile][tile + 1];
    float sum = 0;
    for (unsigned base = 0; base < rows; base += tile) {
        const unsigned row = base + ty;
        float value = 0;
        if (row < rows) {
            if (column == columns) value = 1;
            else if (column < columns && (!previousState || row % window))
                value = input[(row - previousState) * columns + column];
        }
        inputTile[ty][tx] = value;
        deltaTile[ty][tx] = row < rows ? delta[row * channels + loadChannel] : 0.f;
        __syncthreads();
#pragma unroll
        for (unsigned k = 0; k < tile; ++k) sum += deltaTile[k][ty] * inputTile[k][tx];
        __syncthreads();
    }
    if (column < columns) gradient[weights + channel * columns + column] = sum;
    else if (column == columns) gradient[bias + channel] = sum;
}

namespace {

// Both norm reductions use one value per thread and a fixed addition order.
__device__ double sumBlock(double value, double* partial) {
    partial[threadIdx.x] = value;
    __syncthreads();
    for (unsigned stride = threads / 2; stride; stride /= 2) {
        if (threadIdx.x < stride) partial[threadIdx.x] += partial[threadIdx.x + stride];
        __syncthreads();
    }
    return partial[0];
}

} // namespace

extern "C" __global__ void academyNorm(const float* gradient, const unsigned char* trainable,
                                         double* squares, unsigned count, float inverse) {
    const unsigned index = blockIdx.x * blockDim.x + threadIdx.x;
    const double value = index < count && trainable[index] ? gradient[index] * inverse : 0.f;
    __shared__ double partial[threads];
    const double square = sumBlock(value * value, partial);
    if (threadIdx.x == 0) squares[blockIdx.x] = square;
}

extern "C" __global__ void academyClip(const double* squares, float* clip, unsigned count, float inverse) {
    double value = 0;
    for (unsigned i = threadIdx.x; i < count; i += blockDim.x) value += squares[i];
    __shared__ double partial[threads];
    const double total = sumBlock(value, partial);
    if (threadIdx.x == 0)
        *clip = isfinite(total) ? inverse * static_cast<float>(fmin(1., 1. / (sqrt(total) + 1.e-6))) : nanf("");
}

extern "C" __global__ void academyAdam(float* weights, float* first, float* second, const float* gradient,
                                         const unsigned char* trainable, const float* clip, unsigned count,
                                         float decay, double rate, double correctSecond) {
    const unsigned index = blockIdx.x * blockDim.x + threadIdx.x;
    if (index >= count || !trainable[index]) return;
    const float g = gradient[index] * *clip;
    const float m = first[index] = .9f * first[index] + .1f * g;
    const float v = second[index] = .999f * second[index] + .001f * g * g;
    weights[index] = decay * weights[index] - static_cast<float>(rate * m / (sqrtf(v) / correctSecond + 1.e-8));
}
