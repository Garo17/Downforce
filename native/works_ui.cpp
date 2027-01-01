#include "gl.hpp"
#include "works_ui_internal.hpp"
#include "exhibition.hpp"

namespace df::ui {
namespace {
constexpr std::array<std::string_view,21> pages{
    "works","proposal","factory","parts","materials","torsion","research","supply","lab",
    "wings","tunnel","era","ground","suspension","geometry","brakes","gears","steering",
    "design-briefs","inventions","open-tunnel"
};
bool engineering(std::string_view page) {return std::ranges::find(pages,page)!=pages.end();}
}

bool worksEnter(Front& f,std::string_view page) {
    if (!engineering(page)) return false;
    auto& visit=works::visit(f);
    if (!engineering(f.page)) {
        visit.car=0;
        visit.origin=f.page;
        visit.career=f.page!="garage" && f.page!="new-season" && f.book.has_value();
        if (auto w=works::meeting(f)) {
            visit.car=std::clamp(f.seat,0,1);
            visit.career=f.book && !isExhibition(w->spec());
        }
        visit.last.clear();
    }
    f.go(std::string(page=="open-tunnel"?"tunnel":page));
    return true;
}

bool worksPage(Front& f) {
    if (!engineering(f.page)) return false;
    auto& context=works::visit(f);
    bool department=std::ranges::find(std::span(pages).first<9>(),f.page)!=std::span(pages).first<9>().end()
        || f.page=="design-briefs" || f.page=="inventions";
    if (department && (!works::career(f) || !f.book->document().contains("market"))) {
        works::base(f,"CONSTRUCTOR WORKS","ENGINEERING");
        works::note(f.b,"Open a constructor career to commission parts and manage the engineering department.",{52,156,700,65});
        works::leave(f);
        return true;
    }
    bool handled=works::setupPage(f) || works::aeroPage(f) || works::shopPage(f)
        || works::enginePage(f) || works::projectPage(f);
    context.last=f.page;
    return handled;
}

void weekendEngineering(Front& f,bool briefing) {
    const auto& w=f.recording->weekend();
    if (w.spec().kind!=career::SessionKind::Championship) return;
    const auto area=briefing?Box{51,650,1174,40}:Box{731,624,496,42};
    if (!w.canEditSetup()) {
        f.b.label(area.x+10,area.y+14,"QUALIFYING COMPLETE    /    SETUP LOCKED",11,dim,Face::mono,area.w-193);
        works::section(f,"steering",{area.right()-169,area.y,169,area.h},"STEERING  HOME",VK_HOME);
        return;
    }
    const std::array destinations{"suspension","geometry","brakes","gears","steering"};
    const std::array shortLabels{"RIDE  S","TOE  L","BRAKE  F2","GEAR  F3","RACK  HOME"};
    const std::array longLabels{"SUSPENSION   S","ALIGNMENT   L","BRAKES   F2","GEARBOX   F3","STEERING   HOME"};
    const int keys[]{'S','L',VK_F2,VK_F3,VK_HOME};
    for (int i=0;i<5;++i)
        works::section(f,destinations[i],area.column(i,5,5),briefing?longLabels[i]:shortLabels[i],keys[i]);
}

void worksUpdate(Front& f) {
    if (!f.busy() && f.error.empty() && !f.confirmAction) works::aeroUpdate(f);
    works::dynoUpdate(f);
}

VehicleSetup worksExhibition(Front& f,int seat) {
    auto& x=works::exhibition(f);
    auto car=VehicleSetup::grandPrix(x.year,seat/2,x.turbo,x.tunnels);
    car.spec.carNumber=7+seat;
    if (seat>=0 && seat<2) {
        if (x.aeroActive) car.wing=x.wings[seat];
        else if (x.year>=1977) car.wing={3,2,2};
        if (x.tunnels) {
            car.floor.ride=x.ride[seat];
            car.wheels.suspension.front.height=car.wheels.suspension.rear.height=car.floor.height();
        }
        if (x.year==1981)
            car.wheels.suspension.front.height=car.wheels.suspension.rear.height=60;
        factory::detail::applyGarage(car,x.setup,size_t(seat));
        if (x.year==1994) {
            car.rack=x.racks[seat];
            car.engine.steeringAssist=car.rack.mode!=0;
        }
    }
    car.validate();
    return car;
}

void worksExhibitionGrid(Front& f,career::SessionSpec& spec) {
    const auto& x=works::exhibition(f);
    const int y=x.year==1967?spec.year:x.year;
    spec.year=y;
    spec.rules=career::periodRules(y);
    const bool turbo=spec.rules.turboRequired || (spec.rules.turboAllowed && x.turbo);
    const bool floor=spec.rules.tunnelsAllowed && x.tunnels;
    const bool aero=x.aeroActive || (x.year==1967 && y==1968);
    for (const auto key:{"suspension","brake_setup","gear_setup"}) {
        const auto* custom=x.setup.find(key);
        if (custom && !custom->is_null()) spec.setup[key]=*custom;
    }
    auto wings=Json::array();
    const int stage=x.aeroActive?x.wings[0].stage:2;
    for (int i=0;i<int(spec.grid.size());++i) {
        auto& entry=spec.grid[size_t(i)];
        if (i<2) {
            entry.turbo=turbo;entry.tunnels=floor;entry.ride=floor?x.ride[i]:1;
        } else {
            entry.turbo=spec.rules.turboRequired || (spec.rules.turboAllowed && (i<4 || (y>=1982 && y<=1986)));
            entry.tunnels=spec.rules.tunnelsAllowed && (i<4 || (y>=1979 && y<=1982));
        }
        Wings wing{};
        if (aero) {
            if (i<2) wing=x.aeroActive?x.wings[i]:Wings{2,i?0:2,i?0:2};
            else if (i<4) wing={stage,stage>=2?2:0,i==2?2:1,94};
        } else if (y>=1977) wing={3,2,2};
        wings.push_back(factory::detail::wingJson(wing));
    }
    spec.setup["wings"]=std::move(wings);
    spec.setup["formula"]=Json::object({{"year",y},{"turbo",turbo}});
    if (floor) spec.setup["ground"]=Json::object({
        {"tunnels",true},{"ride",Json::array({x.ride[0],x.ride[1]})}});
    if (x.year==1994) {
        auto settings=Json::array();
        for (const auto& rack:x.racks)
            settings.push_back(Json::array({rack.index,rack.mode,rack.wear,rack.servo,rack.bent}));
        spec.setup["steering_setup"]=std::move(settings);
    }
}

namespace works {
void base(Front& f,std::string_view title,std::string_view category,int shownYear) {
    const auto c=career(f);
    const bool championship=championshipDraft(f) || (c && c->mode()==Mode::Championship);
    f.b.header(title,shownYear?shownYear:year(f),std::string(category)+"    /    "+
        (championship?"CHAMPIONSHIP":c?"WORKS":"GARAGE"),false);
    f.b.rect({22,674,1236,1},ink);
    if (c && !championship) f.b.label(1226,692,money(c->available())+" AVAILABLE",11,teal,Face::mono,190,Align::right);
}

void leave(Front& f,std::string page) {
    if (page.empty()) page=visit(f).origin;
    std::string caption=page=="new-season"?"ENTRY":upper(readable(page));
    f.back(std::move(page),std::move(caption));
}

void cars(Front& f,Box box,int first) {
    auto& selected=visit(f).car;
    for (int i=0;i<2;++i) {
        auto caption="CAR "+carNumber(i);
        if (auto c=career(f)) caption+="    /    "+c->names().at(i);
        f.select("works-car"+std::to_string(i),box.column(i,2),caption,first ? first+i:0,selected==i,
                 [&selected,i]{selected=i;});
    }
}

void shortcut(Front& f,std::string id,int key,Action call) {
    f.b.link(id,{},key);
    f.actions[std::move(id)]=std::move(call);
}

void keyList(Front& f,std::string id,int& current,int count) {
    if (!count) return;
    shortcut(f,id+"-up",VK_UP,[&current,count]{current=choice(current,-1,count);});
    shortcut(f,id+"-down",VK_DOWN,[&current,count]{current=choice(current,1,count);});
    shortcut(f,id+"-tab",VK_TAB,[&current,count]{current=choice(current,1,count);});
}

void tabs(Front& f,Box box,std::string_view id,std::span<const std::string_view> names,int& current,int firstKey) {
    for (int i=0;i<int(names.size());++i)
        f.select(std::string(id)+std::to_string(i),box.column(i,int(names.size()),5),upper(names[i]),
                 firstKey ? firstKey+i:0,i==current,[&current,i]{current=i;});
}

void section(Front& f,std::string id,Box box,std::string title,int key) {
    auto dest=id;
    f.button({std::move(id),std::move(title),key,Style::soft},box,[&f,dest]{worksEnter(f,dest);});
}

void action(Front& f,std::string id,Box box,std::string title,Action call,int key,bool available) {
    if (available) f.button({std::move(id),std::move(title),key,Style::normal},box,std::move(call));
    else f.button({std::move(id),std::move(title),0,Style::inactive},box);
}

void save(Front& f,std::string description,std::string button,std::function<void(Book&)> change,std::string result) {
    f.confirm(std::move(description),std::move(button),[&f,change=std::move(change),result=std::move(result)]{
        f.edit(change,result);
    });
}

void chart(Board& b,Box box,std::string_view heading,std::span<const double> a,std::span<const double> bLine,
           double max,std::string_view aName,std::string_view bName,std::span<const double> axis) {
    b.panel(box,dark);
    label(b,box.x+14,box.y+15,heading,box.w-26,white);
    const Box plot{box.x+48,box.y+46,box.w-66,box.h-(axis.empty()?84.f:99.f)};
    b.lattice(plot,24,tint,.15f);
    b.rect({plot.x,plot.y,1,plot.h},line);
    b.rect({plot.x,plot.bottom(),plot.w,1},line);
    for (auto points:{a,bLine}) for (double v:points) max=std::max(max,v);
    max=std::max(1.,max)*1.08;
    for (int i=0;i<=4;++i) {
        float y=plot.y+plot.h*i/4;
        b.rule({plot.x,y},{plot.right(),y},line,1,.45f);
        b.label(plot.x-5,y-5,fixed(max*(4-i)/4,0),9,white,Face::mono,39,Align::right);
    }
    if (axis.size()>=2 && axis.back()>axis.front()) for (int i=0;i<=4;++i) {
        const auto x=plot.x+plot.w*i/4;
        const auto value=axis.front()+(axis.back()-axis.front())*i/4;
        b.rule({x,plot.y},{x,plot.bottom()},line,1,.45f);
        b.label(x,plot.bottom()+7,fixed(value,0),9,white,Face::mono,56,Align::centre);
    }
    auto curve=[&](std::span<const double> values,Colour colour) {
        const auto length=int(values.size());
        const auto point=[&](int j){
            const auto fraction=axis.size()>=size_t(length) && axis.size()>=2 && axis.back()>axis.front()
                ? (axis[size_t(j)]-axis.front())/(axis.back()-axis.front()) : double(j)/std::max(1,length-1);
            return Point{plot.x+plot.w*float(fraction),plot.bottom()-plot.h*float(values[size_t(j)]/max)};
        };
        for (int i=1;i<length;++i) b.rule(point(i-1),point(i),colour,2);
    };
    curve(a,0x83d8b0);
    curve(bLine,gold);
    label(b,plot.x,box.bottom()-23,aName,plot.w*.5f,0x83d8b0);
    label(b,plot.cx(),box.bottom()-23,bName,plot.w*.5f,gold);
}

void trialReport(Board& b,Box box,const factory::Trial& report) {
    b.panel(box);
    const auto& a=report.reference;
    const auto& c=report.candidate;
    const float width=(box.w-42)/3;
    stat(b,box.x+14,box.y+15,"REFERENCE",clockText(a.seconds),width);
    stat(b,box.x+14+width,box.y+15,"CANDIDATE",clockText(c.seconds),width);
    stat(b,box.x+14+2*width,box.y+15,"CHANGE",signedValue(c.seconds-a.seconds,3)+" s",width,c.seconds<a.seconds?teal:red);
    if (a.topSpeed>0 && box.h>=220)
        chart(b,{box.x+10,box.y+65,box.w-20,box.h-75},"LAP SPEED / KM/H",a.speeds,c.speeds,0,"REFERENCE","CANDIDATE");
    else if (a.topSpeed>0) {
        stat(b,box.x+14,box.y+74,"REFERENCE TOP SPEED",fixed(a.topSpeed,1)+" km/h",width);
        stat(b,box.x+14+width,box.y+74,"CANDIDATE TOP SPEED",fixed(c.topSpeed,1)+" km/h",width);
        stat(b,box.x+14+2*width,box.y+74,"CANDIDATE CORNER SPEED",fixed(c.cornerSpeed,1)+" km/h",width);
    }
}

void trial(Front& f,std::string title,TrialWork work,std::function<void(factory::Trial)> complete) {
    auto before=*f.book;
    auto assets=f.root, home=f.home;
    auto drivers=f.ground.drivers();
    f.run(std::move(title),[&f,before=std::move(before),assets,home,drivers,work=std::move(work),
                         complete=std::move(complete)](std::stop_token stop) mutable -> Action {
        auto draft=before;
        factory::Trial result;
        try {result=work(draft,factory::trackTrials(assets,home,drivers,stop));}
        catch (...) {if (stop.stop_requested()) return {};throw;}
        if (stop.stop_requested()) return {};
        return [&f,before=std::move(before),draft=std::move(draft),result,complete=std::move(complete)] {
            f.edit([&](Book& live){
                if (live.document()!=before.document()) throw std::runtime_error("The car changed during the track test.");
                live=draft;
            });
            complete(result);
        };
    });
}
}
}
