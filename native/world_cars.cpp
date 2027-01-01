#include "world.hpp"
#include "adelaide_pit_boards.hpp"
#include "adelaide_response.hpp"
#include "axle_gear.hpp"
#include "personnel.hpp"
#include "pit_service_art.hpp"
#include "five_race.hpp"
#include "live.hpp"
#include <numbers>
#include <tuple>
#include <map>

namespace df::graphics {
namespace {
using PartId=coachwork::Part;
using Skirt=coachwork::Skirt;
int wingIndex(PartId part) {return part==PartId::frontWing?0:part==PartId::rearWing?1:-1;}
struct Component {
    PartId id;
    Vec centre,axis;
    Geometry mesh;
    Matrix pose;
};
struct Corner {
    Matrix pose;
    bool packed=false,absent=false,loose=false;
    Matrix flying;
    Geometry mesh;
    int key=-1;
    std::array<float,16> tread{};
};
struct CarModel {
    bool shown=false,empty=false;
    coachwork::Spec spec;
    coachwork::Damage crush;
    bool built=false;
    std::vector<Component> parts;
    Corner corners[4];
    Geometry gear;
    std::array<Geometry,2> wingSpares;
    std::array<personnel::WingBounds,2> wingBounds;
    std::array<personnel::WingService,2> wingService;
    axle_gear::Pose axlePose;
    bool exposed=false;
    int missing=-1;
    void rebuild(const coachwork::Spec& s,const coachwork::Damage& damage) {
        auto identity=[](const coachwork::Spec& p) {
            return std::tie(p.year,p.number,p.paint,p.pigment,p.wingStage,p.frontWing,p.rearWing,p.skirt,
                            p.sponsors,p.vacant,p.paddles,p.manualLever,p.df89);
        };
        auto severity=[](const coachwork::Damage& d) {
            return std::tie(d.front,d.rear,d.frontWing,d.rearWing,d.frontPanelLost,d.rearPanelLost);
        };
        if (built && identity(s)==identity(spec) && severity(crush)==severity(damage)) return;
        parts.clear();wingBounds={};spec=s;crush=damage;built=true;
        if (s.df89) return;
        for (auto& mesh:coachwork::build(s)) {
            Component part{mesh.part,asVec(mesh.pivot),asVec(mesh.axis),{},{}};
            if (const int wing=wingIndex(mesh.part);wing>=0) {
                const auto used=coachwork::damaged(mesh,damage);
                wingBounds[wing]=personnel::wingBounds(mesh.vertices,used.vertices,wing==0);
                if (wing==0?damage.frontWing:damage.rearWing) wingSpares[wing].upload(mesh.vertices);
                part.mesh.upload(used.vertices);
            }
            else if (mesh.part==PartId::chassis)
                part.mesh.upload(coachwork::damaged(mesh,damage).vertices);
            else part.mesh.upload(mesh.vertices);
            parts.push_back(std::move(part));
        }
    }
};
coachwork::Damage injury(const Health* h) {
    if (!h) return {};
    auto level=[&](Work index,bool wing=false) {
        const std::string& why=h->cause[unsigned(index)];
        double amount=(*h)[index];
        int value=wing ? (amount>=1?3:amount>=.38?2:amount>0?1:0) :
            why.ends_with("impact") ? (amount>=.38?2:amount>=.10?1:0) : (amount>=.33?1:0);
        return why.starts_with("Left")?-value:value;
    };
    return {level(Work::front),level(Work::rear),level(Work::frontWing,true),level(Work::rearWing,true),
            h->detached.test(unsigned(Work::front)),h->detached.test(unsigned(Work::rear))};
}
Matrix hinge(Vec axis,float angle,Vec pivot) {
    if (axis.dot(axis)<.01f) return Matrix{};
    axis=unit(axis);
    float x=axis.x,y=axis.y,z=axis.z,c=std::cos(angle),s=std::sin(angle),k=1-c;
    Matrix m={{{c+x*x*k,x*y*k-z*s,x*z*k+y*s,0},{y*x*k+z*s,c+y*y*k,y*z*k-x*s,0},
               {z*x*k-y*s,z*y*k+x*s,c+z*z*k,0},{0,0,0,1}}};
    return about(m,pivot);
}
float surface(const Terrain& t,const Circuit* course,float x,float y,float z) {
    if (course && !course->decks.empty()) for (auto& bridge:course->decks) {
        auto p=bridge.local(x,y);
        if (std::abs(p.x)>bridge.extent() || std::abs(p.y)>bridge.halfWidth+.3) continue;
        float deck=float(bridge.elevation(p.x));
        if (std::abs(deck-z)<std::abs(t.sample(x,y)-z)+.25f) return deck;
    }
    return t.sample(x,y);
}
Matrix rolling(const WheelLoss& loss,const Terrain& ground,const Circuit* circuit,bool df89,double elapsed) {
    double age=std::max(0.,loss.age(elapsed));
    auto p=loss.position(age);double dist=(p-loss.origin).length();
    double angle=loss.heading;
    if (dist>0) angle+=std::min(1.,age*2)*std::remainder(std::atan2(loss.velocity.y,loss.velocity.x)-angle,2*std::numbers::pi);
    double t=std::clamp((age-2.5)/4,0.,1.);t=t*t*(3-2*t);
    double lean=(loss.corner%2?1:-1)*(t*std::numbers::pi*.5+(1-t)*.17*std::sin(age*10)*std::min(1.,age*3));
    double rim=loss.radius()*std::cos(lean),edge=coachwork::tyreHalfWidth(loss.corner<2,df89)*std::abs(std::sin(lean));
    Matrix m=Matrix::rotate(float(angle),0,float(lean))*Matrix::rotate(0,float(loss.spin+dist/loss.radius()));
    float z=surface(ground,circuit,float(p.x),float(p.y),float(loss.z));
    m.move({float(p.x),float(p.y),z+float(loss.height(age)+std::max(rim+.65*edge,.935*rim+edge))});
    return m;
}
void poseCar(Frame frame,size_t i,CarModel& model,const Terrain& terrain,Matrix& body,const personnel::Load* load,bool historic) {
    const auto& car=frame.cars[i];
    const auto* sim=frame.simulation;
    const auto* rig=sim?&sim->vehicle(i):nullptr;
    const auto* live=sim?sim->live():nullptr;
    const auto* health=live?&live->entries.at(i).health:nullptr;
    const auto* c=sim && sim->settings().track?sim->settings().track->circuit.get():nullptr;
    coachwork::Spec spec;
    spec.df89=!historic;spec.number=car.number;spec.vacant=model.empty;
    if (rig) {
        const auto& setup=rig->setup;
        spec.year=setup.spec.year;spec.wingStage=setup.wing.stage;
        spec.frontWing=setup.wing.front;spec.rearWing=setup.wing.rear;
        const auto skirt=setup.floor.skirt();
        spec.skirt=skirt=="Flexible"?Skirt::flexible:skirt=="Sliding"?Skirt::sliding:skirt=="Fixed"?Skirt::fixed:Skirt::none;
        spec.paddles=setup.engine.gearbox?setup.engine.gearbox->paddles:spec.year>=1991;
        spec.manualLever=spec.year>=1989 && !spec.paddles;
    }
    if (historic && frame.meeting) {
        const auto& entry=frame.meeting->spec().grid.at(i);
        if (i<2 && frame.sponsors) spec.sponsors=*frame.sponsors;
        auto& p=entry.paint;
        if (p[0] || p[1] || p[2]) spec.pigment=std::uint32_t(p[0]*65536+p[1]*256+p[2]);
    }
    const auto damage=injury(health);model.rebuild(spec,damage);
    bool service=false;
    float raised=0;
    double tyrePhase=-1;
    if (frame.meeting && i<frame.meeting->pits().visits.size()) {
        const auto& stop=frame.meeting->pits().visits[i];
        if (stop && stop->phase==PitVisit::Phase::service) {
            service=true;
            if (stop->stop.compound && stop->jam.decision!=Jam::Decision::release) {
                raised=.084f*std::min(1.f,float(std::min(stop->progress,1.-stop->progress)*10.));
                tyrePhase=stop->progress;
            }
        }
    }
    const auto* study=frame.researchRace;
    if (study && study->pit(int(i)).phase==research::PitPhase::service) {
        service=true;
        const auto progress=study->service(int(i)).phase(study->pit(int(i)).timer);
        raised=.084f*std::clamp(float(std::min(progress,1.-progress)*10.),0.f,1.f);
        tyrePhase=progress;
    }
    const auto jack=axle_gear::Service::at(tyrePhase);
    if (!historic) {
        raised=jack.lift;
        service=jack.exposed;
        model.exposed=jack.exposed;
    }
    float heading=float(car.heading),x=float(car.x),y=float(car.y);
    float z=surface(terrain,c,x,y,float(car.z));
    float forward=std::cos(heading),lateral=std::sin(heading);
    auto level=[&](float a,float b) {return surface(terrain,c,x+forward*a-lateral*b,y+lateral*a+forward*b,z);};
    float height[4];
    for (int j=0;j<4;j++) height[j]=level(float(wheelLongitudinal[j]),float(wheelLateral[j]));
    float slope=std::atan((height[0]+height[1]-height[2]-height[3])/4.9f);
    float bank=std::atan((height[1]+height[3]-height[0]-height[2])/2.88f*std::cos(slope));
    float heave=0,restPitch=0,restRoll=0;
    if (rig && rig->wheels.setup.suspension.active) {
        const auto& s=rig->wheels.state.suspension;
        restPitch=float(s.pitch);restRoll=float(s.rollAngle);
        heave=float(((s.frontHeight*1.03+s.rearHeight*1.42)/2.45-(spec.skirt==Skirt::none?40:32))*.001);
    } else if (rig && spec.skirt!=Skirt::none) heave=float((rig->tunnel.gap-32)*.001);
    float k=std::min(1.f,std::abs(float(car.speed)))*(historic?1.f:.26f);
    float pitch=std::lerp(slope+restPitch,float(car.pitch),k);
    float roll=std::lerp(bank+restRoll,float(car.roll),k);
    int missing=health && health->lost?health->lost->corner:-1;
    model.missing=missing;
    int flat=health?health->puncture:-1;
    if (rig && flat<0) for (int j=0;j<4;j++) if (rig->wheels.state.tyres[j].punctured) {flat=j;break;}
    int corner=missing>=0?missing:flat;
    if (corner>=0) {
        const float contact=historic?1.f:jack.load;
        roll+=(corner%2?-.041f:.041f)*(missing>=0?1.1f:1)*contact;
        pitch+=(corner<2?-.022f:.022f)*(missing>=0?.32f:1)*contact;
    }
    constexpr float cg=.32f;
    body=Matrix::rotate(heading,-pitch,roll);
    body.move(Vec{x,y,z+cg+raised}+body.axis(2)*(heave-cg));
    if (load) {body=Matrix::rotate(float(load->heading),0);body.move(load->origin);}
    bool wet=rig && rig->wheels.setup.tyres.compound==TyreCompound::wet;
    std::array<coachwork::Axle,4> axles;
    for (int j=0;j<4;j++) {
        auto& slot=model.corners[j];
        bool front=j<2,collapsed=j==flat;
        slot.absent=missing==j;slot.loose=slot.absent && health->lost->active(frame.elapsed);
        if (slot.loose) slot.flying=rolling(*health->lost,terrain,c,spec.df89,frame.elapsed);
        if (!historic && service) {
            const auto turn=study?study->service(int(i)).cornerPhase(j,study->pit(int(i)).timer):tyrePhase;
            slot.absent=slot.absent || axle_gear::Service::offHub(turn);
        }
        float a=float(wheelLongitudinal[j]),b=float(wheelLateral[j]),radius=front?.306f:.344f;
        float width=coachwork::tyreHalfWidth(front,spec.df89);
        const auto* contact=rig?&rig->forces.contacts[j]:nullptr;
        int bend=front?damage.front:damage.rear;
        if (b*bend<=0) bend=0;
        float camber=(j%2?-1.f:1.f)*(contact?float(contact->camber):0)+bend*.16f;
        float steering=float(sim?car.wheelAngles[j]:(front?car.steer:0))+bend*.14f;
        float spin=float(sim?car.rotation[j]:car.spin);
        float rest=radius*std::cos(camber),edge=width*std::abs(std::sin(camber));
        float support=collapsed ? rest*.67f+1.15f*edge-.004f : std::max(rest+(wet?.65f:.64f)*edge,rest*.99f+.81f*edge);
        float drop=0;
        const auto* tyre=rig?&rig->wheels.state.tyres[j]:nullptr;
        if (rig && !collapsed && !bend && !load && (historic?!service:missing!=j)) {
            float force=sim->ticks()?float(contact->load):float(rig->mass()*9.81*(front?1.03:1.42)/4.9);
            drop=std::clamp(force/(front?82000.f:102000.f)*(1-.12f*float(tyre->shape)),0.f,.038f);
            if (!historic) drop*=jack.load;
        }
        float grade=std::atan((level(a+.21f,b)-level(a-.21f,b))/.42f);
        float incline=std::atan((level(a,b+.21f)-level(a,b-.21f))/.42f*std::cos(grade));
        Matrix ground=Matrix::rotate(heading,-grade,incline);
        Matrix hub=ground*Matrix::rotate(steering,0,camber);
        hub.move(Vec{x+forward*a-lateral*b,y+lateral*a+forward*b,height[j]+raised}+ground.axis(2)*(support-drop));
        if (load) {
            Matrix local=Matrix::rotate(steering,0,camber);
            local.move({a,b,support});hub=body*local;
        }
        auto& axle=axles[j];
        axle=axle_gear::relative(body,hub,spin,float(car.brakeGlow[j]));
        slot.pose=hub*Matrix::rotate(0,spin);
        if (drop>0) {
            float scale=std::cos(camber)/(1+std::sin(camber));
            auto& row=slot.pose.m[3];
            row[0]=-std::sin(spin)*scale;row[1]=std::cos(spin)*scale;row[2]=-support;row[3]=drop;
        }
        if (axle.brakeGlow>.004f) slot.pose.m[3][3]=std::fmod(slot.pose.m[3][3],1.f)+1+std::round(axle.brakeGlow*128);
        slot.tread={};
        if (tyre) for (int strip=0;strip<3;strip++) {
            auto& tread=tyre->tread[strip];
            slot.tread[strip]=float(tread.wear);slot.tread[strip+4]=float(tread.grain);slot.tread[strip+8]=float(tread.blister);
        }
        slot.tread[3]=tyre?float(tyre->spot):0;slot.tread[7]=float(car.pickup[j]);
        slot.tread[12]=radius;slot.tread[13]=(j%2?1.f:-1.f)/width;slot.tread[14]=float(car.number*4+j);
        slot.tread[15]=std::any_of(slot.tread.begin(),slot.tread.begin()+12,[](float a0){return a0!=0;})?1.f:0.f;
        bool hot=axle.brakeGlow>.44f;
        slot.packed=spec.df89 && !(wet || collapsed || service || slot.absent);
        if (slot.packed) continue;
        const bool loose=slot.loose && !historic;
        const bool rimOpen=service && !loose;
        const bool treadWet=loose?health->lost->wet:wet;
        const bool treadFlat=collapsed && !loose;
        int key=spec.number*64+32*int(spec.df89)+16*rimOpen+8*hot+4*treadWet+2*treadFlat;
        if (slot.key!=key) {
            auto wheel=coachwork::wheel(spec,j,treadWet,treadFlat,hot,rimOpen);
            slot.mesh.upload(wheel.vertices);slot.key=key;
        }
    }
    if (!historic) {
        model.axlePose=axle_gear::Pose(axles);
        return;
    }
    auto shell=coachwork::suspension(spec,axles,service);
    model.gear.upload(shell.vertices,true);
    float steer=float(car.rim);
    for (auto& part:model.parts) {
        Matrix rotation;
        if (part.id==PartId::steering) rotation=hinge(part.axis,steer,part.centre);
        if (part.id==PartId::helmet) {
            float gaze=std::clamp(float(car.steer)*1.6f,-.34f,.34f);
            rotation=about(Matrix::rotate(gaze,float(-car.brake*.075),-.45f*roll),part.centre);
        }
        if (part.id==PartId::armLeft || part.id==PartId::armRight)
            rotation=about(Matrix::rotate(0,std::clamp(steer,-1.2f,1.2f)*(part.id==PartId::armLeft?.22f:-.22f)),part.centre);
        part.pose=body*rotation;
    }
}
} // namespace

struct Fleet::Cache {
    adelaide::Response response;
    std::array<CarModel,26> models;
    axle_gear::Shell axles;
    std::unique_ptr<personnel::Kit> kit;
    std::filesystem::path data;
    personnel::Frame people;
    personnel::PitBoards boards;
    int pitStyle=0;
    std::map<personnel::Model,Geometry> outfit;
    Geometry flags;
    Vertices sheets;
    bool classic=false;
};
Fleet::Fleet(std::filesystem::path data):cache(std::make_unique<Cache>()){cache->data=std::move(data);}
Fleet::~Fleet()=default;
bool Fleet::visible(size_t seat) const {return cache->models[seat].shown;}
bool Fleet::vacant(size_t seat) const {return cache->models[seat].empty;}
const coachwork::Damage& Fleet::damage(size_t seat) const {return cache->models[seat].crush;}
std::span<const personnel::Suppression> Fleet::suppression() const {return cache->people.suppression;}
bool Fleet::packedWheel(size_t seat,int corner) const {return cache->models[seat].corners[corner].packed;}
const Matrix& Fleet::wheel(size_t seat,int corner) const {return cache->models[seat].corners[corner].pose;}
void Fleet::drawAxles(const Program& shader,size_t seat,const Matrix& body,bool lit) {
    const auto& model=cache->models[seat];
    cache->axles.draw(shader,body,model.axlePose,model.spec.number,model.exposed,model.missing,lit);
}
void Fleet::tread(const Program& shader,size_t i,int j) const {
    UniformMatrix4fv(shader.location("tyreState"),1,GL_FALSE,cache->models[i].corners[j].tread.data());
}
void Fleet::pitOutfit(int choice) {cache->pitStyle=choice;}
std::optional<Camera> Fleet::intervention(float aspect,Vec& origin,std::string_view& label) const {
    if (cache->response.label.empty()) return {};
    label=cache->response.label;
    return cache->response.camera(aspect,origin);
}
void Fleet::pose(Frame frame,const View& view,const Terrain& ground,std::span<Matrix> bases,bool historic) {
    cache->classic=historic;
    auto sim=frame.simulation;
    auto live=sim?sim->live():nullptr;
    auto& people=cache->people;
    people.clear();
    cache->response={};
    personnel::View region;
    personnel::Floor floor=[&](double x,double y){return ground.sample(float(x),float(y));};
    if (sim) {
        auto& f=frame.cars[view.focus];
        region={Vec{float(f.x),float(f.y),float(f.z)},view.wide?320.:200.,true};
        if (view.lens==Lens::freeCamera) {
            const auto& p=view.freeCamera;
            region.eye=Vec{float(p.x),float(p.y),float(p.z)};
        }
        if (view.lens==Lens::control || view.lens==Lens::incident) region.eye.reset();
        if (live) personnel::sample(*sim,*live,frame.elapsed,people,floor,region);
        region.pitStyle=cache->pitStyle;
        if (frame.researchRace) personnel::samplePit(*frame.researchRace,people,floor,region);
        if (frame.meeting) personnel::samplePit(*sim,frame.meeting->pits(),frame.elapsed,people,floor,region);
        cache->boards.sample(*sim,frame.elapsed,frame.meeting!=nullptr,people,floor,region);
        if (live && !frame.researchRace && sim->settings().track && sim->settings().track->circuit &&
            sim->settings().track->circuit->hasResponders() && (frame.cars.size()==26 || frame.meeting)) {
            personnel::detail::Scene stage(*sim,*live,*sim->settings().track->circuit,frame.elapsed,people,floor,region);
            cache->response=adelaide::direction(stage,view);
        }
    } else cache->boards={};
    for (size_t i=0;i<frame.cars.size();i++) {
        auto& model=cache->models[i];
        model.shown=!(live && live->entries[i].recovered) && !(sim && sim->waiting(i));
        model.empty=std::ranges::find(people.extracted,i)!=people.extracted.end();
        auto load=std::ranges::find(people.loads,i,&personnel::Load::driver);
        poseCar(frame,i,model,ground,bases[i],load==people.loads.end()?nullptr:&*load,historic);
        model.wingService={};
        if (historic && frame.meeting)
            model.wingService=personnel::samplePitService(*sim,frame.meeting->pits(),i,frame.elapsed,
                bases[i],model.spec,model.wingBounds,people,floor,region);
    }
    if (cache->pitStyle) personnel::dressPit(people,cache->pitStyle);
    if (!people.instances.empty()) {
        if (!cache->kit) cache->kit=std::make_unique<personnel::Kit>();
        if (frame.researchRace) cache->kit->loadGarage(cache->data);
        for (auto& person:people.instances) {
            const auto source=person.mesh;
            person.mesh=cache->kit->cacheKey(source);
            auto [it,inserted]=cache->outfit.try_emplace(person.mesh);
            if (inserted) it->second.upload(cache->kit->vertices(source));
        }
    }
    cache->sheets.clear();
    for (auto& flag:people.cloth) personnel::append(cache->sheets,flag.vertices,flag.model);
    cache->flags.upload(cache->sheets,true);
}
void Fleet::draw(const Program& shader,Frame frame,const View& view,std::span<const Matrix> bases,
                 const Camera* camera,Vec centre,float span) {
    auto location=shader.location("model");
    auto draw=[&](const Geometry& mesh,const Matrix& pose){
        UniformMatrix4fv(location,1,GL_TRUE,pose.m[0]);mesh.draw();
    };
    auto visible=[&](Vec p,float radius=3.f) {
        auto delta=p-centre;
        return camera ? camera->sphere(p,radius) && camera->distance(p)<620:delta.dot(delta)<(span+radius)*(span+radius);
    };
    bool front=camera && view.lens==Lens::cockpit;
    for (size_t i=0;i<frame.cars.size();i++) {
        const auto& model=cache->models[i];
        bool followed=int(i)==view.focus;
        bool show=model.shown && visible(bases[i].axis(3)) && !(camera && followed && view.lens==Lens::rear);
        if (camera) {
            const auto& car=frame.cars[i];
            const auto& g=car.driverMotion.grime;
            Uniform4f(shader.location("grime"),float(g.left),float(g.right),float(g.rubber),float(g.wheels));
            shader.set("grimeSeed",float(car.number));
            shader.set("discSpeed",float(car.speed));shader.set("carFinish",cache->classic?0:1);
        }
        if (cache->classic && show) {
            for (const auto& part:model.parts) {
                if (front && followed && part.id==PartId::helmet) continue;
                const int wing=wingIndex(part.id);
                if (wing>=0 && model.wingService[wing].exchanging) {
                    const auto& motion=model.wingService[wing];
                    const int damage=wing==0?model.crush.frontWing:model.crush.rearWing;
                    if (std::abs(damage)<3) draw(part.mesh,motion.removed);
                    draw(damage?model.wingSpares[wing]:part.mesh,motion.replacement);
                    continue;
                }
                draw(part.mesh,part.pose);
            }
            draw(model.gear,bases[i]);
        }
        for (int j=0;j<4;j++) {
            auto& corner=model.corners[j];
            if (corner.packed) continue;
            if (corner.loose ? !visible(corner.flying.axis(3),.6f):!show || corner.absent) continue;
            if (camera && !cache->classic) {shader.set("carFinish",2);tread(shader,i,j);}
            draw(corner.mesh,corner.loose?corner.flying:corner.pose);
        }
    }
    if (camera) shader.set("carFinish",0);
    for (auto& person:cache->people.instances) {
        if (!visible(person.model.axis(3),4)) continue;
        draw(cache->outfit.at(person.mesh),person.model);
    }
    if (cache->flags.count) draw(cache->flags,Matrix{});
}
} // namespace df::graphics
