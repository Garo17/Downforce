#pragma once

#include "arrays.hpp"
#include "json.hpp"
#include <algorithm>
#include <array>
#include <bit>
#include <cmath>
#include <cstring>
#include <filesystem>
#include <span>
#include <vector>

namespace df {struct Matrix;}
namespace df::rig {
namespace fs = std::filesystem;
using npz::Archive;
using npz::Array;
using npz::Bytes;
using npz::Shape;
using Floats = std::vector<float>;
using Point = std::array<float,3>;
using Rotation = std::array<float,4>;
struct RigidPose {Point position;Rotation rotation;Point scale;};
RigidPose separate(const Matrix& matrix);

inline void check(bool ok,const char* reason) {
    if (!ok) throw std::runtime_error(reason);
}
constexpr std::size_t maxAsset=192u<<20;
constexpr int f32=5126,u32=5125,u16=5123,u8=5121;
constexpr int vertices=34962,faces=34963;

struct Container {
    Json root=Json::object({{"asset",Json::object({{"version","2.0"},{"generator","DOWNFORCE Rig"}})},
        {"scene",0},{"scenes",Json::array()},{"nodes",Json::array()},{"meshes",Json::array()},
        {"skins",Json::array()},{"materials",Json::array()},{"bufferViews",Json::array()},
        {"accessors",Json::array()}});
    Bytes blob;

    int add(const char* name,Json data) {
        auto& list=root[name].as_array();
        list.push_back(std::move(data));
        return int(list.size()-1);
    }
    int view(std::span<const std::uint8_t> bytes,int target=0);
    std::span<const std::uint8_t> bytes(int id) const;
    int attribute(std::span<const std::uint8_t> data,int component,int width,int target=vertices);
    int floats(std::span<const float> data,int width,bool bounds=false,int target=vertices);
    template<class T> int integers(std::span<const T> data,int width,int target=vertices) {
        const auto component=sizeof(T)==1?u8:sizeof(T)==2?u16:u32;
        return attribute({reinterpret_cast<const std::uint8_t*>(data.data()),data.size_bytes()},component,width,target);
    }
    std::size_t count(int index) const;
    std::vector<unsigned> unsignedValues(int index,std::size_t size,int width) const;
    Floats values(int index,std::size_t size,int width) const;
    Bytes encode() const;
    static Container parse(std::span<const std::uint8_t> data);
    static Container open(const fs::path& path);
private:
    Bytes elements(int index,std::size_t size,int width,int component) const;
};

struct Split {
    bool seated=false;
    std::size_t points=0,triangles=0,joints=0,frames=0;
};
Split validate(const Archive& source);
Container build(const Archive& source);
Archive bake(const Container& glb);
Bytes encodeTexture(const Array& rgb);
Array decodeTexture(std::span<const std::uint8_t> png);
void addClip(Container& glb,const Archive& source,Json& info);
void bakeClip(const Container& glb,const Json& info,Archive& out);
void exercise(const fs::path& data,const fs::path& output);
Container buildPitArtwork(const fs::path& game,int outfit,bool animated);
} // namespace df::rig
