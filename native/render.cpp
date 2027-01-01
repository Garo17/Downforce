#include "assets.hpp"
#include "adelaide_driver.hpp"
#include "circuit_period.hpp"
#include "adelaide_body.hpp"
#include "adelaide_audience.hpp"
#include "adelaide_visitors.hpp"
#include "cockpit.hpp"
#include "world_effects.hpp"
#include "track_effects.hpp"
#include "adelaide_visor.hpp"
#include "axle_gear.hpp"
#include "live.hpp"
#include "drive_ui_aircraft.hpp"
#include "grid_walk.hpp"
#include "adelaide_wall.hpp"
#include "adelaide_photo.hpp"
#include <map>
#include <utility>
#include "hud.hpp"
#include "world.hpp"
#include "personnel.hpp"
#include "scene_worker.hpp"
#include "supersampling.hpp"

namespace df {
using namespace graphics;
namespace {
struct Crowd {
    using Seat=adelaide::AudienceSeat;
    using Instance=adelaide::AudienceInstance;
    struct Batch {
        Mesh mesh;
        GLuint instances = 0;
    };
    struct Block {
        std::array<float,6> bounds;
        std::vector<std::size_t> members;
    };
    std::array<Batch,128> groups;
    // Each pass owns its CPU lists. Keep the original seat and model order
    // independent of which worker finishes first.
    using Lists=std::array<std::vector<Instance>,128>;
    Lists visible,shadows,reflections;
    std::vector<Seat> seats;
    std::vector<bool> garageExtras;
    std::vector<Block> blocks;
    adelaide::AudienceMotion motion;
    void load(Reader& in,const std::array<float,4>& pit,const Terrain& ground,
              const std::filesystem::path& data)
    {
        static_assert(sizeof(Seat) == 18*4 && sizeof(Instance) == 31*4);
        for (unsigned j=in.count(128); j; --j) {
            auto& b = groups[in.count(127)];
            b.mesh.load(in);
            Reader::require(b.mesh.indexed);
            GenBuffers(1,&b.instances);
            BindBuffer(arrayBuffer,b.instances);
            constexpr std::array widths{4,4,4,4,3,3,3,4},offsets{0,4,8,12,18,21,24,27};
            for (int i=0; i<8; ++i) {
                attribute(i+4,widths[i],31,offsets[i]);
                VertexAttribDivisor(i+4,1);
            }
        }
        seats = in.array<Seat>(in.count(200000));
        for (auto& s : seats) {
            for (auto index : {s.model,s.silhouette})
                Reader::require(index>=0 && index<128 && groups[int(index)].instances);
        }
        // The packed audience also includes standing garage extras.
        // Keep those in unassigned bays and on the upper viewing deck.
        std::map<std::pair<int,int>,std::size_t> partition;
        for (std::size_t i=0;i<seats.size();++i) {
            const auto& seat=seats[i];
            const auto x=seat.origin.x-pit[0],y=seat.origin.y-pit[1];
            const auto along=x*pit[2]+y*pit[3],depth=y*pit[2]-x*pit[3];
            const bool bay=depth>=19 && depth<=23 && along>=-184 && along<=-9 &&
                seat.origin.z<=ground.sample(seat.origin.x,seat.origin.y)+2;
            garageExtras.push_back(bay && std::ranges::any_of(personnel::garageDoors,[&](const personnel::Doors& d){
                return std::abs(along-d.front)<2.5 || std::abs(along-d.rear)<2.5;
            }));
            const auto& p=seat.origin;
            const auto [it,added]=partition.try_emplace({int(std::floor(p.x/24)),int(std::floor(p.y/24))},blocks.size());
            if (added) blocks.push_back({{p.x,p.y,p.z,p.x,p.y,p.z},{}});
            auto& block=blocks[it->second];
            block.members.push_back(i);
            auto& b=block.bounds;
            b={std::min(b[0],p.x),std::min(b[1],p.y),std::min(b[2],p.z),
               std::max(b[3],p.x),std::max(b[4],p.y),std::max(b[5],p.z)};
        }
        motion.load(data/"grandstand-motion.json",seats);
    }
    void collect(Lists& lists,const Camera* cam,float width,bool demo,Vec origin={},float span=0) const
    {
        for (auto& list:lists) list.clear();
        const auto collect=[&](std::size_t i,bool inAisle) {
            if (demo && garageExtras[i]) return;
            Instance member;
            if (!motion.position(i,seats[i],inAisle,member)) return;
            const auto& s=member.seat;
            const auto delta=s.origin-origin;
            const float d=cam?cam->distance(s.origin):std::sqrt(delta.dot(delta));
            const float projected=width*.5f*s.scale;
            if (cam ? d<-3 || projected<2.5f*d || !cam->sphere(s.origin,3):
                d>span+4) return;
            bool distant=(cam?projected<18*d:d>32) && s.look[1]<0 && s.look[1]!=-6;
            if (!distant) motion.attention(i,member);
            lists[int(distant ? s.silhouette:s.model)].push_back(member);
        };
        for (const auto& block:blocks) {
            const auto& b=block.bounds;
            if (cam) {
                if (!cam->visible({b[0]-3,b[1]-3,b[2]-3,b[3]+3,b[4]+3,b[5]+3})) continue;
            } else {
                const auto delta=origin-Vec{std::clamp(origin.x,b[0],b[3]),std::clamp(origin.y,b[1],b[4]),
                    std::clamp(origin.z,b[2],b[5])};
                if (delta.dot(delta)>(span+4)*(span+4)) continue;
            }
            for (auto i:block.members) collect(i,false);
        }
        for (auto i:motion.inAisles()) collect(i,true);
    }
    void draw(const Lists& lists) const
    {
        for (std::size_t i=0;i<groups.size();++i) {
            const auto& list=lists[i];
            if (list.empty()) continue;
            const auto& b=groups[i];
            BindVertexArray(b.mesh.vao);
            BindBuffer(arrayBuffer,b.instances);
            BufferData(arrayBuffer,list.size()*sizeof(Instance),list.data(),streamDraw);
            DrawElementsInstanced(GL_TRIANGLES,b.mesh.count,GL_UNSIGNED_INT,nullptr,GLsizei(list.size()));
        }
    }
};

struct Part {
    Matrix local;
    Mesh mesh;
};
struct Model {
    Team team;
    std::vector<Part> parts;
    adelaide_driver::Body shell;
    void load(Reader& in,int number)
    {
        team.name=in.text();
        team.base=in.read<unsigned>();
        team.trim=in.read<unsigned>();
        parts.resize(in.count(20));
        Reader::require(parts.size()>=6);
        for (auto& part : parts) {
            part.local=in.read<Matrix>();
            if (&part==parts.data()) {
                part.mesh.load(in,[&](const auto& values,unsigned stride){shell.shape.load(values,stride,number);});
                Reader::require(!part.mesh.indexed);
            } else part.mesh.load(in);
        }
    }
};

Matrix sunCamera(Vec p, Vec sun, float span)
{
    float k=2/span, x=sun.x/sun.z, y=sun.y/sun.z;
    return {{{k,0,-k*x,-k*(p.x-x*p.z)}, {0,k,-k*y,-k*(p.y-y*p.z)},
             {0,0,-.025f,p.z*.025f}, {0,0,0,1}}};
}

adelaide_driver::Gesture driverGesture(Frame race,const View& view,std::size_t seat)
{
    using namespace adelaide_driver;
    const auto& car=race.cars[seat];
    const bool sigma=car.number==7;
    if (car.retired) return {};
    if (race.simulation) {
        if (const auto* live=race.simulation->live();live && live->entries.at(seat).health.lost) return {};
    }
    if (const auto t=float(car.driverMotion.visor.phase);t>0 && (!sigma || view.helmet)) {
        const auto neck=aroundNeck(car.driverMotion.head,sigma);
        return tearoff(transform(neck,tabs[sigma?2:1])+neck.axis(3),t);
    }
    if (sigma && view.startDelay && view.gridTime>=2.8)
        return gesture(Gesture::stall,float(view.gridTime-2.8),2.8f);
    if (!race.simulation) return {};
    const auto& vehicle=race.simulation->vehicle(seat);
    const auto speed=std::abs(car.speed);
    if (vehicle.engine.state.clutch.stalled && speed<2)
        return gesture(Gesture::stall,float(1.5-vehicle.engine.state.clutch.restart),1.5f);
    const auto protest=race.elapsed-car.driverMotion.lastProtest-.23;
    const bool win=car.finished && car.position==1;
    if (!win && !(protest>0 && protest<1.65 && speed>2.5 && speed<67 && !car.touching)) return {};
    const auto& f=vehicle.forces;
    const auto load=std::max({std::abs(f.lateralG)/.95,std::max(0.,-f.longitudinalG)/.85,std::abs(car.steer)/.21});
    const float strength=adelaide::ease(float((1-load)/.42));
    return win ? gesture(Gesture::victory,float(race.elapsed-race.simulation->finishTime(seat)),2.75f,strength)
               : gesture(Gesture::protest,float(protest),1.65f,strength);
}
} // namespace

struct Renderer::Data {
    std::vector<Node> nodes;
    Terrain terrain;
    std::vector<Vec> probes;
    Vec sun;
    Matrix streetLight;
    Matrix projection;
    std::unique_ptr<Land> land;
    std::vector<Node> japanNodes;
    bool japanPhotos=false;
    Surface patches;
    Fleet fleet;
    BroadcastAircraft aircraft;
    double flightClock=0;
    bool aircraftPending=false,aircraftAlongside=false;
    bool historic=false;
    Program scene, sky, hills, city, depth, audienceDepth;
    enum Map { grass, permanent, coverage, posters, noise, surrounds, paving, leaves, logos,
               canopy, flags, detail, driver, reflections, tread, grime, mapCount };
    Texture textures[mapCount], blank, moving;
    GLuint shadowBuffer = 0, emptyVao = 0;
    static constexpr int resolution=2048;
    Mesh horizon, skyline, ground, scenery;
    Mesh pitWall, signals[3];
    unsigned rostrumVertices=0;
    Matrix gantry;
    Cockpit cockpit;
    adelaide_driver::Sigma sigma;
    adelaide::GridWalk gridWalk;
    adelaide::PitWall commandWall;
    adelaide::Press press;
    std::string_view channel;
    std::array<float,4> microphone{};
    WeatherEffects weather;
    TrackEffects tracks;
    adelaide_driver::Films films;
    Crowd crowd;
    adelaide::Visitors visitors;
    std::array<Model,26> models;
    std::array<Matrix,26> chassis;
    Hud hud;
    SceneTarget output;
    SceneWorker audienceWorker{2},staffWorker{3};
    int appliedLevel=-1;
    void updateAnisotropy(const Texture& texture) const {
        if (!texture.id || output.filtering<2) return;
        texture.bind(0);
        glTexParameterf(texture.target,0x84FE,float(output.filtering));
    }
    void updateTextures() {
        if (appliedLevel==output.level) return;
        static const auto supported=int(maximumAnisotropy());
        output.filtering=std::min(supported,presets.at(output.level).filter);
        for (int i=0;i<mapCount;++i) if (i!=permanent) updateAnisotropy(textures[i]);
        if (land) {updateAnisotropy(land->grass);updateAnisotropy(land->coverage);}
        if (output.filtering>1) {
            textures[grass].bind(0);
            float actual=0;glGetTexParameterfv(textures[grass].target,0x84fe,&actual);
            output.filtering=int(actual);
        }
        appliedLevel=output.level;
    }

    Data(Reader& in,const std::filesystem::path& pack)
        : nodes(in.array<Node>(in.count(100000))), terrain(in), fleet(pack.parent_path()/"data"),
          gridWalk(pack.parent_path()/"data"), visitors(pack.parent_path()/"data")
    {
        static_assert(sizeof(Vec)==12 && sizeof(Node)==20);
        Reader::require(nodes.size()>=3);
        auto pitFrame=in.read<std::array<float,4>>();
        auto boxes=in.read<Vec>();
        auto layout=in.read<std::array<float,4>>();
        auto border=in.read<float>();
        sun=in.read<Vec>();
        auto sunlight=in.read<Matrix>(); // already column major
        streetLight=sunlight;
        probes=in.array<Vec>(in.count(4096));
        Reader::require(!probes.empty());
        std::array<std::string,8> sources;
        for (auto& s:sources) s=in.text();
        auto source = [&](int i) { return sources[i].c_str(); };
        axle_gear::augment(sources[0],true);
        axle_gear::augment(sources[7],false);
        scene.id=program(source(0),source(1));
        sky.id=program(source(2),source(3));
        hills.id=program(source(4),source(5));
        city.id=program(source(4),source(6));
        depth.id=program(source(7),"#version 330\nvoid main(){}");
        audienceDepth.id=program(source(0),"#version 330\nvoid main(){}");
        for (Program p : {scene,sky,hills,city}) {
            p.use();
            p.set("brightness",1.f);
            p.set("direction",sun);
            p.set("adelaide",1);
            p.set("perspective",1);
            p.set("turbulence",8);
            Uniform2f(p.location("wind"),1,0);
        }
        hills.use();
        hills.set("hills",1);
        scene.use();
        const char* samplers[] = {"grass","permanent","moving","coverage","film","reflection",
            "rubber","posters","turbulence","surrounds","paving","sprays","decals","canopy",
            "deposits","fan_flags"};
        for (int i=0; i<16; ++i) scene.set(samplers[i],i);
        scene.set("season89",1);
        scene.set("has_canopy",1);
        scene.set("border",border);
        scene.set("pitBoxes",boxes);
        Uniform2f(scene.location("extent"),terrain.extentX,terrain.extentY);
        Uniform4fv(scene.location("pitFrame"),1,pitFrame.data());
        Uniform4fv(scene.location("pavingLayout"),1,layout.data());
        UniformMatrix4fv(scene.location("sun_static"),1,GL_FALSE,sunlight.m[0]);
        // An unmarked track uses one empty tile for the entire circuit.
        scene.set("rubberLayout",Vec{std::max(terrain.extentX,terrain.extentY)+1,1,0});
        GenVertexArrays(1,&emptyVao);
        glPixelStorei(GL_UNPACK_ALIGNMENT,1);
        for (auto& tex:textures) tex.load(in);
        blank.create();
        unsigned char empty[]={255,255};
        glTexImage2D(GL_TEXTURE_2D,0,0x8229,2,1,0,GL_RED,GL_UNSIGNED_BYTE,empty);
        setFilter(GL_TEXTURE_2D,false,false,false);
        moving.create();
        moving.shadow(resolution,resolution,nullptr);
        setFilter(GL_TEXTURE_2D,false,false,false);
        GenFramebuffers(1,&shadowBuffer);
        BindFramebuffer(framebuffer,shadowBuffer);
        FramebufferTexture2D(framebuffer,depthAttachment,GL_TEXTURE_2D,moving.id,0);
        glDrawBuffer(GL_NONE);
        glReadBuffer(GL_NONE);
        if (CheckFramebufferStatus(framebuffer)!=complete)
            throw gl::Error("Cannot create the moving shadow map.");
        BindFramebuffer(framebuffer,0);
        horizon.load(in); skyline.load(in); ground.load(in); scenery.load(in);
        crowd.load(in,pitFrame,terrain,pack.parent_path()/"data");
        for (int i=0;i<int(models.size());++i) models[i].load(in,i+7);
        hud.load(in,nodes);
        // Existing packs concatenate all pit-wall stations and then the
        // garage staff. Retain the latter while replacing the former with
        // active stations. The dividing aisle is clear of both sets.
        pitWall.load(in,[&](const auto& vertices,unsigned stride) {
            const unsigned count=unsigned(vertices.size()/stride);
            Reader::require(count%3==0);
            bool garage=false;
            for (unsigned i=0;i<count;i+=3) {
                float lateral=0;
                for (unsigned v=i;v<i+3;++v) {
                    lateral-=(vertices[v*stride]-pitFrame[0])*pitFrame[3];
                    lateral+=(vertices[v*stride+1]-pitFrame[1])*pitFrame[2];
                }
                if (lateral>3*13.f) garage=true;
                else if (garage) {rostrumVertices=0;return;}
                else rostrumVertices=i+3;
            }
        });
        if (pitWall.indexed) rostrumVertices=0;
        gantry=in.read<Matrix>(); // column major, like the baked sun projection
        for (auto& signal:signals) signal.load(in);
        cockpit.load(in,sunlight);
        Reader::require(in.read<std::array<char,4>>() == std::array{'E','N','D','!'});
        sigma.load(pack);
        check("Renderer startup");
    }

    void environment(const Car& car)
    {
        // Blend the nearest two precomputed street reflections along the lap.
        float sample=float(car.trackDistance)*float(probes.size())/float(nodes.size());
        size_t i=size_t(std::max(0.f,sample)) % probes.size(), j=(i+1)%probes.size();
        Vec a=probes[i], b=probes[j];
        float pair[]={a.x,a.y,a.z,float(i), b.x,b.y,b.z,float(j), sample-floorf(sample),1,0,0};
        Uniform4fv(scene.location("probes"),3,pair);
    }

    void cars(Frame race, const View& view, const Camera* cam, Vec origin, float span)
    {
        const Program& shader=cam ? scene:depth;
        if (historic) {
            fleet.draw(shader,race,view,chassis,cam,origin,span);
            return;
        }
        GLint model=shader.location("model");
        GLint finish=scene.location("carFinish");
        for (size_t i=0; i<race.cars.size(); ++i) {
            const Car& c=race.cars[i];
            if (!fleet.visible(i)) continue;
            const auto& body=chassis[i];
            Vec p=body.axis(3), delta=p-origin;
            bool followed=int(i)==view.focus;
            if (cam) {
                if (followed && view.lens==Lens::rear) continue;
                if (!cam->sphere(p,3) || cam->distance(p)>620) continue;
                environment(c);
                const auto& g=c.driverMotion.grime;
                Uniform4f(scene.location("grime"),float(g.left),float(g.right),float(g.rubber),float(g.wheels));
                scene.set("grimeSeed",float(c.number));
                scene.set("discSpeed",float(c.speed));
            } else if (delta.dot(delta)>span*span) continue;
            const auto& parts=models[c.number-7].parts;
            const bool isSigma=c.number==7,skinned=isSigma && bool(sigma);
            const bool occupied=!fleet.vacant(i),onboard=cam && followed && view.lens==Lens::cockpit;
            for (size_t j=0; j<parts.size(); ++j) {
                if (j+1==parts.size()) {
                    fleet.drawAxles(shader,i,body,cam!=nullptr);
                    continue;
                }
                bool wheel=j>=1 && j<=4;
                const bool head=j==parts.size()-2;
                const bool suit=isSigma && j==5;
                // Keep the exterior rig in the shadow pass. The cockpit uses
                // a separate near plane and hand meshes against the dashboard.
                if ((head || suit) && (!occupied || onboard)) continue;
                auto local=parts[j].local;
                Matrix m;
                if (wheel) {
                    if (!fleet.packedWheel(i,int(j)-1)) continue;
                    if (cam) fleet.tread(scene,i,int(j)-1);
                    m=fleet.wheel(i,int(j)-1);
                } else {
                    if (head) local=adelaide_driver::aroundNeck(c.driverMotion.head,isSigma)*local;
                    if (isSigma && j==6) local=adelaide_driver::wheelTurn(adelaide_driver::rimAngle(c))*local;
                    m=body*local;
                }
                UniformMatrix4fv(model,1,GL_TRUE,m.m[0]);
                if (cam) Uniform1i(finish,j==0 ? 3 : wheel ? 2:1);
                if (j==0) models[c.number-7].shell.draw(parts[j].mesh,model,m,c,fleet.damage(i),
                                                       driverGesture(race,view,i),occupied);
                else if (skinned && suit) sigma.body();
                else if (skinned && head) sigma.head(view.helmet);
                else parts[j].mesh.draw();
            }
        }
        if (cam) Uniform1i(finish,0);
        fleet.draw(shader,race,view,chassis,cam,origin,span);
    }

    void visor(Frame race,const View& view,const Camera& cam)
    {
        if (!view.helmet || historic || !sigma) return;
        for (size_t i=0;i<race.cars.size();++i) {
            const auto& car=race.cars[i];
            if (car.number!=7 || !fleet.visible(i) || fleet.vacant(i)) continue;
            if (int(i)==view.focus && (view.lens==Lens::cockpit || view.lens==Lens::rear)) return;
            const auto& body=chassis[i];
            if (!cam.sphere(body.axis(3),3) || cam.distance(body.axis(3))>160) return;
            environment(car);
            scene.set("surface",7);
            scene.set("model",body*adelaide_driver::aroundNeck(car.driverMotion.head,true));
            glEnable(GL_BLEND); glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
            glDepthMask(GL_FALSE);
            sigma.visor();
            glDepthMask(GL_TRUE); glDisable(GL_BLEND);
            scene.set("surface",2);
            return;
        }
    }

    void draw(Frame race,View view,int w,int h,bool mirror,bool flight,GLuint destination=0,
              const Camera* photograph=nullptr)
    {
        if (w<=0 || h<=0 || race.cars.empty()) return;
        if (race.cars.size()>chassis.size() || size_t(view.focus)>=race.cars.size())
            throw std::invalid_argument("Unknown camera subject.");
        const auto& car=race.cars[view.focus];
        const auto* sim=race.simulation;
        const auto* climate=sim?sim->environment():nullptr;
        auto circuit=sim && sim->settings().track ? sim->settings().track->circuit:nullptr;
        bool street=!circuit || circuit->adelaide;
        Vec gridOrigin{};
        const bool staffed=street || (circuit && circuit->originalSuzuka());
        auto& field=street?terrain:land->terrain;
        const auto& survey=street?nodes:japanNodes;
        const auto ceremony=staffed && !mirror && view.gridTime>=0
            ? adelaide::gridCamera(race,view,field,float(w)/h,&gridOrigin) : std::optional<Camera>{};
        Vec wallOrigin{};
        const auto wallCamera=staffed && !mirror && !photograph && race.wall && race.wall->feed
            ? commandWall.camera(race,view,field,survey,float(w)/h,&wallOrigin) : std::optional<Camera>{};
        if (ceremony || wallCamera) {
            view.lens=Lens::trackside;
            view.hud=false;
        }
        if (!mirror) {
            // The race and terrain stay read-only throughout this draw. Fleet
            // samples the marshals and service crews and uploads car geometry
            // while the workers animate the grandstands, visitors and pit wall.
            SceneWorker::Job audience(audienceWorker,street,[&]{
                crowd.motion.prepare(race,terrain);
                visitors.pose(race,terrain);
            });
            SceneWorker::Job staff(staffWorker,staffed,[&]{
                commandWall.pose(race,view,field,survey);
            });
            glDisable(GL_SCISSOR_TEST);
            glDisable(GL_BLEND);glDepthMask(GL_TRUE);glEnable(GL_DEPTH_TEST);
            historic=sim && !sim->vehicle(0).setup.df89 && race.cars.size()<=6;
            fleet.pose(race,view,field,chassis,historic);
            if (!street) tracks.sample(race,land->terrain);
            for (auto& carModel:models) carModel.shell.dirty=true;
            if (!historic && sigma) for (size_t i=0;i<race.cars.size();++i) {
                if (race.cars[i].number==7 && fleet.visible(i) && !fleet.vacant(i))
                    sigma.pose(race.cars[i],race.elapsed,view.helmet,driverGesture(race,view,i));
            }
            if (flight) aircraft.follow(race,view.focus,street?terrain:land->terrain,flightClock);
            staff.finish();
            audience.finish();
            if (view.lens==Lens::cockpit) {
                auto back=view;
                back.lens=Lens::rear;back.hud=false;back.left=back.bottom=0;
                draw(race,back,Cockpit::rearWidth,Cockpit::rearHeight,true,flight);
            }
        }
        std::array<float,104> positions{};
        for (size_t i=0;i<race.cars.size();i++) {
            auto& c=race.cars[i];
            positions[i*4]=float(c.x);positions[i*4+1]=float(c.y);
            positions[i*4+2]=float(std::cos(c.heading));positions[i*4+3]=float(std::sin(c.heading));
        }
        Vec origin=ceremony?gridOrigin:chassis[view.focus].axis(3);
        auto cam=ceremony?*ceremony:flight && view.lens==Lens::helicopter?aircraft.camera(race,view,float(w)/h,aircraftAlongside):
            cameraFor(race,view,field,chassis[view.focus],float(w)/h,mirror);
        if (photograph) cam=*photograph;
        else if (!mirror) {
            channel={};
            if (view.lens==Lens::freeCamera) {
                origin=cam.eye+cam.forward*26.f;
                origin.z=field.sample(origin.x,origin.y);
            } else if (auto assigned=fleet.intervention(float(w)/h,origin,channel)) cam=*assigned;
            if (wallCamera) {
                cam=*wallCamera;
                origin=wallOrigin;
                channel=adelaide::wallTitle(adelaide::wallShot(race,view));
            }
            projection=cam.matrix;
            microphone={cam.eye.x,cam.eye.y,cam.eye.z,std::atan2(cam.forward.y,cam.forward.x)};
        }
        bool perspective=view.lens!=Lens::broadcast && view.lens!=Lens::overhead;
        float span=(view.lens==Lens::aerial || view.lens==Lens::helicopter || view.lens==Lens::overhead ||
                    view.lens==Lens::broadcast || view.lens==Lens::freeCamera)?104.f:52.f;
        // A cockpit's rear view has just drawn the same local shadow casters.
        // An intervention camera can move the origin away from the car.
        const auto focus=chassis[view.focus].axis(3);
        const bool reuseShadows=!mirror && view.lens==Lens::cockpit &&
            origin.x==focus.x && origin.y==focus.y && origin.z==focus.z;
        SceneWorker::Job shadow(staffWorker,street && !reuseShadows,[&]{
            crowd.collect(crowd.shadows,nullptr,0,bool(race.researchRace),origin,span);
        });
        SceneWorker::Job audience(audienceWorker,street,[&]{
            crowd.collect(crowd.visible,&cam,float(w),bool(race.researchRace));
        });
        float rain=0,grey=0,film=0,brightness=1,wx=1,wy=0;
        Vec direction=sun;
        if (climate) {
            rain=float(climate->rainAt(car.x,car.y));
            grey=std::clamp(float(.86*rain+.38*climate->rain+.22*climate->water),0.f,1.f);
            wx=float(climate->wind[0]);wy=float(climate->wind[1]);
            brightness=float(climate->brightness);
            if (!street && climate->sun[2]>.01) direction={float(climate->sun[0]),float(climate->sun[1]),1};
            if (climate->wet || climate->peak>0 || climate->water>0 || climate->rain>0 || rain>0) {
                auto [nx,ny]=climate->waterSize();
                film=float(climate->scale()/std::max({1,nx,ny}));
            }
        }
        const float weatherTime=float(race.elapsed-(race.meeting?race.meeting->countdown()*tickSeconds:0.));
        auto conditions=[&](const Program& p) {
            p.set("perspective",int(perspective));
            const int round=street?0:circuit->period?circuit->period->round:circuit->suzuka()?15:0;
            // Circuits with measured or authored horizons supply their
            // own skyline. Keep the procedural hills for custom maps.
            p.set("adelaide",int(street || (p.id==sky.id && round)));
            if (p.id==scene.id) {
                p.set("circuitRound",round);
                if (round) p.set("surveyLength",float(circuit->baseRoute().size()));
            }
            p.set("direction",direction);
            p.set("brightness",brightness);
            Uniform2f(p.location("wind"),wx,wy);
            Uniform4f(p.location("storm"),grey,rain,film,weatherTime);
        };
        if (!street) land->shadows(depth,direction);
        Matrix light=sunCamera({roundf(origin.x),roundf(origin.y),origin.z},direction,span);
        glEnable(GL_DEPTH_TEST);
        BindFramebuffer(framebuffer,shadowBuffer);
        const bool gridFigures=ceremony && !view.gridClean;
        if (gridFigures) gridWalk.pose(race,view,field,cam,direction);
        glViewport(0,0,resolution,resolution);
        glClear(GL_DEPTH_BUFFER_BIT);
        depth.use();depth.set("camera",light);depth.set("articulated",0);
        cars(race,view,nullptr,origin,span);
        if (staffed) commandWall.draw(depth,nullptr,origin,span);
        if (staffed && !race.researchRace) press.draw(depth,nullptr,origin,span,false);
        if (gridFigures) gridWalk.draw(depth);
        if (street) {
            visitors.draw(depth,nullptr,origin,span);
            audienceDepth.use();conditions(audienceDepth);
            audienceDepth.set("audience",1);
            audienceDepth.set("camera",light);
            crowd.motion.wake(audienceDepth);
            shadow.finish();
            crowd.draw(crowd.shadows);
        }
        BindFramebuffer(framebuffer,mirror?cockpit.rearBuffer():destination);
        glViewport(view.left,view.bottom,w,h);
        glScissor(view.left,view.bottom,w,h);
        glEnable(GL_SCISSOR_TEST);
        glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
        glDisable(GL_DEPTH_TEST);
        textures[noise].bind(8);
        sky.use();conditions(sky);
        sky.set("eye_position",cam.eye);
        UniformMatrix3fv(sky.location("rays"),1,GL_FALSE,cam.rays);
        BindVertexArray(emptyVao);glDrawArrays(GL_TRIANGLES,0,3);
        glEnable(GL_DEPTH_TEST);
        if (street) for (Program program:{hills,city}) {
            program.use();conditions(program);
            program.set("eye",cam.eye);
            program.set("camera",cam.matrix);
            if (program.id==hills.id) {horizon.draw(cam,4);glClear(GL_DEPTH_BUFFER_BIT);}
            else skyline.draw(cam);
        }
        scene.use();conditions(scene);
        if (street) crowd.motion.wake(scene);
        patches.bind(scene,climate,sim?sim->ticks():0);
        if (street) {
            textures[grass].bind(0);textures[permanent].bind(1);textures[coverage].bind(3);
            UniformMatrix4fv(scene.location("sun_static"),1,GL_FALSE,streetLight.m[0]);
        } else {
            land->grass.bind(0);land->permanent.bind(1);land->coverage.bind(3);
            scene.set("sun_static",land->light);
        }
        moving.bind(2);blank.bind(6);textures[posters].bind(7);
        textures[surrounds].bind(9);textures[paving].bind(10);textures[leaves].bind(11);
        textures[logos].bind(12);textures[canopy].bind(13);textures[flags].bind(15);
        if (!street || historic) {
            std::array<float,12> zero{};
            Uniform4fv(scene.location("probes"),3,zero.data());
        }
        scene.set("has_canopy",int(street));
        scene.set("season89",int(!historic));
        Uniform2f(scene.location("extent"),field.extentX,field.extentY);
        scene.set("camera",cam.matrix);scene.set("sun_cars",light);
        scene.set("body_bias",historic ? 0.f:span/(resolution*80));
        scene.set("eye_position",cam.eye);
        // A free camera has no followed car. Disable the foreground
        // cutaway ray that would punch holes through the garage walls.
        scene.set("to_eye",view.lens==Lens::freeCamera?Vec{}:cam.forward*-1);
        Uniform2f(scene.location("focus"),origin.x,origin.y);scene.set("focus_z",origin.z);
        scene.set("entries",int(race.cars.size()));
        Uniform4fv(scene.location("chassis"),GLsizei(race.cars.size()),positions.data());
        scene.set("model",Matrix{});
        scene.set("has_mirror",0);
        if (film>0 && !mirror && (ceremony || view.lens==Lens::cockpit || view.lens==Lens::chase)) {
            auto reflected=weather.reflection(scene,cam,race,view.focus);
            if (street) {
                SceneWorker::Job reflection(staffWorker,true,[&]{
                    crowd.collect(crowd.reflections,&reflected,640,bool(race.researchRace));
                });
                scenery.draw(reflected);
                reflection.finish();
                scene.set("audience",1);crowd.draw(crowd.reflections);scene.set("audience",0);
                if (!race.researchRace || !commandWall.active())
                    pitWall.draw(reflected,6,commandWall.active()?rostrumVertices:0);
                UniformMatrix4fv(scene.location("model"),1,GL_FALSE,gantry.m[0]);
                signals[view.phase==Phase::lights?1:race.elapsed>0 && race.elapsed<8?2:0].draw();
            } else {
                land->drawFixtures(reflected);
                if (land->lettering.id) textures[posters].bind(7);
            }
            textures[grime].bind(6);
            cars(race,view,&reflected,origin,span);
            if (staffed) {
                scene.set("surface",5);
                commandWall.draw(scene,&reflected,origin,span);
                if (!race.researchRace) press.draw(scene,&reflected,origin,span,false);
                if (street) visitors.draw(scene,&reflected,origin,span);
                scene.set("surface",2);
            }
            if (gridFigures) gridWalk.draw(scene);
            weather.surface(scene,cam,view,w,h,destination);
        }
        tracks.bindSurface(scene);
        scene.set("surface",0);
        if (street) ground.draw(cam);else land->drawGround(cam);
        scene.set("surface",1);
        if (street) {
            scenery.draw(cam);
            audience.finish();
            scene.set("audience",1);crowd.draw(crowd.visible);scene.set("audience",0);
            scene.set("surface",5);
            if (!race.researchRace || !commandWall.active())
                pitWall.draw(cam,6,commandWall.active()?rostrumVertices:0);
            UniformMatrix4fv(scene.location("model"),1,GL_FALSE,gantry.m[0]);
            signals[view.phase==Phase::lights ? 1 : race.elapsed>0 && race.elapsed<8 ? 2:0].draw();
        } else {
            land->drawFixtures(cam);
            if (land->lettering.id) textures[posters].bind(7);
        }
        scene.set("surface",2);
        textures[detail].bind(0);textures[tread].bind(3);textures[grime].bind(6);
        textures[reflections].bind(9);textures[driver].bind(12);
        cars(race,view,&cam,origin,span);
        if (staffed || gridFigures) {
            scene.set("surface",5);
            if (staffed) commandWall.draw(scene,&cam,origin,span);
            if (staffed && !race.researchRace) press.draw(scene,&cam,origin,span,!photograph);
            if (street) visitors.draw(scene,&cam,origin,span);
            if (gridFigures) gridWalk.draw(scene);
            scene.set("surface",2);
        }
        visor(race,view,cam);
        if (flight && view.lens!=Lens::overhead && (view.lens!=Lens::helicopter || aircraftAlongside)) aircraft.draw(scene,cam);
        films.draw(race,view,cam,fleet,chassis,brightness,historic);
        tracks.draw(cam,fleet.suppression(),emptyVao);
        if (film>0) weather.draw(cam,race,fleet,view,rain,weatherTime,w,h,emptyVao);
        if (view.lens==Lens::cockpit) {
            const auto* vehicle=sim ? &sim->vehicle(view.focus):nullptr;
            const bool pedals=view.pedals>0 && (vehicle ? vehicle->engine.spec.year==1989:!historic);
            const auto& team=models[car.number-7].team;
            if (!historic && (!pedals || view.pedals!=2))
                cockpit.draw(car,team,chassis[view.focus],direction,depth,
                             street?textures[permanent]:static_cast<const Texture&>(land->permanent),
                             textures[detail],vehicle,driverGesture(race,view,view.focus),brightness,1-.48f*grey,
                             w,h,view.left,view.bottom,destination);
            if (pedals)
                cockpit.drawPedals(car,team,vehicle,textures[detail],!historic && car.number==7,
                                   view.pedals,brightness,view.left,view.bottom,w,h);
        }
        glDisable(GL_DEPTH_TEST);
        if (view.lens==Lens::cockpit && !view.pedals && (historic || car.number!=7 || view.helmet))
            films.cockpit(car,brightness,emptyVao);
        if (view.hud) hud.draw(race,view,models[car.number-7].team,w,h);
        glDisable(GL_SCISSOR_TEST);
        check("Frame");
    }
};

Renderer::Renderer(const std::filesystem::path& path)
{
    Reader in(path);
    data=std::make_unique<Data>(in,path);
}
Renderer::~Renderer()=default;
const std::vector<Node>& Renderer::route() const { return data->nodes; }
const std::vector<Node>& Renderer::photoRoute() const {return data->japanPhotos?data->japanNodes:data->nodes;}
const Team& Renderer::entry(int number) const { return data->models.at(number-7).team; }
std::string_view Renderer::cameraTitle() const {return data->channel;}
std::array<float,4> Renderer::microphone() const {return data->microphone;}
adelaide::Press& Renderer::press() {return data->press;}
unsigned Renderer::rearImage() const {return data->cockpit.rearTexture().id;}
unsigned Renderer::adelaideGroundImage() const {return data->textures[Data::grass].id;}
std::array<float,3> Renderer::project(int car,float lift) const {
    Vec p=data->chassis.at(car).axis(3);p.z+=lift;
    if (!data->fleet.visible(size_t(car))) return {0,0,-1};
    return projectWorld(p.x,p.y,p.z);
}
std::array<float,3> Renderer::projectWorld(float x,float y,float z) const {
    auto q=[&](int i){auto& row=data->projection.m[i];return row[0]*x+row[1]*y+row[2]*z+row[3];};
    float w=q(3);if (w<=0) return {0,0,-1};
    return {.5f+.5f*q(0)/w,.5f-.5f*q(1)/w,w};
}
void Renderer::prepareAircraft(double raceClock,bool alongside) {
    data->flightClock=raceClock;data->aircraftAlongside=alongside;data->aircraftPending=true;
}
std::optional<std::array<float,3>> Renderer::aircraftPosition(const Race& race) const {
    if (!data->aircraft.following(race)) return {};
    const auto p=data->aircraft.location();
    return std::array{p.x,p.y,p.z};
}
void Renderer::graphicsSettings(int quality,int crew) {
    if (quality<0 || quality>=int(presets.size()) || crew<0 || crew>=int(pitOutfits.size()))
        throw std::invalid_argument("Unknown display preference.");
    data->output.level=quality;
    data->fleet.pitOutfit(crew);
}
std::array<int,4> Renderer::rasterSettings() const {return data->output.settings();}
void Renderer::draw(Frame race, const View& view, int w, int h) {
    const bool flight=std::exchange(data->aircraftPending,false);
    if (w<1 || h<1 || race.cars.empty()) return;
    auto local=view;
    int rw=w,rh=h;
    data->updateTextures();
    auto destination=data->output.prepare(rw,rh);
    if (destination) local.left=local.bottom=0;
    try {
        const auto* simulation=race.simulation;
        const auto* road=simulation && simulation->settings().track?
                         simulation->settings().track->circuit.get():nullptr;
        // Both the grid walk and photographers need this track's terrain
        // before the first camera is chosen, including on the loading frame.
        const bool street=!road || road->adelaide;
        data->japanPhotos=road && road->originalSuzuka();
        if (!street && (!data->land || data->land->course.get()!=road || data->land->cars!=int(race.cars.size()))) {
            data->land.reset();data->patches.reset();
            data->land=std::make_unique<Land>(simulation->settings().track->circuit,int(race.cars.size()));
            data->updateAnisotropy(data->land->grass);data->updateAnisotropy(data->land->coverage);
            data->japanNodes=data->japanPhotos?road->nodes():std::vector<Node>{};
        }
        if (street) data->tracks.sample(race,data->terrain);
        if ((street || data->japanPhotos) && !race.researchRace && view.lens!=Lens::inspection) {
            auto& press=data->press;
            for (const auto& shot:press.advance(race,view,street?data->terrain:data->land->terrain,photoRoute())) {
                press.develop(shot,[&](const Camera& lens,std::size_t focus,unsigned film) {
                    auto photo=local;
                    photo.focus=int(focus);
                    photo.lens=Lens::trackside;
                    photo.left=photo.bottom=0;
                    photo.gridTime=-1;
                    photo.hud=false;
                    data->draw(race,photo,adelaide::photoWidth,adelaide::photoHeight,false,false,film,&lens);
                });
            }
        }
        data->draw(race,local,rw,rh,false,flight,destination);
        if (destination) data->output.present(view.left,view.bottom,w,h,data->emptyVao);
    } catch (...) {
        gl::BindFramebuffer(gl::framebuffer,0);
        glDisable(GL_SCISSOR_TEST);
        throw;
    }
}
} // namespace df
