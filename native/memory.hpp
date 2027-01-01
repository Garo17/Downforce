#pragma once

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <limits>
#include <memory>
#include <span>
#include <stdexcept>
#include <string_view>
#include <vector>

#if defined(_M_X64) || defined(__SSE2__)
#include <xmmintrin.h>
#endif

namespace df::drivers { struct Networks; }
namespace df { struct TrackProbe; }

namespace df::brain {

inline constexpr std::size_t nInputs = 88;
inline constexpr std::size_t nOutputs = 16;
inline constexpr std::size_t nDrivers = 26;
inline constexpr std::size_t hidden = 128;
inline constexpr std::size_t window = 60;
inline constexpr int firstNumber = 7;

inline constexpr auto inputNames = std::to_array<std::string_view>({
    "speed", "side_speed", "yaw", "long_g", "lat_g", "rpm", "gear",
    "rev_fraction", "wheelspin", "slip", "wheel_angle", "shift_cut", "gas",
    "brake", "steer", "roll",
    "fl_load", "fl_lateral", "fl_longitudinal", "fl_bump", "fl_offroad",
    "fr_load", "fr_lateral", "fr_longitudinal", "fr_bump", "fr_offroad",
    "rl_load", "rl_lateral", "rl_longitudinal", "rl_bump", "rl_offroad",
    "rr_load", "rr_lateral", "rr_longitudinal", "rr_bump", "rr_offroad",
    "mass", "power", "inertia", "downforce", "drag", "shift_time", "top_gear",
    "top_speed", "cross_track", "heading_error", "left_wall", "right_wall",
    "turn_10", "clearance_10", "turn_30", "clearance_30", "turn_65", "clearance_65",
    "turn_120", "clearance_120", "front_distance", "front_across", "front_closing",
    "front_deceleration", "rear_distance", "rear_across", "rear_closing",
    "rear_deceleration", "left_distance", "left_across", "left_closing",
    "left_deceleration", "right_distance", "right_across", "right_closing",
    "right_deceleration", "line", "lane", "pressure", "queue", "time_to_collision",
    "braking_margin", "second_distance", "second_closing", "second_deceleration",
    "left_lateral_closing", "right_lateral_closing", "predicted_left_wall",
    "predicted_right_wall", "steering_rate", "front_grip_reserve", "rear_grip_reserve",
});
inline constexpr auto outputNames = std::to_array<std::string_view>({
    "gas", "brake", "steering", "shift", "line", "brake_lead", "correction", "commit",
    "defend", "risk", "gap", "abandon", "emergency", "steering_aggression",
    "throttle_recovery", "entry_speed",
});
static_assert(inputNames.size() == nInputs && outputNames.size() == nOutputs);
static_assert(sizeof(float) == sizeof(std::uint32_t) && std::numeric_limits<float>::is_iec559);

using Inputs = std::array<float, nInputs>;
using Outputs = std::array<float, nOutputs>;
using State = std::array<float, hidden>;

namespace detail {

inline constexpr std::size_t gates = 3 * hidden;
enum Parameter : std::size_t { mean, scale, wi, wh, bi, bh, out, bias, rlOut, rlBias, count };
inline constexpr std::array<std::size_t, count> lengths{
    nInputs, nInputs, nDrivers * gates * nInputs, nDrivers * gates * hidden,
    nDrivers * gates, nDrivers * gates, nDrivers * nOutputs * hidden,
    nDrivers * nOutputs, nDrivers * nOutputs * hidden, nDrivers * nOutputs,
};
inline constexpr auto offsets = [] {
    std::array<std::size_t, count + 1> result{};
    for (std::size_t i = 0; i < count; ++i) result[i + 1] = result[i] + lengths[i];
    return result;
}();

inline constexpr auto crcTable = [] {
    std::array<std::uint32_t, 256> table{};
    for (std::uint32_t i = 0; i < table.size(); ++i) {
        auto value = i;
        for (int j = 0; j < 8; ++j)
            value = (value >> 1) ^ ((value & 1) ? 0xedb88320u : 0u);
        table[i] = value;
    }
    return table;
}();

constexpr std::uint32_t crcByte(std::uint32_t crc, std::uint32_t byte) {
    return (crc >> 8) ^ crcTable[(crc ^ byte) & 0xffu];
}

inline constexpr std::uint32_t schemaChecksum = [] {
    std::uint32_t crc = 0xffffffffu;
    for (const auto name : inputNames) {
        for (const unsigned char c : name) crc = crcByte(crc, c);
        crc = crcByte(crc, 0);
    }
    for (const auto name : outputNames) {
        for (const unsigned char c : name) crc = crcByte(crc, c);
        crc = crcByte(crc, 0);
    }
    return ~crc;
}();

// DFAI v1 is a fixed little-endian header followed by IEEE binary32 arrays in
// Parameter order. The two readouts share one recurrent trunk and normalizer.
inline constexpr auto header = std::to_array<std::uint32_t>({
    0x49414644u, 1u, nInputs, nOutputs, nDrivers, hidden, window,
    firstNumber, static_cast<std::uint32_t>(offsets.back()), schemaChecksum,
});

inline std::uint32_t payloadChecksum(std::span<const float> weights) {
    std::uint32_t crc = 0xffffffffu;
    for (const float weight : weights) {
        const auto bits = std::bit_cast<std::uint32_t>(weight);
        for (unsigned shift = 0; shift < 32; shift += 8) crc = crcByte(crc, bits >> shift);
    }
    return ~crc;
}

template<class T>
void readLittle(std::istream& stream, std::span<T> values) {
    if constexpr (std::endian::native == std::endian::little) {
        stream.read(reinterpret_cast<char*>(values.data()),
                    static_cast<std::streamsize>(values.size_bytes()));
    } else {
        for (T& value : values) {
            std::array<unsigned char, 4> bytes{};
            stream.read(reinterpret_cast<char*>(bytes.data()), 4);
            std::uint32_t bits = 0;
            for (unsigned i = 0; i < 4; ++i) bits |= std::uint32_t{bytes[i]} << (i * 8);
            value = std::bit_cast<T>(bits);
        }
    }
    if (!stream) throw std::runtime_error("Truncated Adelaide driver model");
}

template<class T>
void writeLittle(std::ostream& stream, std::span<const T> values) {
    if constexpr (std::endian::native == std::endian::little) {
        stream.write(reinterpret_cast<const char*>(values.data()),
                     static_cast<std::streamsize>(values.size_bytes()));
    } else {
        for (const T value : values) {
            const auto bits = std::bit_cast<std::uint32_t>(value);
            for (unsigned shift = 0; shift < 32; shift += 8)
                stream.put(static_cast<char>((bits >> shift) & 0xffu));
        }
    }
}

template<std::size_t Width>
inline float dot(const float* row, const float* column) {
#if defined(_M_X64) || defined(__SSE2__)
    // Four independent accumulators keep the vector multiply/add lanes busy.
    static_assert(Width % 4 == 0);
    __m128 a = _mm_setzero_ps();
    __m128 b = a, c = a, d = a;
    std::size_t i = 0;
    for (; i + 16 <= Width; i += 16) {
        a = _mm_add_ps(a, _mm_mul_ps(_mm_loadu_ps(row + i), _mm_loadu_ps(column + i)));
        b = _mm_add_ps(b, _mm_mul_ps(_mm_loadu_ps(row + i + 4), _mm_loadu_ps(column + i + 4)));
        c = _mm_add_ps(c, _mm_mul_ps(_mm_loadu_ps(row + i + 8), _mm_loadu_ps(column + i + 8)));
        d = _mm_add_ps(d, _mm_mul_ps(_mm_loadu_ps(row + i + 12), _mm_loadu_ps(column + i + 12)));
    }
    for (; i < Width; i += 4)
        a = _mm_add_ps(a, _mm_mul_ps(_mm_loadu_ps(row + i), _mm_loadu_ps(column + i)));
    const __m128 all = _mm_add_ps(_mm_add_ps(a, b), _mm_add_ps(c, d));
    const __m128 pairs = _mm_add_ps(all, _mm_movehl_ps(all, all));
    return _mm_cvtss_f32(_mm_add_ss(pairs, _mm_shuffle_ps(pairs, pairs, 0x55)));
#else
    float sum = 0;
    for (std::size_t i = 0; i < Width; ++i) sum += row[i] * column[i];
    return sum;
#endif
}

inline float sigmoid(float x) {
    return 1.0f / (1.0f + std::exp(-std::clamp(x, -40.0f, 40.0f)));
}

} // namespace detail

struct Model {
    // Read-only specialist networks travel with the course and are shared by
    // every comparison grid. A .dfai checkpoint stores only the GRU itself.
    std::shared_ptr<const df::drivers::Networks> controls;
    std::shared_ptr<const df::TrackProbe> adelaide;
    using Parameters = std::array<std::span<const float>, detail::count>;

    static Model fromParameters(const Parameters& parameters) {
        Model model;
        model.weights_.reserve(detail::offsets.back());
        for (std::size_t i = 0; i < parameters.size(); ++i) {
            if (parameters[i].size() != detail::lengths[i])
                throw std::runtime_error("Invalid Adelaide driver parameter dimensions");
            model.weights_.insert(model.weights_.end(), parameters[i].begin(), parameters[i].end());
        }
        model.validate();
        return model;
    }

    static Model load(const std::filesystem::path& path) {
        std::ifstream in(path, std::ios::binary);
        if (!in) throw std::runtime_error("Cannot open Adelaide driver model");
        std::array<std::uint32_t, detail::header.size() + 1> words{};
        detail::readLittle(in, std::span<std::uint32_t>(words));
        if (!std::equal(detail::header.begin(), detail::header.end(), words.begin()))
            throw std::runtime_error("Unsupported Adelaide driver model schema");

        Model model;
        model.weights_.resize(detail::offsets.back());
        detail::readLittle(in, std::span<float>(model.weights_));
        if (in.peek() != std::char_traits<char>::eof() || in.bad())
            throw std::runtime_error("Invalid Adelaide driver model length");
        if (words.back() != detail::payloadChecksum(model.weights_))
            throw std::runtime_error("Adelaide driver model checksum mismatch");
        model.validate();
        return model;
    }

    void save(const std::filesystem::path& path) const {
        validate();
        std::ofstream out(path, std::ios::binary | std::ios::trunc);
        if (!out) throw std::runtime_error("Cannot write Adelaide driver model");
        detail::writeLittle(out, std::span<const std::uint32_t>(detail::header));
        const auto checksum = detail::payloadChecksum(weights_);
        detail::writeLittle(out, std::span<const std::uint32_t>(&checksum, 1));
        detail::writeLittle(out, std::span<const float>(weights_));
        out.close();
        if (!out) throw std::runtime_error("Cannot finish Adelaide driver model");
    }

    Outputs step(std::size_t driver, const Inputs& inputs, State& state) const {
        return predict(driver, inputs, state, detail::rlOut, detail::rlBias);
    }

    Outputs stepBase(std::size_t driver, const Inputs& inputs, State& state) const {
        return predict(driver, inputs, state, detail::out, detail::bias);
    }

    float& bias(std::size_t driver, std::size_t output) {
        checkReadout(driver, output);
        return weights_[detail::offsets[detail::rlBias] + driver * nOutputs + output];
    }

    float& readout(std::size_t driver, std::size_t output, std::size_t unit) {
        checkReadout(driver, output);
        if (unit >= hidden) throw std::out_of_range("Adelaide driver hidden unit");
        return weights_[detail::offsets[detail::rlOut] + (driver * nOutputs + output) * hidden + unit];
    }

private:
    Model() = default;
    std::vector<float> weights_;

    void validate() const {
        // Reserve room for both gate dot products after clipping inputs and state.
        constexpr float limit = std::numeric_limits<float>::max() / (8 * (nInputs + hidden));
        if (weights_.size() != detail::offsets.back() ||
            !std::all_of(weights_.begin(), weights_.end(), [](float value) { return std::abs(value) <= limit; }))
            throw std::runtime_error("Invalid Adelaide driver model weights");
    }

    static void checkReadout(std::size_t driver, std::size_t output) {
        if (driver >= nDrivers || output >= nOutputs)
            throw std::out_of_range("Adelaide driver readout index");
    }

    const float* parameter(detail::Parameter name, std::size_t offset = 0) const {
        return weights_.data() + detail::offsets[name] + offset;
    }

    Outputs predict(std::size_t driver, const Inputs& inputs, State& state,
                    detail::Parameter outputWeights, detail::Parameter outputBias) const {
        if (driver >= nDrivers) throw std::out_of_range("Adelaide driver index");
        Inputs normalized;
        const float* mean = parameter(detail::mean);
        const float* scale = parameter(detail::scale);
        for (std::size_t i = 0; i < nInputs; ++i) {
            const float value = std::isfinite(inputs[i]) ? inputs[i] : mean[i];
            normalized[i] = scale[i] == 0.0f ? 0.0f : std::clamp((value - mean[i]) * scale[i], -4.0f, 4.0f);
        }
        for (float& value : state)
            value = std::isfinite(value) ? std::clamp(value, -1.0f, 1.0f) : 0.0f;

        const std::size_t gateOffset = driver * detail::gates;
        const float* wi = parameter(detail::wi, gateOffset * nInputs);
        const float* wh = parameter(detail::wh, gateOffset * hidden);
        const float* bi = parameter(detail::bi, gateOffset);
        const float* bh = parameter(detail::bh, gateOffset);
        std::array<float, detail::gates> inputGate, recurrentGate;
        for (std::size_t i = 0; i < detail::gates; ++i) {
            inputGate[i] = detail::dot<nInputs>(wi + i * nInputs, normalized.data()) + bi[i];
            recurrentGate[i] = detail::dot<hidden>(wh + i * hidden, state.data()) + bh[i];
        }
        for (std::size_t i = 0; i < hidden; ++i) {
            const float reset = detail::sigmoid(inputGate[i] + recurrentGate[i]);
            const float keep = detail::sigmoid(inputGate[hidden + i] + recurrentGate[hidden + i]);
            const float candidate = std::tanh(inputGate[2 * hidden + i] + reset * recurrentGate[2 * hidden + i]);
            state[i] = candidate + keep * (state[i] - candidate);
        }

        const float* out = parameter(outputWeights, driver * nOutputs * hidden);
        const float* biasValues = parameter(outputBias, driver * nOutputs);
        Outputs output;
        for (std::size_t i = 0; i < nOutputs; ++i) {
            const float lower = i >= 2 && i <= 4 ? -1.0f : 0.0f;
            output[i] = std::clamp(detail::dot<hidden>(out + i * hidden, state.data()) + biasValues[i], lower, 1.0f);
        }
        return output;
    }
};

} // namespace df::brain
