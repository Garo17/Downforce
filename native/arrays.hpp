#pragma once
// Interchange format for legacy training, track layers and artwork. Loading
// never evaluates Python or extracts anything to a filesystem path.
#include <bit>
#include <cstdint>
#include <cstring>
#include <filesystem>
#include <map>
#include <span>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

namespace df::npz {
using Bytes=std::vector<std::uint8_t>;
using Shape=std::vector<std::size_t>;
static_assert(std::endian::native==std::endian::little);

template<class T> constexpr std::string_view type()
{
    if constexpr (std::is_same_v<T,float>) return "<f4";
    else if constexpr (std::is_same_v<T,double>) return "<f8";
    else if constexpr (std::is_same_v<T,std::uint8_t>) return "|u1";
    else if constexpr (std::is_same_v<T,std::int8_t>) return "|i1";
    else if constexpr (std::is_same_v<T,std::int16_t>) return "<i2";
    else if constexpr (std::is_same_v<T,std::uint16_t>) return "<u2";
    else if constexpr (std::is_same_v<T,std::int32_t>) return "<i4";
    else if constexpr (std::is_same_v<T,std::uint32_t>) return "<u4";
    else if constexpr (std::is_same_v<T,std::int64_t>) return "<i8";
    else if constexpr (std::is_same_v<T,std::uint64_t>) return "<u8";
    else if constexpr (std::is_same_v<T,bool>) return "|b1";
    else static_assert(!sizeof(T),"Unsupported array element type");
}

struct Array {
    std::string dtype;
    Shape shape;
    Bytes bytes;
    std::size_t count() const;
    std::size_t itemSize() const;
    void validate() const;
    std::string text(std::size_t index=0) const;
    template<class T> std::vector<T> values() const {
        validate();
        if (dtype!=type<T>()) throw std::runtime_error("Unexpected array type "+dtype);
        std::vector<T> result(count());
        if constexpr (std::is_same_v<T,bool>) {
            for (std::size_t i=0; i<result.size(); ++i) result[i]=bytes[i]!=0;
        } else if (!bytes.empty()) std::memcpy(result.data(),bytes.data(),bytes.size());
        return result;
    }
    template<class T> std::vector<T> values(const Shape& dimensions) const {
        if (shape!=dimensions) throw std::runtime_error("Unexpected array dimensions.");
        return values<T>();
    }
    template<class T> T scalar() const { return values<T>(Shape{}).at(0); }
    template<class T> static Array make(Shape shape, std::span<const T> data) {
        Array result{std::string(type<T>()),std::move(shape),Bytes(data.size_bytes())};
        result.validate();
        if (!data.empty()) std::memcpy(result.bytes.data(),data.data(),data.size_bytes());
        return result;
    }
    template<class T> static Array number(T n) { return make<T>({},std::span<const T>(&n,1)); }
    static Array strings(Shape shape, const std::vector<std::string>& utf8);
};

using Archive=std::map<std::string,Array,std::less<>>;
Archive read(const std::filesystem::path& path, std::size_t limit=256u<<20);
void write(const std::filesystem::path& path,const Archive& arrays);
Bytes inflate(std::span<const std::uint8_t> rawDeflate, std::size_t expected);
std::uint32_t crc32(std::span<const std::uint8_t> bytes);
} // namespace df::npz
