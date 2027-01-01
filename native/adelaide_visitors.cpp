#include "adelaide_visitors.hpp"
#include "arrays.hpp"
#include "personnel_internal.hpp"
#include "world.hpp"

namespace df::adelaide {
using personnel::detail::ease;
namespace {
using namespace personnel::detail;
using graphics::Geometry;
enum Role {fan,customer,vendor};
constexpr std::size_t joints=15,affine=12;
enum Prop {emptyTray,cash,cooler,basket};

struct Leg {
    double start,x,y,heading,speed,duration,rest,facing;
    std::optional<double> sip;
};
struct Sale {
    std::array<double,7> beats;
    double refill,discard,end;
};
struct Visitor {
    int role,variant;
    bool trackside;
    double phase;
    int partner=-1;
    std::string key,partnerKey;
    std::vector<Leg> legs;
    std::vector<double> ends;
    std::vector<Sale> sales;
    std::vector<int> clips;
};
struct Step {double x,y,heading,distance,motion,sip;};

double loop(double time,double span) {return time-span*std::floor(time/span);}
Step step(const Visitor& v,double at)
{
    constexpr double ramp=.62;
    const auto clock=loop(at+v.phase,v.ends.back());
    const auto index=std::size_t(std::ranges::upper_bound(v.ends,clock)-v.ends.begin());
    const auto& leg=v.legs[index];
    const auto& next=v.legs[(index+1)%v.legs.size()];
    const auto t=clock-leg.start,future=leg.duration-t;
    if (future>0) {
        const auto distance=leg.speed*(future<ramp?leg.duration-ramp-future*future/(2*ramp):
            t<ramp?t*t/(2*ramp):t-ramp/2);
        return {leg.x-std::sin(leg.heading)*distance,leg.y+std::cos(leg.heading)*distance,
            leg.heading,distance,std::min({ramp,t,future})/ramp,0};
    }
    const double age=-future,wait=leg.rest-age;
    const double sip=leg.sip?ease(1.25-std::abs(age-*leg.sip),0,.72):0;
    const double heading=std::min(age,wait)>=.82?leg.facing:age<wait?
        turn(leg.heading,leg.facing,ease(age,0,.82)):turn(leg.facing,next.heading,ease(wait,.82,0));
    return {next.x,next.y,heading,0,0,sip};
}

struct Keys {
    const float* a;
    const float* b;
    float blend;
    Matrix at(unsigned joint) const {
        Matrix model;
        for (unsigned i=0;i<3;++i) for (unsigned j=0;j<4;++j)
            model.m[i][j]=std::lerp(a[joint*affine+4*i+j],b[joint*affine+4*i+j],blend);
        return model;
    }
    std::optional<Matrix> prop(unsigned joint) const {
        const auto visible=[&](const float* row) {
            return row[joint*affine] || row[joint*affine+1] || row[joint*affine+2];
        };
        const bool hasA=visible(a),hasB=visible(b);
        if (hasA && hasB) return at(joint);
        if (blend<.5 ? !hasA:!hasB) return {};
        const auto* frame=hasA?a:b;
        return Keys{frame,frame,0}.at(joint);
    }
};
Keys sample(const std::vector<float>& data,int clip,unsigned rows,unsigned columns,double position)
{
    const auto f=std::clamp(position,0.,double(rows-1));
    const auto i=unsigned(f),next=std::min(i+1,rows-1);
    const auto* start=data.data()+std::size_t(clip)*rows*columns*affine;
    return {start+i*columns*affine,start+next*columns*affine,float(f-i)};
}

float watch(const Matrix& base,std::span<const Car> cars)
{
    float interest=0,look=0;
    for (const auto& car:cars) {
        if (car.speed<3 || car.retired) continue;
        const auto delta=xyz(car.x,car.y)-origin(base);
        const auto distance=norm(delta);
        if (distance<1 || distance>56) continue;
        const double forward=delta.dot(base.axis(1));
        const auto weight=float((1-ease(distance,16,56))*ease(forward/distance,-.2,.4));
        if (weight<=interest) continue;
        const auto steer=std::atan2(double(-delta.dot(base.axis(0))),forward);
        look=float(std::clamp(steer,-.84,.84))*weight;
        interest=weight;
    }
    return look;
}
}

struct Visitors::Data {
    std::vector<Visitor> paths;
    std::vector<Geometry> meshes;
    std::vector<int> rigs,props;
    std::vector<float> gait,idle,sip,stride,sales,refill,discard,durations;
    struct ActorFrame {
        Vec position;
        std::vector<std::pair<int,Matrix>> parts;
    };
    std::vector<ActorFrame> posed,fixtures;

    explicit Data(const std::filesystem::path& dir) {
        const auto file=dir/"public-footpaths.json";
        if (!std::filesystem::exists(file)) return;
        const auto raw=read_json(file);
        if (raw["version"]!=Json(1)) throw std::runtime_error("Unknown Adelaide pedestrian routes.");
        std::map<std::string,int,std::less<>> ids;
        for (const auto& p:raw["walkers"].as_array()) {
            const auto& role=p["role"].as_string();
            const auto variant=p["variant"].get<int>();
            if (variant<0 || variant>=8 || (role!="fan" && role!="customer" && role!="vendor"))
                throw std::runtime_error("Invalid Adelaide public performer.");
            auto& v=paths.emplace_back(Visitor{role=="vendor"?vendor:role=="customer"?customer:fan,
                variant,p["trackside"].as_bool(),p["phase"].as_number(),-1,p["key"].as_string(),
                p["partner"].is_null()?std::string():p["partner"].as_string(),{},{},{},{}});
            if (!ids.emplace(v.key,int(paths.size()-1)).second) throw std::runtime_error("Duplicate public path.");
            for (const auto& l:p["legs"].as_array())
                v.legs.push_back({l["start"].as_number(),l["x"].as_number(),l["y"].as_number(),l["heading"].as_number(),
                    l["speed"].as_number(),l["duration"].as_number(),l["rest"].as_number(),l["facing"].as_number(),
                    l["sip"].is_null()?std::nullopt:std::optional(l["sip"].as_number())});
            for (const auto& f:p["ends"].as_array()) v.ends.push_back(f.as_number());
            for (const auto& item:p["sales"].as_array()) {
                auto& s=v.sales.emplace_back();
                for (int i=0;i<7;++i) s.beats[i]=item["beats"].at(i).as_number();
                s.refill=item["refill"].as_number();s.discard=item["discard"].as_number();s.end=item["end"].as_number();
                for (int i=1;i<7;++i)
                    if (s.beats[i]<=s.beats[i-1]) throw std::runtime_error("Unordered public sale cues.");
            }
            if (v.legs.empty() || v.legs.size()!=v.ends.size() || v.ends.back()<=0 || !std::ranges::is_sorted(v.ends))
                throw std::runtime_error("Invalid Adelaide public footpath.");
            v.clips.assign(v.sales.size(),-1);
        }
        for (auto& v:paths) if (!v.partnerKey.empty()) {
            v.partner=ids.at(v.partnerKey);
            const auto& other=paths[std::size_t(v.partner)];
            if (v.sales.size()!=other.sales.size() || other.partnerKey!=v.key ||
                (v.role==vendor)==(other.role==vendor))
                throw std::runtime_error("Invalid pair of Adelaide public performers.");
        }
        const auto bank=npz::read(dir/"public-performers.npz");
        const auto offsets=bank.at("offsets").values<unsigned>();
        if (offsets.empty() || offsets.front()!=0) throw std::runtime_error("Invalid public model offsets.");
        const auto geometry=bank.at("meshes").values<float>({offsets.back(),10});
        for (std::size_t i=1;i<offsets.size();++i) {
            if (offsets[i]<=offsets[i-1] || offsets[i]>offsets.back() || (offsets[i]-offsets[i-1])%3)
                throw std::runtime_error("Invalid public model triangles.");
            const auto a=geometry.data()+offsets[i-1]*10;
            std::vector<coachwork::Vertex> vertices;
            for (auto p=a;p<geometry.data()+offsets[i]*10;p+=10)
                vertices.push_back({{p[0],p[1],p[2]},{p[3],p[4],p[5]},{p[6],p[7],p[8]},p[9]});
            meshes.emplace_back().upload(vertices);
        }
        rigs=bank.at("rigs").values<int>({3,8,joints});
        props=bank.at("props").values<int>({4});
        if (std::ranges::any_of(rigs,[&](int id){return id<-1 || id>=int(meshes.size());}) ||
            std::ranges::any_of(props,[&](int id){return id<0 || id>=int(meshes.size());}))
            throw std::runtime_error("Invalid public mesh references.");
        gait=bank.at("walk").values<float>({3,8,25,joints,3,4});
        idle=bank.at("idle").values<float>({3,8,joints,3,4});
        sip=bank.at("sip").values<float>({8,17,joints,3,4});
        stride=bank.at("stride").values<float>({3,8});
        refill=bank.at("refill").values<float>({64,31,16,3,4});
        discard=bank.at("discard").values<float>({8,31,16,3,4});
        durations=bank.at("durations").values<float>({2});
        const auto count=bank.at("saleKeys").shape.at(0);
        const auto keys=bank.at("saleKeys").values<int>({count,3});
        sales=bank.at("sale").values<float>({count,61,32,3,4});
        for (std::size_t i=0;i<count;++i) {
            auto& v=paths.at(keys[3*i]);
            const auto j=keys[3*i+1],clip=keys[3*i+2];
            if (v.role!=vendor || v.partner<0 || clip<0 || std::size_t(clip)>=count || v.clips.at(j)>=0)
                throw std::runtime_error("Invalid Adelaide public sale clip.");
            v.clips.at(j)=clip;
        }
        for (const auto& v:paths) if (v.role==vendor &&
            std::ranges::any_of(v.clips,[](int key){return key<0;}))
            throw std::runtime_error("Missing Adelaide public sale clip.");
        for (const auto& v:paths) if (v.partner<0 && !v.sales.empty())
            throw std::runtime_error("Missing Adelaide public sale partner.");
        posed.resize(paths.size());
    }

    int mesh(int role,int variant,unsigned joint) const {return rigs[(role*8+variant)*joints+joint];}
    void actor(ActorFrame& out,const Matrix& base,const Keys& keys,int role,int variant,int first=0,
               bool accessory=true) const {
        for (unsigned i=0;i<(accessory?joints:joints-1);++i) {
            int part=mesh(role,variant,i);
            if (i==joints-1 && role==vendor) part=props[emptyTray];
            if (part>=0) out.parts.emplace_back(part,base*keys.at(first+i));
        }
    }
    void pose(Frame frame,const Terrain& ground)
    {
        if (fixtures.empty()) for (const auto& v:paths) {
            if (v.sales.empty()) continue;
            const auto& home=v.legs[0];
            auto base=at(xyz(home.x,home.y,ground.sample(float(home.x),float(home.y))),v.legs.back().facing);
            if (v.role==vendor) {
                const auto stock=sample(sales,v.clips[0],61,32,50).at(30);
                base.move(point(base,xyz(origin(stock).x,origin(stock).y)));
            }
            fixtures.push_back({origin(base),{{props[v.role==vendor?cooler:basket],base}}});
        }
        for (std::size_t i=0;i<paths.size();++i) {
            const auto& v=paths[i];
            auto& out=posed[i];
            out.parts.clear();
            const auto s=step(v,frame.elapsed);
            const auto base=at(xyz(s.x,s.y,ground.sample(float(s.x),float(s.y))),s.heading);
            out.position=origin(base)+xyz(0,0,.85);
            int role=v.role;
            const bool seller=role==vendor;
            bool trayCup=seller;
            int buyerVariant=v.variant;
            double aimWeight=1;
            if (!v.sales.empty()) {
                const double t=loop(frame.elapsed+v.phase,v.ends.back());
                const auto sale=std::ranges::upper_bound(v.sales,t,{},&Sale::end);
                if (sale!=v.sales.end()) {
                    const auto& sellerPath=seller?v:paths[std::size_t(v.partner)];
                    const auto& buyerPath=seller?paths[std::size_t(v.partner)]:v;
                    buyerVariant=buyerPath.variant;
                    const int index=int(sale-v.sales.begin());
                    const double reset=seller?sale->refill:sale->discard;
                    const double duration=durations[seller?0:1];
                    if (t>=sale->beats.front() && t<=sale->beats.back()) {
                        const int k=std::min(5,int(std::ranges::upper_bound(sale->beats,t)-sale->beats.begin())-1);
                        const auto beat=k+(t-sale->beats[k])/(sale->beats[k+1]-sale->beats[k]);
                        const auto keys=sample(sales,sellerPath.clips.at(index),61,32,beat*10);
                        actor(out,base,keys,seller?vendor:fan,v.variant,seller?0:15,seller);
                        if (seller) {
                            if (const auto cup=keys.prop(30)) out.parts.emplace_back(mesh(customer,buyerVariant,14),base * *cup);
                            if (const auto note=keys.prop(31)) out.parts.emplace_back(props[cash],base * *note);
                        }
                        continue;
                    }
                    if (t>=reset && t<=reset+duration) {
                        const auto keys=sample(seller?refill:discard,
                            seller?v.variant*8+buyerVariant:v.variant,31,16,30*(t-reset)/duration);
                        actor(out,base,keys,seller?vendor:fan,v.variant);
                        if (const auto cup=keys.prop(15)) out.parts.emplace_back(mesh(customer,buyerVariant,14),base * *cup);
                        continue;
                    }
                    trayCup=seller && (t<sale->beats.front() || t>reset+duration);
                    if (!seller) role=t<sale->beats.front() || t>reset?fan:customer;
                    const double gap=std::min({std::abs(t-sale->beats.front()),std::abs(t-sale->beats.back()),
                        std::abs(t-reset),std::abs(t-reset-duration)});
                    aimWeight=ease(gap,0,.58);
                }
            }
            const int clip=role*8+v.variant;
            const auto walking=sample(gait,clip,25,joints,24*cycle(s.distance/stride[clip]));
            const auto still=sample(idle,clip,1,joints,0);
            const auto drink=sample(sip,v.variant,17,joints,16*s.sip);
            const float turnHead=v.trackside?watch(base,frame.cars)*float(aimWeight):0.f;
            for (unsigned joint=0;joint<joints;++joint) {
                const auto id=mesh(role,v.variant,joint);
                if (id<0) continue;
                auto pose=still.at(joint);
                if (s.motion>0) {
                    const auto target=walking.at(joint);
                    for (int a=0;a<3;++a) for (int b=0;b<4;++b)
                        pose.m[a][b]=std::lerp(pose.m[a][b],target.m[a][b],float(s.motion));
                } else if (role==customer && s.sip>0) pose=drink.at(joint);
                if (joint==1) pose=pose*at({},turnHead);
                out.parts.emplace_back(role==vendor && joint==14 && !v.sales.empty()?props[emptyTray]:id,base*pose);
                if (joint==14 && trayCup && !v.sales.empty())
                    out.parts.emplace_back(mesh(customer,buyerVariant,14),base*pose*at(xyz(.19,.17,.028)));
            }
        }
    }
};

Visitors::Visitors(const std::filesystem::path& assets):data(std::make_unique<Data>(assets)) {}
Visitors::~Visitors()=default;
void Visitors::pose(Frame frame,const Terrain& ground) {data->pose(frame,ground);}
void Visitors::draw(const graphics::Program& shader,const Camera* camera,Vec origin,float span) const
{
    const auto location=shader.location("model");
    const auto draw=[&](const Data::ActorFrame& person) {
        const auto delta=person.position-origin;
        if (camera ? !camera->sphere(person.position,2) || camera->distance(person.position)>290 :
                    delta.dot(delta)>(span+3)*(span+3)) return;
        for (const auto& [id,m]:person.parts) {
            gl::UniformMatrix4fv(location,1,GL_TRUE,m.m[0]);
            data->meshes[std::size_t(id)].draw();
        }
    };
    for (const auto& p:data->posed) draw(p);
    for (const auto& p:data->fixtures) draw(p);
}
} // namespace df::adelaide
