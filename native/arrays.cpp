#include "arrays.hpp"

#include <algorithm>
#include <array>
#include <charconv>
#include <fstream>
#include <limits>
#include <numeric>

namespace df::npz {
namespace {
using View=std::span<const std::uint8_t>;

void require(bool ok, const char* reason="Invalid NPZ data.")
{
    if (!ok) throw std::runtime_error(reason);
}

View slice(View bytes, std::size_t offset, std::size_t length)
{
    require(offset<=bytes.size() && length<=bytes.size()-offset,"Truncated archive.");
    return bytes.subspan(offset,length);
}

std::uint32_t le(View data, std::size_t offset, int width=4)
{
    auto bytes=slice(data,offset,width);
    std::uint32_t v=0;
    for (int i=0;i<width;++i) v|=std::uint32_t(bytes[i])<<(i*8);
    return v;
}

void append(Bytes& dst, std::uint32_t value, int width=4)
{
    for (int i=0;i<width;++i) dst.push_back(static_cast<std::uint8_t>(value>>(8*i)));
}

std::string_view asText(View data)
{
    return {reinterpret_cast<const char*>(data.data()),data.size()};
}

std::size_t natural(std::string_view value)
{
    std::size_t n=0;
    const auto result=std::from_chars(value.data(),value.data()+value.size(),n);
    require(result.ec==std::errc{} && result.ptr==value.data()+value.size(),"Invalid array dimension.");
    return n;
}

class Bits {
    View source;
    std::size_t next=0;
    std::uint32_t buffer=0;
    unsigned length=0;
public:
    explicit Bits(View data) : source(data) {}
    std::uint32_t peek(unsigned count) {
        while (length<count && next<source.size()) {
            buffer|=std::uint32_t(source[next++])<<length;
            length+=8;
        }
        return buffer&((1u<<count)-1);
    }
    std::uint32_t take(unsigned count) {
        auto result=peek(count);
        require(length>=count,"Truncated DEFLATE stream.");
        length-=count;
        buffer>>=count;
        return result;
    }
    void align() { take(length%8); }
    bool end() const { return next==source.size() && length<8; }
};

// Canonical codes are MSB first inside an LSB-first stream. Cache short codes
// and use the length counts for the longer tail. The last byte may be padded.
struct Huffman {
    struct Short { std::uint16_t symbol, bits; };
    std::array<Short,512> table{};
    std::array<unsigned,16> counts{};
    std::array<unsigned,288> symbols{};
    explicit Huffman(View lengths) {
        require(lengths.size()<=symbols.size());
        for (unsigned n:lengths) { require(n<=15); if (n) ++counts[n]; }
        unsigned first=0, index=0;
        for (unsigned n=1;n<=15;++n) {
            first=(first+counts[n-1])*2;
            require(first+counts[n]<=(1u<<n),"Overfilled prefix table.");
            unsigned code=first;
            for (unsigned symbol=0;symbol<lengths.size();++symbol) {
                if (lengths[symbol]!=n) continue;
                symbols[index++]=symbol;
                if (n<=9) {
                    unsigned flipped=0;
                    for (unsigned i=0;i<n;++i) flipped=(flipped<<1)|((code>>i)&1);
                    for (unsigned k=flipped;k<table.size();k+=1u<<n)
                        table[k]={std::uint16_t(symbol),std::uint16_t(n)};
                }
                ++code;
            }
        }
    }
    unsigned decode(Bits& stream) const {
        const auto entry=table[stream.peek(9)];
        if (entry.bits) { stream.take(entry.bits); return entry.symbol; }
        unsigned code=0, first=0, pos=0;
        for (unsigned n=1;n<=15;++n) {
            code=code*2+stream.take(1);
            if (code>=first && code-first<counts[n]) return symbols[pos+code-first];
            pos+=counts[n];
            first=(first+counts[n])*2;
        }
        throw std::runtime_error("No matching prefix in compressed data.");
    }
};

void decodeBlock(Bits& input, Bytes& output, std::size_t required,
                 const Huffman& literals, const Huffman& offsets)
{
    constexpr unsigned lengths[]={3,4,5,6,7,8,9,10,11,13,15,17,19,23,27,31,35,43,51,59,67,83,99,115,131,163,195,227,258};
    constexpr unsigned extra[]={0,0,0,0,0,0,0,0,1,1,1,1,2,2,2,2,3,3,3,3,4,4,4,4,5,5,5,5,0};
    for (;;) {
        const unsigned symbol=literals.decode(input);
        if (symbol==256) break;
        if (symbol<256) {
            require(output.size()<required);
            output.push_back(std::uint8_t(symbol));
            continue;
        }
        require(symbol<=285);
        const unsigned length=lengths[symbol-257]+input.take(extra[symbol-257]);
        const unsigned slot=offsets.decode(input);
        require(slot<=29);
        const unsigned bits=slot<4 ? 0 : slot/2-1;
        const unsigned distance=(slot<4 ? slot : ((2+(slot&1))<<bits))+1+input.take(bits);
        require(distance<=output.size() && length<=required-output.size(),"Invalid compressed run.");
        for (unsigned i=0;i<length;++i) output.push_back(output[output.size()-distance]);
    }
}

void dynamicBlock(Bits& input, Bytes& result, std::size_t expected)
{
    const unsigned a=input.take(5)+257, b=input.take(5)+1, c=input.take(4)+4;
    require(a<=286 && b<=32);
    constexpr unsigned order[]={16,17,18,0,8,7,9,6,10,5,11,4,12,3,13,2,14,1,15};
    std::array<std::uint8_t,19> codes{};
    for (unsigned i=0;i<c;++i) codes[order[i]]=std::uint8_t(input.take(3));
    const Huffman tree(codes);
    std::array<std::uint8_t,318> values{};
    for (unsigned i=0;i<a+b;) {
        const auto n=tree.decode(input);
        if (n<16) { values[i++]=std::uint8_t(n); continue; }
        require(n!=16 || i>0);
        const auto value=n==16 ? values[i-1] : 0;
        const auto repeat=n==16 ? input.take(2)+3 : n==17 ? input.take(3)+3 : input.take(7)+11;
        require(repeat<=a+b-i);
        for (unsigned k=0;k<repeat;++k) values[i++]=std::uint8_t(value);
    }
    require(values[256]>0);
    decodeBlock(input,result,expected,Huffman(View(values).first(a)),Huffman(View(values).subspan(a,b)));
}

Array decodeArray(View data)
{
    require(data.size()>=10 && asText(data.first(6))=="\x93NUMPY" && data[6]>=1 && data[6]<=3 && !data[7],
            "Invalid array header.");
    const unsigned width=data[6]==1 ? 2 : 4;
    const auto size=le(data,8,width);
    require(size && size<=(1u<<20));
    auto header=asText(slice(data,8+width,size));
    auto consume=[&](std::string_view prefix) {
        require(header.starts_with(prefix),"Unsupported array header, dtype or storage order.");
        header.remove_prefix(prefix.size());
    };
    consume("{'descr': '");
    const auto end=header.find('\'');
    require(end!=std::string_view::npos);
    Array result;
    result.dtype=header.substr(0,end);
    header.remove_prefix(end);
    consume("', 'fortran_order': False, 'shape': (");
    while (!header.starts_with(")")) {
        auto pos=header.find_first_of(",)");
        require(pos!=std::string_view::npos && result.shape.size()<16);
        result.shape.push_back(natural(header.substr(0,pos)));
        header.remove_prefix(pos);
        if (header.starts_with(",")) consume(",");
        if (header.starts_with(" ")) consume(" ");
    }
    consume("), }");
    require(header.find_first_not_of(" \n\r\t")==std::string_view::npos);
    auto payload=data.subspan(8+width+size);
    result.bytes.assign(payload.begin(),payload.end());
    result.validate();
    return result;
}

Bytes encodeArray(const Array& array)
{
    array.validate();
    std::string header="{'descr': '"+array.dtype+"', 'fortran_order': False, 'shape': (";
    for (std::size_t i=0;i<array.shape.size();++i) {
        if (i) header+=", ";
        header+=std::to_string(array.shape[i]);
    }
    if (array.shape.size()==1) header+=",";
    header+="), }";
    header+=std::string(63-((10+header.size())%64),' ')+"\n";
    require(header.size()<65536);
    Bytes data{0x93,'N','U','M','P','Y',1,0};
    append(data,static_cast<std::uint32_t>(header.size()),2);
    data.insert(data.end(),header.begin(),header.end());
    data.insert(data.end(),array.bytes.begin(),array.bytes.end());
    return data;
}

void utf8(std::string& output, std::uint32_t cp)
{
    require(cp<=0x10ffff && (cp<0xd800 || cp>0xdfff),"Invalid Unicode in array.");
    if (cp<128) { output.push_back(char(cp)); return; }
    const int tail=cp<2048 ? 1 : cp<65536 ? 2 : 3;
    output.push_back(char((tail==1 ? 0xc0 : tail==2 ? 0xe0 : 0xf0)|(cp>>(6*tail))));
    for (int n=tail-1;n>=0;--n) output.push_back(char(0x80|((cp>>(n*6))&63)));
}

std::vector<std::uint32_t> codepoints(std::string_view text)
{
    std::vector<std::uint32_t> out;
    for (std::size_t i=0;i<text.size();) {
        unsigned start=std::uint8_t(text[i++]);
        if (start<128) { out.push_back(start); continue; }
        require(start>=0xc2 && start<=0xf4);
        const unsigned tail=start<224 ? 1 : start<240 ? 2 : 3;
        std::uint32_t value=start&(127u>>(tail+1));
        for (unsigned j=0;j<tail;++j) {
            require(i<text.size() && (text[i]&0xc0)==0x80);
            value=(value<<6)|(text[i++]&63);
        }
        require(value>=std::array{0u,128u,2048u,65536u}[tail] && value<=0x10ffff &&
                (value<0xd800 || value>0xdfff));
        out.push_back(value);
    }
    return out;
}

} // namespace

Bytes inflate(View bytes, std::size_t expected)
{
    static const Huffman fixed([] {
        std::array<std::uint8_t,288> result{};
        for (int i=0;i<288;++i) result[i]=i<144 ? 8 : i<256 ? 9 : i<280 ? 7 : 8;
        return result;
    }());
    static const Huffman distance([] { std::array<std::uint8_t,32> r{}; r.fill(5); return r; }());
    Bits input(bytes);
    Bytes result;
    result.reserve(expected);
    bool last=false;
    while (!last) {
        last=input.take(1)!=0;
        switch (input.take(2)) {
        case 0: {
            input.align();
            const unsigned n=input.take(16);
            require((n^input.take(16))==65535 && n<=expected-result.size());
            for (unsigned i=0;i<n;++i) result.push_back(std::uint8_t(input.take(8)));
            break;
        }
        case 1: decodeBlock(input,result,expected,fixed,distance); break;
        case 2: dynamicBlock(input,result,expected); break;
        default: throw std::runtime_error("Invalid compression block type.");
        }
    }
    require(result.size()==expected && input.end(),"Incorrect decompressed length.");
    return result;
}

std::uint32_t crc32(View bytes)
{
    static constexpr auto table=[] {
        std::array<std::uint32_t,256> result{};
        for (unsigned i=0;i<256;++i) {
            unsigned n=i;
            for (int k=0;k<8;++k) n=(n>>1)^((n&1) ? 0xedb88320u : 0);
            result[i]=n;
        }
        return result;
    }();
    std::uint32_t sum=0xffffffffu;
    for (auto b:bytes) sum=table[(sum^b)&255]^(sum>>8);
    return ~sum;
}

std::size_t Array::count() const
{
    std::size_t result=1;
    require(shape.size()<=16);
    for (auto n:shape) {
        require(n<=(1ull<<32) && (!n || result<=std::numeric_limits<std::size_t>::max()/n));
        result*=n;
    }
    return result;
}

std::size_t Array::itemSize() const
{
    require(dtype.size()>=3 && (dtype[0]=='<' || dtype[0]=='|'),"Only plain little-endian data arrays are supported.");
    const auto size=natural(std::string_view(dtype).substr(2));
    require(size>0 && size<=1048576);
    switch (dtype[1]) {
    case 'b': require(size==1); break;
    case 'i': case 'u': require(size==1 || size==2 || size==4 || size==8); break;
    case 'f': require(size==2 || size==4 || size==8); break;
    case 'U': return 4*size;
    case 'S': break;
    default: throw std::runtime_error("Unsupported or object array.");
    }
    return size;
}

void Array::validate() const
{
    const auto width=itemSize();
    require(bytes.size()%width==0 && bytes.size()/width==count(),"Array payload and shape disagree.");
}

std::string Array::text(std::size_t index) const
{
    validate();
    require(index<count() && (dtype[1]=='U' || dtype[1]=='S'));
    const auto width=itemSize();
    auto item=slice(bytes,index*width,width);
    std::string result;
    if (dtype[1]=='S') result=asText(item);
    else for (std::size_t i=0;i<width;i+=4) utf8(result,le(item,i));
    while (!result.empty() && result.back()==0) result.pop_back();
    return result;
}

Array Array::strings(Shape shape, const std::vector<std::string>& strings)
{
    Array array{"",std::move(shape),{}};
    require(array.count()==strings.size());
    std::size_t width=1;
    for (const auto& s:strings) width=std::max(width,codepoints(s).size());
    array.dtype="<U"+std::to_string(width);
    const auto size=array.itemSize();
    for (const auto& s:strings) {
        const auto end=array.bytes.size()+size;
        for (auto cp:codepoints(s)) append(array.bytes,cp);
        array.bytes.resize(end);
    }
    return array;
}

Archive read(const std::filesystem::path& path, std::size_t limit)
{
    std::ifstream file(path,std::ios::binary|std::ios::ate);
    if (!file) throw std::runtime_error("Cannot open "+path.string());
    const auto size=std::size_t(file.tellg());
    require(size>=22 && size<=limit && size<=0xffffffffu,"Empty, truncated or oversized NPZ file.");
    Bytes bytes(size);
    file.seekg(0);
    require(bool(file.read(reinterpret_cast<char*>(bytes.data()),size)));
    std::size_t eocd=size-22;
    while (le(bytes,eocd)!=0x06054b50 || eocd+22+le(bytes,eocd+20,2)!=size) {
        require(eocd>0 && size-eocd<65557,"Missing ZIP directory.");
        --eocd;
    }
    const unsigned count=le(bytes,eocd+10,2);
    std::size_t here=le(bytes,eocd+16);
    require(count && count<=4096 && le(bytes,eocd+4)==0 && le(bytes,eocd+8,2)==count &&
            here+le(bytes,eocd+12)==eocd,"Invalid archive directory.");
    Archive result;
    for (unsigned i=0;i<count;++i) {
        require(le(bytes,here)==0x02014b50 && !le(bytes,here+34,2));
        const unsigned flags=le(bytes,here+8,2), method=le(bytes,here+10,2);
        const unsigned crc=le(bytes,here+16), compressed=le(bytes,here+20), original=le(bytes,here+24);
        const unsigned length=le(bytes,here+28,2);
        const auto name=asText(slice(bytes,here+46,length));
        const std::size_t local=le(bytes,here+42);
        require(name.size()>4 && name.ends_with(".npy") && name.find_first_of("/\\:")==std::string_view::npos &&
                name.find('\0')==std::string_view::npos && !(flags&1) && (method==0 || method==8),
                "Invalid member name or unsupported archive mode.");
        require(le(bytes,local)==0x04034b50 && le(bytes,local+6,2)==flags && le(bytes,local+8,2)==method &&
                le(bytes,local+26,2)==length && asText(slice(bytes,local+30,length))==name,
                "Archive entries disagree.");
        const std::size_t begin=local+30+length+le(bytes,local+28,2);
        require(original<=limit && begin+compressed<=le(bytes,eocd+16),"Oversized or invalid archive member.");
        limit-=original;
        const auto raw=slice(bytes,begin,compressed);
        Bytes expanded;
        if (method==8) expanded=inflate(raw,original);
        View data=method==8 ? View(expanded) : raw;
        require(data.size()==original && crc32(data)==crc,"Array checksum mismatch.");
        const auto key=std::string(name.substr(0,length-4));
        require(result.emplace(key,decodeArray(data)).second,"Duplicate array.");
        here+=46ull+length+le(bytes,here+30,2)+le(bytes,here+32,2);
    }
    require(here==eocd);
    return result;
}

void write(const std::filesystem::path& path,const Archive& arrays)
{
    require(!arrays.empty() && arrays.size()<=4096);
    Bytes bytes, directory;
    for (const auto& [key,value] : arrays) {
        require(!key.empty() && key.size()<=65530 && key.find_first_of("/\\:")==std::string::npos
                && key.find('\0')==std::string::npos);
        const auto name=key+".npy";
        const auto data=encodeArray(value);
        require(bytes.size()+data.size()+name.size()+30<=0xffffffffu);
        const auto pos=std::uint32_t(bytes.size());
        append(bytes,0x04034b50); append(bytes,20,2); append(bytes,0x800,2);
        append(bytes,0,2); append(bytes,0,2); append(bytes,33,2);
        append(bytes,crc32(data));
        for (int i=0;i<2;++i) append(bytes,std::uint32_t(data.size()));
        append(bytes,std::uint32_t(name.size()),2); append(bytes,0,2);
        append(directory,0x02014b50); append(directory,20,2);
        directory.insert(directory.end(),bytes.begin()+pos+4,bytes.end());
        append(directory,0,2); append(directory,0); append(directory,0); append(directory,pos);
        directory.insert(directory.end(),name.begin(),name.end());
        bytes.insert(bytes.end(),name.begin(),name.end());
        bytes.insert(bytes.end(),data.begin(),data.end());
    }
    require(bytes.size()+directory.size()+22<=0xffffffffu);
    const auto start=std::uint32_t(bytes.size());
    bytes.insert(bytes.end(),directory.begin(),directory.end());
    append(bytes,0x06054b50); append(bytes,0);
    for (int i=0;i<2;++i) append(bytes,std::uint32_t(arrays.size()),2);
    append(bytes,std::uint32_t(directory.size())); append(bytes,start); append(bytes,0,2);
    std::ofstream out;
    out.exceptions(std::ios::badbit|std::ios::failbit);
    out.open(path,std::ios::binary);
    out.write(reinterpret_cast<const char*>(bytes.data()),bytes.size());
    out.close();
}

} // namespace df::npz
