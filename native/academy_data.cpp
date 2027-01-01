#include "academy_internal.hpp"

#include "grid_networks.hpp"
#include "route.hpp"

#include <atomic>
#include <chrono>
#include <fstream>
#include <numeric>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <bcrypt.h>
#else
#include <fcntl.h>
#include <openssl/evp.h>
#include <sys/file.h>
#include <unistd.h>
#endif

namespace df::academy {
namespace {

using namespace brain;
constexpr std::size_t archiveLimit = 512u << 20;

class Digest {
public:
    Digest() {
#ifdef _WIN32
        static const struct Provider {
            BCRYPT_ALG_HANDLE value = nullptr;
            Provider() { require(BCryptOpenAlgorithmProvider(&value, BCRYPT_SHA256_ALGORITHM, nullptr, 0) >= 0,
                                 "Cannot open academy SHA-256 provider."); }
            ~Provider() { BCryptCloseAlgorithmProvider(value, 0); }
        } provider;
        require(BCryptCreateHash(provider.value, &hash_, nullptr, 0, nullptr, 0, 0) >= 0,
                "Cannot create academy digest.");
#else
        hash_ = EVP_MD_CTX_new();
        if (!hash_ || EVP_DigestInit_ex(hash_, EVP_sha256(), nullptr) != 1) {
            EVP_MD_CTX_free(hash_);
            throw std::runtime_error("Cannot create academy digest.");
        }
#endif
    }
    ~Digest() {
#ifdef _WIN32
        BCryptDestroyHash(hash_);
#else
        EVP_MD_CTX_free(hash_);
#endif
    }
    void put(std::span<const std::byte> data) {
        if (data.empty()) return;
#ifdef _WIN32
        require(data.size() <= std::numeric_limits<ULONG>::max() &&
                BCryptHashData(hash_, reinterpret_cast<PUCHAR>(const_cast<std::byte*>(data.data())),
                               static_cast<ULONG>(data.size()), 0) >= 0, "Cannot hash academy data.");
#else
        require(EVP_DigestUpdate(hash_, data.data(), data.size()) == 1, "Cannot hash academy data.");
#endif
    }
    std::string finish() {
        std::array<unsigned char, 32> result{};
#ifdef _WIN32
        require(BCryptFinishHash(hash_, result.data(), static_cast<ULONG>(result.size()), 0) >= 0,
                "Cannot finish academy digest.");
#else
        unsigned size = 0;
        require(EVP_DigestFinal_ex(hash_, result.data(), &size) == 1 && size == result.size(),
                "Cannot finish academy digest.");
#endif
        std::string hex;
        for (auto byte : result) {
            constexpr std::string_view alphabet = "0123456789abcdef";
            hex.push_back(alphabet[byte >> 4]);
            hex.push_back(alphabet[byte & 15]);
        }
        return hex;
    }
private:
#ifdef _WIN32
    BCRYPT_HASH_HANDLE hash_ = nullptr;
#else
    EVP_MD_CTX* hash_ = nullptr;
#endif
};

template<class T> bool allFinite(std::span<const T> values) {
    return std::all_of(values.begin(), values.end(), [](T value) { return std::isfinite(value); });
}

template<std::size_t N>
void names(const npz::Array& values, const std::array<std::string_view, N>& expected, std::size_t size = N) {
    require(values.shape == npz::Shape{size}, "Wrong DF-89 channel dimensions.");
    for (std::size_t i = 0; i < size; ++i)
        require(values.text(i) == expected[i], "Wrong DF-89 channel order.");
}

void numbers(const npz::Array& values) {
    const auto ids = integers(values, {nDrivers});
    for (std::size_t i = 0; i < ids.size(); ++i)
        require(ids[i] == firstNumber + static_cast<int>(i), "Wrong DF-89 model driver order.");
}

npz::Shape shapeFor(const Weights& model, std::size_t i) {
    const std::size_t width = model.drivers.front().width;
    const std::array<npz::Shape, Network::count> shapes{{
        {nDrivers, 3 * width, model.inputs}, {nDrivers, 3 * width, width}, {nDrivers, 3 * width},
        {nDrivers, 3 * width}, {nDrivers, model.outputs, width}, {nDrivers, model.outputs}
    }};
    return shapes.at(i);
}

void unpack(Weights& result, Network::Block block, std::span<const float> values) {
    require(allFinite(values), "Non-finite DF-89 weights.");
    const auto count = values.size() / nDrivers;
    for (std::size_t i = 0; i < nDrivers; ++i) {
        auto src = values.subspan(i * count, count);
        auto& dest = result.drivers[i].weights[block];
        if (block == Network::wi && result.inputs != nInputs) {
            for (std::size_t row = 0; row < 3 * result.drivers[i].width; ++row)
                std::copy_n(src.data() + row * result.inputs, result.inputs, dest.data() + row * nInputs);
        } else {
            std::copy(src.begin(), src.end(), dest.begin());
            if (block == Network::bias && result.outputs < nOutputs) {
                dest[13] = .5f;
                dest[14] = .5f;
            }
        }
    }
}

Weights loadDfai(const Path& path) {
    std::ifstream in(path, std::ios::binary);
    require(bool(in), "Cannot open DF-89 model.");
    std::array<std::uint32_t, detail::header.size() + 1> header{};
    detail::readLittle(in, std::span<std::uint32_t>(header));
    require(std::equal(detail::header.begin(), detail::header.end(), header.begin()),
            "Unsupported DF-89 model schema.");
    std::vector<float> payload(detail::offsets.back());
    detail::readLittle(in, std::span(payload));
    require(in.peek() == std::char_traits<char>::eof() && !in.bad() &&
            header.back() == detail::payloadChecksum(payload), "Invalid DF-89 model checksum or length.");
    const auto param = [&](std::size_t i) {
        return std::span<const float>(payload).subspan(detail::offsets[i], detail::lengths[i]);
    };
    Weights result;
    result.drivers.assign(nDrivers, Network{});
    require(allFinite(param(detail::mean)) && allFinite(param(detail::scale)), "Non-finite DF-89 normalization.");
    std::copy_n(param(detail::mean).begin(), nInputs, result.mean.begin());
    std::copy_n(param(detail::scale).begin(), nInputs, result.scale.begin());
    for (std::size_t i = 0; i < Network::count; ++i)
        unpack(result, static_cast<Network::Block>(i), param(detail::wi + i));
    const auto out = param(detail::rlOut), bias = param(detail::rlBias);
    require(allFinite(out) && allFinite(bias), "Non-finite DF-89 reinforced outputs.");
    result.reinforcedWeights.assign(out.begin(), out.end());
    result.reinforcedBias.assign(bias.begin(), bias.end());
    return result;
}

std::vector<std::string> strings(std::span<const std::string_view> data) {
    return {data.begin(), data.end()};
}

void checkPractice(const Practice& data) {
    const auto frames = data.frames();
    require(frames && data.observations.size() == frames * nDrivers &&
            data.actions.size() == data.observations.size(), "Wrong DF-89 practice dimensions.");
    require(std::all_of(data.lengths.begin(), data.lengths.end(), [=](auto n) { return n > 0 && n <= frames; }),
            "A DF-89 driver length is outside the recording.");
    require((data.planChannels == 0 || data.planChannels == legacyOutputs || data.planChannels == nOutputs) &&
            data.plans.size() == data.observations.size() * data.planChannels &&
            allFinite(std::span<const float>(data.plans)), "Invalid DF-89 teacher plans.");
    for (std::size_t i = 0; i < data.observations.size(); ++i)
        require(allFinite(std::span<const float>(data.observations[i])) &&
                allFinite(std::span<const float>(data.actions[i])), "Non-finite DF-89 practice data.");
    require(std::all_of(data.delays.begin(), data.delays.end(), [](auto n) { return n <= 24; }),
            "Invalid observation delay in DF-89 practice data.");
    checkOrder(data.order);
}

template<class Row>
npz::Array packRows(const std::vector<Row>& rows, std::size_t frames) {
    constexpr auto width = std::tuple_size_v<Row>;
    static_assert(sizeof(Row) == sizeof(float) * width);
    const auto bytes = std::as_bytes(std::span(rows));
    npz::Array result{"<f4", {frames, nDrivers, width}, npz::Bytes(bytes.size())};
    std::memcpy(result.bytes.data(), bytes.data(), bytes.size());
    return result;
}

template<class Row>
std::vector<Row> unpackRows(const npz::Array& array, std::size_t frames) {
    constexpr auto width = std::tuple_size_v<Row>;
    static_assert(sizeof(Row) == sizeof(float) * width);
    array.validate();
    require(array.dtype == "<f4" && array.shape == npz::Shape{frames, nDrivers, width},
            "Wrong DF-89 practice row dimensions. Recollect data with the signed duel gap.");
    std::vector<Row> result(frames * nDrivers);
    std::memcpy(result.data(), array.bytes.data(), array.bytes.size());
    return result;
}

} // namespace

void require(bool condition, std::string_view message) {
    if (!condition) throw std::runtime_error(std::string(message));
}

std::string hashBytes(std::string_view bytes) {
    Digest digest;
    digest.put(std::as_bytes(std::span(bytes.data(),bytes.size())));
    return digest.finish();
}

std::string hashFile(const Path& path) {
    std::ifstream in(path, std::ios::binary);
    require(bool(in), "Cannot hash academy file: " + path.string());
    auto block = std::make_unique<std::array<char, 1u << 20>>();
    Digest digest;
    do {
        in.read(block->data(), block->size());
        digest.put(std::as_bytes(std::span(block->data(), static_cast<std::size_t>(in.gcount()))));
    } while (in);
    require(in.eof() && !in.bad(), "Cannot read academy file: " + path.string());
    return digest.finish();
}

std::string hashWeights(const Weights& weights) {
    Digest digest;
    digest.put(std::as_bytes(std::span(weights.mean)));
    digest.put(std::as_bytes(std::span(weights.scale)));
    for (const auto& driver : weights.drivers)
        for (const auto& block : driver.weights) digest.put(std::as_bytes(std::span(block)));
    return digest.finish();
}

std::string hashTheta(const Theta& theta) {
    Digest digest;
    digest.put(std::as_bytes(std::span(theta)));
    return digest.finish();
}

void replace(const Path& destination, const std::function<void(const Path&)>& write) {
    if (destination.has_parent_path()) std::filesystem::create_directories(destination.parent_path());
    static std::atomic<unsigned> serial{0};
    auto temporary = destination;
    const auto timestamp = std::chrono::steady_clock::now().time_since_epoch().count();
    temporary += ".pending-" + std::to_string(timestamp) + "-" + std::to_string(++serial);
    try {
        write(temporary);
#ifdef _WIN32
        require(MoveFileExW(temporary.c_str(), destination.c_str(), MOVEFILE_REPLACE_EXISTING | MOVEFILE_WRITE_THROUGH),
                "Cannot replace academy checkpoint: " + destination.string());
#else
        std::filesystem::rename(temporary, destination);
#endif
    } catch (...) {
        std::error_code error;
        std::filesystem::remove(temporary, error);
        throw;
    }
}

RunLock::RunLock(const Path& folder) {
    std::filesystem::create_directories(folder);
    const auto lock = folder / ".academy.lock";
#ifdef _WIN32
    file_ = CreateFileW(lock.c_str(), GENERIC_WRITE, 0, nullptr, OPEN_ALWAYS,
                       FILE_ATTRIBUTE_TEMPORARY | FILE_FLAG_DELETE_ON_CLOSE, nullptr);
    require(file_ != INVALID_HANDLE_VALUE, "The academy run directory is in use or read-only.");
#else
    file_ = open(lock.c_str(), O_CREAT | O_RDWR, 0600);
    require(file_ >= 0, "Cannot open the academy run lock.");
    if (flock(file_, LOCK_EX | LOCK_NB) != 0) {
        close(file_);
        throw std::runtime_error("The academy run directory is already in use.");
    }
#endif
}

RunLock::~RunLock() {
#ifdef _WIN32
    CloseHandle(file_);
#else
    close(file_);
#endif
}

std::vector<std::int64_t> integers(const npz::Array& array, const npz::Shape& shape) {
    if (array.dtype == "<i8") return array.values<std::int64_t>(shape);
    const auto narrow = array.values<std::int32_t>(shape);
    return {narrow.begin(), narrow.end()};
}

void checkOrder(const Order& order) {
    auto sorted = order;
    std::sort(sorted.begin(), sorted.end());
    for (std::size_t i = 0; i < sorted.size(); ++i)
        require(sorted[i] == firstNumber + static_cast<int>(i), "Each DF-89 driver must start exactly once.");
}

Network::Network(unsigned units) : width(units) {
    require(units == 64 || units == hidden, "Unsupported DF-89 recurrent width.");
    const std::array<std::size_t, count> lengths{3 * width * nInputs, 3 * width * width, 3 * width,
                                               3 * width, nOutputs * width, nOutputs};
    for (std::size_t i = 0; i < weights.size(); ++i) weights[i].resize(lengths[i]);
}

std::vector<float> setupBlock(const Weights& weights, Network::Block block) {
    const auto shape = shapeFor(weights, block);
    const auto length = std::accumulate(shape.begin() + 1, shape.end(), std::size_t{1}, std::multiplies{});
    std::vector<float> result;
    result.reserve(length * nDrivers);
    for (const auto& net : weights.drivers) {
        const auto& values = net.weights[block];
        if (block == Network::wi && weights.inputs != nInputs) {
            for (std::size_t row = 0; row < 3 * net.width; ++row)
                result.insert(result.end(), values.data() + row * nInputs, values.data() + row * nInputs + weights.inputs);
        } else {
            result.insert(result.end(), values.data(), values.data() + length);
        }
    }
    return result;
}

npz::Archive modelArchive(const Weights& model) {
    require(model.drivers.size() == nDrivers, "A DF-89 model needs 26 networks.");
    require(std::all_of(model.drivers.begin(), model.drivers.end(), [&](const auto& net) {
        return net.width == model.drivers.front().width;
    }), "DF-89 models must share a recurrent width.");
    npz::Archive data;
    data["inputs"] = npz::Array::strings({model.inputs}, strings(std::span(inputNames).first(model.inputs)));
    data["outputs"] = npz::Array::strings({model.outputs}, strings(std::span(outputNames).first(model.outputs)));
    std::array<std::int64_t, nDrivers> numbers{};
    std::iota(numbers.begin(), numbers.end(), firstNumber);
    data["numbers"] = npz::Array::make<std::int64_t>({nDrivers}, numbers);
    data["window"] = npz::Array::number<std::int64_t>(window);
    data["mean"] = npz::Array::make<float>({model.inputs}, std::span(model.mean).first(model.inputs));
    data["scale"] = npz::Array::make<float>({model.inputs}, std::span(model.scale).first(model.inputs));
    for (std::size_t b = 0; b < Network::count; ++b)
        data[keys[b]] = npz::Array::make<float>(shapeFor(model, b), setupBlock(model, static_cast<Network::Block>(b)));
    return data;
}

Weights readArchive(const npz::Archive& archive) {
    Weights weights;
    weights.inputs = archive.at("inputs").count();
    weights.outputs = archive.at("outputs").count();
    const auto& recurrent = archive.at("wh").shape;
    require(recurrent.size() == 3, "Invalid DF-89 recurrent dimensions.");
    const auto width = recurrent.back();
    require((width == 64 && weights.inputs == legacyInputs && weights.outputs == legacyOutputs) ||
            ((width == 64 || width == hidden) && weights.inputs == nInputs && weights.outputs == nOutputs),
            "Incompatible DF-89 recurrent model dimensions.");
    names(archive.at("inputs"), inputNames, weights.inputs);
    names(archive.at("outputs"), outputNames, weights.outputs);
    numbers(archive.at("numbers"));
    require(integers(archive.at("window"), {}).front() == window, "Wrong DF-89 window size.");
    weights.drivers.assign(nDrivers, Network(static_cast<unsigned>(width)));
    const auto mean = archive.at("mean").values<float>({weights.inputs});
    const auto scale = archive.at("scale").values<float>({weights.inputs});
    require(allFinite(std::span(mean)) && allFinite(std::span(scale)), "Non-finite DF-89 normalization.");
    std::copy(mean.begin(), mean.end(), weights.mean.begin());
    std::copy(scale.begin(), scale.end(), weights.scale.begin());
    for (std::size_t i = 0; i < Network::count; ++i)
        unpack(weights, static_cast<Network::Block>(i), archive.at(keys[i]).values<float>(shapeFor(weights, i)));
    return weights;
}

Weights Weights::load(const Path& base, const Path& readout) {
    if (base.extension() == ".dfai") {
        require(readout.empty(), "DFAI already stores its reinforced readout.");
        return loadDfai(base);
    }
    auto model = readArchive(npz::read(base));
    if (readout.empty()) return model;
    const auto overlay = npz::read(readout);
    require(overlay.at("base").shape.empty() && overlay.at("base").text() == hashFile(base),
            "This reinforced readout belongs to a different DF-89 model.");
    names(overlay.at("outputs"), outputNames, model.outputs);
    numbers(overlay.at("numbers"));
    model.reinforcedWeights = overlay.at("out").values<float>(shapeFor(model, Network::out));
    model.reinforcedBias = overlay.at("bias").values<float>(shapeFor(model, Network::bias));
    require(allFinite(std::span<const float>(model.reinforcedWeights)) &&
            allFinite(std::span<const float>(model.reinforcedBias)), "Non-finite reinforced DF-89 outputs.");
    return model;
}

void Weights::applyReinforced() {
    if (reinforcedWeights.empty()) return;
    unpack(*this, Network::out, reinforcedWeights);
    unpack(*this, Network::bias, reinforcedBias);
    reinforcedWeights.clear();
    reinforcedBias.clear();
}

void Weights::save(const Path& path) const {
    if (path.extension() == ".dfai") {
        auto model = playable(nullptr, true);
        replace(path, [&](const Path& pending) { model.save(pending); });
    } else {
        require(path.extension() == ".npz", "Choose a .dfai or .npz model file.");
        replace(path, [&](const Path& pending) { npz::write(pending, modelArchive(*this)); });
    }
}

brain::Model Weights::playable(const Theta* theta, bool useReinforced) const {
    require(drivers.size() == nDrivers, "A DF-89 model needs 26 networks.");
    require(!theta || !useReinforced, "A new readout adjustment requires the base readout.");
    Weights expanded = *this;
    if (useReinforced) expanded.applyReinforced();
    expanded.inputs = nInputs;
    expanded.outputs = nOutputs;
    for (auto& controller : expanded.drivers) {
        if (controller.width == hidden) continue;
        Network padded;
        widen(padded, controller);
        controller = std::move(padded);
    }
    Model::Parameters params;
    params[detail::mean] = mean;
    params[detail::scale] = scale;
    std::array<std::vector<float>, Network::count> blocks;
    for (std::size_t b = 0; b < Network::count; ++b) {
        blocks[b] = setupBlock(expanded, static_cast<Network::Block>(b));
        params[detail::wi + b] = blocks[b];
    }
    auto output = blocks[Network::out], bias = blocks[Network::bias];
    if (useReinforced && !reinforcedWeights.empty()) {
        for (std::size_t d = 0; d < nDrivers; ++d) {
            const auto& original = drivers[d];
            std::copy(original.weights[Network::bias].begin(), original.weights[Network::bias].end(),
                      blocks[Network::bias].begin() + d * nOutputs);
            for (std::size_t o = 0; o < nOutputs; ++o)
                std::copy_n(original.weights[Network::out].data() + o * original.width, original.width,
                            blocks[Network::out].data() + (d * nOutputs + o) * hidden);
        }
    }
    if (theta) {
        constexpr Outputs gain{.045f,.025f,.018f,.10f,.05f,.12f,.12f,.18f,.15f,.16f,.10f,.10f,.08f,.10f,.10f,.025f};
        constexpr Outputs shift{.045f,.015f,.004f,.09f,.022f,.06f,.06f,.14f,.11f,.12f,.08f,.05f,.025f,.06f,.06f,.01f};
        for (std::size_t d = 0; d < nDrivers; ++d) {
            for (std::size_t j = 0; j < nOutputs; ++j) {
                const auto row = d * nOutputs + j;
                const auto factor = 1.f + (*theta)[d][0][j] * gain[j];
                for (std::size_t k = 0; k < hidden; ++k) output[row * hidden + k] *= factor;
                bias[row] += (*theta)[d][1][j] * shift[j];
            }
        }
    }
    params[detail::rlOut] = output;
    params[detail::rlBias] = bias;
    return Model::fromParameters(params);
}

Practice Practice::load(const Path& path) {
    const auto archive = npz::read(path, archiveLimit);
    names(archive.at("inputs"), inputNames);
    const auto& shape = archive.at("x").shape;
    require(shape.size() == 3 && shape.front(), "Invalid DF-89 practice dimensions.");
    Practice result;
    const auto frames = shape.front();
    result.observations = unpackRows<Inputs>(archive.at("x"), frames);
    result.actions = unpackRows<Actions>(archive.at("y"), frames);
    const auto lengths = integers(archive.at("lengths"), {nDrivers});
    const auto order = integers(archive.at("order"), {nDrivers});
    const auto delays = integers(archive.at("delay_ticks"), {nDrivers});
    for (std::size_t i = 0; i < nDrivers; ++i) {
        require(lengths[i] > 0 && static_cast<std::uint64_t>(lengths[i]) <= frames &&
                order[i] >= firstNumber && order[i] < firstNumber + static_cast<int>(nDrivers) &&
                delays[i] >= 0 && delays[i] <= 24, "Invalid DF-89 practice driver metadata.");
        result.lengths[i] = static_cast<std::size_t>(lengths[i]);
        result.order[i] = static_cast<int>(order[i]);
        result.delays[i] = static_cast<unsigned>(delays[i]);
    }
    if (const auto plans = archive.find("plans"); plans != archive.end()) {
        require(plans->second.shape.size() == 3, "Invalid DF-89 teacher plan dimensions.");
        result.planChannels = plans->second.shape.back();
        result.plans = plans->second.values<float>({frames, nDrivers, result.planChannels});
    }
    checkPractice(result);
    return result;
}

void Practice::save(const Path& path) const {
    checkPractice(*this);
    npz::Archive archive;
    archive["inputs"] = npz::Array::strings({nInputs}, strings(inputNames));
    archive["x"] = packRows(observations, frames());
    archive["y"] = packRows(actions, frames());
    const auto meta = [](const auto& row) {
        const std::array<std::int64_t, nDrivers> values = [&] {
            std::array<std::int64_t, nDrivers> converted{};
            std::copy(row.begin(), row.end(), converted.begin());
            return converted;
        }();
        return npz::Array::make<std::int64_t>({nDrivers}, values);
    };
    archive["lengths"] = meta(lengths);
    archive["order"] = meta(order);
    archive["delay_ticks"] = meta(delays);
    if (planChannels) archive["plans"] = npz::Array::make<float>({frames(), nDrivers, planChannels}, plans);
    replace(path, [&](const Path& pending) { npz::write(pending, archive); });
}

std::vector<brain::Outputs> practiceTargets(std::span<const brain::Inputs> inputs,
                                             std::span<const Actions> actions) {
    require(inputs.size() == actions.size(), "A DF-89 observation needs nine action labels.");
    const auto size = inputs.size();
    std::vector<Outputs> labels(size);
    const auto unit = [](float value) { return std::clamp(value, 0.f, 1.f); };
    constexpr auto sensor = [](std::string_view name) {
        return static_cast<std::size_t>(std::find(inputNames.begin(), inputNames.end(), name) - inputNames.begin());
    };
    const auto next = [size](std::size_t t, std::size_t offset) { return (t + offset) % size; };
    std::size_t lastSlide = size;
    for (std::size_t t = 0; t < size; ++t) {
        const auto& row = inputs[t];
        const auto& [gas, brake, steer, shift, line, lane, pressure, queue, gap] = actions[t];
        const auto& after = actions[next(t, 3)];
        const auto& later = inputs[next(t, forecast)];
        float shiftVote = shift, peakBrake = actions[next(t, 1)][1];
        bool attack = lane > 0, defend = lane < 0;
        for (std::size_t k = 1; k <= 6; ++k) {
            shiftVote += (1.f - static_cast<float>(k) / 7.f) * actions[next(t, k)][3];
            peakBrake = std::max(peakBrake, actions[next(t, k)][1]);
        }
        bool abandon = false, sustainedAttack = attack;
        for (std::size_t k = 0; k <= forecast; ++k) {
            const auto& future = actions[next(t, k)];
            attack |= future[5] > 0;
            defend |= future[5] < 0;
            if (k < forecast && sustainedAttack && future[8] > 0 && actions[next(t, k+1)][5] <= 0)
                abandon = true;
            sustainedAttack &= actions[next(t, k+1)][5] > 0;
        }
        const float risk = after[0] * std::min(1.f, std::abs(inputs[next(t, 3)][sensor("lat_g")]) * 2.f + row[sensor("slip")]);
        const float distance = 50.f * later[sensor("front_distance")];
        const float time = 5.f * row[sensor("time_to_collision")];
        const float margin = 50.f * row[sensor("braking_margin")];
        const float threat = std::min((1.6f - time) / 1.2f, (4.f - margin) / 8.f);
        const float hardBrake = (std::max(peakBrake, brake) - .45f) / .5f;
        const float build = std::abs(after[2]) - std::abs(steer);
        const float speed = row[sensor("speed")] * 80.f;
        const float side = 4.f * row[sensor("side_speed")];
        if (speed > 12.f && std::abs(side) > .105f * speed) lastSlide = t;
        const float opening = after[0] - gas;
        labels[t] = {gas, brake, steer, std::clamp(shiftVote, -1.f, 1.f), after[4] / 5.f,
                     unit(peakBrake - brake), unit(std::abs(after[2] - steer)), float(attack), float(defend),
                     risk * (1.f - pressure), distance > 0 ? unit((distance - 5.f) / 20.f) : 1.f, float(abandon),
                     row[sensor("front_distance")] > 0 ? unit(threat) * unit(hardBrake) : 0.f,
                     build > .005f ? unit(build / .16f) : .5f,
                     lastSlide <= t && t - lastSlide <= forecast && opening > 0 ? unit(opening / .08f) : .5f,
                     unit(later[sensor("speed")])};
    }
    return labels;
}

Course Course::load(const Path& assets) { return load(assets,{}); }

Course Course::load(const Path& assets,const Path& candidates) {
    Course result;
    result.nodes = readRoute(assets / "Adelaide.dfpack");
    result.specialists = drivers::loadModel(assets / "Adelaide.dfai", assets / "data", candidates);
    require(result.specialists->controls && result.specialists->adelaide,
            "The academy requires the Adelaide race pack and driver specialists.");
    require(result.specialists->controls->stations == result.nodes.size(), "The academy track and specialists differ.");
    Digest identity;
    identity.put(std::as_bytes(std::span(result.nodes)));
    const auto& key = result.specialists->adelaide->key;
    identity.put(std::as_bytes(std::span(key)));
    for (auto asset : {"driver.npz", "grid_road.npz", "grid_drivers.npz", "grid_pedals.npz", "grid_racecraft.npz"}) {
        const auto path = (candidates.empty() ? assets / "data" : candidates) / asset;
        const auto content = hashFile(path);
        identity.put(std::as_bytes(std::span(content)));
    }
    result.identity = identity.finish();
    return result;
}

} // namespace df::academy
