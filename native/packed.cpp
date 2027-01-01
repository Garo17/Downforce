#include "packed.hpp"

#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <utility>

namespace df::packed {
namespace {
using Bytes=npz::Bytes;
using View=std::span<const std::uint8_t>;
constexpr std::string_view alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";

void require(bool ok)
{
    if (!ok) throw std::runtime_error("Invalid compressed session layer.");
}

std::uint32_t checksum(View data)
{
    std::uint32_t first=1,second=0;
    while (!data.empty()) {
        const auto count=std::min<std::size_t>(data.size(),5552);
        for (auto c:data.first(count)) { first+=c; second+=first; }
        first%=65521; second%=65521;
        data=data.subspan(count);
    }
    return (second<<16)|first;
}

struct Writer {
    Bytes out{0x78,0x01};
    unsigned bits=0,used=0;
    void write(unsigned value,unsigned n) {
        bits|=value<<used; used+=n;
        while (used>=8) {out.push_back(std::uint8_t(bits));bits>>=8;used-=8;}
    }
    void reverse(unsigned value,unsigned n) {
        unsigned reversed=0;
        for (unsigned i=0;i<n;++i) {reversed=2*reversed+(value&1);value>>=1;}
        write(reversed,n);
    }
    void literal(unsigned code) {
        if (code<=143) reverse(0x30+code,8);
        else if (code<=255) reverse(0x190+code-144,9);
        else if (code<=279) reverse(code-256,7);
        else reverse(0xc0+code-280,8);
    }
    void reference(unsigned distance,unsigned length) {
        static constexpr unsigned lengths[]={3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,
                                            35,43,51,59,67,83,99,115,131,163,195,227,258};
        const auto i=unsigned(std::upper_bound(std::begin(lengths),std::end(lengths),length)-std::begin(lengths)-1);
        literal(257+i);
        if (i>7 && i<28) write(length-lengths[i],i/4-1);
        if (distance<=4) reverse(distance-1,5);
        else {
            const auto extra=std::bit_width(distance-1)-2;
            const auto code=(distance-1)>>extra;
            reverse(2*extra+code,5);
            write(distance-1-(code<<extra),extra);
        }
    }
};
} // namespace

// Fixed-Huffman DEFLATE with a short rolling history for initially empty
// asphalt layers and repeated values. The decoder accepts dynamic tables too.
Bytes compress(View data)
{
    require(data.size()<=512u<<20);
    Writer writer;
    writer.out.reserve(data.size()/4+128);
    writer.write(3,3);
    std::vector<int> buckets(65536,-1);
    auto install=[&](int i) {
        unsigned key=data[i]|(data[i+1]<<8)|(data[i+2]<<16);
        return std::exchange(buckets[(key*2654435761u)>>16],i);
    };
    const int end=int(data.size());
    int i=0;
    while (i<end) {
        int other=i+2<end ? install(i) : -1;
        int n=0;
        if (other>=0 && i-other<=32768) {
            const int cap=std::min(258,end-i);
            while (n<cap && data[i+n]==data[other+n]) ++n;
        }
        if (n<3) writer.literal(data[i++]);
        else {
            writer.reference(unsigned(i-other),unsigned(n));
            if (i+n<end) install(i+n-2);
            i+=n;
        }
    }
    writer.literal(256);
    if (writer.used) writer.write(0,8-writer.used);
    const auto adler=checksum(data);
    for (int shift:{24,16,8,0}) writer.out.push_back(std::uint8_t(adler>>shift));
    return std::move(writer.out);
}

Bytes expand(View data,std::size_t expected)
{
    require(expected<=(512u<<20) && data.size()>=8 && (data[0]&15)==8 && data[0]>>4<=7
        && !(data[1]&32) && (256*data[0]+data[1])%31==0);
    auto out=npz::inflate(data.subspan(2,data.size()-6),expected);
    std::uint32_t adler=0;
    for (auto c:data.last(4)) adler=(adler<<8)|c;
    require(checksum(out)==adler);
    return out;
}

std::string base64(View data)
{
    std::string result;
    result.reserve((data.size()+2)/3*4);
    for (std::size_t i=0;i<data.size();i+=3) {
        const auto tail=data.size()-i;
        const unsigned bits=(data[i]<<16)|(tail>1 ? data[i+1]<<8 : 0)|(tail>2 ? data[i+2] : 0);
        result.push_back(alphabet[bits>>18]);
        result.push_back(alphabet[(bits>>12)&63]);
        result.push_back(tail>1 ? alphabet[(bits>>6)&63] : '=');
        result.push_back(tail>2 ? alphabet[bits&63] : '=');
    }
    return result;
}

Bytes unbase64(std::string_view text)
{
    static constexpr auto reverse=[] {
        std::array<int,256> map{};
        map.fill(-1);
        for (int i=0;i<64;++i) map[alphabet[i]]=i;
        return map;
    }();
    require(text.size()%4==0);
    Bytes result;
    result.reserve(text.size()/4*3);
    for (std::size_t i=0;i<text.size();i+=4) {
        unsigned data=0,pad=0;
        for (int j=0;j<4;++j) {
            const auto c=std::uint8_t(text[i+j]);
            if (c=='=') {
                require(j>=2 && i+4==text.size());
                ++pad; data<<=6;
            } else {
                require(!pad && reverse[c]>=0);
                data=(data<<6)|unsigned(reverse[c]);
            }
        }
        require(!pad || !(data&((1u<<(pad*8))-1)));
        result.push_back(std::uint8_t(data>>16));
        if (pad<2) result.push_back(std::uint8_t(data>>8));
        if (!pad) result.push_back(std::uint8_t(data));
    }
    return result;
}

std::string encode(std::span<const float> values)
{
    static_assert(std::endian::native==std::endian::little && sizeof(float)==4);
    for (auto value:values) require(value>=0 && value<=1);
    return base64(compress(View(reinterpret_cast<const std::uint8_t*>(values.data()),values.size_bytes())));
}

std::vector<float> decode(std::string_view text,std::size_t count)
{
    require(count<=(128u<<20) && text.size()<=8*count+1024);
    auto bytes=expand(unbase64(text),count*4);
    std::vector<float> values(count);
    if (count) std::memcpy(values.data(),bytes.data(),bytes.size());
    for (auto value:values) require(value>=0 && value<=1);
    return values;
}

} // namespace df::packed
