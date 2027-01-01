#include "rig_glb.hpp"
#include <iostream>

namespace df::rig {
namespace {
void equal(const Archive& first,const Archive& next) {
    check(first.size()==next.size(),"The rig lost a data stream.");
    for (const auto& [name,a]:first) {
        const auto& b=next.at(name);
        if (a.dtype!=b.dtype || a.shape!=b.shape || a.bytes!=b.bytes)
            throw std::runtime_error("Round trip changed "+name+" in the character.");
    }
}
void reject(auto fn) {
    try {fn();}
    catch (const std::exception&) {return;}
    throw std::runtime_error("Accepted a damaged rig.");
}
void setFloat(Container& asset,int index,std::size_t item,float value) {
    const auto& ref=asset.root["accessors"].at(index);
    const auto& span=asset.root["bufferViews"].at(ref["bufferView"].as_unsigned());
    const auto offset=span["byteOffset"].as_unsigned()+item*sizeof(float);
    check(offset+4<=asset.blob.size(),"Missing fixture component.");
    std::memcpy(asset.blob.data()+offset,&value,sizeof(float));
}
void editProof(Container& glb,const Archive& source) {
    const auto& attrs=glb.root["meshes"].at(0)["primitives"].at(0)["attributes"];
    const auto input=source.at("vertices").values<float>();
    setFloat(glb,attrs["POSITION"].get<int>(),0,input[0]+.001f);
    if (source.contains("skin")) {
        const int ref=glb.root["animations"].at(0)["samplers"].at(1)["output"].get<int>();
        const auto frame=glb.values(ref,source.at("skin").shape[0],3);
        setFloat(glb,ref,0,frame[0]+.02f);
        const auto edited=bake(glb);
        check(edited.at("vertices").values<float>()[0]==input[0]+.001f &&
              edited.at("skin").values<float>()[9]==frame[0]+.02f,"Edited geometry or motion was lost.");
    } else {
        auto pixels=source.at("rgb");
        pixels.bytes[0]^=255;
        const int atlas=glb.view(encodeTexture(pixels));
        glb.root["images"].at(0)["bufferView"]=atlas;
        const auto edited=bake(glb);
        check(edited.at("vertices").values<float>()[0]==input[0]+.001f &&
              edited.at("rgb").bytes==pixels.bytes,"Edited geometry or paint was lost.");
    }
    setFloat(glb,attrs["WEIGHTS_0"].get<int>(),0,-1);
    reject([&] {bake(glb);});
    glb.root["accessors"].at(attrs["POSITION"].as_unsigned())["byteOffset"]=UINT32_MAX;
    reject([&] {bake(glb);});
}
} // namespace

void exercise(const fs::path& data,const fs::path& output) {
    if (!output.empty())
        check(!fs::exists(output) && fs::create_directory(output),"Choose a new directory for the test assets.");
    std::size_t points=0,triangles=0,frames=0;
    for (const char* name:{"sigma_1989","grid_07","grid_blue","grid_red","grid_pearl","grid_amber"}) {
        const auto filename=std::string(name)+".npz";
        const auto source=npz::read(data/filename,maxAsset);
        const auto layout=validate(source);
        auto bytes=build(source).encode();
        Container asset;
        if (output.empty()) asset=Container::parse(bytes);
        else {
            const auto file=output/(std::string(name)+".glb");
            write_file_atomic(file,{reinterpret_cast<const char*>(bytes.data()),bytes.size()});
            asset=Container::open(file);
        }
        const auto rebuilt=bake(asset);
        equal(source,rebuilt);
        if (!output.empty()) {
            npz::write(output/filename,rebuilt);
            equal(source,npz::read(output/filename,maxAsset));
        }
        if (layout.seated || std::string_view(name)=="grid_07") {
            editProof(asset,source);
            bytes.pop_back();reject([&]{Container::parse(bytes);});
        }
        std::cout<<name<<" verified "<<layout.points<<" vertices and "<<layout.triangles<<" triangles.\n";
        points+=layout.points;triangles+=layout.triangles;frames+=layout.frames;
    }
    std::cout<<"Six binary glTF round trips passed. "<<points<<" vertices, "<<triangles
             <<" triangles and "<<frames<<" grid frames. Edited pose, paint and geometry passed.\n";
}
} // namespace df::rig
