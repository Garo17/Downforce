#pragma once

#include <array>
#include <bit>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <span>
#include <string>
#include <string_view>
#include <type_traits>
#include <vector>

namespace df::asset_export {

using Byte = std::uint8_t;
inline constexpr std::string_view signature = "DF89GL03";
inline constexpr std::string_view terminator = "END!";
static_assert(std::endian::native == std::endian::little && sizeof(float) == 4);

struct Mesh {
    unsigned stride = 10;
    std::vector<float> vertices;
    std::vector<std::uint32_t> indices;
    std::vector<std::uint32_t> starts;
    std::vector<std::array<float, 6>> bounds;
};

struct Texture {
    unsigned width = 0, height = 0, layers = 1, channels = 1;
    bool depth = false, repeatX = false, repeatY = false, mips = false;
    std::vector<Byte> pixels;
};

class Writer {
    std::ostream& stream_;
public:
    explicit Writer(std::ostream& stream) : stream_(stream) {}
    void raw(std::span<const std::byte> bytes);
    template<class T> void array(std::span<const T> values) {
        static_assert(std::is_trivially_copyable_v<T>);
        raw(std::as_bytes(values));
    }
    template<class T> void value(const T& value) { array(std::span(&value, 1)); }
    void count(std::size_t size);
    template<class T> void blob(std::span<const T> values) {
        count(values.size_bytes());
        array(values);
    }
    void marker(std::string_view name) { array(std::span(name)); }
    void text(std::string_view text) { blob(std::span(text)); }
    void mesh(const Mesh& mesh);
    void texture(const Texture& texture);
};

// Chunk offsets refer to payloads. The prefix walk checks counts, lengths,
// layout and EOF without holding a second copy of the whole pack in memory.
enum class Encoding { structure, bytes, float32 };
struct Chunk {
    std::string name;
    std::uint64_t offset, size;
    Encoding encoding;
};
using Index = std::vector<Chunk>;
Index inspect(const std::filesystem::path& path);

struct Difference {
    std::uint64_t different = 0, count = 0;
    double maximum = 0, rms = 0;
};

Difference compare(std::istream& reference, const Chunk& expected, std::istream& candidate,
                   const Chunk& actual);
Difference compare(std::istream& reference, const Chunk& expected,
                   std::span<const std::byte> actual);

void tile(Mesh& mesh);
void bound(Mesh& mesh, bool force = false);

} // namespace df::asset_export
