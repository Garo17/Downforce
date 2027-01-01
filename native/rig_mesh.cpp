#include "rig_glb.hpp"

#include <array>
#include <limits>
#include <set>

namespace df::rig {
namespace {
constexpr std::array<std::string_view,15> driverBones{
    "fixed","upper_arm.L","forearm.L","hand.L","upper_arm.R","forearm.R","hand.R",
    "hair.bob.L","hair.bob.R","hair.lock.L","hair.lock.R","hair.nape","hair.fringe",
    "hair.crown.01","hair.crown.02"};
void expect(const Archive& data,const std::string& name,const std::string& dtype,const Shape& shape) {
    const auto& a=data.at(name);
    a.validate();
    if (a.dtype!=dtype || a.shape!=shape) throw std::runtime_error("Unexpected rig data in "+name+".");
}
float fromHalf(std::uint16_t bits) {
    const int exponent=(bits>>10)&31;
    check(exponent!=31,"Non-finite grid morph.");
    const float value=std::ldexp(float((bits&1023)+(exponent?1024:0)),exponent?exponent-25:-24);
    return bits&0x8000?-value:value;
}
std::uint16_t toHalf(float x) {
    check(std::isfinite(x) && std::abs(x)<=65504.f,"Out-of-range grid morph.");
    int exponent;
    const auto m=std::frexp(std::abs(x),&exponent);
    const auto scaled=exponent< -13 ? int(std::nearbyint(std::ldexp(std::abs(x),24))) :
                                      (exponent+13)*1024+int(std::nearbyint(m*2048));
    return std::uint16_t((std::signbit(x)?0x8000:0) | (x==0?0:scaled));
}
Floats expand(const Array& data) {
    Floats output(data.count());
    for (std::size_t i=0;i<output.size();++i) {
        std::uint16_t field;
        std::memcpy(&field,data.bytes.data()+2*i,2);
        output[i]=fromHalf(field);
    }
    return output;
}
Array half(const Floats& data,Shape shape) {
    std::vector<std::uint16_t> words;
    words.reserve(data.size());
    for (float x:data) words.push_back(toHalf(x));
    auto array=Array::make<std::uint16_t>(std::move(shape),words);
    array.dtype="<f2";
    return array;
}
// The game is Z-up. A quarter turn preserves winding and the signed axes.
Floats gather(const Floats& input,std::size_t stride,std::size_t start,std::size_t width,bool turn=false) {
    const auto n=input.size()/stride;
    Floats result(n*width);
    for (std::size_t i=0;i<n;++i) {
        const auto* p=&input[i*stride+start];
        auto* out=&result[i*width];
        std::copy_n(p,width,out);
        if (turn) {out[1]=p[2];out[2]=-p[1];}
    }
    return result;
}
void scatter(Floats& result,std::size_t stride,std::size_t start,const Floats& data,std::size_t width,bool turn=false) {
    check(result.size()/stride==data.size()/width,"Mismatched rig stream sizes.");
    for (std::size_t i=0;i<result.size()/stride;++i) {
        auto* p=&result[i*stride+start];
        const auto* in=&data[i*width];
        std::copy_n(in,width,p);
        if (turn) {p[1]=-in[2];p[2]=in[1];}
    }
}
int integer(const Json& value) {return value.get<int>();}
auto bytes(const std::vector<unsigned>& data) {
    check(std::ranges::all_of(data,[](unsigned x){return x<=255;}),"Out-of-range joint or region.");
    Bytes result;
    result.reserve(data.size());
    for (auto v:data) result.push_back(static_cast<std::uint8_t>(v));
    return result;
}
} // namespace

Split validate(const Archive& a) {
    Split layout;
    layout.seated=a.contains("pivots");
    const bool sigma=layout.seated;
    const auto n=layout.points=a.at("vertices").shape.at(0);
    const auto m=layout.triangles=a.at("indices").count()/3;
    check(n>0 && n<=(sigma?65535u:300000u) && m && m<=(sigma?666666u:1000000u),"Unsupported character geometry size.");
    const std::size_t stride=sigma?8:10;
    expect(a,"vertices","<f4",{n,stride});
    expect(a,"weights","<f4",{n,4});
    expect(a,"joints","|u1",{n,4});
    if (sigma) {
        layout.joints=driverBones.size();
        expect(a,"indices","<u2",{m*3});
        check(std::ranges::max(a.at("indices").values<std::uint16_t>())<n,"Invalid driver triangle.");
        const auto face=a.at("face_end").scalar<std::int64_t>(),body=a.at("body_start").scalar<std::int64_t>();
        check(face>0 && body>face && std::size_t(body)<m*3 && face%3==0 && body%3==0,"Invalid driver face and body groups.");
        expect(a,"pivots","<f4",{layout.joints,3});
        expect(a,"rgb","|u1",{1024,1536,3});
        const auto& names=a.at("names");
        check(names.shape==Shape{layout.joints},"Unexpected driver skeleton.");
        for (std::size_t k=0;k<layout.joints;++k)
            check(names.text(k)==driverBones[k],"Changed joint names or order in the driver rig.");
    } else {
        const auto& skin=a.at("skin").shape;
        const auto frames=layout.frames=skin.at(0),joints=layout.joints=skin.at(1);
        check(frames>=2 && frames<=2400 && joints && joints<=32,"Invalid grid cast clip.");
        expect(a,"indices","<u4",{m,3});
        check(std::ranges::max(a.at("indices").values<unsigned>())<n,"Invalid grid triangle.");
        expect(a,"skin","<f4",{frames,joints,4,3});
        expect(a,"blink","<f4",{n,6});
        expect(a,"group","|u1",{n});
        check(std::ranges::max(a.at("group").bytes)<10,"Unknown grid material region.");
        expect(a,"morph","<f2",{n,3,6});
        expect(a,"strand","<f2",{n,4});
        expect(a,"lids","<f4",{frames});
        expect(a,"acting","<f4",{frames,3,3});
        expect(a,"cloth","<f4",{frames,7,3});
        expect(a,"follow","<f4",{frames,5,3});
    }
    for (const auto& [name,field]:a) if (field.dtype=="<f4")
        for (float f:field.values<float>()) if (!std::isfinite(f))
            throw std::runtime_error("Non-finite component in "+name+".");
    const auto& ids=a.at("joints").bytes;
    auto weights=a.at("weights").values<float>(),points=a.at("vertices").values<float>();
    for (std::size_t i=0;i<n;++i) {
        double length=0,total=0;
        for (int axis=3;axis<=5;++axis) length+=std::pow(points[i*stride+axis],2);
        check(length>.8 && length<1.2,"Invalid character normal.");
        for (int j=0;j<4;++j) {
            const auto k=4*i+j;
            check(weights[k]>=0 && weights[k]<=1.0001f && ids[k]<layout.joints,"Invalid joint influence.");
            total+=weights[k];
        }
        check(std::abs(total-1.)<.001,"Bone weights must sum to one.");
    }
    return layout;
}

Container build(const Archive& a) {
    const auto layout=validate(a);
    const bool sigma=layout.seated;
    Container glb;
    auto& root=glb.root;
    auto info=Json::object({{"schema","downforce-rig-1"},{"kind",sigma?"driver":"grid"}});
    const auto points=a.at("vertices").values<float>();
    const auto stride=sigma?8:10;
    auto attrs=Json::object({
        {"POSITION",glb.floats(gather(points,stride,0,3,true),3,true)},
        {"NORMAL",glb.floats(gather(points,stride,3,3,true),3)},
        {"JOINTS_0",glb.integers<std::uint8_t>(a.at("joints").bytes,4)},
        {"WEIGHTS_0",glb.floats(a.at("weights").values<float>(),4)}});
    auto part=Json::object({{"mode",4},{"material",0}});
    auto pbr=Json::object({{"metallicFactor",0},{"roughnessFactor",.72}});
    auto mesh=Json::object({{"name",sigma?"Wren 07 driver":"Grid cast"}});
    auto detail=Json::object();
    if (sigma) {
        attrs["TEXCOORD_0"]=glb.floats(gather(points,stride,6,2),2);
        part["indices"]=glb.integers<std::uint16_t>(a.at("indices").values<std::uint16_t>(),1,faces);
        const int image=glb.view(encodeTexture(a.at("rgb")));
        root["images"]=Json::array({Json::object({{"bufferView",image},{"mimeType","image/png"}})});
        root["textures"]=Json::array({Json::object({{"source",0}})});
        pbr["baseColorTexture"]=Json::object({{"index",0}});
        info["faceEnd"]=a.at("face_end").scalar<std::int64_t>();
        info["bodyStart"]=a.at("body_start").scalar<std::int64_t>();
    } else {
        auto rgb=gather(points,stride,6,3);
        float scale=1;
        const auto [low,high]=std::ranges::minmax(rgb);
        check(low>=0 && high<=128,"Unsupported grid paint value.");
        while (scale<high) scale*=2;
        info["paintScale"]=scale;
        for (auto& v:rgb) v/=scale;
        attrs["COLOR_0"]=glb.floats(rgb,3);
        attrs["_DF_SURFACE"]=glb.floats(gather(points,stride,9,1),1);
        const auto& groups=a.at("group").bytes;
        attrs["_DF_REGION"]=glb.floats(Floats(groups.begin(),groups.end()),1);
        attrs["_DF_STRAND"]=glb.floats(gather(expand(a.at("strand")),4,0,4,true),4);
        part["indices"]=glb.integers<unsigned>(a.at("indices").values<unsigned>(),1,faces);
        auto deltas=expand(a.at("morph"));
        auto targets=Json::array();
        auto addMorph=[&](const Floats& data,int step,int first) {
            targets.push_back(Json::object({
                {"POSITION",glb.floats(gather(data,step,first,3,true),3,true)},
                {"NORMAL",glb.floats(gather(data,step,first+3,3,true),3)}}));
        };
        addMorph(a.at("blink").values<float>(),6,0);
        for (int j=0;j<3;++j) addMorph(deltas,18,6*j);
        part["targets"]=std::move(targets);
        mesh["weights"]=Json::array({0,0,0,0});
        detail["targetNames"]=Json::array({"Blink","Response X","Response Y","Response Z"});
    }
    glb.add("materials",Json::object({{"name",sigma?"Driver atlas":"Grid costume"},{"doubleSided",true},
                                       {"pbrMetallicRoughness",std::move(pbr)}}));
    part["attributes"]=std::move(attrs);
    mesh["primitives"]=Json::array({std::move(part)});
    glb.add("nodes",Json::object({{"name","Character"},{"mesh",0},{"skin",0}}));
    glb.add("nodes",Json::object({{"name","Armature"}}));
    auto children=Json::array();
    auto skin=Json::object({{"skeleton",1}});
    Floats pivots(layout.joints*3),bind;
    if (sigma) pivots=gather(a.at("pivots").values<float>(),3,0,3,true);
    for (std::size_t i=0;i<layout.joints;++i) {
        const auto* p=&pivots[3*i];
        const auto name=sigma?a.at("names").text(i):"Grid "+std::to_string(i);
        auto node=Json::object({{"name",name}});
        if (sigma) node["translation"]=Json::array({p[0],p[1],p[2]});
        children.push_back(glb.add("nodes",std::move(node)));
        bind.insert(bind.end(),{1,0,0,0, 0,1,0,0, 0,0,1,0, -p[0],-p[1],-p[2],1});
    }
    skin["inverseBindMatrices"]=glb.floats(bind,16,false,0);
    skin["joints"]=children;
    root["nodes"].at(1)["children"]=std::move(children);
    glb.add("skins",std::move(skin));
    glb.add("scenes",Json::object({{"nodes",Json::array({0,1})}}));
    if (!sigma) addClip(glb,a,info);
    detail["DOWNFORCE"]=std::move(info);
    mesh["extras"]=std::move(detail);
    glb.add("meshes",std::move(mesh));
    return glb;
}

Archive bake(const Container& glb) {
    const auto& root=glb.root;
    check(root["meshes"].size()==1 && root["skins"].size()==1,"Choose one DOWNFORCE character.");
    const auto& mesh=root["meshes"].at(0);
    const auto& info=mesh["extras"]["DOWNFORCE"];
    const bool sigma=info["kind"].as_string()=="driver";
    check(info["schema"].as_string()=="downforce-rig-1" && (sigma || info["kind"].as_string()=="grid") &&
          mesh["primitives"].size()==1,"Unsupported character schema.");
    const auto& part=mesh["primitives"].at(0);
    check(part.value("mode",4)==4,"The character must be triangulated.");
    const auto& attr=part["attributes"];
    const auto n=glb.count(integer(attr["POSITION"]));
    const auto count=glb.count(integer(part["indices"]));
    const std::size_t stride=sigma?8:10;
    check(n && n<=(sigma?65535u:300000u) && count && !(count%3) && count<=(sigma?2000000u:3000000u),
          "Unexpected rig dimensions.");
    Archive result;
    Floats data(n*stride);
    auto attribute=[&](const Json& fields,const char* name,int size) {
        return glb.values(integer(fields[name]),n,size);
    };
    scatter(data,stride,0,attribute(attr,"POSITION",3),3,true);
    scatter(data,stride,3,attribute(attr,"NORMAL",3),3,true);
    auto indices=glb.unsignedValues(integer(part["indices"]),count,1);
    check(std::ranges::max(indices)<n,"Triangle refers to a missing vertex.");
    result["joints"]=Array::make<std::uint8_t>({n,4},bytes(glb.unsignedValues(integer(attr["JOINTS_0"]),n,4)));
    result["weights"]=Array::make<float>({n,4},attribute(attr,"WEIGHTS_0",4));
    const auto& rig=root["skins"].at(0);
    const auto joints=rig["joints"].size();
    check(joints && joints<=32,"Invalid number of skin joints.");
    if (sigma) {
        check(joints==driverBones.size(),"Only the Wren 07 skeleton can drive the seated animation.");
        const auto& mat=root["materials"].at(integer(part["material"]));
        const int texture=integer(mat["pbrMetallicRoughness"]["baseColorTexture"]["index"]);
        const auto& image=root["images"].at(integer(root["textures"].at(texture)["source"]));
        check(image["mimeType"].as_string()=="image/png" && !image.contains("uri"),"Use an embedded PNG atlas.");
        result["rgb"]=decodeTexture(glb.bytes(integer(image["bufferView"])));
        std::vector<std::uint16_t> local;
        local.reserve(count);
        for (auto v:indices) local.push_back(static_cast<std::uint16_t>(v));
        result["indices"]=Array::make<std::uint16_t>({count},local);
        result["face_end"]=Array::number(info["faceEnd"].get<std::int64_t>());
        result["body_start"]=Array::number(info["bodyStart"].get<std::int64_t>());
        scatter(data,stride,6,attribute(attr,"TEXCOORD_0",2),2);
        std::vector<std::string> names;
        Floats offsets;
        for (const auto& ref:rig["joints"].as_array()) {
            const auto& joint=root["nodes"].at(integer(ref));
            names.push_back(joint["name"].as_string());
            const auto& t=joint["translation"].as_array();
            check(t.size()==3 && !joint.contains("matrix") && !joint.contains("rotation") && !joint.contains("scale"),
                  "Keep driver pivots as unrotated bind points.");
            offsets.insert(offsets.end(),{float(t[0].as_number()),-float(t[2].as_number()),float(t[1].as_number())});
        }
        result["pivots"]=Array::make<float>({joints,3},offsets);
        result["names"]=Array::strings({joints},names);
    } else {
        auto rgb=attribute(attr,"COLOR_0",3);
        float scale=float(info["paintScale"].as_number());
        check(scale>=1 && scale<=128,"Invalid vertex colour scale.");
        for (auto& c:rgb) {
            check(c>=0 && c<=1,"Grid paint channels must be between zero and one.");
            c*=scale;
        }
        scatter(data,stride,6,rgb,3);
        scatter(data,stride,9,attribute(attr,"_DF_SURFACE",1),1);
        result["indices"]=Array::make<unsigned>({count/3,3},indices);
        Bytes regions;
        for (float v:attribute(attr,"_DF_REGION",1)) {
            check(v>=0 && v<10 && v==std::floor(v),"Invalid grid cast region.");
            regions.push_back(static_cast<std::uint8_t>(v));
        }
        result["group"]=Array::make<std::uint8_t>({n},regions);
        Floats fibres(n*4),blink(n*6),response(n*18);
        scatter(fibres,4,0,attribute(attr,"_DF_STRAND",4),4,true);
        const auto& targets=part["targets"];
        check(targets.is_array() && targets.size()==4,"Retain the four character morph targets.");
        for (int i=0;i<4;++i) {
            auto& output=i?response:blink;
            scatter(output,i?18:6,i?6*(i-1):0,attribute(targets.at(i),"POSITION",3),3,true);
            scatter(output,i?18:6,i?6*(i-1)+3:3,attribute(targets.at(i),"NORMAL",3),3,true);
        }
        result["strand"]=half(fibres,{n,4});
        result["blink"]=Array::make<float>({n,6},blink);
        result["morph"]=half(response,{n,3,6});
        bakeClip(glb,info,result);
    }
    result["vertices"]=Array::make<float>({n,stride},data);
    (void)validate(result);
    return result;
}
} // namespace df::rig
