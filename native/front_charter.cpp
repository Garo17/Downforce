#include "gl.hpp"
#include "front.hpp"
#include <algorithm>
#include <numbers>

namespace df::ui {
namespace {
void geography(Front& f,const Json& nations,int home) {
    auto& b=f.b;
    Box map{607,182,613,381};
    b.rect(map,dark);b.lattice(map.inset(10),24,0x8ac6bd,.1f);
    auto s=map.inset(58);
    std::vector<Point> coords;
    for (auto& country:nations.as_array())
        coords.push_back({country["east"].get<float>(),-country["north"].get<float>()});
    auto [west,east]=std::ranges::minmax_element(coords,{},&Point::x);
    auto [north,south]=std::ranges::minmax_element(coords,{},&Point::y);
    auto x0=west->x,y0=north->y;
    float dx=std::max(1.f,east->x-x0),dy=std::max(1.f,south->y-y0);
    for (auto& v:coords) v={s.x+(v.x-x0)*s.w/dx,s.y+18+(v.y-y0)*(s.h-28)/dy};
    // Spread overlapping labels in the schematic, keeping the trade routes.
    for (int k=0;k<32;++k) for (size_t i=0;i<coords.size();++i) for (size_t j=i+1;j<coords.size();++j) {
        auto& a=coords[i];auto& d=coords[j];
        if (std::abs(a.x-d.x)>87 || std::abs(a.y-d.y)>52) continue;
        Point v=(a-d);v.x*=.35f;
        auto norm=std::hypot(v.x,v.y);
        if (norm<1) v={1,-1};
        v=v*(2.f/std::max(1.f,norm));
        a=a+v;d=d-v;
        for (auto pos:{&a,&d}) {
            pos->x=std::clamp(pos->x,s.x,s.right());pos->y=std::clamp(pos->y,s.y+7,s.bottom()-8);
        }
    }
    for (size_t i=0;i<coords.size();++i) {
        Point p=coords[i],start=p;
        auto vertex=[&](int n) {
            float angle=2*std::numbers::pi_v<float>*n/26;
            float r=.8f+.22f*std::sin(50.f*float(i)+n*7.8f)+.13f*std::sin(14.f*float(i)+n*2.6f);
            return p+Point{44*std::cos(angle),31*std::sin(angle)}*r;
        };
        start=vertex(0);
        for (int j=1;j<=26;++j) {
            auto q=vertex(j%26);
            b.triangle(p,start,q,0x194642);b.rule(start,q,0x427569,.8f);start=q;
        }
    }
    for (size_t i=0;i<coords.size();++i) if (int(i)!=home) {
        Point a=coords[home],target=coords[i],prev=a;
        float bow=std::min(105.f,std::abs(a.x-target.x)*.26f);
        for (int j=1;j<=96;++j) {
            float t=j/96.f;
            Point v=a*(1-t)+target*t;v.y-=bow*4*t*(1-t);
            if (j%3!=1) b.rule(prev,v,0x96d8c6,.92f);
            prev=v;
        }
    }
    for (size_t i=0;i<coords.size();++i) {
        auto p=coords[i];auto& nation=nations[i];bool here=int(i)==home;
        if (here) {b.ellipse(p,10,10,gold);b.ellipse(p,9,9,dark);}
        auto dye=here ? gold:0x92e0c2;
        b.polygon({{p.x-4,p.y},{p.x,p.y-4},{p.x+4,p.y},{p.x,p.y+4}},dye);
        b.label(p.x,p.y+15,upper(nation["name"].as_string()),10,here?card:dye,Face::mono,82,Align::centre);
        auto id="nation"+std::to_string(i);
        b.link(id,{p.x-39,p.y-10,78,40},0,nation["capital"].as_string());
        f.actions[id]=[&f,i]{f.founder.base=int(i);};
    }
    b.label(627,198,"UBV    /    MOTOR CLUBS",11,gold,Face::mono,295,Align::left,1);
    b.label(1200,198,"N  ↑",11,0x92e0c2,Face::mono,70,Align::right);
    b.label(627,538,"FREIGHT ROUTES    /    SCHEMATIC",10,0x92e0c2);
}
}
void Front::charter() {
    auto& nations=config.document()["countries"];
    auto& nation=nations[founder.base];
    int count=int(nations.size());
    b.header("FOUNDING CHARTER",1967,"GP1    /    01");
    b.title(50,110,"FULL CAMPAIGN",28);
    b.label(1223,117,"1947 - 1966    /    PREHISTORY",11,teal,Face::mono,522,Align::right,1);
    b.rect({51,154,1171,1},dim);
    b.title(51,182,upper(founder.name)+"  /  "+upper(career::origins[founder.origin]),20,ink,518);
    b.label(51,219,"Keep control. Meet an annual bank covenant.",12,dim,Face::body,524);
    b.label(51,271,"01   HOME COUNTRY",11,teal,Face::mono,512,Align::left,1);
    arrows("base",{51,299,514,40},nation["name"].as_string()+"   /   "+nation["capital"].as_string(),
        [this,count]{founder.base=(founder.base+count-1)%count;},
        [this,count]{founder.base=(founder.base+1)%count;},VK_LEFT,VK_RIGHT);
    b.label(51,357,"Industry "+nation["industry"].dump()+"/5    Tradition "+nation["tradition"].dump()+"/5    "+nation["bloc"].as_string()+" bloc",11,ink,Face::mono,513);
    b.label(51,405,"02   PRINCIPAL'S AMBITION",11,teal,Face::mono,512,Align::left,1);
    arrows("ambition",{51,434,514,40},std::string(career::ambitions[founder.ambition]),
        [this]{founder.ambition=(founder.ambition+6)%7;},[this]{founder.ambition=(founder.ambition+1)%7;},VK_UP,VK_DOWN);
    b.label(51,512,"03   CAREER SAVING",11,teal,Face::mono,512,Align::left,1);
    select("open-slots",{51,539,250,44},"1   OPEN SLOTS",'1',!founder.ironman,[this]{founder.ironman=false;});
    select("ironman",{315,539,250,44},"2   IRONMAN",'2',founder.ironman,[this]{founder.ironman=true;});
    b.label(51,603,founder.ironman ? "One rolling file. Resume the latest session without rewinding.":"Save during sessions and keep separate copies.",12,dim,Face::body,516);
    geography(*this,nations,founder.base);
    b.label(608,591,"40 historic races run before your first winter.",14,ink,Face::bold,602);
    b.label(608,625,"Allow several minutes. Esc suspends the current race.",12,dim,Face::body,602);
    back("found");
    button({"creator-pack","DATA PACK   P",'P'},{232,688,174,43});
    b.label(438,703,"← →   Home country   /   ↑ ↓   Ambition",11,teal,Face::mono,387);
    button({"sign","SIGN CHARTER    ENTER",VK_RETURN,Style::accept},{849,683,372,51},[this]{create(Mode::GP1);});
}
} // namespace df::ui
