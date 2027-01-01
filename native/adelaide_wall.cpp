#include "adelaide_wall_internal.hpp"
#include "suzuka_pit.hpp"

#include <algorithm>
#include <ranges>

namespace df::adelaide {
namespace {
using namespace wall;
using graphics::Geometry;

constexpr int firstNumber=7, fieldSize=26, historicSize=6;
constexpr std::array boxes{-152.,-96.,-40.};

int number(Frame frame,const View& view)
{
    return view.focus>=0 && size_t(view.focus)<frame.cars.size() ? frame.cars[view.focus].number : 0;
}

const Car* carFor(Frame frame,int bib)
{
    const auto found=std::ranges::find(frame.cars,bib,&Car::number);
    return found==frame.cars.end()?nullptr:&*found;
}

double elapsed(Frame frame) {return frame.simulation?frame.simulation->elapsed:std::max(0.,frame.elapsed);}

WallReading reading(Frame frame,const View& view,int bib)
{
    const auto* car=carFor(frame,bib);
    if (!car) return {};
    const auto* race=frame.simulation;
    const auto* live=race?race->live():nullptr;
    const size_t seat=size_t(car-frame.cars.data());
    const auto* timer=race?race->lapTimer(seat):nullptr;
    const auto last=timer?timer->last:car->last>0?std::optional{car->last}:std::nullopt;
    const auto laps=timer?int(timer->laps):std::max(0,car->lap-int(!car->finished));
    const auto now=elapsed(frame);
    WallReading row{bib,car->position,laps,last?std::optional{std::llround(*last*1000)}:std::nullopt,
                    WallStatus::race,now,false};
    const auto* visit=frame.meeting && seat<frame.meeting->pits().visits.size()
        ? &frame.meeting->pits().visits[seat] : nullptr;
    if (car->retired) {
        row.status=WallStatus::retired;
        const auto at=live?live->entries.at(seat).retiredAt:-1.;
        row.age=at>=0?std::max(0.,now-at):reaction;
    } else if (car->finished) {
        row.status=car->position==1?WallStatus::win:WallStatus::finished;
        row.age=race?std::max(0.,now-race->finishTime(seat)):victory;
    } else if (view.phase==Phase::lights || view.phase==Phase::grid || (frame.meeting && frame.meeting->countdown()>0)) {
        row.status=WallStatus::grid;
    } else if (visit && *visit) {
        row.status=WallStatus::box;
        row.age=std::max(0.,now-(*visit)->arrived);
    } else {
        const bool exhibition=frame.cars.size()==fieldSize;
        if (exhibition && frame.wall && bib>=firstNumber && bib<firstNumber+fieldSize) {
            const double t=frame.wall->rehearsal[bib-firstNumber],age=now-t;
            if (t>=0 && age>=0 && age<wallCallTime) {
                row.status=WallStatus::box;
                row.age=age;
                row.rehearsal=true;
                return row;
            }
        }
        if (!live) return row;
        const auto& control=live->director;
        if (control.stopped()) row.status=WallStatus::red;
        else if (control.escort()) row.status=WallStatus::safety;
        else if (control.restricted.test(seat)) row.status=WallStatus::yellow;
        else if (exhibition) for (const auto& e:live->events | std::views::reverse) {
            const double age=std::max(0.,now-e.tick*tickSeconds);
            if (age>=reaction) break;
            if (e.kind!=LiveEvent::Kind::pass || e.driver!=seat) continue;
            row.status=WallStatus::pass;
            row.age=age;
            break;
        }
    }
    return row;
}

bool available(Frame frame,std::span<const Node> nodes)
{
    if (frame.cars.size()!=historicSize && frame.cars.size()!=fieldSize) return false;
    const auto* race=frame.simulation;
    const auto* route=race && race->settings().track?race->settings().track->circuit.get():nullptr;
    if (route && route->originalSuzuka()) return nodes.size()==route->route.size();
    if (nodes.size()!=3780) return false;
    if (!route) return true;
    return route->adelaide && !route->reverse && !route->route.empty() &&
           std::hypot(route->route.front().x-nodes.front().x,route->route.front().y-nodes.front().y)<.1;
}

Matrix anchor(int team,bool full,bool bay,const Terrain& ground,std::span<const Node> nodes)
{
    // The original spectator boxes centre between two boards seven metres
    // apart. The six-car weekend follows the spacing of its service boxes.
    const bool japan=nodes.size()==5859;
    const double metre=full?(japan?-178.:-186.5)+team*14:boxes[team];
    const auto i=nodes.size()-size_t(std::ceil(-metre));
    const float f=float(metre+std::ceil(-metre));
    const auto xy=[&](size_t n){return Vec{nodes[n].x,nodes[n].y,0};};
    const auto tangent=[&](size_t n){return unit(xy(n+1)-xy(n-1));};
    const auto along=unit(blend(tangent(i),tangent(i+1),f));
    const Vec toward{along.y,-along.x,0};
    const float lateral=japan?(bay?float(suzuka::pit::garage(metre)+3.35):11.35f):(bay?18.7f:8.92f);
    auto centre=blend(xy(i),xy(i+1),f)-toward*lateral;
    centre.z=ground.sample(centre.x,centre.y)+(bay?0.f:.54f);
    return basis(along*-1,toward,{0,0,1},centre);
}

const WallReading* called(const std::array<WallReading,2>& pair)
{
    const WallReading* best=nullptr;
    for (const auto& row:pair)
        if (row.rehearsal && (!best || row.age<best->age)) best=&row;
    return best;
}

struct Shot {WallShot id; Vec aim,offset; float width;};

Shot shot(Frame frame,const View& view,const std::array<WallReading,2>& pair)
{
    const bool first=number(frame,view)==pair[0].number;
    const float side=first?-1.f:1.f,x=side*.625f;
    if (frame.wall && frame.wall->timing)
        return {WallShot::timing,{x,.32f,1.245f},{-side*.06f,-.35f,.04f},.91f};
    const auto* call=called(pair);
    const auto* recent=priority(pair);
    if (recent && (recent->status==WallStatus::retired || recent->status==WallStatus::win || !call))
        return {WallShot::team,{0,0,1.34f},{.15f,5.85f,1.18f},5.28f};
    if (call) {
        if (call->age>=1.96 && call->age<7.13)
            return {WallShot::crew,{0,2.67f,.88f},{.78f,5.80f,.99f},5.77f};
        return {WallShot::call,{-.69f,0,1.38f},{-1.05f,4.65f,.72f},4.35f};
    }
    const double t=std::fmod(std::max(0.,elapsed(frame)-(frame.wall?frame.wall->since:0.)),18.);
    if (t<5.8) return {WallShot::team,{0,0,1.22f},{float(.34-.12*t),6.1f,1.48f},5.57f};
    if (t<9.1) return {WallShot::timing,{0,.32f,1.25f},{0,-.57f,.22f},2.25f};
    if (t<12.5) return {WallShot::chart,{1.84f,.21f,1.17f},{.84f,-.14f,1.16f},1.13f};
    return {WallShot::engineer,{x,.01f,1.44f},{side*1.66f,3.63f,1.14f},2.39f};
}

std::array<WallReading,2> pairFor(Frame frame,const View& view,int first)
{
    return {reading(frame,view,first),reading(frame,view,first+1)};
}

Colours teamColours(Frame frame,int team)
{
    const auto original=colours(team);
    if (frame.cars.size()==fieldSize) return original;
    constexpr std::array pigments{0x087562u,0xEB3924u,0x245DBBu};
    unsigned base=pigments[team];
    if (frame.meeting) {
        const auto& paint=frame.meeting->spec().grid.at(team*2).paint;
        if (paint[0] || paint[1] || paint[2]) base=unsigned(paint[0]*65536+paint[1]*256+paint[2]);
    }
    return {base,white,team==0?"DF-01":team==1?"V12":"GP1"};
}

using ScreenKey=std::array<std::tuple<int,int,int,std::optional<long long>,WallStatus>,2>;

ScreenKey screenKey(const std::array<WallReading,2>& row)
{
    const auto key=[](const WallReading& r) {return std::tuple{r.number,r.position,r.laps,r.lapMs,r.status};};
    return {key(row[0]),key(row[1])};
}

struct Shared {
    std::array<Geometry,3> legs;
    Geometry wiring,needle;

    Shared()
    {
        const personnel::Kit kit;
        const auto outfit=variant(Outfit::pit);
        constexpr personnel::Part geometry[]{personnel::Part::shoe,personnel::Part::shin,personnel::Part::thigh};
        for (size_t i=0;i<legs.size();++i) legs[i].upload(kit.vertices({geometry[i],outfit}));
        wiring.upload(cord().data);
        needle.upload(watchHand().data);
    }
};

struct Equipment {
    Geometry slick,gun,socket,drum,line;

    Equipment()
    {
        const personnel::Kit kit;
        slick.upload(kit.vertices({personnel::Part::tyre,1}));
        gun.upload(kit.vertices({personnel::Part::wheelGun,0}));
        socket.upload(kit.vertices({personnel::Part::socket,0}));
        drum.upload(reel().data);
        line.upload(hose().data);
    }
};

struct Station {
    int first=0;
    Colours colours{};
    Matrix base,bay;
    std::array<WallReading,2> pair{};
    std::array<StaffPose,4> people{};
    std::optional<std::array<Mechanic,2>> crew;
    Geometry furniture,readout;
    std::optional<ScreenKey> previous;
    std::optional<Colours> built;
    std::array<StaffMeshes,4> meshes;
    std::array<grid::CrewMeshes,2> workers;
    std::optional<Colours> builtCrew;

    void prepare()
    {
        if (built==colours) return;
        furniture.upload(desk(colours,first).data);
        for (int i=0;i<int(meshes.size());++i) meshes[i]=staff(colours,(first-firstNumber)/2,i);
        built=colours;
        previous.reset();
    }

    void prepareDisplay()
    {
        const auto key=screenKey(pair);
        if (previous==key) return;
        readout.upload(display(pair).data,true);
        previous=key;
    }

    void prepareCrew()
    {
        if (builtCrew==colours) return;
        workers[0]=grid::uniform({grid::Role::carrier,grid::Face::fresh,colours,true});
        workers[1]=grid::uniform({grid::Role::gun,grid::Face::alternate,colours,true});
        builtCrew=colours;
    }
};

} // namespace

std::array<WallReading,2> wallPair(Frame frame,const View& view)
{
    const int bib=number(frame,view);
    if (bib<firstNumber || bib>=firstNumber+fieldSize) return {};
    return pairFor(frame,view,bib-(bib-firstNumber)%2);
}

WallShot wallShot(Frame frame,const View& view) {return shot(frame,view,wallPair(frame,view)).id;}

struct PitWall::Data {
    std::array<Station,13> stations;
    std::unique_ptr<Shared> shared;
    std::unique_ptr<Equipment> equipment;
    int teams=0;
};

PitWall::PitWall():data(std::make_unique<Data>()) {}
PitWall::~PitWall()=default;
bool PitWall::active() const {return data->teams!=0;}

std::optional<Camera> PitWall::camera(Frame frame,const View& view,const Terrain& ground,
                                     std::span<const Node> nodes,float aspect,Vec* origin) const
{
    if (!frame.wall || !frame.wall->feed || frame.cars.size()!=fieldSize || !available(frame,nodes)) return {};
    const auto pair=wallPair(frame,view);
    if (!pair[0].number || !pair[1].number) return {};
    const auto s=shot(frame,view,pair);
    const auto base=anchor((pair[0].number-firstNumber)/2,true,s.id==WallShot::crew,ground,nodes);
    if (origin) *origin=base.axis(3);
    Camera camera;
    const auto target=point(base,s.aim),offset=direction(base,s.offset);
    camera.eye=target+offset;
    camera.forward=unit(offset*-1);
    const auto right=unit(cross({0,0,1},camera.forward));
    camera.project(right,cross(camera.forward,right),float(2*norm(offset)/s.width),aspect,0,.15f);
    return camera;
}

void PitWall::pose(Frame frame,const View& view,const Terrain& ground,std::span<const Node> nodes)
{
    data->teams=available(frame,nodes)?int(frame.cars.size()/2):0;
    const bool full=data->teams==13;
    for (int i=0;i<data->teams;++i) {
        auto& team=data->stations[i];
        team.first=firstNumber+2*i;
        team.colours=teamColours(frame,i);
        team.base=anchor(i,full,false,ground,nodes);
        team.bay=anchor(i,full,true,ground,nodes);
        team.pair=pairFor(frame,view,team.first);
        std::array<Vec,2> positions{};
        for (size_t j=0;j<positions.size();++j) {
            const auto* car=carFor(frame,team.pair[j].number);
            if (car) positions[j]=xyz(car->x,car->y,car->z);
        }
        const double now=std::max(0.,frame.elapsed);
        const auto work=cues(team.pair,positions,team.base,now);
        for (int j=0;j<int(work.size());++j) team.people[j]=gesture(team.first,j,now,work[j]);
        team.crew.reset();
        if (const auto* call=called(team.pair)) {
            if (call->age>=1 && call->age<wallCallTime-1) {
                const double age=(call->age-1)*wallCallTime/(wallCallTime-2);
                team.crew=std::array{rehearse(age,true),rehearse(age,false)};
            }
        }
    }
}

void PitWall::draw(const graphics::Program& shader,const Camera* camera,Vec origin,float span) const
{
    if (!data->teams) return;
    const auto model=shader.location("model");
    const auto draw=[&](const Geometry& mesh,const Matrix& matrix) {
        gl::UniformMatrix4fv(model,1,GL_TRUE,matrix.m[0]);
        mesh.draw();
    };
    const auto visible=[&](const Matrix& base,float radius) {
        const auto centre=point(base,{0,0,1});
        if (camera) return camera->sphere(centre,radius) && camera->distance(centre)<260;
        const auto delta=centre-origin;
        return delta.dot(delta)<(span+radius)*(span+radius);
    };
    for (int i=0;i<data->teams;++i) {
        auto& team=data->stations[i];
        if (visible(team.base,3.25f)) {
            team.prepare();
            if (!data->shared) data->shared=std::make_unique<Shared>();
            const auto& kit=*data->shared;
            draw(team.furniture,team.base);
            if (camera && camera->distance(team.base.axis(3))<24) {
                team.prepareDisplay();
                draw(team.readout,team.base);
            }
            for (int role=0;role<int(seats.size());++role) {
                const auto base=team.base*at(xyz(seats[role],0));
                const auto& pose=team.people[role];
                const auto& m=team.meshes[role];
                const std::array<const Geometry*,grid::boneCount> body{
                    &m.torso,&m.head,&kit.legs[0],&kit.legs[1],&kit.legs[2],&m.sleeve,&m.forearm,&m.leftHand,
                    &kit.legs[0],&kit.legs[1],&kit.legs[2],&m.sleeve,&m.forearm,&m.rightHand};
                for (int part=0;part<grid::boneCount;++part) draw(*body[part],base*pose.bones[part]);
                draw(kit.wiring,base*pose.cord);
                if (role==3) draw(kit.needle,base*pose.watchHand);
            }
        }
        if (team.crew && visible(team.bay,5.5f)) {
            team.prepareCrew();
            if (!data->equipment) data->equipment=std::make_unique<Equipment>();
            const auto& kit=*data->equipment;
            for (int role=0;role<2;++role) {
                const auto& pose=(*team.crew)[role];
                const auto base=team.bay*pose.position;
                for (int part=0;part<grid::boneCount;++part)
                    draw(team.workers[role].part(grid::Bone(part)),base*pose.bones[part]);
                if (role==0) draw(kit.slick,base*pose.tool);
                else {
                    draw(kit.gun,base*pose.tool);
                    draw(kit.socket,base*pose.tool);
                    draw(kit.drum,team.bay*at(xyz(2.98,.38)));
                    for (const auto& segment:pose.hose) draw(kit.line,team.bay*segment);
                }
            }
        }
    }
    gl::UniformMatrix4fv(model,1,GL_TRUE,Matrix{}.m[0]);
}

} // namespace df::adelaide
