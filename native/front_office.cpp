#include "gl.hpp"
#include "front.hpp"
#include "office.hpp"
#include "factory.hpp"
#include <algorithm>

namespace df::ui {
namespace {
std::string entryTitle(const career::SessionSpec& s) {
    if (s.kind==career::SessionKind::Historical) return "HISTORIC HEAT    /    "+std::to_string(s.year)+"    /    "+std::to_string(s.round+1)+" OF 2";
    if (s.kind==career::SessionKind::Junior) return "JUNIOR CUP    /    HEAT "+std::to_string(s.round+1);
    return "ROUND "+digits(s.round+1)+" / 12";
}
}
void Front::office() {
    const Book& c=book.value();
    auto& d=c.document();auto& world=c.campaign();
    auto& design=d["designs"][0];auto& wing=d["aero"]["wings"][0];
    bool gp=c.mode()==Mode::GP1;
    const bool suspended=next && !next->checkpoint.is_null();
    const bool winter=c.winter();
    auto team=c.teams().front();
    auto members=c.names();
    int year=c.year();
    b.header("TEAM OFFICE",year,"SEASON "+digits(year-1966)+(gp&&year<=1999?" / 33":std::string()),false);
    b.rect({22,674,1236,1},ink);
    std::vector<Control> items{
        {"office","OFFICE  O",'O',Style::selected},{"market","DRIVERS  T",'T',Style::soft},
        {"staff","STAFF  P",'P',Style::soft},{"works","DEVELOPMENT D",'D',Style::soft},
        {"supply","ENGINES F8",VK_F8,Style::soft},{"lab","DYNO  F9",VK_F9,Style::soft},
        {"wings","WINGS  W",'W',Style::soft},{"accounts","LEDGER  B",'B',Style::soft},
        {"archive","HISTORY H",'H',Style::soft}};
    if (gp) items.push_back({"paddock","PADDOCK F4",VK_F4,Style::soft});
    items.push_back({"files","FILES F12",VK_F12,Style::soft});
    float x=50,width=1189.f-7*(int(items.size())-1),sum=0;
    for (auto& item:items) sum+=float(item.caption.size()+2);
    for (auto& item:items) {
        float w=std::round(width*float(item.caption.size()+2)/sum);
        b.button(item.id,{x,95,w,42},item.caption,item.key,item.style,{},11);x+=w+7;
    }
    b.panel({50,152,740,281});
    b.rect({50,152,6,281},teal);
    std::string base=gp ? world["config"]["countries"][world["base"].get<size_t>()]["capital"].as_string():"QUICK CAREER";
    b.label(76,172,upper(base)+"   /   "+upper(career::origins[d["origin"].get<int>()]),11,dim,Face::mono,580,Align::left,1);
    b.title(75,186,upper(team),40,ink,578);
    b.rect({76,230,697,1},dim);
    b.rect({685,192,86,28},teal);b.label(728,201,"TYPE "+digits(year-1966),10,card,Face::mono,77,Align::centre);
    b.label(76,248,wing.value("stage",0)?"AERO PACKAGE":"WINGLESS",11,teal,Face::mono,231,Align::left,1.5f);
    int power=440+8*design.value("engine",0),mass=600-4*design.value("chassis",0);
    b.label(76,275,std::to_string(power)+" hp  /  "+std::to_string(mass)+" kg",18,ink,Face::bold,246);
    b.label(76,307,"07 + 08    "+std::to_string(100-7*design.value("reliability",0))+"% wear rate",11,dim,Face::mono,245);
    b.label(76,337,"POWER UNIT",10,dim,Face::mono,245,Align::left,1);
    std::string powerUnit="Standard";
    if (auto supply=d.find("suppliers");supply && supply->is_array() && !supply->empty() && (*supply)[0].is_string()) {
        auto key=(*supply)[0].as_string();
        if (!key.empty()) powerUnit=factory::supplier(year,key).name;
    }
    b.label(76,364,powerUnit,14,ink,Face::bold,249);
    button({"era",d.value("turbo",false)?"TURBO ERA    Y":fixed(c.rules().naturallyAspiratedLitres)+" L   N/A    Y",'Y',Style::soft},{76,390,245,30});
    b.rect({336,236,438,145},field);b.lattice({336,236,438,145},16,teal,.11f);
    b.border({336,236,438,145},line);
    b.label(348,242,"CAR 07   /   PLAN",9,teal,Face::mono,167,Align::left,1);
    b.rect({352,314,406,1},line);
    b.label(763,242,"GP"+digits(year%100)+"-001",9,teal,Face::mono,110,Align::right,1);
    Plate plate{7,liveries.at(d["paint"].get<size_t>()),wing.value("front",0)>0,wing.value("rear",0)>0};
    plate.yaw=0;
    if (gp) plate.sponsors=office::sponsorPanels(c);
    carPlan(b,{556,314},61,plate);
    button({"inspect","INSPECT 3D   J",'J',Style::soft},{586,390,188,30});
    b.panel({809,152,421,281});
    b.label(828,167,next ? entryTitle(*next):c.retired()?"RETIRED":winter?"WINTER":"SEASON COMPLETE",11,teal,Face::mono,376,Align::left,1);
    auto track=next ? next->track:winter ? c.calendar()[0]:"Final standings";
    b.title(827,198,readable(track),25,ink,373);
    b.rect({827,232,383,1},line);b.rect({1085,239,124,59},paper);
    auto financial=[&](float left,std::string_view title,int value,Colour colour) {
        b.label(left,248,title,9,dim,Face::mono,116,Align::left,1);
        b.label(left,270,money(value),18,colour,Face::bold,115);
    };
    financial(828,"FUNDS",c.funds(),ink);financial(961,"RESERVED",c.reserved(),ink);
    financial(1093,"AVAILABLE",c.available(),c.available()<0?red:teal);
    auto table=c.standings(true);
    int rank=1,points=0;
    for (auto& row:table) {if (!row.index) {points=row.points;break;}++rank;}
    b.label(828,315,"CONSTRUCTORS    /    "+(!c.rounds()?std::string("NO RESULTS"):"P"+std::to_string(rank)+"   "+std::to_string(points)+" PTS"),
        11,teal,Face::mono,379,Align::left,1);
    for (int i=0;i<12;++i) b.rect(Box{829,339,381,6}.column(i,12,5),i<c.rounds()?teal:line);
    if (next) button({"delegate",suspended ? "RESUME SESSION":"DELEGATE RACES",0,Style::soft},{828,389,382,32},
        [this,suspended]{if (suspended) startWork(0);else go("delegate");});
    else if (winter) button({"register","ENTER SEASON",0,Style::soft},{828,389,382,32},[this]{enter(false);});
    else button({"table","CHAMPIONSHIP TABLE",0,Style::soft},{828,389,382,32});
    for (int i=0;i<2;++i) {
        float left=i ? 425.f:50.f;
        b.panel({left,450,365,103});
        b.rect({left,450,58,103},teal);
        b.title(left+29,485,digits(7+i),27,card,53,Align::centre);
        auto& deal=d["market"]["seats"][i];
        b.label(left+72,467,members.at(i),17,ink,Face::bold,171);
        int leader=d["market"].value("leader",-1);
        b.label(left+72,497,deal.is_null() ? "OPEN SEAT":leader<0?"EQUAL STATUS":leader==i?"TEAM LEADER":"NUMBER TWO",9,teal,Face::mono,163,Align::left,1);
        b.label(left+72,525,deal.is_null() ? "Choose a driver for this car.":money(deal.value("salary",0))+" / yr    +"+money(deal.value("bonus",0))+
            " / win    "+std::to_string(deal.value("years",0))+" yr left",10,dim,Face::mono,279);
        button({"contract"+std::to_string(i),deal.is_null()?"RECRUIT":"CONTRACT",0,Style::soft},{left+257,468,96,33},[this,i]{seat=i;go("market");});
    }
    b.panel({809,450,421,103});
    b.label(828,466,gp ? "CAMPAIGN AMBITION":"CHAMPIONSHIP",10,teal,Face::mono,380,Align::left,1);
    b.label(828,485,gp ? career::ambitions.at(world["ambition"].get<size_t>()):"Constructors' title",16,ink,Face::bold,380);
    button({"retrospective","CAREER RETROSPECTIVE    A",'A',Style::selected},{828,512,382,31});
    b.rect({51,565,1177,1},line);
    b.label(50,588,"DEPARTMENTS",10,dim,Face::mono,109,Align::left,1);
    bar({168,575,1056,35},{{"crew","PIT CREW U",'U',Style::soft},{"strategist","STRATEGIST I",'I',Style::soft},{"technical","TECHNICAL G",'G',Style::soft},
        {"parts","PARTS F7",VK_F7,Style::soft},{"materials","MATERIALS F6",VK_F6,Style::soft},{"factory","FACTORY V",'V',Style::soft},{"research","RESEARCH R",'R',Style::soft}});
    b.label(50,632,"CAR SETUP",10,dim,Face::mono,109,Align::left,1);
    bar({168,620,449,35},{{"suspension","SUSPENSION S",'S',Style::soft},{"brakes","BRAKES F2",VK_F2,Style::soft},{"gears","GEARS F3",VK_F3,Style::soft}});
    back("garage","GARAGE");
    button({"found","NEW CAREER",0,Style::soft},{230,688,144,43},[this]{founder=career::defaultsFor(Mode::Quick);founder.seed=unsigned(std::chrono::steady_clock::now().time_since_epoch().count())&0x7fffffff;go("found");});
    button({winter?"market":"calendar",winter?"DRIVER MARKET    ENTER":"SEASON DESK    ENTER",VK_RETURN,Style::accept},{844,684,386,51});
}

void Front::enter(bool fill) {
    edit([fill](Book& c) {
        if (fill) for (int which=0;which<2;++which) {
            auto candidates=c.roster();
            if (std::ranges::any_of(candidates,[which](auto& d){return d.seat==which;})) continue;
            std::stable_sort(candidates.begin(),candidates.end(),[](auto& a,auto& d){return a.asking<d.asking;});
            for (auto& d:candidates) if (!d.seat && !d.retired) {
                auto quote=c.quote(which,d.id,d.asking,0,1);
                if (quote.counter<=0 || !c.quote(which,d.id,quote.counter,0,1).accepted) continue;
                c.sign(which,d.id,quote.counter,0,1);break;
            }
        }
        c.registerSeason();
    },"Drivers registered. The season is open.");
    go("calendar");
}
} // namespace df::ui
