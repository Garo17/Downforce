#include "rig_glb.hpp"
#include "export.hpp"
#include "pit_crew_art.hpp"
#include "personnel_internal.hpp"

#include <fstream>

namespace df::rig {
namespace {
using namespace personnel::detail;
using Vertex=coachwork::Vertex;

struct Pack {
    asset_export::Index chunks;
    std::ifstream in;
    explicit Pack(const fs::path& path):chunks(asset_export::inspect(path)),in(path,std::ios::binary) {}
    template<class T> std::vector<T> read(const std::string& name) {
        const auto chunk=std::ranges::find(chunks,name,&asset_export::Chunk::name);
        check(chunk!=chunks.end() && chunk->size%sizeof(T)==0,"Missing or invalid Wren mesh in Adelaide.dfpack.");
        std::vector<T> values(std::size_t(chunk->size/sizeof(T)));
        in.seekg(std::streamoff(chunk->offset));
        if (!values.empty())
            in.read(reinterpret_cast<char*>(values.data()),std::streamsize(chunk->size));
        check(bool(in),"Could not read Wren mesh.");
        return values;
    }
    Matrix transform(const std::string& name) {
        const auto values=read<float>(name+".pose");
        check(values.size()==16,"Wrong chassis part transform.");
        Matrix matrix;
        std::memcpy(matrix.m,values.data(),sizeof(matrix.m));
        return matrix;
    }
};

float linear(float v)
{
    v=std::clamp(v,0.f,1.f);
    return v<=.04045f?v/12.92f:std::pow((v+.055f)/1.055f,2.4f);
}

struct Scene {
    Container file;
    struct Track {
        int node;
        std::vector<RigidPose> samples;
    };
    std::vector<Track> tracks;
    std::vector<int> children;
    Scene() {
        file.root.as_object().erase("skins");
        file.add("materials",Json::object({{"name","Pit box materials"},{"doubleSided",true},
            {"pbrMetallicRoughness",Json::object({{"metallicFactor",0},{"roughnessFactor",.68}})}}));
    }

    int mesh(std::string_view name,std::span<const Vertex> data,std::span<const unsigned> elements={}) {
        check(!data.empty() && (elements.empty()?data.size()%3==0:elements.size()%3==0),
              "Pit artwork needs triangle meshes.");
        Floats positions,normals,colours;
        for (const auto& v:data) {
            positions.insert(positions.end(),v.position.begin(),v.position.end());
            normals.insert(normals.end(),v.normal.begin(),v.normal.end());
            for (float value:v.colour) colours.push_back(linear(value));
        }
        auto primitive=Json::object({{"attributes",Json::object({{"POSITION",file.floats(positions,3,true)},
            {"NORMAL",file.floats(normals,3)},{"COLOR_0",file.floats(colours,3)}})},{"material",0}});
        if (!elements.empty()) {
            check(std::ranges::max(elements)<data.size(),"Wren mesh index is outside the vertex buffer.");
            primitive["indices"]=file.integers<unsigned>(elements,1,faces);
        }
        return file.add("meshes",Json::object({{"name",std::string(name)},
            {"primitives",Json::array({std::move(primitive)})}}));
    }

    std::size_t node(std::string name,int meshId) {
        const int id=file.add("nodes",Json::object({{"name",std::move(name)},{"mesh",meshId}}));
        children.push_back(id);
        tracks.push_back({id,{}});
        return tracks.size()-1;
    }
    void pose(std::size_t id,const Matrix& transform) {
        auto& samples=tracks.at(id).samples;
        auto pose=separate(transform);
        if (!samples.empty()) {
            float dot=0;
            for (int j=0;j<4;++j) dot+=samples.back().rotation[j]*pose.rotation[j];
            if (dot<0) for (auto& component:pose.rotation) component=-component;
        }
        samples.push_back(pose);
    }

    Container finish(unsigned frames) {
        Json samplers=Json::array(),channels=Json::array();
        Floats times;
        for (unsigned f=0;f<frames;++f) times.push_back(float(f)/60.f);
        const auto time=frames>1?file.floats(times,1,true,0):0;
        for (const auto& track:tracks) {
            check(track.samples.size()==frames,"A pit stop part disappeared from the clip.");
            auto& node=file.root["nodes"].at(track.node);
            const auto add=[&](const char* path,auto field) {
                const auto& value=track.samples.front().*field;
                node[path]=Json::array();
                for (float v:value) node[path].push_back(v);
                if (std::ranges::all_of(track.samples,[&](const auto& p){return p.*field==value;})) return;
                Floats values;
                for (const auto& p:track.samples) values.insert(values.end(),(p.*field).begin(),(p.*field).end());
                channels.push_back(Json::object({{"sampler",samplers.size()},
                    {"target",Json::object({{"node",track.node},{"path",path}})}}));
                samplers.push_back(Json::object({{"input",time},{"output",file.floats(values,int(value.size()),false,0)},
                    {"interpolation","LINEAR"}}));
            };
            add("translation",&RigidPose::position);
            add("rotation",&RigidPose::rotation);
            add("scale",&RigidPose::scale);
        }
        auto nodes=Json::array();
        for (int id:children) nodes.push_back(id);
        const auto root=file.add("nodes",Json::object({{"name","Adelaide pit box"},{"children",std::move(nodes)},
            {"rotation",Json::array({-.70710678,0.,0.,.70710678})}}));
        file.add("scenes",Json::object({{"nodes",Json::array({root})}}));
        if (channels.size())
            file.root["animations"]=Json::array({Json::object({{"name","Wren slick-to-wet pit stop"},
                {"channels",std::move(channels)},{"samplers",std::move(samplers)}})});
        return std::move(file);
    }
};

std::string_view partName(personnel::Part part)
{
    using P=personnel::Part;
    switch (part) {
    case P::shoe:return "Boot";
    case P::shin:return "Shin";
    case P::thigh:return "Thigh";
    case P::torso:return "Torso";
    case P::head:return "Head";
    case P::upperArm:return "Upper arm";
    case P::forearm:return "Forearm";
    case P::glove:return "Glove";
    case P::lollipop:return "Release paddle";
    case P::wheelGun:return "Wheel gun";
    case P::socket:return "Wheel socket";
    case P::airHose:return "Pneumatic hose";
    case P::jack:return "Jack";
    case P::jackHandle:return "Jack handle";
    default:return "Crew equipment";
    }
}

std::vector<Vertex> wren(const npz::Archive& source) {
    const auto& model=source.at("vertices");
    const auto points=model.values<float>();
    const auto& map=source.at("rgb");
    const auto colour=map.values<std::uint8_t>();
    const auto indices=source.at("indices").values<std::uint16_t>();
    check(model.shape.size()==2 && model.shape[1]==8 && map.shape.size()==3 && map.shape[2]==3 &&
          map.shape[0] && map.shape[1],"Invalid Wren driver atlas.");
    std::vector<Vertex> result;
    for (auto i:indices) {
        check(i<model.shape[0],"Invalid Wren driver vertex.");
        const auto* p=points.data()+8*i;
        const auto u=std::size_t(std::clamp(double(p[6])*map.shape[1],0.,double(map.shape[1]-1)));
        const auto v=std::size_t(std::clamp(double(p[7])*map.shape[0],0.,double(map.shape[0]-1)));
        const auto* rgb=colour.data()+3*(u+v*map.shape[1]);
        result.push_back({{p[0],p[1],p[2]},{p[3],p[4],p[5]},
                          {rgb[0]/255.f,rgb[1]/255.f,rgb[2]/255.f},.1f});
    }
    return result;
}
} // namespace

Container buildPitArtwork(const fs::path& game,int outfit,bool animated)
{
    check(outfit>=0 && outfit<=3,"Unknown pit crew outfit.");
    Scene scene;
    personnel::Kit kit;
    if (!outfit) kit.loadGarage(game/"data");
    const Circuit studio;
    const Race race({{0,0,0,6,6},{60,0,0,6,6},{60,60,0,6,6},{0,60,0,6,6}},1,0);
    personnel::PitArtwork frame;
    std::vector<std::pair<std::size_t,Matrix>> car;
    std::array<std::size_t,8> wheels{};
    std::array<std::size_t,4> locks{};
    std::array<std::size_t,2> traffic{};
    std::array<Matrix,2> trafficBody{};
    std::optional<std::size_t> apron;
    if (animated) {
        Pack pack(game/"Adelaide.dfpack");
        for (const auto& [key,name]:{std::pair{"car.7.0","DF-89 chassis"},
                                   std::pair{"car.7.6","Steering wheel"}}) {
            const auto mesh=scene.mesh(name,pack.read<Vertex>(std::string(key)+".vertices"),
                                      pack.read<unsigned>(std::string(key)+".indices"));
            car.emplace_back(scene.node(name,mesh),pack.transform(key));
        }
        auto spec=coachwork::Spec{};
        spec.df89=true;
        const auto driver=wren(npz::read(game/"data"/"sigma_1989.npz"));
        car.emplace_back(scene.node("Wren 07",scene.mesh("Seated driver",driver)),Matrix{});
        const auto suspension=coachwork::suspension(spec,coachwork::restAxles(),true);
        car.emplace_back(scene.node("Suspension",scene.mesh("Suspension",suspension.vertices)),Matrix{});
        constexpr std::string_view corners[]{"Front left","Front right","Rear left","Rear right"};
        for (int i=0;i<4;++i) for (int fresh=0;fresh<2;++fresh) {
            const auto name=std::string(corners[i])+(fresh?" wet":" slick");
            const auto tyre=coachwork::wheel(spec,i,fresh!=0,false,false,true);
            wheels[i*2+fresh]=scene.node(name,scene.mesh(name,tyre.vertices));
        }
        Builder nut;
        nut.rod(xyz(0,-.018),xyz(0,.018),.045,0xCF9D51,6,.65,true);
        const auto nutMesh=scene.mesh("Centre-lock nut",nut.data);
        for (int i=0;i<4;++i) locks[i]=scene.node(std::string(corners[i])+" centre lock",nutMesh);
        for (int i=0;i<2;++i) {
            const auto key=i?"car.11.0":"car.9.0";
            const auto name="Passing DF-89 "+std::to_string(9+2*i);
            std::vector<Vertex> geometry;
            const auto bodyVertices=pack.read<Vertex>(std::string(key)+".vertices");
            const auto index=pack.read<unsigned>(std::string(key)+".indices");
            for (auto j:index) geometry.push_back(bodyVertices.at(j));
            for (int corner=0;corner<4;++corner) {
                const auto tyre=coachwork::wheel(spec,corner);
                personnel::append(geometry,tyre.vertices,
                    at(xyz(tyre.pivot[0],tyre.pivot[1],tyre.pivot[2])));
            }
            traffic[i]=scene.node(name,scene.mesh(name,geometry));
            trafficBody[i]=pack.transform(key);
        }
        Builder ground;
        ground.box(xyz(0,0,-.052),xyz(120,16,.10),0x71706A);
        for (int side:{-1,1}) ground.box(xyz(0,side*2.7,0),xyz(6,.048,.006),0xF0ECE1);
        ground.box(xyz(2.7,0,0),xyz(.048,5.4,.006),0xF0ECE1);
        for (int i=-3;i<=3;++i) {
            ground.box(xyz(4.7*i,5.4,1.54),xyz(.20,.50,3.08),0xA9A698);
            ground.box(xyz(4.7*i,6.9,2.96),xyz(4.72,3.1,.24),0xA9A698);
        }
        apron=scene.node("Pit apron and garage fronts",scene.mesh("Pit apron and garage fronts",ground.data));
    }

    std::map<personnel::Model,int> geometry;
    std::vector<std::pair<personnel::Model,std::size_t>> crew;
    const unsigned frames=animated?901:1;
    for (unsigned i=0;i<frames;++i) {
        personnel::samplePitArtwork(race,studio,animated?double(i)/60-4:3.45,outfit,frame);
        if (!i) {
            std::map<std::string_view,unsigned> numbered;
            for (const auto& instance:frame.crew.instances) {
                const auto label=partName(instance.mesh.part);
                auto [mesh,insert]=geometry.try_emplace(instance.mesh);
                if (insert) mesh->second=scene.mesh(label,kit.vertices(instance.mesh));
                auto name=std::string(label)+" "+std::to_string(++numbered[label]);
                crew.emplace_back(instance.mesh,scene.node(std::move(name),mesh->second));
            }
        }
        check(crew.size()==frame.crew.instances.size(),"Pit crew topology changed during the clip.");
        for (std::size_t j=0;j<crew.size();++j) {
            const auto& instance=frame.crew.instances[j];
            check(crew[j].first==instance.mesh,"Pit crew order changed during the clip.");
            scene.pose(crew[j].second,instance.model);
        }
        if (animated) {
            for (const auto& [node,local]:car) scene.pose(node,frame.body*local);
            for (std::size_t j=0;j<wheels.size();++j) scene.pose(wheels[j],frame.wheels[j]);
            const double seconds=double(i)/60;
            for (int j=0;j<2;++j)
                scene.pose(traffic[j],at(xyz((seconds-(j?10.8:4.7))*16,-5.7))*trafficBody[j]);
            auto socket=frame.crew.instances.begin();
            for (int corner=0;corner<4;++corner) {
                const auto ax=frame.wheels[2*corner+(seconds>=7.5?1:0)];
                const auto lip=point(ax,xyz(0,(corner%2?1:-1)*(corner<2?.15:.20),0));
                const auto carry=ease(seconds,4.78,5.55)*(1-ease(seconds,8.37,9.47));
                socket=std::find_if(socket,frame.crew.instances.end(),[](const auto& part){return part.mesh.part==personnel::Part::socket;});
                const auto tool=socket==frame.crew.instances.end()?at(lip,corner%2?pi:0):socket++->model;
                auto nut=tool;
                nut.move(blend(lip,origin(tool),carry));
                scene.pose(locks[corner],nut);
            }
            scene.pose(*apron,Matrix{});
        }
    }
    return scene.finish(frames);
}
} // namespace df::rig
