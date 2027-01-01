#include "grid_walk_internal.hpp"

#include <algorithm>

namespace df::adelaide {
namespace {

struct Shot {
    int number;
    Vec eye, aim;
    float width;
};

Shot opening(float t)
{
    if (t<1.35f) {
        const float u=t/2.8f;
        return {7,{4.4f+u,-3.3f+1.83f*u,1.48f-.47f*u},{.05f,-.92f+u*.35f,1.10f},4.82f+.48f*u};
    }
    if (t<2.8f) {
        const float u=(t-1.35f)/1.45f, a=-.90f+.22f*u;
        const auto& amber=grid::presenters[4];
        const float x=amber.front, y=amber.side;
        return {7,{x+2.86f*std::cos(a),y+2.86f*std::sin(a),1.54f-.09f*u},
                  {x-.081f,y+.079f,1.406f+.036f*u},2.06f-.20f*u};
    }
    if (t<4.45f) {
        const float u=(t-2.8f)/1.65f;
        return {7,{2.27f,3.04f-u*.43f,1.38f},{-.55f,1.48f,1.26f},2.37f-.31f*u};
    }
    if (t<6.6f) {
        const float u=(t-4.45f)/2.15f;
        return {7,{4.6f+.4f*u,.51f-.45f*u,1.53f-.22f*u},{1.42f,1.70f,1.43f-.14f*u},2.f+.85f*u*u};
    }
    if (t<paradeEnd) {
        const float u=(t-6.6f)/3.15f;
        return {7,{7.35f+u,-.18f-.97f*u,1.45f+2.02f*u},{.14f,.21f-.25f*u,.86f},7.58f+.44f*u};
    }
    const float u=float((t-clearCue)/(gridDuration-clearCue));
    return {7,{2.21f,-1.06f+.7f*u,1.16f},{-.08f,0,.79f},1.97f-.59f*u};
}

Shot signCamera(int car, float u) { return {car,{.74f,.78f-.32f*u,1.44f},{3.81f,0,1.16f},2.09f}; }
Shot starterCamera(int car, float u) {
    return {car,{-3.48f+.45f*u,2.18f,.86f+.34f*u},{-2.20f,.06f,.66f},2.39f+.47f*u};
}

Shot shot(double seconds, bool delayed)
{
    const float t=float(seconds);
    if (delayed) {
        if (seconds<1.15) return signCamera(7,t/1.15f);
        if (seconds<2.85) return {7,{1.9f,-2.65f,1.85f},{.07f,-.06f,.675f},1.82f};
        if (seconds<4.65) return {7,{-5.7f,4.4f,2.5f},{-1.3f,1.3f,.64f},6.1f};
        if (seconds<8.35) return starterCamera(7,(t-4.65f)/3.7f);
        const float u=float((t-8.35)/(delayDuration-8.35));
        return {7,{-7.1f,-4.5f,3.3f+2.4f*u},{-.4f,1.35f,.65f},10.4f};
    }
    if (seconds<paradeEnd || seconds>=clearCue) return opening(t);
    if (seconds<boardCue) {
        const float u=float((seconds-paradeEnd)/(boardCue-paradeEnd));
        return {9,{13-u*2,5.9f,5.3f+u*2},{-6,1.75f,.66f},16.7f};
    }
    if (seconds<13.95) return signCamera(9,(t-12)/1.95f);
    if (seconds<15.87) {
        const float u=(t-13.95f)/1.92f;
        return {7,{2.17f-.29f*u,1.09f,1.59f},{.14f,-.44f,.94f},2.23f};
    }
    if (seconds<18.03) {
        const float u=(t-15.87f)/2.16f;
        return {9,{3.08f,2.36f-.35f*u,1.07f+.29f*u},{1.42f,1.09f,.65f},2.25f};
    }
    if (seconds<19.53) return signCamera(9,(t-18.03f)/1.5f);
    if (seconds<22.57) return starterCamera(16,(t-19.53f)/3.04f);
    if (seconds<wideCue) return {9,{-4.2f,-2.9f,2.6f},{1.6f,2.0f,.87f},9.43f};
    const float u=float((seconds-wideCue)/(clearCue-wideCue));
    return {7,{-11.6f,2.5f,6.9f+1.8f*u},{11.2f,-1.91f,.54f},19.6f};
}

constexpr int gridOrder[]{9,16,14,8,12,15,18,21,10,17,22,23,11,7,24,13,26,20,19,28,29,25,30,31,27,32};

constexpr grid::Colours colours[]{
    {0x122851,0xFFBE19,"WREN"},{0xD61414,0xF2F4E9,"VELA"},{0x008247,0xFFDD28,"TORO"},
    {0xFFD12A,0x192453,"SOTTO"},{0xF2F4E9,0x122A63,"CRUDE"},{0x243989,0xFF70AF,"PMS"},
    {0xF2F4E9,0x861935,"TORO"},{0x38BFD0,0xF2F4E9,"RIVIERA"},{0x171820,0xFFB41F,"CASH"},
    {0x215BA9,0xF2F4E9,"SOTTO"},{0xB41021,0x142752,"CURVA"},{0xFFCC25,0x00643E,"CURVA"},
    {0xF2F4E9,0xFF3824,"FOSSIL"},
};
constexpr grid::Colours marshal{0xEC551C,0xFFF6DE,"GRID"};

const Car* subject(Frame frame, int number)
{
    auto found=std::ranges::find(frame.cars,number,&Car::number);
    return found==frame.cars.end()?nullptr:&*found;
}

Matrix staticFrame(const Car& car,const Terrain& ground)
{
    return grid::place({float(car.x),float(car.y),ground.sample(float(car.x),float(car.y))},car.heading);
}

double ease(double t, double a, double b)
{
    const double u=std::clamp((t-a)/(b-a),0.,1.);
    return u*u*(3-2*u);
}

} // namespace

std::optional<Camera> gridCamera(Frame frame, const View& view, const Terrain& ground, float aspect, Vec* subjectOrigin)
{
    if (view.gridTime<0 || frame.cars.size()!=std::size(gridOrder)) return {};
    const auto s=shot(view.gridTime,view.startDelay);
    const auto* car=subject(frame,s.number);
    if (!car) return {};
    const auto model=staticFrame(*car,ground);
    if (subjectOrigin) *subjectOrigin=model.axis(3);
    Camera camera;
    camera.eye=grid::point(model,s.eye);
    const auto difference=grid::point(model,s.aim)-camera.eye;
    camera.forward=graphics::unit(difference);
    const auto right=graphics::unit({-difference.y,difference.x,0});
    const auto up=graphics::cross(camera.forward,right);
    camera.project(right,up,2*std::sqrt(difference.dot(difference))/s.width,aspect,0,.15f);
    return camera;
}

struct GridWalk::Data {
    grid::Cast cast;
    std::map<grid::Outfit, grid::CrewMeshes> uniforms;
    std::map<std::pair<grid::Gear,int>,grid::Geometry> props;
    std::vector<grid::Instance> figures;

    explicit Data(const std::filesystem::path& assets) : cast(assets) { figures.reserve(2500); }

    void add(const Matrix& base, const grid::Job& job, const std::optional<grid::Outfit>& outfit)
    {
        const Matrix root=base*job.root;
        if (outfit) {
            auto it=uniforms.find(*outfit);
            if (it==uniforms.end()) it=uniforms.emplace(*outfit,grid::uniform(*outfit)).first;
            for (int i=0;i<grid::boneCount;++i)
                figures.push_back({&it->second.part(grid::Bone(i)),root*job.bones[i]});
        }
        for (int i=0;i<job.toolCount;++i) {
            const auto& tool=job.tools[i];
            const auto key=std::pair{tool.kind,tool.variant};
            auto it=props.find(key);
            if (it==props.end()) it=props.emplace(key,grid::equipment(tool.kind,tool.variant)).first;
            figures.push_back({&it->second,root*tool.model});
        }
    }
};

GridWalk::GridWalk(const std::filesystem::path& assets) : data(std::make_unique<Data>(assets)) {}
GridWalk::~GridWalk()=default;

void GridWalk::pose(Frame frame, const View& view, const Terrain& ground, const Camera& camera, Vec sun)
{
    using namespace grid;
    data->figures.clear();
    const double t=view.gridTime;
    const bool delayed=view.startDelay;
    if (t<0 || t>=(delayed?delayDuration:clearCue) || frame.cars.size()!=std::size(gridOrder)) return;
    const auto* focus=subject(frame,shot(t,delayed).number);
    if (!focus) return;
    if (!delayed && t<paradeEnd) data->cast.pose(*focus,t,ground,camera,sun,data->figures);

    for (const auto& car : frame.cars) {
        const int n=car.number;
        if (delayed && n!=stallNumber) continue;
        const auto it=std::ranges::find(gridOrder,n);
        if (it==std::end(gridOrder)) continue;
        const auto pos=std::hypot(car.x-focus->x,car.y-focus->y);
        const Matrix base=ground.chassis(car);
        const float radius=delayed || t>crankCue?9.6f:5.5f;
        if (pos>10 && !camera.sphere(base.axis(3)+Vec{0,0,.85f},radius)) continue;
        const bool detailed=pos<13;
        const int slot=int(it-std::begin(gridOrder)), lane=slot%2?2:-2;
        const auto team=colours[(n-7)/2];
        const auto outfit=[&](Role role, Face face=Face::normal, bool official=false) {
            // The far rig uses a common silhouette for all duties in a team.
            return Outfit{detailed?role:Role::chief,detailed?face:Face::normal,official?marshal:team,detailed};
        };
        if (delayed) {
            data->add(base,board(std::min(t,6+8*.36),true,n),outfit(Role::chief,Face::normal,true));
            const double age=t-recrankCue;
            data->add(base,starter(age<0?age:age+4.64,5.92-lane),outfit(Role::gun));
            continue;
        }
        if (slot%8==0)
            data->add(base,board(std::min(t-boardCue,9+15*.36),false,n),outfit(Role::chief,Face::normal,true));
        const bool presenting=n==stallNumber && t<paradeEnd;
        const int shift=(n-stallNumber)%6;
        const double work=std::max(.083*t,t-checkCue);
        if (!presenting && t<wideCue) {
            const double phase=work+.087*shift;
            auto job=engineer(phase,5.1+lane);
            wait(job,n,1,t,.52*(1-ease(phase,.81,1.25)));
            data->add(base,job,outfit(Role::chief));
        }
        const double crank=std::max(.055*t,t-crankCue+4.64-.085*shift);
        auto starting=starter(crank,5.92-lane);
        wait(starting,n,2,t,1-ease(crank,1.8,2.4));
        data->add(base,starting,outfit(Role::gun,n%2?Face::alternate:Face::normal));
        if (t>=wideCue) continue;
        constexpr Face faces[]{Face::normal,Face::alternate,Face::fresh,Face::normal};
        for (int i=0;i<4;++i) {
            const bool front=i<2;
            const int side=i%2?1:-1;
            const double phase=work-.096*((i+shift)%4);
            const double end=5.68+.375*(side*lane>0?8:16);
            auto job=blanket(front,side,std::min(phase,end));
            wait(job,n,3+i,t,1-ease(phase,1.7,2.32)+ease(phase,end,end+.55));
            data->add(base,job,presenting?std::optional<Outfit>{}:outfit(Role::carrier,faces[i]));
        }
    }
}

void GridWalk::draw(const graphics::Program& shader) const
{
    if (data->figures.empty()) return;
    const GLint model=shader.location("model");
    for (const auto& item:data->figures) {
        gl::UniformMatrix4fv(model,1,GL_TRUE,item.model.m[0]);
        item.mesh->draw();
    }
    gl::UniformMatrix4fv(model,1,GL_TRUE,Matrix{}.m[0]);
}

} // namespace df::adelaide
