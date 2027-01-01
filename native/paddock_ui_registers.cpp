#include "gl.hpp"
#include "paddock_ui_internal.hpp"
#include "staff_ui_internal.hpp"
#include "office_internal.hpp"
#include <algorithm>
#include <set>
#include <tuple>

namespace df::ui::paddock {
namespace {
using career::detail::RaceRecord;
using career::firstYear;
using career::firstHeatYear;

struct Filing {
    int year=0,round=0;
    std::string role,entrant,detail;
    enum Source { none,gp1,past,junior,pastPapers,juniorPapers } source=none;
};

struct Posting {int year;std::string name,team,role;int salary,term;};
std::vector<Posting> staffRolls(const Book& c) {
    std::vector<Posting> result;
    std::set<std::tuple<int,std::string,std::string,std::string,int,int>> seen;
    std::set<int> covered;
    const auto post=[&](int y,std::string name,std::string team,std::string role,int salary=0,int term=0) {
        if (seen.emplace(y,name,team,role,salary,term).second)
            result.push_back({y,std::move(name),std::move(team),std::move(role),salary,term});
    };
    for (const auto& roll:c.campaign()["archive"]["staff"].as_array()) {
        const auto y=integer(roll,"year");
        covered.insert(y);
        for (const auto& member:roll["people"].as_array())
            post(y,str(member,"name"),str(member,"team"),str(member,"role"),integer(member,"salary"),integer(member,"term"));
    }
    for (int y=firstYear;y<=c.year();++y) {
        if (covered.contains(y) && y!=c.year()) continue;
        const auto& s=c.season(y);
        const auto teams=c.teams(y);
        const auto& staff=optional(s,"staff");
        if (staff.contains("seats") && staff.contains("people")) for (int i=0;i<std::min(2,count(staff["seats"]));++i) {
            const auto& person=item(staff["people"],item(staff["seats"],i).get<int>());
            post(y,office::raceEngineerName(person),teams.front(),"Race engineer "+digits(i+7),person.value("salary",0),person.value("years",0));
        }
        for (int i=0;i<3;++i) {
            const auto& tech=item(s["technical"],i);
            post(y,str(tech["director"],"name"),teams.at(i),"Technical director");
            post(y,str(tech["designer"],"name"),teams.at(i),"Chief designer");
        }
        const auto& strategist=optional(s,"strategist");
        if (!strategist.is_null()) post(y,str(strategist,"name"),teams.front(),"Race strategist");
    }
    return result;
}

const Json& cup(const Book& c,bool junior) {return c.campaign()[junior?"academy":"past"];}

personnel::Desks& staffDesk(Front& f) {
    const auto& c=*f.book;
    auto& staff=f.state<personnel::Desks>("staff-ui");
    const auto id=c.document()["seed"].dump()+"/"+c.teams().front()+"/"+std::to_string(c.year())+"/"+std::to_string(int(c.mode()));
    if (staff.identity!=id) {
        staff={};staff.identity=id;staff.juniorClub=std::max(0,c.campaign()["academy"].value("patron",-1));
    }
    return staff;
}

void support(Front& f,Visit& v,bool junior,int race,bool papers=false) {
    if (junior) {
        auto& staff=staffDesk(f);
        staff.juniorResult=race;
        staff.entryPapers=papers;
        f.state<std::string>("paddock-archived-from")=f.page;
        f.go("staff-junior-results");
    } else {
        v.choices["historic-race"]=race;
        v.choices["historic-papers"]=int(papers);
        f.go("paddock-prehistory");
    }
}

std::vector<Filing> driverRecord(const Book& c,const std::string& name) {
    std::vector<Filing> filings;
    for (int year=c.year();year>=firstYear;--year) {
        const auto& records=c.season(year)["records"];
        const auto names=c.names(year),teams=c.teams(year);
        const auto driver=std::ranges::find(names,name);
        if (driver==names.end()) continue;
        const auto uid=int(driver-names.begin());
        for (int n=count(records)-1;n>=0;--n) {
            const auto& row=item(records,n);
            const auto& entry=row["entry"];
            if (!career::detail::has(entry["people"],uid)) continue;
            const auto race=RaceRecord::load(row);
            for (int i=0;i<6;++i) if (item(entry["people"],i)==Json(uid) && office::detail::started(race.result,i)) {
                auto result=race.result.finish[i]?"P"+std::to_string(race.position(i)+1):race.result.reasons[i];
                filings.push_back({year,n,"GP1 R"+digits(n+1),teams.at(item(entry["owners"],i).get<int>()),
                    result.empty()?"Retired":std::move(result),Filing::gp1});
            }
        }
    }
    for (bool junior:{true,false}) {
        const auto& races=cup(c,junior)["races"];
        for (int i=count(races)-1;i>=0;--i) {
            const auto& race=item(races,i);
            const auto& people=race["names"].as_array();
            const auto found=std::ranges::find(people,Json(name));
            if (found==people.end()) continue;
            const auto car=int(found-people.begin());
            const auto& order=race["order"].as_array();
            const auto rank=int(std::ranges::find(order,Json(car))-order.begin())+1;
            filings.push_back({integer(race,"year"),i,junior?"Junior Cup":"Pre-1967",item(race["teams"],car/2).as_string(),
                item(race["times"],car).is_null()?"Retired":"P"+std::to_string(rank),junior?Filing::junior:Filing::past});
        }
    }
    std::ranges::stable_sort(filings,std::greater{},&Filing::year);
    return filings;
}

struct File {std::string name,affiliation,terms;const Json* agreement=nullptr;};

std::string employ(const Json& row,bool filed) {
    return money(integer(row,"salary"))+" a year   ·   "+money(integer(row,"bonus"))+" per win   ·   "+row["years"].dump()+
        (filed?" yr from "+row["year"].dump():" yr remaining");
}
std::string clauses(const Json& row) {
    constexpr std::array statuses{"No status guarantee","Equal status","Priority driver","Supporting driver"};
    constexpr std::array goals{"No finish target","Podium","Top four","Classified finish"};
    return row["starts"].dump()+" starts   /   "+statuses.at(integer(row,"status"))+"   /   "+row["tests"].dump()+
        " tests   /   "+(row["first"].as_bool()?"First choice of prototypes   /   ":"")+goals.at(integer(row,"target"));
}

std::vector<File> contractFiles(const Book& c,int y,int kind) {
    const auto& data=c.document();
    const auto& world=c.campaign();
    std::vector<File> result;
    if (kind==0) {
        const auto teams=c.teams(y);
        const auto& people=data["market"]["drivers"];
        const auto& past=y<c.year()?item(data["history"],y-firstYear):data;
        const auto& deals=y<c.year()?past["contracts"]:data["market"]["seats"];
        const auto& agreements=world["contracts"]["agreements"].as_array();
        std::set<const Json*> used;
        const auto append=[&](const Json& a,File file) {
            file.terms=employ(a,true);
            file.agreement=&a;
            result.push_back(std::move(file));
            used.insert(&a);
        };
        for (int i=0;i<count(deals);++i) {
            const auto& row=item(deals,i);
            if (row.is_null()) continue;
            File leaf{str(item(people,integer(row,"driver")),"name"),teams.at(i/2)+"   /   No. "+digits(i+7),employ(row,false)};
            const auto filed=std::find_if(agreements.rbegin(),agreements.rend(),[&](const Json& value){
                return integer(value,"year")==y && integer(value,"seat")==i && value["driver"]==row["driver"] &&
                    value["salary"]==row["salary"] && value["bonus"]==row["bonus"] && value["years"]==row["years"] &&
                    (str(value,"state")=="Signed" || str(value,"state")=="Closed");
            });
            if (filed!=agreements.rend()) append(*filed,std::move(leaf));
            else result.push_back(std::move(leaf));
        }
        for (const auto& a:agreements) if (integer(a,"year")==y && !used.contains(&a))
            append(a,{str(a,"name"),teams.front()+"   /   No. "+digits(integer(a,"seat")+7),{}});
        for (const auto& journal:past["journal"].as_array()) {
            const auto& text=journal.as_string();
            if (!(text.starts_with("07   ") || text.starts_with("08   ")) || text.find("k / yr")==text.npos) continue;
            const auto end=text.find("   ",5);
            if (end==text.npos) continue;
            result.push_back({text.substr(5,end-5),teams.front()+"   /   No. "+text.substr(0,2)+"   /   Signature journal",text.substr(end+3)});
        }
    } else if (kind==1) {
        for (const auto& posting:staffRolls(c)) if (posting.year==y && posting.term && posting.role.starts_with("Race engineer"))
            result.push_back({posting.name,posting.team+"   /   "+posting.role,money(posting.salary)+" a year   ·   "+
                std::to_string(posting.term)+" yr remaining"});
    } else if (kind==2) {
        const auto prefix=std::to_string(y)+"   ";
        for (const auto& row:world["motors"]["contracts"].as_array()) if (row.as_string().starts_with(prefix))
            result.push_back({c.teams(y).front(),"Power-unit agreement",row.as_string().substr(prefix.size())});
    } else {
        constexpr std::array panels{"Nose","Side panels","Tail"};
        constexpr std::array bonus{"Retainer","Podiums","Wins"};
        for (const auto& row:world["sponsors"]["contracts"].as_array()) if (integer(row,"year")==y) {
            const auto name=str(item(world["config"]["sponsors"],integer(row,"sponsor")),"name");
            result.push_back({name,std::string(panels.at(integer(row,"panel")))+"   /   "+(row["exclusive"].as_bool()?"Exclusive":"Shared")+
                "   /   "+bonus.at(integer(row,"bonus")),money(integer(row,"retainer"))+"   ·   "+str(row,"demand")});
        }
    }
    return result;
}
}

void archivePeople(Sheet& s) {
    const auto& c=s.c;
    const bool staff=s.selection("arc-staff",2)!=0;
    std::map<std::string,std::vector<Filing>,std::less<>> registry;
    std::map<std::string,int,std::less<>> licences;
    if (staff) {
        for (const auto& p:staffRolls(c)) registry[p.name].push_back({p.year,0,p.role,p.team,
            p.term?money(p.salary)+" / yr   ·   "+std::to_string(p.term)+" yr":""});
        for (bool junior:{false,true}) {
            const auto& series=cup(c,junior);
            const auto& grids=series["grids"].as_array();
            for (int i=0;i<int(grids.size());++i) for (const auto& club:grids[i].as_array()) {
                const int year=(junior?firstYear:firstHeatYear)+i,where=i*(junior?3:2);
                const auto link=junior?Filing::juniorPapers:Filing::pastPapers;
                const auto label=junior?"Junior Cup":"Pre-1967";
                registry[str(club,"engineer")].push_back({year,where,"Club engineer",str(club,"name"),label,link});
                registry[str(club,"manager")].push_back({year,where,"Club principal",str(club,"name"),label,link});
            }
        }
    } else {
        for (const auto& driver:c.roster(true)) licences[driver.name]=driver.id;
        for (bool junior:{false,true}) for (const auto& person:cup(c,junior)["people"].as_array())
            licences.try_emplace(str(person,"name"),integer(person,"market_id"));
        for (const auto& [name,id]:licences) registry.try_emplace(name);
    }
    s.title("Personnel",staff?"STAFF ROLLS":"DRIVER RECORDS");
    s.action("arc-people-mode",{948,235,273,40},staff?"DRIVERS":"TECHNICAL STAFF",[&v=s.v,staff] {
        v.choices["arc-staff"]=!staff;v.choices.erase("arc-person-log");v.person.clear();
    });
    if (registry.empty()) {s.text(317,338,"No files have been opened.",16,ink,Face::body);return;}
    if (const auto focus=registry.find(s.v.person);focus!=registry.end())
        s.v.choices["arc-person"]=int(std::distance(registry.begin(),focus));
    const int i=s.selection("arc-person",int(registry.size()));
    auto& [name,roll]=*std::next(registry.begin(),i);
    if (!staff) roll=driverRecord(c,name);
    else std::ranges::stable_sort(roll,std::greater{},&Filing::year);
    const int pages=(int(roll.size())+5)/6;
    const auto p=s.selection("arc-person-log",pages);
    s.cycle("arc-person",{317,235,612,40},name+(staff?"":"   /   Driver"),int(registry.size()),true,0,
        [&v=s.v]{v.person.clear();v.choices.erase("arc-person-log");});
    if (roll.empty()) s.text(317,341,"No race starts filed for this driver.",15,ink,Face::body,901);
    for (int n=0;n<6 && n+6*p<int(roll.size());++n) {
        const auto& file=roll[n+6*p];
        const auto row=303.f+48*n;
        s.sheet({317,row,904,42},file.year);
        s.text(333,row+21,std::to_string(file.year),13,teal);
        s.text(428,row+21,file.role,14,ink,Face::bold,236);
        s.text(684,row+21,file.entrant,13,ink,Face::body,204);
        s.text(902,row+21,file.detail,12,ink,Face::mono,185);
        if (file.source!=Filing::none) s.action("arc-person-result-"+std::to_string(n),{1092,row+5,114,31},
            file.source>=Filing::pastPapers?"PAPERS":"RESULT",[&f=s.f,&v=s.v,file] {
                if (file.source==Filing::gp1) openMeeting(f,v,file.year,file.round);
                else support(f,v,file.source==Filing::junior || file.source==Filing::juniorPapers,file.round,file.source>=Filing::pastPapers);
            });
    }
    if (pages>1) s.cycle("arc-person-log",{806,619,415,36},"Career entries   "+std::to_string(p+1)+" / "+std::to_string(pages),pages);
    if (!staff && licences.at(name)>=0) s.action("arc-profile",{317,620,295,36},"PERSONNEL DOSSIER",[&f=s.f,uid=licences.at(name)]{
        staffDesk(f).dossier=uid;
        f.state<std::string>("paddock-archived-from")=f.page;
        f.go("staff-profile");
    });
}

void archiveConstructors(Sheet& s) {
    const auto& c=s.c;
    const auto& world=c.campaign();
    const auto founder=c.teams().front();
    std::set<std::string> index;
    for (int y=firstYear;y<=c.year();++y) for (auto& name:c.teams(y)) index.insert(name);
    for (bool junior:{false,true}) for (const auto& race:cup(c,junior)["races"].as_array())
        for (const auto& name:race["teams"].as_array()) index.insert(name.as_string());
    index.erase(founder);
    std::vector<std::string> names{founder};
    names.insert(names.end(),index.begin(),index.end());
    const auto& name=names.at(s.selection("arc-constructor",int(names.size())));
    const bool makers=s.selection("arc-makers",2)!=0;
    s.title("Constructors",makers?"CHASSIS & ENGINE MAKERS":"OWNERSHIP REGISTER");
    s.cycle("arc-constructor",{317,235,537,40},name,int(names.size()),true,0,[&v=s.v]{
        v.choices.erase("arc-manufacturer");v.choices.erase("arc-ownership");
    });
    s.action("arc-makers-mode",{872,235,349,40},makers?"OWNERSHIP":"MANUFACTURERS",[&v=s.v,makers]{v.choices["arc-makers"]=!makers;});
    struct Manufacturer {int year,round,frame,starts;std::string build,engine;};
    std::vector<Manufacturer> entries;
    std::set<int> years;
    int starts=0,wins=0,titles=0;
    for (int y=firstYear;y<=c.year();++y) {
        const auto& rows=c.season(y)["records"];
        const auto teams=c.teams(y);
        const auto which=std::ranges::find(teams,name);
        if (which==teams.end()) continue;
        const int id=int(which-teams.begin());
        if (count(rows)==12 && c.standings(true,{},y).front().index==id) ++titles;
        for (int n=0;n<count(rows);++n) {
            if (!career::detail::has(item(rows,n)["entry"]["owners"],id)) continue;
            const auto m=meeting(c,y,n);
            for (int car=0;car<6;++car) if (item(m.race.entry["owners"],car)==Json(id) && office::detail::started(m.race.result,car)) {
                ++starts;
                years.insert(y);
                wins+=m.race.winner()==car;
                if (!makers) continue;
                const int frame=m.frames[car];
                const auto chassis=str(item(world["chassis"]["frames"],frame),"factory");
                const auto engine=m.file?item((*m.file)["engines"],car).as_string():"Engine unfiled";
                const auto found=std::ranges::find_if(entries,[&](const Manufacturer& row){return row.build==chassis && row.engine==engine;});
                if (found==entries.end()) entries.push_back({y,n,frame,1,chassis,engine});
                else {found->year=y;found->round=n;found->frame=frame;++found->starts;}
            }
        }
    }
    int lastPast=-1,lastJunior=-1,pasts=0,juniors=0,pastTitles=0;
    for (bool junior:{false,true}) {
        const auto& races=cup(c,junior)["races"];
        for (int i=0;i<count(races);++i) if (career::detail::has(item(races,i)["teams"],name)) {
            if (junior) {lastJunior=i;++juniors;}
            else {lastPast=i;++pasts;pastTitles+=career::detail::has(item(races,i)["titles"],name);}
        }
    }
    s.text(317,303,"GP1   "+std::to_string(years.size())+" seasons   ·   "+std::to_string(starts)+" starts   ·   "+
        std::to_string(wins)+" wins   ·   "+std::to_string(titles)+" titles",13,ink,Face::bold,540);
    s.text(1221,303,juniors?"JUNIOR CUP   "+std::to_string(juniors)+" meetings":"PRE-1967   "+std::to_string(pasts)+" meetings   ·   "+
        std::to_string(pastTitles)+" titles",12,teal,Face::mono,350,Align::right);
    if (makers) {
        std::ranges::sort(entries,std::greater{},[](const Manufacturer& row){return std::pair(row.year,row.round);});
        const int pages=(int(entries.size())+4)/5;
        const auto p=s.selection("arc-manufacturer",pages);
        for (int i=0;i<5 && i+p*5<int(entries.size());++i) {
            const auto& row=entries[i+p*5];
            const auto y=326.f+53*i;
            s.sheet({317,y,904,47},row.year);
            s.text(333,y+24,std::to_string(row.year),13,teal);
            s.text(435,y+24,row.build,15,ink,Face::bold,263);
            s.text(707,y+24,row.engine,14,ink,Face::body,297);
            s.action("arc-maker-frame-"+std::to_string(i),{1017,y+7,185,33},std::to_string(row.starts)+" STARTS",
                [&f=s.f,&v=s.v,id=row.frame]{openFrame(f,v,id);});
        }
        if (entries.empty()) s.text(317,362,"No GP1 manufacturer entries filed.",15,ink,Face::body,901);
        if (pages>1) s.cycle("arc-manufacturer",{846,619,375,36},"Suppliers   "+std::to_string(p+1)+" / "+std::to_string(pages),pages);
    } else {
        struct Owner {int year;std::string note;};
        std::vector<Owner> events;
        const auto& config=world["config"];
        for (const auto& firm:world["archive"]["companies"].as_array()) {
            const auto& teams=firm["teams"].as_array();
            const auto found=std::ranges::find(teams,Json(name));
            if (found==teams.end()) continue;
            const auto at=int(found-teams.begin());
            const auto nation=str(item(config["countries"],item(firm["countries"],at).get<int>()),"name");
            events.push_back({integer(firm,"year"),item(firm["owners"],at).as_string()+"   /   "+nation+" licence"});
        }
        for (bool junior:{false,true}) {
            const auto& grids=cup(c,junior)["grids"].as_array();
            bool found=false;
            for (int i=0;i<int(grids.size()) && !found;++i) for (const auto& club:grids[i].as_array()) if (str(club,"name")==name) {
                const auto nation=str(item(config["countries"],integer(club,"country")),"name");
                events.push_back({(junior?firstYear:firstHeatYear)+i,str(club,"partner")+"   /   "+nation+"   /   Principal "+
                    str(club,"manager")+"   /   Engineer "+str(club,"engineer")});
                found=true;
                break;
            }
        }
        const auto addNotes=[&](const Json& list,int fallback) {
            for (const auto& entry:list.as_array()) {
                const auto& row=entry.as_string();
                if (row.find(name)==row.npos) continue;
                const int year=row.size()>4 && std::ranges::all_of(row.substr(0,4),[](char c){return c>='0' && c<='9';})?std::stoi(row.substr(0,4)):fallback;
                events.push_back({year,year==fallback?row:row.substr(5)});
            }
        };
        addNotes(world["treasury"]["equity_log"],c.year());
        addNotes(cup(c,false)["news"],firstHeatYear);
        addNotes(cup(c,true)["news"],firstYear);
        std::ranges::stable_sort(events,std::greater{},&Owner::year);
        const int pages=(int(events.size())+4)/5;
        const int p=s.selection("arc-ownership",pages);
        for (int i=0;i<5 && i+5*p<int(events.size());++i) {
            const auto& file=events[i+5*p];
            const auto y=326.f+53*i;
            s.sheet({317,y,904,47},file.year);
            s.text(333,y+24,std::to_string(file.year),13,teal);
            s.text(428,y+24,file.note,14,ink,Face::body,774);
        }
        if (events.empty()) s.text(317,362,"No ownership entries filed.",15,ink,Face::body,901);
        if (pages>1) s.cycle("arc-ownership",{846,619,375,36},"Ownership entries   "+std::to_string(p+1)+" / "+std::to_string(pages),pages);
    }
    if (lastPast>=0 || lastJunior>=0) s.action("arc-constructor-cup",{317,619,333,36},lastPast>=0?"PRE-1967 CLASSIFICATION":"JUNIOR CLASSIFICATION",
        [&f=s.f,&v=s.v,lastPast,lastJunior]{support(f,v,lastPast<0,lastPast<0?lastJunior:lastPast);});
}

void archiveContracts(Sheet& s) {
    constexpr std::array categories{"Race drivers","Race engineers","Power units","Sponsor rights"};
    const auto y=archiveYear(s);
    const auto kind=s.selection("arc-contract-kind",int(categories.size()));
    const auto files=contractFiles(s.c,y,kind);
    s.title("Contracts",std::to_string(y));
    yearPicker(s,y);
    s.cycle("arc-contract-kind",{560,235,661,40},categories[kind],int(categories.size()),true,0,[&v=s.v]{v.choices.erase("arc-contract-leaf");});
    constexpr Box area{317,294,904,317};
    s.sheet(area,y);
    s.paperTitle(area,std::string(categories[kind])+" file",std::to_string(y));
    if (files.empty()) {s.text(335,382,"No agreements filed for this season.",15,ink,Face::body,865);return;}
    const auto i=s.selection("arc-contract-leaf",int(files.size()));
    const auto& file=files[i];
    s.text(335,393,file.affiliation,13,teal,Face::mono,file.agreement?700.f:865.f);
    s.text(335,432,file.name,25,ink,Face::title,865);
    s.text(335,481,file.terms,16,ink,Face::body,865);
    if (file.agreement) {
        s.text(1201,393,str(*file.agreement,"state"),13,teal,Face::mono,150,Align::right);
        s.text(335,516,clauses((*file.agreement)["terms"]),13,teal,Face::mono,864);
        s.text(695,577,"Agent   /   "+str(*file.agreement,"agent")+"    Awarded "+money(integer(*file.agreement,"award")),12,dim,Face::mono,510);
    }
    if (kind<=1) {s.lineAt(557,335,651);s.text(335,579,"Terms on file",12,dim);}
    if (files.size()>1) s.cycle("arc-contract-leaf",{796,619,425,36},"Document "+std::to_string(i+1)+" of "+std::to_string(files.size()),int(files.size()));
    if (kind==0) s.action("arc-contract-driver",{317,620,285,37},"DRIVER CAREER",[&f=s.f,&v=s.v,name=file.name]{
        v.person=name;v.choices["arc-staff"]=0;f.go("paddock-personnel");
    });
}
}
