#include "adelaide_pit_boards.hpp"
#include "personnel_internal.hpp"

#include <format>

namespace df::personnel {
namespace {
using namespace detail;
constexpr double centre=1.055,gripSpace=.36;
constexpr std::array rows{.548,.25,-.02,-.288};

std::string gap(const Race& race,std::size_t front,std::size_t back)
{
    for (auto i:{front,back})
        if (const auto* timer=race.lapTimer(i);timer && timer->invalid) return "--";
    const auto progress=[&](std::size_t i) {
        const auto& car=race.cars[i];
        if (!car.finished) return race.progress(i);
        const auto* timer=race.lapTimer(i);
        return race.length()*double(timer?timer->laps:std::max(0,car.lap-1));
    };
    const double distance=std::max(0.,progress(front)-progress(back));
    const int laps=int((distance+1e-6)/race.length());
    if (laps) return std::to_string(laps)+"L";
    if (race.cars[front].finished && race.cars[back].finished) return "--";
    return std::format("{:.0f}M",distance);
}

Matrix station(const Stage& s,int number)
{
    constexpr std::array boxes{-152,-96,-40};
    const int index=number-7;
    const bool japan=s.track.originalSuzuka();
    const int metres=s.race.cars.size()==26 ? (japan?-182:-190)+7*index:boxes.at(index/2)+(index%2?4:-4);
    const auto route=s.track.baseRoute();
    const auto i=route.size()-std::size_t(-metres);
    auto f=route[i+1]-route[i-1];
    f=f*(1/f.length());
    const auto towards=xyz(f.y,-f.x);
    const auto base=s.ground(route[i]-xy(towards)*(japan?9.54:8.39),.60);
    return basis(xyz(f)*-1.f,towards,xyz(0,0,1),base);
}

struct Motion {
    double amount=0,lift=0,grasp=0,work=0,look=0;
    bool presenting=false;
};
Motion gesture(Vec position,double time,int direction,bool finished,bool working)
{
    constexpr double present=100,stowed=-52;
    const double distance=position.x*direction;
    if (finished && (distance>=0 || !working)) return {};
    const double ready=ease(time,-2,0);
    if (position.y>1 && position.y<22 && distance>=stowed && distance<=present) {
        const auto travel=std::min(present-distance,time*60);
        const auto grasp=ease(travel,0,10)*ease(distance,stowed,-34);
        const auto lift=ease(travel,8,24)*ease(distance,-35,-9);
        const auto swing=ease(std::min(travel/30,(distance+18)/18),0,1);
        const auto look=1-ease(distance,-27,23)*ease(ready,.64,1);
        return {swing,lift,grasp,ready,ready*look,time>0 && distance>-18};
    }
    const double before=std::abs(distance-present),after=std::abs(distance-stowed);
    const double work=ready*(1-ease(std::hypot(std::min(before,after),position.y-8),7,75));
    return {0,0,0,work,ease(work,0,.35)*(before<after?1-ease(work,.64,1):1),false};
}

void row(std::vector<Vertex>& vertices,std::string_view word,int layer,int direction,
         double z,double start,double width,double height)
{
    constexpr std::string_view glyphs[]{"0123456789ML-^vP","0123456789LAPS  "};
    for (std::size_t i=0;i<word.size();++i) {
        const auto glyph=glyphs[layer].find(word[i]);
        if (glyph==std::string_view::npos) continue;
        std::array<Vertex,4> tile;
        constexpr std::array dx{0,1,1,0},dy{0,0,1,1};
        for (int j=0;j<4;++j) {
            tile[j]={{.023f*direction,float(centre-direction*(start+(i+dx[j])*width)),float(z+(.5-dy[j])*height)},
                     {float(direction),0,0},
                     {float((glyph%8+.015+.97*dx[j])/8),float((glyph/8+.015+.97*dy[j])/2),
                      float(-1-firstPitCardSheet-layer)},.035f};
        }
        for (int j:{0,1,2,0,2,3}) vertices.push_back(tile[j]);
    }
}

void cards(const Stage& s,const Matrix& frame,int direction,int number,int place,int left,
           std::string_view ahead,std::string_view behind)
{
    auto& sheet=s.frame.cloth.emplace_back(Cloth{{},frame,number});
    auto& v=sheet.vertices;
    v.reserve(120);
    row(v,std::format("{:02}",number),1,direction,rows[0],-.51,.206,.25);
    row(v,std::format("P{:02}",place),0,direction,rows[0],-.067,.19,.25);
    const auto interval=[&](std::string_view arrow,std::string_view value,int line) {
        const double width=std::min(.19,.79/value.size());
        row(v,arrow,0,direction,rows[line],-.51,.185,.24);
        row(v,value,0,direction,rows[line],.5-value.size()*width,width,.25);
    };
    interval("^",ahead,1);
    interval("v",behind,2);
    row(v,"LAPS",1,direction,rows[3],-.50,.116,.16);
    const auto laps=std::to_string(left);
    const double width=std::min(.20,.52/laps.size());
    row(v,laps,0,direction,rows[3],.5-laps.size()*width,width,.235);
}

Matrix pose(const Stage& s,const Matrix& base,int number,int direction,const Motion& m)
{
    const auto phase=number*2.3999632297;
    const auto sway=std::sin(2.1*s.now+phase),settle=std::cos(3.7*s.now-phase);
    const auto swing=ease(m.amount,.13,1),down=1-m.lift;
    const auto angle=std::lerp(pi/2,.205+.048*std::sin(phase)+.024*sway,swing);
    const auto tilt=(1.32+.10*std::sin(phase))*down;
    const auto roll=swing*(.044*std::cos(phase)+.015*settle+.008*sway);
    const auto frame=at(xyz(direction*.12*down+swing*.018*sway,.45-.055*down+swing*(.31+.009*settle),
                 1.06+.032*std::sin(phase)+.20*ease(m.lift,0,.78)+swing*(.07+.013*sway)),
                 direction*angle,-direction*tilt,roll);

    const auto bend=ease(m.work,0,.46)*(1-m.grasp);
    auto body=walking(0,0);
    body.hip=xyz(-direction*.048*bend,.055*bend,.90-.03*m.amount);
    body.lean=.16+.36*m.amount+.22*bend;
    body.twist=direction*(.31*bend-.08*m.amount);
    body.yaw=direction*(-.99+2.10*m.look)+.12*std::cos(phase);
    body.pitch=-.10-(.47+.29*m.work)*m.look*(1-m.grasp);
    for (int i=0;i<2;++i) {
        const int side=2*i-1;
        body.boots[i]=at(xyz(side*.205,-.054+.117*side),-side*.24);
        const bool upper=side==-direction;
        const double free=upper?1-m.grasp:0;
        auto wrist=at({},direction*angle,-direction*tilt*(1-free),roll)*
                   at({},side*(.63-1.77*free)-direction*angle,0,-.43*free);
        const auto handle=point(frame,xyz(0,0,(upper?.5:-.5)*gripSpace));
        Vec palm=handle-wrist.axis(1)*.028f;
        auto rowZ=std::lerp(rows[1],rows[2],ease(m.work,.23,.46));
        rowZ=std::lerp(rowZ,rows[3],ease(m.work,.66,.91));
        const auto slide=std::sin(tau*m.work);
        palm=blend(palm,point(frame,xyz(direction*(.08+.075*slide*slide),.64+.10*slide,rowZ)),free);
        palm.z+=float(.14*std::sin(pi*free));
        body.hands[i]=palm;
        wrist.move(palm);
        body.wrists[i]=wrist;
    }
    actor(s,base,body,Outfit::pit,unsigned(number)%figuresPerRole,Role::board,unsigned(number));
    return base*frame;
}
}

void PitBoards::sample(const Race& race,double time,bool grandPrix,Frame& out,const Floor& floor,const View& view)
{
    const auto* track=race.settings().track && race.settings().track->circuit?
        race.settings().track->circuit.get():nullptr;
    const auto count=race.cars.size();
    if (track!=course_ || time<last_ || count!=size_) displays_={};
    course_=track;
    last_=time;
    size_=count;
    if (!track || !track->hasResponders() || track->baseRoute().size()<192 ||
        (count!=2 && count!=6 && count!=26) || race.lapCount()<=0) return;
    const Stage stage{race,*track,time,out,floor,view};
    std::array<std::size_t,26> order{};
    std::size_t active=0;
    for (std::size_t i=0;i<count;++i)
        if (!race.cars[i].retired) order[active++]=i;
        else if (const auto number=race.cars[i].number;number>=7 && number<=32) displays_[number-7]={};
    const auto ranked=std::span(order).first(active);
    std::ranges::sort(ranked,{},[&](std::size_t i){return race.cars[i].position;});
    const bool finalPass=grandPrix && active && race.cars[ranked.front()].finished;
    const int direction=track->reverse?-1:1;
    std::string ahead="--";
    for (std::size_t rank=0;rank<ranked.size();++rank) {
        const auto i=ranked[rank];
        const auto& car=race.cars[i];
        const auto behind=rank+1<ranked.size()?gap(race,i,ranked[rank+1]):"--";
        if (car.number<7 || car.number>(count==26?32:12)) {ahead=behind;continue;}
        const auto base=station(stage,car.number);
        const auto* timer=race.lapTimer(i);
        int left=std::max(0,race.lapCount()-(timer?int(timer->laps):car.lap-1));
        if (car.finished) left=0;
        else if (finalPass) left=std::min(left,1);
        auto& display=displays_[car.number-7];
        const auto motion=gesture(inverse(base,xyz(car.x,car.y)),time,direction,car.finished,display.working);
        if (!display.reading.number || (!display.presenting && motion.presenting))
            display.reading={car.number,int(rank+1),left,ahead,behind};
        display.presenting=motion.presenting;
        display.working=motion.work>0;
        ahead=behind;
        if (!stage.visible(origin(base),4)) continue;
        const auto board=pose(stage,base,car.number,direction,motion);
        stage.push(Part::pitBoardStep,0,base,Role::board,unsigned(car.number));
        stage.push(Part::pitBoard,0,board,Role::board,unsigned(car.number));
        const auto& r=display.reading;
        cards(stage,board,direction,r.number,r.position,r.remaining,r.ahead,r.behind);
    }
}

} // namespace df::personnel
