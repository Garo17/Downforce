#include "research_adaptive.hpp"

#include <cmath>
#include <fstream>
#include <set>

#ifdef _WIN32
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <bcrypt.h>
#pragma comment(lib, "bcrypt.lib")
#else
#include <openssl/sha.h>
#endif

namespace df::research {
namespace {

const std::map<std::string_view, npz::Shape> shapes{
    {"mean", {126}}, {"scale", {126}}, {"wi", {26,384,126}}, {"wh", {26,384,128}},
    {"bi", {26,384}}, {"bh", {26,384}}, {"out", {26,16,128}}, {"bias", {26,16}},
    {"s0", {26,6,80}}, {"s1", {26,80}}, {"s2", {26,80,64}}, {"s3", {26,64}},
    {"s4", {26,64,3}}, {"s5", {26,3}},
    {"p0", {26,12,2,3}}, {"p1", {26,20,96}}, {"p2", {26,96}}, {"p3", {26,96,96}},
    {"p4", {26,96}}, {"p5", {26,96,2}}, {"p6", {26,2}},
    {"motor", {26,4,128}}, {"offsets", {26,4}}, {"tuning", {26,8}}, {"origin", {}},
    {"numbers", {26}}, {"donors", {26}}, {"spacing", {26,3}}, {"contest", {26,12}},
    {"rc_w1", {26,128,52}}, {"rc_b1", {26,128}}, {"rc_w2", {26,128,128}},
    {"rc_b2", {26,128}}, {"rc_wx", {26,64,128}}, {"rc_wh", {26,64,64}},
    {"rc_bh", {26,64}}, {"rc_wo", {26,6,64}}, {"rc_bo", {26,6}},
    {"pit_w", {26,128,35}}, {"pit_b", {26,128}}, {"pit_head", {26,5,128}},
    {"pit_bias", {26,5}}, {"pit_mask", {26,5,128}}, {"tyre_response", {26}},
};

const std::map<std::string_view, npz::Shape> trafficShapes{
    {"wi_traffic", {driversCount,384,std::tuple_size_v<MemoryTraffic>}},
    {"rc_w1_traffic", {driversCount,128,std::tuple_size_v<RacecraftTraffic>}},
};

bool shared(std::string_view key) { return key == "mean" || key == "scale" || key == "origin"; }

void require(bool condition, std::string_view message)
{
    if (!condition) throw std::runtime_error(std::string(message));
}

std::string sha256(std::span<const std::uint8_t> bytes)
{
    std::array<unsigned char, 32> result{};
#ifdef _WIN32
    struct Provider {
        BCRYPT_ALG_HANDLE handle = nullptr;
        Provider() { require(BCryptOpenAlgorithmProvider(&handle, BCRYPT_SHA256_ALGORITHM, nullptr, 0) >= 0,
                             "Cannot open SHA-256 provider."); }
        ~Provider() { BCryptCloseAlgorithmProvider(handle, 0); }
    };
    static const Provider provider;
    require(bytes.size() <= std::numeric_limits<ULONG>::max(), "Research checkpoint exceeds hash size limit.");
    require(BCryptHash(provider.handle, nullptr, 0, const_cast<PUCHAR>(bytes.data()),
                      static_cast<ULONG>(bytes.size()), result.data(), static_cast<ULONG>(result.size())) >= 0,
            "Cannot hash research checkpoint.");
#else
    require(SHA256(bytes.data(), bytes.size(), result.data()) != nullptr, "Cannot hash research checkpoint.");
#endif
    std::string digest;
    digest.reserve(64);
    constexpr std::string_view hex = "0123456789abcdef";
    for (auto value : result) {
        digest += hex[value >> 4];
        digest += hex[value & 15];
    }
    return digest;
}

std::string fileHash(const std::filesystem::path& file)
{
    constexpr auto maxActorSize = 32u << 20;
    auto bytes = std::filesystem::file_size(file);
    require(bytes && bytes <= maxActorSize, "Invalid research checkpoint file size.");
    std::ifstream stream(file, std::ios::binary);
    npz::Bytes data(static_cast<std::size_t>(bytes));
    require(bool(stream.read(reinterpret_cast<char*>(data.data()), static_cast<std::streamsize>(data.size()))),
            "Cannot read research checkpoint.");
    return sha256(data);
}

bool validDigest(std::string_view hash)
{
    return hash.size() == 64 && hash.find_first_not_of("0123456789abcdef") == std::string_view::npos;
}

bool equalArchives(const npz::Archive& left, const npz::Archive& right)
{
    if (left.size() != right.size()) return false;
    return std::equal(left.begin(), left.end(), right.begin(), [](const auto& a, const auto& b) {
        return a.first == b.first && a.second.dtype == b.second.dtype &&
               a.second.shape == b.second.shape && a.second.bytes == b.second.bytes;
    });
}

void validateLineage(const Checkpoint& checkpoint)
{
    const auto& doc = checkpoint.lineage;
    const auto generation = checkpoint.generation();
    require(generation >= firstGeneration && validDigest(checkpoint.hash()), "Invalid research lineage generation or digest.");
    require(doc.at("models").size() == driversCount && doc.at("model_generations").size() == driversCount &&
            doc.at("populations").size() == driversCount, "Expected 26 driver lineages.");
    if (auto parent = doc.find("parent")) require(validDigest(parent->as_string()), "Invalid parent checkpoint digest.");
    const auto computed = checkpoint.model->identities();
    const auto generations = checkpoint.generations();
    std::set<std::string> unique;
    for (int i = 0; i < driversCount; ++i) {
        require(doc.at("models").at(i).as_string() == computed[i] && unique.insert(computed[i]).second,
                "Research driver digest mismatch.");
        require(generations[i] >= 300 && generations[i] <= generation &&
                doc.at("populations").at(i).as_string() == "pit-five-lap", "Invalid research driver ancestry.");
    }
}

} // namespace

Model::Model(npz::Archive arrays) : arrays_(std::move(arrays))
{
    const bool traffic = hasTrafficInputs();
    const bool reverse = arrays_.contains("reverse");
    require(arrays_.size() == shapes.size()+(traffic?trafficShapes.size():0)+reverse, "Unexpected research actor arrays.");
    const auto loadTensor = [&](std::string_view key,const npz::Shape& shape) {
        const auto found = arrays_.find(key);
        const auto fail = "Incompatible research actor tensor " + std::string(key) + ".";
        require(found != arrays_.end() && found->second.shape == shape, fail);
        const auto& array = found->second;
        if (key == "p0") {
            const auto row = array.values<double>();
            require(std::ranges::all_of(row, [](double v) { return std::isfinite(v); }), fail);
        } else if (key == "origin") {
            require(array.scalar<std::int64_t>() == 300, fail);
        } else if (key == "numbers" || key == "donors") {
            const auto numbers = array.values<std::int16_t>();
            for (int i = 0; i < driversCount; ++i)
                require(key == "numbers" ? numbers[i] == i + 7 : numbers[i] >= 7 && numbers[i] <= 32, fail);
        } else {
            auto values = array.values<float>();
            require(std::ranges::all_of(values, [](float v) { return std::isfinite(v); }), fail);
            if (key == "scale") require(std::ranges::all_of(values, [](float v) { return v > 0; }), fail);
            if (key == "pit_mask") require(std::ranges::all_of(values, [](float v) { return v == 0 || v == 1; }), fail);
            floats_.emplace(key, std::move(values));
        }
    };
    for (const auto& [key, shape] : shapes) loadTensor(key,shape);
    if (reverse) loadTensor("reverse",{driversCount,3,reverseWidth});
    if (traffic)
        for (const auto& [key, shape] : trafficShapes) loadTensor(key,shape);
    for (int i = 0; i < driversCount; ++i) pilots_[i] = drivers::PilotWeights::from(arrays_, i);
}

std::shared_ptr<const Model> withTrafficInputs(std::shared_ptr<const Model> model)
{
    require(bool(model),"Missing research actor.");
    if (model->hasTrafficInputs()) return model;
    auto arrays = model->archive();
    for (const auto& [key, shape] : trafficShapes) {
        const std::vector<float> zero(shape[0]*shape[1]*shape[2]);
        arrays.emplace(std::string(key),npz::Array::make<float>(shape,zero));
    }
    return std::make_shared<Model>(std::move(arrays));
}

std::shared_ptr<const Model> withRecoveryInputs(std::shared_ptr<const Model> model)
{
    model = withTrafficInputs(std::move(model));
    if (model->archive().contains("reverse")) return model;
    auto arrays = model->archive();
    std::vector<float> values;
    for (int i=0;i<driversCount;++i)
        values.insert(values.end(),initialReverse.begin(),initialReverse.end());
    arrays.emplace("reverse",npz::Array::make<float>({driversCount,3,reverseWidth},values));
    return std::make_shared<Model>(std::move(arrays));
}

std::shared_ptr<const Model> Model::load(const std::filesystem::path& actorFile)
{
    return std::make_shared<Model>(npz::read(actorFile, 32u << 20));
}

std::span<const float> Model::floats(std::string_view key, int driver) const
{
    auto found = floats_.find(key);
    if (found == floats_.end()) throw std::out_of_range("Unknown research parameter " + std::string(key));
    std::span<const float> data = found->second;
    if (driver < 0) return data;
    if (driver >= driversCount || shared(key)) throw std::out_of_range("Invalid research parameter row.");
    auto size = data.size() / driversCount;
    return data.subspan(driver * size, size);
}

std::array<std::string, driversCount> Model::identities() const
{
    std::array<std::string, driversCount> identities;
    npz::Bytes bytes;
    for (int i = 0; i < driversCount; ++i) {
        bytes.clear();
        for (const auto& [key, array] : arrays_) {
            auto size = shared(key) ? array.bytes.size() : array.bytes.size() / driversCount;
            auto begin = array.bytes.begin() + (shared(key) ? 0 : i * size);
            bytes.insert(bytes.end(), key.begin(), key.end());
            bytes.insert(bytes.end(), begin, begin + size);
        }
        identities[i] = sha256(bytes);
    }
    return identities;
}

Checkpoint Checkpoint::load(const std::filesystem::path& directory)
{
    auto lineage = read_json(directory / "lineage.json", 1u << 20);
    const auto path = directory / "actor.npz";
    require(lineage.at("sha256").as_string() == fileHash(path), "Research checkpoint file digest mismatch.");
    Checkpoint result{Model::load(path), std::move(lineage)};
    validateLineage(result);
    return result;
}

Checkpoint Checkpoint::save(const std::filesystem::path& directory, std::shared_ptr<const Model> model,
                            const std::array<unsigned, driversCount>& generations, Json::Object fields)
{
    require(bool(model), "Missing research actor.");
    std::filesystem::create_directories(directory);
    const auto path = directory / "actor.npz";
    const auto record = directory / "lineage.json";
    if (std::filesystem::exists(path)) {
        require(equalArchives(npz::read(path, 32u << 20), model->archive()), "Research checkpoint already contains different weights.");
    } else {
        require(!std::filesystem::exists(record), "Research checkpoint lineage has no actor file.");
        // The series lock serializes checkpoint commits. Rename only after
        // the complete archive is closed so an interruption can retry it.
        const auto temporary = directory / "actor.part.npz";
        npz::write(temporary, model->archive());
        std::filesystem::rename(temporary, path);
    }
    const auto identities = model->identities();
    fields["sha256"] = fileHash(path);
    fields["models"] = Json::array({identities.begin(), identities.end()});
    fields["model_generations"] = Json::array({generations.begin(), generations.end()});
    fields["populations"] = Json::array(Json::Array(driversCount, "pit-five-lap"));
    Checkpoint result{std::move(model), Json::object(std::move(fields))};
    validateLineage(result);
    if (std::filesystem::exists(record))
        require(read_json(record) == result.lineage, "Research checkpoint already contains different lineage.");
    else
        write_json_atomic(record, result.lineage);
    return result;
}

std::array<unsigned, driversCount> Checkpoint::generations() const
{
    std::array<unsigned, driversCount> result;
    for (int i = 0; i < driversCount; ++i) result[i] = lineage.at("model_generations").at(i).get<unsigned>();
    return result;
}

std::shared_ptr<const Model> mix(const Model& first, const Model& second,
                                 const std::array<int, driversCount>& choices)
{
    require(std::ranges::all_of(choices, [](int choice) { return choice == 0 || choice == 1; }),
            "Unknown research parent index.");
    require(first.hasTrafficInputs() == second.hasTrafficInputs(),"Research parents use different traffic inputs.");
    require(first.archive().contains("reverse")==second.archive().contains("reverse"),"Different reverse controls.");
    auto arrays = first.archive();
    for (auto& [key, target] : arrays) {
        const auto& source = second.archive().at(key);
        if (shared(key)) {
            require(target.bytes == source.bytes, "Research parents have different shared parameters.");
            continue;
        }
        auto size = target.bytes.size() / driversCount;
        for (int i = 0; i < driversCount; ++i)
            if (choices[i] == 1) std::copy_n(source.bytes.begin() + i * size, size, target.bytes.begin() + i * size);
    }
    return std::make_shared<Model>(std::move(arrays));
}

} // namespace df::research
