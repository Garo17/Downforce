#include "rig_glb.hpp"
#include <fstream>
#include <limits>

namespace df::rig {
namespace {
static_assert(std::endian::native==std::endian::little);
constexpr std::uint32_t magic=0x46546c67, json=0x4e4f534a, binary=0x004e4942;
void word(Bytes& dest,std::size_t number) {
    check(number<=UINT32_MAX,"Binary asset is too large.");
    for (int i=0;i<4;++i) dest.push_back(std::uint8_t(number>>(8*i)));
}
unsigned word(std::span<const std::uint8_t> src,std::size_t start) {
    check(start<=src.size() && src.size()-start>=4,"Incomplete binary glTF chunk.");
    unsigned number;
    std::memcpy(&number,src.data()+start,4);
    return number;
}
std::string_view element(int width) {
    switch (width) {
    case 1:return "SCALAR";
    case 2:return "VEC2";
    case 3:return "VEC3";
    case 4:return "VEC4";
    case 16:return "MAT4";
    default:throw std::runtime_error("Unsupported vertex shape.");
    }
}
std::size_t unit(int component) {
    switch (component) {
    case f32:case u32:return 4;
    case u16:return 2;
    case u8:return 1;
    default:throw std::runtime_error("Unsupported vertex component.");
    }
}
std::size_t offset(const Json& data) {
    return data.contains("byteOffset")?data["byteOffset"].get<std::size_t>():0;
}
template<class T> std::vector<T> unpack(std::span<const std::uint8_t> data) {
    std::vector<T> out(data.size()/sizeof(T));
    std::memcpy(out.data(),data.data(),data.size());
    return out;
}
} // namespace

int Container::view(std::span<const std::uint8_t> data,int target) {
    while (blob.size()%4) blob.push_back(0);
    check(!data.empty() && data.size()<=maxAsset && blob.size()<=maxAsset-data.size(),"Invalid rig buffer size.");
    auto record=Json::object({{"buffer",0},{"byteOffset",blob.size()},{"byteLength",data.size()}});
    if (target) record["target"]=target;
    blob.insert(blob.end(),data.begin(),data.end());
    return add("bufferViews",std::move(record));
}
std::span<const std::uint8_t> Container::bytes(int index) const {
    const auto& info=root["bufferViews"].at(std::size_t(index));
    const auto start=offset(info), length=info["byteLength"].get<std::size_t>();
    check(info["buffer"].get<int>()==0 && length && start<=blob.size() && length<=blob.size()-start,
          "Out-of-range embedded buffer.");
    return {blob.data()+start,length};
}
int Container::attribute(std::span<const std::uint8_t> data,int component,int width,int target) {
    const auto name=element(width);
    const auto stride=unit(component)*width;
    check(!data.empty() && data.size()%stride==0,"Mismatched attribute size.");
    return add("accessors",Json::object({{"bufferView",view(data,target)},{"componentType",component},
        {"count",data.size()/stride},{"type",name}}));
}
int Container::floats(std::span<const float> data,int width,bool bounds,int target) {
    check(std::ranges::all_of(data,[](float v){return std::isfinite(v);}),"Non-finite values in a rig.");
    const auto id=attribute({reinterpret_cast<const std::uint8_t*>(data.data()),data.size_bytes()},f32,width,target);
    if (bounds) {
        auto lo=Json::array(),hi=Json::array();
        for (int i=0;i<width;++i) {
            float a=data[i],b=data[i];
            for(std::size_t j=i;j<data.size();j+=width) {
                a=std::min(a,data[j]);b=std::max(b,data[j]);
            }
            lo.push_back(a);hi.push_back(b);
        }
        auto& accessor=root["accessors"].at(id);
        accessor["min"]=std::move(lo);accessor["max"]=std::move(hi);
    }
    return id;
}
std::size_t Container::count(int index) const {
    return root["accessors"].at(std::size_t(index))["count"].get<std::size_t>();
}
Bytes Container::elements(int index,std::size_t size,int width,int component) const {
    const auto& info=root["accessors"].at(std::size_t(index));
    check(info["type"].as_string()==element(width) && info["componentType"].get<int>()==component &&
          !info.contains("sparse") && !info.value("normalized",false) && size && count(index)==size,
          "Unexpected accessor type, count or encoding in the rig.");
    int id=info["bufferView"].get<int>();
    const auto& layout=root["bufferViews"].at(id);
    const auto source=bytes(id);
    const auto begin=offset(info), step=unit(component)*width;
    const auto stride=layout.contains("byteStride")?layout["byteStride"].get<std::size_t>():step;
    check(stride>=step && stride<=252 && begin<=source.size() && step<=source.size()-begin &&
          size-1<=(source.size()-begin-step)/stride,"Accessor exceeds the embedded buffer.");
    Bytes result(size*step);
    if (stride==step) std::memcpy(result.data(),source.data()+begin,result.size());
    else for (std::size_t n=0;n<size;++n)
        std::memcpy(result.data()+n*step,source.data()+begin+n*stride,step);
    return result;
}
std::vector<unsigned> Container::unsignedValues(int index,std::size_t size,int width) const {
    int component=root["accessors"].at(index)["componentType"].get<int>();
    check(component==u8 || component==u16 || component==u32,"Expected an unsigned attribute.");
    const auto data=elements(index,size,width,component);
    if (component==u8) return {data.begin(),data.end()};
    if (component==u16) {
        auto narrowed=unpack<std::uint16_t>(data);
        return {narrowed.begin(),narrowed.end()};
    }
    return unpack<unsigned>(data);
}
Floats Container::values(int index,std::size_t size,int width) const {
    auto out=unpack<float>(elements(index,size,width,f32));
    check(std::ranges::all_of(out,[](float v){return std::isfinite(v);}),"Non-finite values in binary data.");
    return out;
}

Bytes Container::encode() const {
    Json doc=root;
    doc["buffers"]=Json::array({Json::object({{"byteLength",blob.size()}})});
    auto text=doc.dump();
    while (text.size()%4) text.push_back(' ');
    const auto padded=(blob.size()+3)&~std::size_t(3);
    check(text.size()+padded+28<=maxAsset,"Character asset exceeds the size limit.");
    Bytes result;
    result.reserve(28+text.size()+padded);
    word(result,magic);word(result,2);word(result,28+text.size()+padded);
    word(result,text.size());word(result,json);
    result.insert(result.end(),text.begin(),text.end());
    word(result,padded);word(result,binary);
    result.insert(result.end(),blob.begin(),blob.end());
    result.resize(28+text.size()+padded);
    return result;
}
Container Container::parse(std::span<const std::uint8_t> data) {
    check(data.size()>=28 && data.size()<=maxAsset && word(data,0)==magic && word(data,4)==2 &&
          word(data,8)==data.size() && word(data,16)==json,"Expected binary glTF 2.0.");
    const std::size_t info=word(data,12);
    check(info>0 && info<=data.size()-28 && info<=16*1024*1024 && !(info%4) &&
          word(data,24+info)==binary && word(data,20+info)==data.size()-28-info,
          "Expected an embedded binary glTF geometry chunk.");
    Container out;
    out.root=Json::parse({reinterpret_cast<const char*>(data.data()+20),info});
    const auto& buffers=out.root["buffers"];
    check(out.root["asset"]["version"].as_string()=="2.0" && buffers.is_array() && buffers.size()==1 &&
          !buffers.at(0).contains("uri") && !out.root.contains("extensionsRequired"),
          "Use one embedded buffer without external files or required extensions.");
    const auto length=buffers.at(0)["byteLength"].get<std::size_t>();
    check(length<=data.size()-28-info && data.size()-28-info-length<4,"Invalid rig buffer length.");
    out.blob.assign(data.begin()+28+info,data.begin()+28+info+length);
    return out;
}
Container Container::open(const fs::path& path) {
    std::ifstream file(path,std::ios::binary | std::ios::ate);
    const std::streamoff length=file.tellg();
    check(file && length>0 && length<=std::streamoff(maxAsset),"Missing or oversized character asset.");
    Bytes data(static_cast<std::size_t>(length));
    file.seekg(0);
    check(bool(file.read(reinterpret_cast<char*>(data.data()),length)),"Could not read the character file.");
    return parse(data);
}
} // namespace df::rig
