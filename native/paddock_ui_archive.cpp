#include "gl.hpp"
#include "paddock_ui_internal.hpp"
#include "staff_ui_internal.hpp"
#include "office_internal.hpp"
#include <algorithm>
#include <limits>

namespace df::ui::paddock {
namespace {
using career::detail::RaceRecord;
using career::firstYear;
constexpr Box paperBox{317,294,904,311};

void roundPicker(Sheet& s,int y,int n,int total) {
    if (!total) {s.text(560,255,"No classified races",14,ink,Face::bold);return;}
    const auto& race=item(s.c.season(y)["records"],n);
    s.cycle("arc-round",{560,235,443,40},"R"+digits(n+1)+"  /  "+readable(str(race,"track")),s.v.round,total,true,
        [&v=s.v]{v.photoSeat=-1;v.choices.erase("arc-layout");});
}

void firstWin(Sheet& s,Box button) {
    const auto first=s.c.retrospective().firstWin;
    const int chassis=first && first->frame?*first->frame:-1;
    s.action("arc-first-win",button,"OUR FIRST WINNING CHASSIS",[&f=s.f,&v=s.v,chassis]{openFrame(f,v,chassis);},0,
             chassis>=0?Style::soft:Style::inactive);
}

void standings(Sheet& s,int y) {
    s.sheet(paperBox,y);
    s.paperTitle(paperBox,"Championship tables",count(s.c.season(y)["records"])==12?"FINAL":"PROVISIONAL");
    const auto people=s.c.standings(false,{},y),teams=s.c.standings(true,{},y);
    const auto pages=(int(std::max(people.size(),teams.size()))+5)/6;
    const int chunk=s.selection("arc-standings",pages);
    for (int i=0;i<2;++i) {
        const float x=333.f+i*448;
        const auto& rows=i?teams:people;
        s.text(x,356,i?"CONSTRUCTORS":"DRIVERS",12,dim);
        s.text(x+426,356,"WINS    PTS",11,dim,Face::mono,130,Align::right);
        for (int j=6*chunk;j<int(rows.size()) && j<6*chunk+6;++j) {
            const auto row=386.f+34*(j%6);
            const auto& p=rows[j];
            s.text(x,row,digits(j+1),13,teal);
            s.text(x+49,row,p.name,15,ink,Face::bold,255);
            s.text(x+426,row,std::to_string(p.wins)+"     "+(p.excluded?"EXCL":std::to_string(p.points)),12,ink,Face::mono,122,Align::right);
            s.lineAt(row+16,x,x+426);
        }
    }
    firstWin(s,{317,619,332,36});
    if (pages>1) s.cycle("arc-standings",{879,619,342,36},"Places   "+std::to_string(chunk+1)+" / "+std::to_string(pages),pages);
}

void results(Sheet& s,const Meeting& m) {
    s.sheet(paperBox,m.year);
    s.paperTitle(paperBox,readable(m.race.track),m.race.result.weather);
    constexpr std::array x{335.f,389.f,448.f,684.f,922.f,1081.f};
    constexpr std::array h{"POS","NO.","DRIVER","ENTRANT","TIME / STATUS","CHASSIS"};
    for (int i=0;i<int(x.size());++i) s.text(x[i],356,h[i],11,dim);
    for (int rank=0;rank<6;++rank) {
        const auto car=m.race.result.order[rank];
        const float y=386.f+34*rank;
        const auto elapsed=m.race.result.finish[car];
        s.text(x[0],y,elapsed?digits(rank+1):"—",14,ink,Face::bold);
        s.text(x[1],y,digits(car+7),13,teal);
        s.text(x[2],y,m.driver(car),14,ink,Face::bold,215);
        s.text(x[3],y,m.entrant(car),13,ink,Face::body,213);
        s.text(x[4],y,elapsed?time(elapsed):m.result(car),12,ink,Face::mono,150);
        if (m.frames[car]>=0) s.action("arc-frame-"+std::to_string(car),{1078,y-14,128,28},serial(s.c,m.frames[car]),
             [&f=s.f,&v=s.v,id=m.frames[car]]{openFrame(f,v,id);});
        s.lineAt(y+17,331,1207);
    }
    if (const auto lap=m.race.result.fastest) s.text(335,585,"Fastest lap   "+m.driver(lap->first)+"   ·   "+time(lap->second),12,teal,Face::mono,867);
    s.action("arc-see-photo",{317,619,275,36},"PHOTOGRAPHS",[&f=s.f,&v=s.v,y=m.year,n=m.round,car=m.race.result.order.front()]{
        openMeeting(f,v,y,n,"paddock-photos",car);
    });
    const auto& papers=s.c.campaign()["press"]["archive"].as_array();
    const auto clip=std::ranges::any_of(papers,[&](const Json& issue){return integer(issue,"year")==m.year && integer(issue,"round")==m.round+1;});
    s.action("arc-see-press",{607,619,275,36},"PRESS CLIPPINGS",[&f=s.f,y=m.year,n=m.round]{openPress(f,y,n);},0,
        clip?Style::soft:Style::inactive);
    s.action("arc-results-2",{897,619,324,36},"TRACK LAP RECORDS",[&v=s.v]{v.archiveView=2;});
}

void lapRecords(Sheet& s,const Meeting& m) {
    struct Record {int year=0,round=0,car=0;double elapsed=std::numeric_limits<double>::infinity();};
    std::map<int,std::array<Record,2>> records;
    for (int y=firstYear;y<=s.c.year();++y) {
        const auto& season=s.c.season(y);
        const auto& rows=season["records"];
        const auto layout=season["register"]["layouts"].value(m.race.track,0);
        for (int n=0;n<count(rows);++n) {
            const auto& row=item(rows,n);
            if (str(row,"track")!=m.race.track) continue;
            const auto race=RaceRecord::load(row);
            auto& pair=records[layout];
            if (const auto pole=race.pole();pole && *race.result.qualifying[*pole]<pair[0].elapsed)
                pair[0]={y,n,*pole,*race.result.qualifying[*pole]};
            if (const auto lap=race.result.fastest;lap && lap->second<pair[1].elapsed) pair[1]={y,n,lap->first,lap->second};
        }
    }
    const auto base=s.c.season(m.year)["register"]["layouts"].value(m.race.track,0);
    const auto start=int(std::distance(records.begin(),records.find(base)));
    const auto [layout,lap]=*std::next(records.begin(),s.selection("arc-layout",int(records.size()),start));
    const auto stamp=layout?"WORKS "+std::to_string(layout):"ORIGINAL";
    const auto y=std::max(lap[0].year,lap[1].year);
    const Box area{317,294,904,281};
    s.sheet(area,y?y:m.year);
    s.paperTitle(area,readable(m.race.track)+" lap records",stamp);
    for (int i=0;i<2;++i) {
        const float row=387.f+93*i;
        const auto info=lap[i];
        s.text(335,row,i?"Grand Prix":"Qualifying",16,ink,Face::bold);
        if (info.year) {
            const auto file=meeting(s.c,info.year,info.round);
            s.text(535,row,time(info.elapsed),22,teal,Face::title,205);
            s.text(750,row,file.driver(info.car),16,ink,Face::bold,280);
            s.text(750,row+30,file.entrant(info.car)+"   /   "+std::to_string(info.year)+" R"+digits(info.round+1),13,ink,Face::mono,294);
            s.action("arc-record-"+std::to_string(i),{1054,row-8,147,42},"RESULT",[&f=s.f,&v=s.v,info]{openMeeting(f,v,info.year,info.round);});
        } else s.text(535,row,"No time filed",14,ink,Face::body);
        s.lineAt(row+57,334,1204);
    }
    s.action("arc-results-0",{317,619,275,36},"ROUND CLASSIFICATION",[&v=s.v]{v.archiveView=0;});
    if (records.size()>1) s.cycle("arc-layout",{860,619,361,36},stamp,int(records.size()),false,start);
}

void gpResults(Sheet& s) {
    const auto year=archiveYear(s);
    const auto total=count(s.c.season(year)["records"]);
    const auto n=wrap(s.v.round,total);
    s.title("GP1 results",std::to_string(year)+"   /   "+std::to_string(total)+" OF 12");
    yearPicker(s,year);
    roundPicker(s,year,n,total);
    s.action("arc-toggle-results",{1016,235,205,40},s.v.archiveView?"ROUND RESULT":"STANDINGS",
        [&v=s.v]{v.archiveView=int(v.archiveView==0);},0,total?Style::soft:Style::inactive);
    if (!total) {
        const Box area{317,294,904,154};
        s.sheet(area,year);
        s.paperTitle(area,"Results register",std::to_string(year));
        s.text(335,381,"The opening Grand Prix will appear here after classification.",15,ink,Face::body,866);
        firstWin(s,{317,482,332,39});
    } else if (s.v.archiveView==1) standings(s,year);
    else if (s.v.archiveView==2) lapRecords(s,meeting(s.c,year,n));
    else results(s,meeting(s.c,year,n));
}

void chassis(Sheet& s) {
    const auto& garage=s.c.campaign()["chassis"];
    const auto& frames=garage["frames"];
    const auto& ledger=garage["starts"];
    s.title("Chassis register",std::to_string(count(frames))+" SERIAL NUMBERS");
    if (frames.empty()) {s.text(317,254,"The works register opens when GP1 is founded.",15,ink,Face::body);return;}
    const int id=wrap(s.v.frame,count(frames));
    const auto& frame=item(frames,id);
    const auto tag=serial(frame),alias=str(frame,"alias");
    const auto y=integer(frame,"year");
    s.cycle("arc-frame",{317,235,561,40},tag+"   /   "+(alias.empty()?str(frame,"factory"):alias),s.v.frame,count(frames),true,
        [&v=s.v]{v.choices.erase("arc-frame-log");v.choices.erase("arc-frame-start");});
    firstWin(s,{894,235,327,40});
    struct Run {int year,round,car;};
    std::vector<Run> starts;
    for (int i=0;i<count(ledger);++i) {
        const auto& row=item(ledger,i);
        if (!career::detail::has(row,id)) continue;
        const auto year=firstYear+i/12,n=i%12;
        const auto record=RaceRecord::load(item(s.c.season(year)["records"],n));
        for (int j=0;j<6;++j) if (item(row,j)==Json(id) && office::detail::started(record.result,j)) starts.push_back({year,n,j});
    }
    const Box left{317,294,440,311},right{773,294,448,311};
    s.sheet(left,y);
    s.paperTitle(left,tag,std::to_string(y));
    s.row(335,365,401,"Manufacturer",str(frame,"factory"));
    s.row(335,399,401,"Registered owner",str(frame,"owner"));
    s.row(335,433,401,"Workshop alias",alias.empty()?"—":alias);
    s.row(335,467,401,"Race starts",std::to_string(starts.size()));
    std::vector<std::string> changes;
    for (const auto& entry:frame["changes"].as_array()) {
        const auto& text=entry.as_string();
        if (text.find("Built by ")!=text.npos || text.find("Sold to ")!=text.npos || text.find("Rebuilt by ")!=text.npos ||
            text.find(" rebuilds ")!=text.npos) changes.push_back(text);
    }
    const int pages=(int(changes.size())+2)/3;
    const int p=s.selection("arc-frame-log",pages,-1);
    for (int i=0;i<3 && p*3+i<int(changes.size());++i) {
        const Box leaf{331,489.f+i*32,412,30};
        s.b.rect(leaf,field);
        s.text(341,leaf.cy(),changes[p*3+i],11,ink,Face::mono,389);
    }
    std::optional<std::pair<int,int>> drawing;
    for (const auto& brief:s.c.campaign()["briefs"]["files"].as_array()) {
        const auto& batch=brief["batch"];
        if (!batch.is_null() && std::ranges::any_of(batch["starts"].as_array(),[&](const Json& start){return start["chassis"].as_string()==tag;}))
            drawing=std::pair(integer(brief,"year"),integer(batch,"proposal"));
    }
    if (pages>1) s.cycle("arc-frame-log",{317,619,drawing?260.f:440.f,36},"Workshop entries "+std::to_string(p+1)+" / "+std::to_string(pages),pages,false,-1);
    if (drawing) s.action("arc-chassis-drawing",{pages>1?589.f:317.f,619,pages>1?168.f:440.f,36},"ENGINEERING DRAWINGS",
        [&f=s.f,drawing]{f.state<std::optional<std::pair<int,int>>>("paddock drawing")=drawing;f.issue("design-briefs");});
    if (starts.empty()) {
        s.sheet(right,y);
        s.paperTitle(right,"Race log",std::to_string(y));
        s.text(792,379,"No Grand Prix starts recorded.",15,ink,Face::body,405);
        return;
    }
    const int index=s.selection("arc-frame-start",int(starts.size()),-1);
    const auto point=starts.at(index);
    const auto m=meeting(s.c,point.year,point.round);
    const auto& last=starts.back();
    const auto recent=last.year==point.year && last.round==point.round?m:meeting(s.c,last.year,last.round);
    const auto driver=m.driver(point.car);
    s.sheet(right,point.year);
    s.paperTitle(right,driver,upper(m.result(point.car)));
    s.text(792,369,std::to_string(point.year)+" R"+digits(point.round+1)+"   ·   "+readable(m.race.track),13,teal,Face::mono,407);
    s.row(792,412,407,"Entrant",m.entrant(point.car));
    s.row(792,452,407,"Competition number",digits(point.car+7));
    s.text(792,493,"Last raced by "+recent.driver(last.car),15,ink,Face::bold,407);
    s.text(792,520,std::to_string(last.year)+" R"+digits(last.round+1)+"   /   "+recent.entrant(last.car),12,teal,Face::mono,407);
    s.cycle("arc-frame-start",{789,550,419,40},"Race start "+std::to_string(index+1)+" of "+std::to_string(starts.size()),int(starts.size()),false,-1);
    s.action("arc-chassis-result",{773,619,139,36},"RESULT",[&f=s.f,&v=s.v,point]{openMeeting(f,v,point.year,point.round);});
    s.action("arc-chassis-photo",{922,619,139,36},"PHOTO",[&f=s.f,&v=s.v,point]{openMeeting(f,v,point.year,point.round,"paddock-photos",point.car);});
    s.action("arc-chassis-driver",{1072,619,149,36},"DRIVER",[&f=s.f,&v=s.v,driver]{
        v.person=driver;v.choices["arc-staff"]=0;f.go("paddock-personnel");
    });
}

void photographs(Sheet& s) {
    const auto y=archiveYear(s);
    const auto total=count(s.c.season(y)["records"]);
    const int n=wrap(s.v.round,total);
    s.title("Photographs",std::to_string(y)+"   /   CONTACT SHEET");
    yearPicker(s,y);
    roundPicker(s,y,n,total);
    if (!total) {s.text(317,335,"The race photographer files the first plate after the opening Grand Prix.",15,ink,Face::body,904);return;}
    const auto m=meeting(s.c,y,n);
    const auto car=s.v.photoSeat<0?m.race.result.order.front():s.v.photoSeat;
    s.sheet({317,294,904,362},y);
    paintPhoto(s,{328,309,576,300},m,car);
    s.text(925,335,m.driver(car),19,ink,Face::title,279);
    s.text(925,367,m.entrant(car)+"   /   "+m.result(car),12,teal,Face::mono,279);
    s.row(925,406,279,"Weather",m.race.result.weather);
    s.row(925,444,279,"Chassis",serial(s.c,m.frames[car]));
    if (m.file) s.text(926,475,item((*m.file)["engines"],car).as_string(),13,ink,Face::bold,278);
    for (int i=0;i<6;++i) s.action("arc-seat-"+std::to_string(i),{926.f+i*47,502,42,37},digits(7+i),
        [&v=s.v,i]{v.photoSeat=i;},0,i==car?Style::selected:Style::soft);
    s.action("arc-photo-frame",{925,565,279,37},"CHASSIS REGISTER",[&f=s.f,&v=s.v,id=m.frames[car]]{openFrame(f,v,id);},0,
        m.frames[car]<0?Style::inactive:Style::soft);
    const auto finish=m.race.result.finish[car];
    s.text(331,633,std::to_string(y)+" R"+digits(n+1)+"  ·  "+readable(m.race.track)+"  ·  "+
        (finish?"Finish "+time(finish):m.result(car)),12,ink,Face::mono,575);
    s.action("arc-photo-result",{925,616,279,34},"ROUND CLASSIFICATION",[&f=s.f,&v=s.v,y,n]{openMeeting(f,v,y,n);});
}

void historic(Sheet& s) {
    const auto& world=s.c.campaign();
    const auto& past=world["past"];
    const auto& races=past["races"];
    const int total=count(races);
    s.title("Pre-1967 results",total?std::to_string(s.selection("historic-race",total,-1)+1)+" OF "+std::to_string(total)+" HEATS":"");
    if (!total) {s.text(317,255,"The historical meeting book is empty.",15,ink,Face::body);return;}
    const int n=s.selection("historic-race",total,-1);
    const auto& race=item(races,n);
    const auto y=integer(race,"year");
    const auto papers=s.selection("historic-papers",2)!=0;
    s.sheet({304,227,931,431},y);
    s.cycle("historic-race",{317,241,518,40},std::to_string(y)+"    /    "+readable(str(race,"track")),total,true,-1);
    s.action("cup-entries",{944,241,276,40},papers?"E   CLASSIFICATION":"E   ENTRY PAPERS",
        [&v=s.v,papers]{v.choices["historic-papers"]=!papers;},'E');
    if (papers) {
        const auto& grid=item(past["grids"],n/2);
        s.text(317,310,"OPENING ACCOUNTS     /     PERSONNEL AND DRIVER CONTRACTS",12,teal,Face::mono,902,Align::left,1);
        for (int i=0;i<3;++i) {
            const auto x=317.f+306*i;
            const auto& club=item(grid,i);
            const auto nation=str(item(world["config"]["countries"],integer(club,"country")),"name");
            s.lineAt(331,x,x+287,ink);
            s.text(x,359,str(club,"name"),20,ink,Face::title,276);
            s.text(x,389,str(club,"partner")+"   /   "+nation,12,teal,Face::mono,276);
            s.row(x,433,282,"Balance",money(integer(club,"cash")));
            s.row(x,466,282,"Principal",str(club,"manager"));
            s.row(x,499,282,"Engineer",str(club,"engineer"));
            for (int j=0;j<2;++j) {
                const auto& person=item(past["people"],item(club["members"],j).get<int>());
                s.text(x,551.f+36*j,str(person,"name"),15,ink,Face::bold,206);
                s.text(x+282,551.f+36*j,item(club["contract"],j).dump()+" yr",13,teal,Face::mono,74,Align::right);
            }
        }
        s.text(317,633,"Opening terms and balances are recorded before race income.",13,ink,Face::body,904);
        return;
    }
    constexpr std::array x{317.f,385.f,668.f,940.f,1140.f};
    constexpr std::array headers{"POS","DRIVER","TEAM","TIME","POINTS"};
    for (int i=0;i<5;++i) s.text(x[i],310,headers[i],12,dim,Face::mono,0,Align::left,1);
    for (int p=0;p<6;++p) {
        const auto car=item(race["order"],p).get<int>();
        const auto& elapsed=item(race["times"],car);
        const auto yRow=348.f+40*p;
        s.text(x[0],yRow,digits(p+1),17,ink,Face::title);
        s.text(x[1],yRow,item(race["names"],car).as_string(),15,ink,Face::bold,255);
        s.text(x[2],yRow,item(race["teams"],car/2).as_string(),14,ink,Face::body,245);
        s.text(x[3],yRow,elapsed.is_null()?"Retired":fixed(elapsed.as_number(),3)+" s",13);
        s.text(1181,yRow,item(race["scores"],car).dump(),14,teal,Face::mono,81,Align::centre);
        s.lineAt(yRow+19);
    }
    const auto& titles=race["titles"];
    if (titles.empty()) s.text(317,618,race["contacts"].dump()+" contacts recorded by the stewards.   /   "+race["clocks"].dump()+" physics steps",14,ink,Face::body,904);
    else s.text(317,618,"CHAMPIONS    "+item(titles,0).as_string()+"   /   "+item(titles,1).as_string(),16,teal,Face::bold,903);
}
}

std::string Meeting::driver(int car) const {return names.at(item(race.entry["people"],car).get<int>());}
std::string Meeting::entrant(int car) const {return teams.at(item(race.entry["owners"],car).get<int>());}
std::string Meeting::result(int car) const {
    const auto& reason=race.result.reasons.at(car);
    return race.result.finish.at(car)?"P"+std::to_string(race.position(car)+1):reason.empty()?"Retired":reason;
}
Meeting meeting(const Book& c,int y,int n) {
    const auto& files=c.campaign()["archive"]["races"].as_array();
    const auto file=std::ranges::lower_bound(files,std::pair(y,n+1),{},[](const Json& row){
        return std::pair(integer(row,"year"),integer(row,"round"));
    });
    const auto& ledger=c.campaign()["chassis"]["starts"];
    const auto frames=career::detail::toFixed<int>(item(ledger,(y-firstYear)*12+n));
    return {y,n,RaceRecord::load(item(c.season(y)["records"],n)),c.names(y),c.teams(y),frames,
        file==files.end() || integer(*file,"year")!=y || integer(*file,"round")!=n+1?nullptr:&*file};
}
int archiveYear(Sheet& s) {
    if (s.v.year<firstYear) s.v.year=s.c.year();
    s.v.year=std::clamp(s.v.year,firstYear,s.c.year());
    return s.v.year;
}
void yearPicker(Sheet& s,int year) {
    auto& offset=s.v.choices["arc-year-offset"];
    offset=year-firstYear;
    s.cycle("arc-year",{317,235,227,40},std::to_string(year),offset,s.c.year()-firstYear+1,false,
        [&v=s.v]{v.year=firstYear+v.choices.at("arc-year-offset");v.round=-1;v.photoSeat=-1;
            v.choices.erase("arc-layout");v.choices.erase("arc-contract-leaf");});
}
void openMeeting(Front& f,Visit& v,int y,int n,std::string route,int car) {
    v.year=y;v.round=n;v.archiveView=0;v.photoSeat=car;
    v.choices.erase("arc-layout");
    f.go(std::move(route));
}
void openFrame(Front& f,Visit& v,int frame) {
    v.frame=frame;
    v.choices.erase("arc-frame-log");
    v.choices.erase("arc-frame-start");
    f.go("paddock-chassis");
}
void openPress(Front& f,int y,int n) {
    const auto& c=*f.book;
    auto& staff=f.state<personnel::Desks>("staff-ui");
    const auto id=c.document()["seed"].dump()+"/"+c.teams().front()+"/"+std::to_string(c.year())+"/"+std::to_string(int(c.mode()));
    if (staff.identity!=id) {
        staff={};staff.identity=id;
        staff.juniorClub=std::max(0,c.campaign()["academy"].value("patron",-1));
    }
    std::vector<int> years;
    int issue=0;
    for (const auto& row:c.campaign()["press"]["archive"].as_array()) {
        const auto date=integer(row,"year");
        if (years.empty() || years.back()!=date) years.push_back(date);
        if (date!=y) continue;
        if (integer(row,"round")==n+1) break;
        ++issue;
    }
    staff.pressYear=int(std::ranges::find(years,y)-years.begin());
    staff.pressIssue=issue;
    f.state<std::string>("paddock-archived-from")=f.page;
    f.go("staff-press-archive");
}

void archivePage(Sheet& s) {
    const auto& page=s.f.page;
    if (page=="paddock-chassis") chassis(s);
    else if (page=="paddock-photos") photographs(s);
    else if (page=="paddock-prehistory") historic(s);
    else if (page=="paddock-personnel") archivePeople(s);
    else if (page=="paddock-constructors") archiveConstructors(s);
    else if (page=="paddock-contracts") archiveContracts(s);
    else gpResults(s);
}
}
