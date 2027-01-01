#include "circuit_raster.hpp"
#include <algorithm>
#include <bit>
#include <charconv>
#include <cstring>

namespace df {
namespace {
// RFC 7693, unkeyed BLAKE2b with a 16-byte output. A lap record uses the
// original layout identifier, separate from the driver's SHA-256 course ID.
class RecordDigest {
    using Word=std::uint64_t;
    static constexpr std::array<Word,8> iv{
        0x6a09e667f3bcc908,0xbb67ae8584caa73b,0x3c6ef372fe94f82b,0xa54ff53a5f1d36f1,
        0x510e527fade682d1,0x9b05688c2b3e6c1f,0x1f83d9abfb41bd6b,0x5be0cd19137e2179};
    std::array<Word,8> state=iv;
    std::array<Word,16> block{};
    Word total=0;
    size_t used=0;
    void flush(bool last) {
        constexpr unsigned char sigma[][16]={
            {0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15},
            {14,10,4,8,9,15,13,6,1,12,0,2,11,7,5,3},
            {11,8,12,0,5,2,15,13,10,14,3,6,7,1,9,4},
            {7,9,3,1,13,12,11,14,2,6,5,10,4,0,15,8},
            {9,0,5,7,2,4,10,15,14,1,11,12,6,8,3,13},
            {2,12,6,10,0,11,8,3,4,13,7,5,15,14,1,9},
            {12,5,1,15,14,13,4,10,0,7,6,3,9,2,8,11},
            {13,11,7,14,12,1,3,9,5,0,15,4,8,6,2,10},
            {6,15,14,9,11,3,0,8,12,2,13,7,1,4,10,5},
            {10,2,8,4,7,6,1,5,15,11,9,14,3,12,13,0}};
        Word v[16];
        std::ranges::copy(state,v);
        std::ranges::copy(iv,v+8);
        total+=used;v[12]^=total;
        if (last) v[14]=~v[14];
        auto g=[](Word& a,Word& b,Word& c,Word& d,Word x,Word y) {
            a+=b+x;d=std::rotr(d^a,32);c+=d;b=std::rotr(b^c,24);
            a+=b+y;d=std::rotr(d^a,16);c+=d;b=std::rotr(b^c,63);
        };
        for (int i=0;i<12;++i) {
            auto& s=sigma[i%10];
            for (int n=0;n<4;++n) g(v[n],v[n+4],v[n+8],v[n+12],block[s[n*2]],block[s[n*2+1]]);
            for (int n=0;n<4;++n) g(v[n],v[(n+1)%4+4],v[(n+2)%4+8],v[(n+3)%4+12],block[s[n*2+8]],block[s[n*2+9]]);
        }
        for (int i=0;i<8;++i) state[i]^=v[i]^v[i+8];
        used=0;block.fill(0);
    }
    void bytes(const void* ptr,size_t amount) {
        auto source=static_cast<const unsigned char*>(ptr);
        while (amount) {
            if (used==128) flush(false);
            auto n=std::min(128-used,amount);
            std::memcpy(reinterpret_cast<unsigned char*>(block.data())+used,source,n);
            used+=n;source+=n;amount-=n;
        }
    }
public:
    RecordDigest() {static_assert(std::endian::native==std::endian::little); state[0]^=0x01010010;}
    template<class T> void add(const std::vector<T>& a) {bytes(a.data(),a.size()*sizeof(T));}
    void add(std::string_view a) {bytes(a.data(),a.size());}
    std::string finish() {
        flush(true);
        auto data=reinterpret_cast<const unsigned char*>(state.data());
        std::string result;
        for (int i=0;i<16;++i) {
            constexpr auto hex="0123456789abcdef";
            result+=hex[data[i]>>4];result+=hex[data[i]&15];
        }
        return result;
    }
};
std::string coordinate(double x) {
    char chars[64];
    auto r=std::to_chars(chars,chars+64,x,std::chars_format::fixed,4);
    if (r.ec!=std::errc{}) throw std::runtime_error("Invalid timing line.");
    return std::string(chars,r.ptr);
}
}
std::string Circuit::recordKey() const {
    RecordDigest digest;
    digest.add("("+std::to_string(rows)+", "+std::to_string(columns)+")");
    digest.add(cells);
    for (const auto& [key,data]:layers) {
        digest.add(key);
        if (adelaide && (key=="bumps" || key=="drainage")) {
            std::vector<std::uint16_t> samples;
            samples.reserve(data.size());
            for (float v:data) samples.push_back(circuit_detail::halfBits(v));
            digest.add(samples);
        } else digest.add(data);
    }
    if (!decks.empty()) digest.add(routeElevations);
    for (const auto& gate:gates) digest.add(coordinate(gate.center.x)+" "+coordinate(gate.center.y));
    return digest.finish();
}
} // namespace df
