#include "gl.hpp"
#include "front.hpp"
#include <algorithm>

namespace df::ui {
namespace {
using Series=career::SessionKind;
std::string series(const career::SessionSpec& s) {
    if (s.kind==Series::Junior) return "JUNIOR CUP";
    if (s.kind==Series::Historical) return "PREHISTORY";
    return "GRAND PRIX ONE";
}
}
void Front::calendar() {
    const auto& c=book.value();
    bool season=c.mode()==Mode::Championship;
    bool past=!c.founded();
    bool saved=next && !next->checkpoint.is_null();
    bool complete=c.complete();
    bool junior=next && next->kind==Series::Junior;
    int y=next?next->year:c.year();
    auto name=c.teams().front();
    bool delegating=page=="delegate";
    b.header(delegating?"DELEGATE RACES":"SEASON DESK",y,c.ironman()?"IRONMAN":season?"CHAMPIONSHIP":"CAREER");
    b.title(50,104,upper(past?"THE EARLY YEARS":name),39,ink,755);
    b.label(1228,117,next ? series(*next)+"   /   "+digits(next->round+1):complete?"FINAL CLASSIFICATION":"WINTER",
        12,teal,Face::mono,417,Align::right,1.5f);
    b.rect({51,159,1176,1},ink);
    b.panel({50,180,676,459});
    b.rect({50,180,676,51},teal);
    b.label(70,199,past?"HISTORIC FIELD":"RACE CALENDAR",12,card,Face::mono,422,Align::left,1);
    if (past && next) {
        b.label(704,199,"1947 - 1966",12,card,Face::mono,173,Align::right);
        for (int i=0;i<6;++i) {
            auto& driver=next->grid[i];float top=247.f+56*i;
            b.rect({69,top,634,48},i%2?paper:field);
            b.label(83,top+17,digits(i+7),14,teal);
            b.label(152,top+17,driver.name,14,ink,Face::bold,251);
            b.label(695,top+17,upper(driver.teamName),12,dim,Face::mono,251,Align::right);
        }
        int done=(y-1947)*2+next->round;
        b.meter({70,594,630,6},done/40.,teal);
        b.label(70,613,std::to_string(done)+" OF 40 HEATS COMPLETE",11,teal);
    } else {
        auto tracks=c.calendar();auto people=c.names();
        const auto laps=c.raceDistance();
        b.label(702,199,std::to_string(laps)+(laps==1?" LAP":" LAPS"),11,card,Face::mono,158,Align::right);
        for (int i=0;i<12;++i) {
            float top=239.f+32.3f*i;
            bool current=i==c.rounds() && !c.winter();
            b.rect({62,top,651,30},current ? gold:i%2 ? paper:card);
            b.label(78,top+10,digits(i+1),11,current?ink:dim);
            b.label(131,top+9,readable(tracks[i]),12,ink,Face::bold,221);
            if (i<c.rounds()) {
                auto& r=c.season()["records"][i];
                auto winner=r["order"][0].get<int>();
                auto title=r["finish"][winner].is_null() ? "NO FINISHER":digits(winner+7)+"  "+people[winner];
                b.label(378,top+10,title,11,teal,Face::mono,220);
                b.label(697,top+10,r["weather"].as_string(),10,dim,Face::mono,81,Align::right);
            } else if (current) b.label(697,top+10,junior?"JUNIOR CUP FIRST":saved?"SESSION SAVED":"NEXT ROUND",11,ink,Face::mono,265,Align::right);
        }
    }
    Box panel{748,180,479,459};b.panel(panel);
    if (delegating && next) {
        b.label(772,204,"TEAM ORDERS",11,teal,Face::mono,379,Align::left,1.5f);
        b.title(771,233,"DELEGATE RACES",31,ink,433);
        b.body({772,296,423,91},"Your drivers and strategist will complete each session. You can suspend a run with Esc and resume it later.",14,dim);
        button({"one","THIS EVENT    1",'1',Style::soft},{772,405,429,50},[this]{startWork(1);});
        button({"three","NEXT THREE EVENTS    3",'3',Style::soft},{772,468,429,50},[this]{startWork(3);});
        button({"rest",past?"ALL HISTORIC HEATS    ENTER":"REST OF SEASON    ENTER",VK_RETURN,Style::selected},{772,531,429,62},
            [this,past]{startWork(past?40:15);});
        back("calendar","SEASON DESK");return;
    }
    if (next) {
        auto& s=*next;
        b.label(772,203,series(s)+"   /   "+std::to_string(s.laps)+(s.laps==1?" LAP":" LAPS"),11,teal,Face::mono,430,Align::left,1);
        b.title(770,237,upper(readable(s.track)),34,ink,432);
        b.rect({772,288,429,1},line);
        auto conditions=upper(s.weather)+"   /   "+(s.reliability=="off"?"DAMAGE OFF":"NORMAL DAMAGE");
        if (season && s.year!=career::firstYear) conditions+="   /   "+
            (s.grid[0].turbo ? "1.5 L TURBO":fixed(s.rules.naturallyAspiratedLitres)+" L N/A");
        b.label(772,310,conditions,11,dim,Face::mono,426);
        for (int i=0;i<6;++i) {
            float yy=352.f+i*32;
            b.label(772,yy,digits(i+7),11,teal);
            b.label(821,yy,s.grid[i].name,12,ink,Face::bold,188);
            b.label(1202,yy,upper(s.grid[i].teamName),10,dim,Face::mono,178,Align::right);
        }
        if (season && !saved) {
            button({"suspension","SUSPENSION S",'S',Style::soft},{772,539,148,36});
            button({"brakes","BRAKES F2",VK_F2,Style::soft},{928,539,132,36});
            button({"gears","GEARS F3",VK_F3,Style::soft},{1068,539,134,36});
        }
        button({"delegate","DELEGATE RACES   D",'D',Style::soft},{772,season && !saved?584.f:554.f,430,47});
        if (saved) b.label(772,616,"SESSION STORED    /    "+std::string(c.ironman()?"IRONMAN":"OPEN SLOTS"),10,teal);
    } else if (complete) {
        b.title(771,207,c.retired()?"RETIRED":"SEASON COMPLETE",33,ink,429);
        b.label(772,291,"CHAMPION",11,teal);b.label(772,323,c.standings().front().name,22,ink,Face::bold,426);
        b.label(772,392,"CONSTRUCTORS",11,teal);b.label(772,424,c.standings(true).front().name,22,ink,Face::bold,426);
        if (c.decisionDue()) button({"retrospective","CAREER RETROSPECTIVE    A",'A',Style::soft},{772,551,430,50});
    } else {
        b.title(771,209,"WINTER",35);b.body({772,283,404,150},"Sign both drivers in the market, then enter your team for the coming season.",15);
    }
    back(season || past ? "garage":"office",season || past ? "GARAGE":"OFFICE");
    if (!past) button({"table","STANDINGS   T",'T',Style::soft},{231,688,193,43});
    if (season) button({"new-season","NEW SEASON",0,Style::soft},{436,688,150,43});
    else button({"files","FILES  F12",VK_F12,Style::soft},{436,688,150,43});
    if (saved && !c.ironman()) button({"restart","RESTART",0,Style::soft},{598,688,139,43},[this]{
        confirm("Discard this suspended weekend and return to the first session?","RESTART",[this]{
            edit([](Book& value){journal::restart(value);});go("calendar");
        });
    });
    if (next) primary("enter",{749,680,478,55},saved?"RESUME":past?"HISTORIC HEAT":junior?"JUNIOR CUP":"RACE WEEKEND",[this]{startWork(0);});
    else if (c.retired()) primary("retrospective",{749,680,478,55},"RETROSPECTIVE");
    else if (c.decisionDue()) primary("retrospective",{749,680,478,55},"REVIEW CAREER");
    else if (complete && c.mode()==Mode::Quick && y==career::lastHistoricalYear) primary("retrospective",{749,680,478,55},"REVIEW CAREER");
    else if (complete && season) primary("new-season",{749,680,478,55},"NEW CHAMPIONSHIP");
    else if (complete) primary("advance",{749,680,478,55},"CONTINUE TO "+std::to_string(y+1),[this]{
        edit([this](Book& value){value.advance(root/"circuits",home);});landing();
    });
    else primary("market",{749,680,478,55},"DRIVER MARKET");
}
void Front::table() {
    const auto& c=book.value();
    b.header("CHAMPIONSHIP TABLE",c.year(),digits(c.rounds())+"  /  12 ROUNDS");
    b.title(50,104,"STANDINGS",35);
    auto rows=[&](float top,bool teams) {
        b.rect({51,top,1175,39},teal);
        b.label(68,top+14,teams?"CONSTRUCTORS":"DRIVERS",11,card,Face::mono,219,Align::left,1.5f);
        for (int j=0;j<12;++j) b.label(374.f+51*j,top+14,digits(j+1),10,card,Face::mono,40,Align::centre);
        b.label(1035,top+14,"WINS",10,card,Face::mono,67,Align::centre);
        b.label(1140,top+14,"POINTS",10,card,Face::mono,100,Align::centre);
        int row=0;
        for (auto& entry:c.standings(teams)) {
            float y=top+44+row*41.f;
            b.rect({51,y,1175,38},row%2?field:card);
            b.label(70,y+13,digits(row+1),12,teal);
            b.label(121,y+12,entry.name,13,ink,Face::bold,211);
            for (int j=0;j<int(entry.scores.size());++j) {
                bool lost=std::ranges::find(entry.dropped,j)!=entry.dropped.end();
                b.label(374.f+51*j,y+14,std::to_string(entry.scores[j]),11,lost?line:ink,Face::mono,43,Align::centre);
                if (lost) b.rect({360.f+51*j,y+18,29,1},red);
            }
            b.label(1035,y+13,std::to_string(entry.wins),12,ink,Face::mono,73,Align::centre);
            b.label(1140,y+12,entry.excluded?"EXCL":std::to_string(entry.points),14,teal,Face::bold,102,Align::centre);
            ++row;
        }
    };
    rows(160,false);rows(476,true);
    back("calendar","SEASON DESK");
    b.label(1217,703,"Struck scores are dropped from the total.",12,dim,Face::body,760,Align::right);
}
} // namespace df::ui
