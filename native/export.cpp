#include "export.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <limits>
#include <stdexcept>

namespace df::asset_export {
namespace {
void require(bool condition, std::string_view detail)
{
    if (!condition) throw std::runtime_error("Invalid Adelaide pack: " + std::string(detail));
}

class Parser {
    std::ifstream file_;
    std::uint64_t end_, pos_ = 0;
    Index result_;

    void check(std::uint64_t size) const { require(size <= end_ - pos_, "truncated section"); }
    std::uint32_t number(unsigned maximum)
    {
        std::uint32_t value;
        check(sizeof value);
        file_.read(reinterpret_cast<char*>(&value), sizeof value);
        pos_ += sizeof value;
        require(value <= maximum, "section count exceeds limit");
        return value;
    }
    void take(std::string name, std::uint64_t size, Encoding type)
    {
        check(size);
        result_.push_back({std::move(name), pos_, size, type});
        pos_ += size;
        file_.seekg(static_cast<std::streamoff>(pos_));
    }
    void structure(std::string name, std::uint64_t start)
    {
        result_.push_back({std::move(name), start, pos_ - start, Encoding::structure});
    }
    void marker(std::string_view expected)
    {
        check(expected.size());
        std::string actual(expected.size(), '\0');
        file_.read(actual.data(), actual.size());
        pos_ += actual.size();
        require(actual == expected, "invalid version or end marker");
    }
    void floats(std::string name, unsigned count)
    {
        take(std::move(name), 4ull * count, Encoding::float32);
    }
    void text(std::string name)
    {
        const unsigned n = number(1u << 20);
        require(n != 0, "empty shader or model name");
        take(std::move(name), n, Encoding::bytes);
    }
    void texture(const std::string& name)
    {
        const auto start = pos_;
        const unsigned w = number(16384), h = number(16384), layers = number(256), channels = number(4);
        const bool depth = number(1) != 0;
        for (int i = 0; i < 3; ++i) number(1);
        const unsigned bytes = number(256u << 20);
        require(w && h && layers && channels && (!depth || (layers == 1 && channels == 1)) &&
                bytes == std::uint64_t(w) * h * layers * channels * (depth ? 4 : 1), name + " texture dimensions");
        structure(name + ".format", start);
        take(name, bytes, depth ? Encoding::float32 : Encoding::bytes);
    }
    void mesh(const std::string& name)
    {
        auto start = pos_;
        const unsigned stride = number(10), bytes = number(256u << 20);
        require((stride == 6 || stride == 10) && bytes && bytes % (4 * stride) == 0, name + " vertex layout");
        structure(name + ".format", start);
        take(name + ".vertices", bytes, Encoding::float32);
        const unsigned indexBytes = number(64u << 20), points = indexBytes ? indexBytes / 4 : bytes / (4 * stride);
        require(indexBytes % 4 == 0 && points % 3 == 0, name + " triangle layout");
        take(name + ".indices", indexBytes, Encoding::structure);
        const unsigned groups = number(100000);
        if (groups) {
            start = pos_;
            unsigned previous = number(points);
            require(previous == 0, name + " first group");
            for (unsigned i = 0; i < groups; ++i) {
                const unsigned next = number(points);
                require(next > previous && next % 3 == 0, name + " mesh group order");
                previous = next;
            }
            require(previous == points, name + " last group");
            structure(name + ".starts", start);
            floats(name + ".bounds", groups * 6);
        }
    }
    void tiles(const std::string& name, unsigned count, unsigned variants)
    {
        for (unsigned i = 0; i < count; ++i) {
            const std::string tile = name + "." + std::to_string(i);
            const auto start = pos_;
            if (variants == 11) {
                number(2);
                require(number(10000) != 0, tile + " digit divisor");
            }
            const unsigned x = number(348), y = number(184), w = number(348), h = number(184);
            require(w && h && x + w <= 348 && y + h <= 184, tile + " tile bounds");
            structure(tile + ".rect", start);
            take(tile, std::uint64_t(w) * h * 3 * variants, Encoding::bytes);
        }
    }
    void dashboard()
    {
        text("dashboard.vertex");
        text("dashboard.fragment");
        for (auto name : {"glove", "sleeve", "lever", "needle"}) mesh("dashboard." + std::string(name));
        floats("dashboard.lever_matrix", 16);
        floats("dashboard.column_matrix", 16);
        for (unsigned team = 0; team < 13; ++team) {
            const std::string prefix = "dashboard." + std::to_string(team);
            for (auto name : {"panel", "wheel", "windscreen"}) mesh(prefix + "." + name);
            floats(prefix + ".needle_position", 3);
            floats(prefix + ".apertures", 12);
            floats(prefix + ".emissive", 3);
            floats(prefix + ".grip", 65 * 4 * 16);
            texture(prefix + ".legends");
            tiles(prefix + ".digits", number(12), 11);
            const auto start = pos_;
            number(1);
            structure(prefix + ".arc", start);
            tiles(prefix + ".bars", number(33), 2);
        }
    }
public:
    explicit Parser(const std::filesystem::path& path)
        : file_(path, std::ios::binary), end_(std::filesystem::file_size(path))
    {
        if (!file_) throw std::runtime_error("Cannot read " + path.string());
        file_.exceptions(std::ios::badbit | std::ios::failbit);
    }
    Index parse()
    {
        marker(signature);
        const unsigned nodes = number(100000);
        require(nodes >= 3, "too few route stations");
        floats("route", nodes * 5);
        const auto terrainStart = pos_;
        const unsigned w = number(4096), h = number(4096);
        require(w >= 2 && h >= 2, "terrain dimensions");
        structure("terrain.format", terrainStart);
        floats("terrain", w * h);
        floats("extent", 2);
        floats("pit_frame", 4);
        floats("pit_boxes", 3);
        floats("paving_layout", 4);
        floats("border_sun", 4);
        floats("static_light", 16);
        const unsigned probes = number(4096);
        require(probes != 0, "no reflection probes");
        floats("probe_origins", probes * 3);
        for (auto name : {"vertex", "lighting", "fullscreen", "sky", "distant",
                          "hills_lighting", "city_lighting", "shadow"}) text("shader." + std::string(name));
        for (auto name : {"grass", "static", "coverage", "posters", "noise", "surrounds", "paving",
                          "sprays", "pit_ink", "canopy", "flags", "detail", "drivers", "reflections",
                          "tread", "deposits"}) texture("texture." + std::string(name));
        for (auto name : {"hills", "city", "floor", "furniture"}) mesh(name);
        unsigned batches = number(128);
        std::array<bool, 128> seen{};
        for (unsigned i = 0; i < batches; ++i) {
            const unsigned id = number(127);
            require(!seen[id], "duplicate crowd batch");
            seen[id] = true;
            mesh("crowd." + std::to_string(id));
        }
        floats("crowd.seats", number(200000) * 18);
        for (unsigned i = 7; i <= 32; ++i) {
            const std::string name = "car." + std::to_string(i);
            text(name + ".team");
            take(name + ".paint", 8, Encoding::structure);
            const auto parts = number(20);
            require(parts >= 6, "too few car parts");
            for (unsigned j = 0; j < parts; ++j) {
                const std::string part = name + "." + std::to_string(j);
                floats(part + ".pose", 16);
                mesh(part);
            }
        }
        for (auto name : {"code", "title", "strong"}) {
            const std::string prefix = "font." + std::string(name);
            const auto start = pos_;
            require(number(79) != 0, "font height");
            for (unsigned i = 0; i < 96; ++i) number(70);
            const auto bytes = number(16 * 6 * 80 * 80);
            require(bytes == 16 * 6 * 80 * 80, "font atlas dimensions");
            structure(prefix + ".metrics", start);
            take(prefix, bytes, Encoding::bytes);
        }
        mesh("pit_staff");
        floats("gantry", 16);
        for (auto name : {"off", "red", "green"}) mesh("signal." + std::string(name));
        dashboard();
        marker(terminator);
        require(pos_ == end_, "data follows the end marker");
        return std::move(result_);
    }
};

class Metrics {
    Difference result_;
    long double squares_ = 0;
public:
    void add(const void* reference, const void* candidate, std::size_t bytes, Encoding encoding)
    {
        const auto* a = static_cast<const unsigned char*>(reference);
        const auto* b = static_cast<const unsigned char*>(candidate);
        const unsigned step = encoding == Encoding::float32 ? 4 : 1;
        require(bytes % step == 0, "unaligned comparison chunk");
        result_.count += bytes / step;
        if (std::memcmp(a, b, bytes) == 0) return;
        for (std::size_t i = 0; i < bytes; i += step) {
            if (std::memcmp(a + i, b + i, step) == 0) continue;
            ++result_.different;
            double distance = 0;
            if (step == 4) {
                float x, y;
                std::memcpy(&x, a + i, 4);
                std::memcpy(&y, b + i, 4);
                distance = std::isfinite(x) && std::isfinite(y) ? std::abs(double(x) - y)
                                                              : std::numeric_limits<double>::infinity();
            } else distance = std::abs(int(a[i]) - b[i]);
            result_.maximum = std::max(result_.maximum, distance);
            squares_ += distance * distance;
        }
    }
    Difference finish()
    {
        if (result_.count) result_.rms = std::sqrt(static_cast<double>(squares_ / result_.count));
        return result_;
    }
};
} // namespace

void Writer::raw(std::span<const std::byte> bytes)
{
    if (!bytes.empty()) stream_.write(reinterpret_cast<const char*>(bytes.data()), bytes.size());
    if (!stream_) throw std::runtime_error("Writing Adelaide pack failed.");
}

void Writer::count(std::size_t n)
{
    if (n > std::numeric_limits<std::uint32_t>::max()) throw std::length_error("Oversize pack section.");
    value(static_cast<std::uint32_t>(n));
}

void Writer::mesh(const Mesh& mesh)
{
    require((mesh.stride == 6 || mesh.stride == 10) && !mesh.vertices.empty() &&
            mesh.vertices.size() % mesh.stride == 0 && mesh.vertices.size() <= (256u << 18) &&
            mesh.indices.size() <= (64u << 18), "mesh data");
    const std::size_t vertices = mesh.vertices.size() / mesh.stride;
    const std::size_t points = mesh.indices.empty() ? vertices : mesh.indices.size();
    require(points % 3 == 0 && (mesh.indices.empty() ||
            *std::ranges::max_element(mesh.indices) < vertices), "mesh triangle indices");
    require(mesh.bounds.empty() ? mesh.starts.empty() :
            mesh.starts.size() == mesh.bounds.size() + 1 && mesh.starts.front() == 0 &&
            mesh.starts.back() == points && std::ranges::is_sorted(mesh.starts) &&
            mesh.bounds.size() <= 100000, "mesh bounds");
    count(mesh.stride);
    blob(std::span(mesh.vertices));
    blob(std::span(mesh.indices));
    count(mesh.bounds.size());
    array(std::span(mesh.starts));
    array(std::span(mesh.bounds));
}

void Writer::texture(const Texture& texture)
{
    require(texture.width && texture.width <= 16384 && texture.height && texture.height <= 16384 &&
            texture.layers && texture.layers <= 256 && texture.channels && texture.channels <= 4 &&
            (!texture.depth || (texture.channels == 1 && texture.layers == 1)) &&
            std::uint64_t(texture.width) * texture.height * texture.layers * texture.channels *
                (texture.depth ? 4 : 1) == texture.pixels.size() && texture.pixels.size() <= (256u << 20),
            "texture data");
    for (unsigned n : {texture.width, texture.height, texture.layers, texture.channels,
                       unsigned(texture.depth), unsigned(texture.repeatX), unsigned(texture.repeatY),
                       unsigned(texture.mips)}) count(n);
    blob(std::span(texture.pixels));
}

Index inspect(const std::filesystem::path& path) { return Parser(path).parse(); }

Difference compare(std::istream& reference, const Chunk& expected, std::istream& candidate,
                   const Chunk& actual)
{
    require(expected.size == actual.size && expected.encoding == actual.encoding, "mismatched chunks");
    reference.seekg(static_cast<std::streamoff>(expected.offset));
    candidate.seekg(static_cast<std::streamoff>(actual.offset));
    std::array<char, 65536> a{}, b{};
    Metrics metric;
    for (std::uint64_t remain = expected.size; remain != 0;) {
        const auto size = static_cast<std::streamsize>(std::min<std::uint64_t>(remain, a.size()));
        require(bool(reference.read(a.data(), size)) && bool(candidate.read(b.data(), size)), "comparison read failed");
        metric.add(a.data(), b.data(), static_cast<std::size_t>(size), expected.encoding);
        remain -= size;
    }
    return metric.finish();
}

Difference compare(std::istream& reference, const Chunk& expected, std::span<const std::byte> actual)
{
    require(expected.size == actual.size(), "mismatched comparison size");
    reference.seekg(static_cast<std::streamoff>(expected.offset));
    std::array<char, 65536> a{};
    Metrics metric;
    while (!actual.empty()) {
        const std::size_t size = std::min(actual.size(), a.size());
        require(bool(reference.read(a.data(), size)), "comparison read failed");
        metric.add(a.data(), actual.data(), size, expected.encoding);
        actual = actual.subspan(size);
    }
    return metric.finish();
}

void tile(Mesh& mesh)
{
    if (mesh.indices.empty()) return;
    require(mesh.indices.size() % 6 == 0 && mesh.indices[2] > mesh.indices[0], "grid index layout");
    const unsigned stride = mesh.indices[2] - mesh.indices[0];
    std::vector<std::pair<unsigned, std::size_t>> order;
    order.reserve(mesh.indices.size() / 6);
    for (std::size_t i = 0; i < mesh.indices.size(); i += 6) {
        const unsigned vertex = mesh.indices[i];
        const auto key = mesh.indices[i + 2] - vertex == stride ?
            (vertex / stride) / 48 * (stride / 48 + 1) + (vertex % stride) / 48 :
            std::numeric_limits<unsigned>::max();
        order.emplace_back(key, i);
    }
    std::ranges::sort(order);
    std::vector<unsigned> indices;
    indices.reserve(mesh.indices.size());
    for (const auto& [key, i] : order) {
        const auto first = mesh.indices.begin() + static_cast<std::ptrdiff_t>(i);
        indices.insert(indices.end(), first, first + 6);
    }
    mesh.indices = std::move(indices);
}

void bound(Mesh& mesh, bool force)
{
    mesh.starts.clear();
    mesh.bounds.clear();
    const bool indexed = !mesh.indices.empty();
    const std::size_t count = indexed ? mesh.indices.size() : mesh.vertices.size() / mesh.stride;
    if (count < 4096 && !force) return;
    const std::size_t blockSize = 3 * (indexed ? 384 : 96);
    for (std::size_t first = 0; first < count; first += blockSize) {
        mesh.starts.push_back(static_cast<unsigned>(first));
        std::array<float, 6> range{INFINITY, INFINITY, INFINITY, -INFINITY, -INFINITY, -INFINITY};
        float cloth = 0;
        for (std::size_t i = first; i < std::min(first + blockSize, count); ++i) {
            const auto* p = mesh.vertices.data() + (indexed ? mesh.indices[i] : i) * mesh.stride;
            for (unsigned j = 0; j < 3; ++j) {
                range[j] = std::min(range[j], p[j]);
                range[j + 3] = std::max(range[j + 3], p[j]);
            }
            if (!indexed && mesh.stride == 10) {
                const float flex = p[9] * 1024;
                if (flex >= 3 && flex <= 4)
                    cloth = std::max(cloth, 2 * (p[5] < 0 ? 4.5f : 2.16f) * (flex - 3));
            }
        }
        for (unsigned j = 0; j < 3; ++j) {
            range[j] -= 1 + cloth;
            range[j + 3] += 1 + cloth;
        }
        mesh.bounds.push_back(range);
    }
    if (!mesh.bounds.empty()) mesh.starts.push_back(static_cast<unsigned>(count));
}

} // namespace df::asset_export
