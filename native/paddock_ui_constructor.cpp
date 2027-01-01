#include "gl.hpp"
#include "paddock_ui_internal.hpp"
#include <algorithm>
#include <numbers>

namespace df::ui::paddock {
namespace {
constexpr Colour mint=0x96e8c5;
constexpr std::array<std::string_view,3> foundership{"Independent","Fabricator","Manufacturer"};
constexpr std::array<std::string_view,3> terms{"Keep control. Meet an annual bank covenant.",
    "A chassis contact wants one customer car each year.","Develop an engine or pay royalties to the works."};

void freightMap(Sheet& s,const Json& config,int home,int host,Box area) {
    const auto& nations=config["countries"].as_array();
    const auto east=[](const Json& n){return n["east"].get<float>();};
    const auto north=[](const Json& n){return n["north"].get<float>();};
    const auto ex=std::ranges::minmax_element(nations,{},east);
    const auto ny=std::ranges::minmax_element(nations,{},north);
    const float minX=east(*ex.min),minY=north(*ny.min),maxY=north(*ny.max);
    const float dx=std::max(1.f,east(*ex.max)-minX),dy=std::max(1.f,maxY-minY);
    std::vector<Point> points;
    for (const auto& nation:nations) {
        const auto x=area.x+64+(east(nation)-minX)*(area.w-128)/dx;
        const auto y=area.y+69+(maxY-north(nation))*(area.h-140)/dy;
        Point best{x,y};
        float penalty=1e9f;
        for (float a=area.x+58;a<area.right()-48;a+=15) for (float b=area.y+62;b<area.bottom()-57;b+=11) {
            float cost=std::hypot(a-x,b-y);
            for (auto p:points) cost+=2*std::max(0.f,98-std::abs(a-p.x))*std::max(0.f,54-std::abs(b-p.y));
            if (cost<penalty) {penalty=cost;best={a,b};}
        }
        points.push_back(best);
    }
    s.b.rect(area,dark);
    s.b.lattice(area.inset(12),24,mint,.1f);
    for (size_t i=0;i<points.size();++i) {
        std::array<Point,22> boundary;
        for (size_t j=0;j<boundary.size();++j) {
            const float angle=2*std::numbers::pi_v<float>*float(j)/float(boundary.size());
            const float r=.88f+.17f*std::sin(float(i)*50+float(j)*7.8f);
            boundary[j]=points[i]+Point{42*std::cos(angle),32*std::sin(angle)}*r;
        }
        for (size_t j=0;j<boundary.size();++j) {
            const auto next=boundary[(j+1)%boundary.size()];
            s.b.triangle(points[i],boundary[j],next,0x1b4741);
            s.b.rule(boundary[j],next,0x34635b);
        }
        for (size_t j=0;j<i;++j)
            if (nations[i]["bloc"]==nations[j]["bloc"])
                s.b.rule(points[i],points[j],0x4f8978,.85f);
    }
    const auto a=points[home],z=points[host];
    const auto arc=[&](int i) {
        const float t=i/40.f;
        auto p=a*(1-t)+z*t;
        p.y-=std::min(39.f,std::hypot(a.x-z.x,a.y-z.y)*.15f)*std::sin(t*std::numbers::pi_v<float>);
        return p;
    };
    for (int j=0;j<40;j+=2) s.b.rule(arc(j),arc(j+1),gold,1.4f);
    for (size_t i=0;i<points.size();++i) {
        const auto p=points[i];
        const bool active=int(i)==home || int(i)==host;
        if (active) {s.b.ellipse(p,10,10,gold);s.b.ellipse(p,9,9,dark);}
        s.b.ellipse(p,4,4,active?gold:mint);
        s.text(p.x,p.y+22,upper(str(nations[i],"name")),10,active?card:mint,Face::mono,93,Align::centre);
    }
    s.text(area.x+20,area.y+23,"UBV   /   MOTOR CLUBS",11,gold,Face::mono,295,Align::left,1);
    s.text(area.right()-20,area.y+23,"N  ↑",11,mint,Face::mono,70,Align::right);
    s.text(area.x+20,area.bottom()-20,"FREIGHT ROUTES    /    SCHEMATIC",10,mint,Face::mono,310);
}

void freight(Sheet& s) {
    const auto& world=s.c.campaign();
    const auto& config=world["config"];
    const career::Config network(config);
    const auto n=std::min(s.c.rounds(),11);
    const auto track=s.c.calendar()[n];
    const auto base=integer(world,"base"),host=network.host(track);
    const auto& nations=config["countries"];
    const auto& country=item(nations,base);
    const auto origin=integer(s.c.document(),"origin");
    s.title(str(country,"capital"),str(country,"name")+"   /   "+str(country,"bloc")+" bloc");
    freightMap(s,config,base,host,{317,242,537,305});
    s.metric({870,242,351,82},"R"+digits(n+1)+"   "+readable(track),std::to_string(network.distance(base,host))+" km");
    s.row(870,358,350,"Host club",str(item(nations,host),"name"));
    s.row(870,398,350,"Manufacturing",country["industry"].dump()+" / 5");
    s.row(870,438,350,"Racing tradition",country["tradition"].dump()+" / 5");
    s.row(870,478,350,"Founder",foundership.at(origin));
    s.row(870,518,350,"Save policy",s.c.ironman()?"Ironman":"Open slots");
    s.text(317,588,career::ambitions.at(integer(world,"ambition")),23,ink,Face::title,904);
    s.text(317,627,terms.at(origin),15,teal,Face::body,904);
}

career::Invitation invitation(const Book& book) {
    const auto& entry=book.campaign()["invitation"];
    const auto kind=std::ranges::find(career::detail::entryKinds,entry["kind"].as_string());
    return {career::EntryKind(kind-career::detail::entryKinds.begin()),integer(entry,"driver"),integer(entry,"omitted"),
            str(entry,"privateer"),entry.value("supported",false)};
}

void saveEntry(Front& f,career::Invitation plan,std::string notice="Provisional entry filed.") {
    f.edit([=](Book& book){book.fileEntries(plan);},std::move(notice));
}

void entries(Sheet& s) {
    const auto& c=s.c;
    const int n=std::min(c.rounds(),11);
    s.title("Grid licences","R"+digits(n+1)+"   /   "+readable(c.calendar()[n]));
    if (c.winter()) {
        s.text(317,289,"Register your two drivers to open the entry book.",20,ink,Face::bold,899);
        s.text(317,343,"Number 12 can be leased for one race to a third car or an independent entrant.",14,ink,Face::body,899);
        s.navigate("market",{317,396,271,49},"DRIVER MARKET",VK_RETURN);
        return;
    }
    const auto plan=invitation(c);
    const auto& reg=c.season()["register"];
    const auto& sheet=c.complete()?c.season()["records"].as_array().back()["entry"]:reg["filed"];
    const auto raceKind=sheet["kind"].as_string();
    const bool frozen=locked(c) || c.complete();
    const bool practice=frozen && s.f.next && journal::nominationOpen(*s.f.next);
    const auto overflow=frozen?std::vector<int>{}:eligible(c);
    const auto locals=frozen?std::vector<int>{}:eligible(c,true);
    for (int i=0;i<int(career::detail::entryKinds.size());++i) {
        const auto kind=career::EntryKind(i);
        const auto label=career::detail::entryKinds[i];
        const auto& choices=kind==career::EntryKind::Local?locals:overflow;
        const bool enabled=!frozen && (kind==career::EntryKind::Regular || !choices.empty());
        auto next=plan;
        next.kind=kind;
        next.omitted=5;
        next.privateer=kind==career::EntryKind::Customer?"Palmer Sport":"";
        if (kind==career::EntryKind::Regular) next.driver=-1;
        else if (enabled && std::ranges::find(choices,next.driver)==choices.end()) next.driver=choices.front();
        s.action("lic-"+std::to_string(i),{317.f+182*i,241,173,39},upper(label),[&f=s.f,next]{saveEntry(f,next);},0,
                 !enabled?Style::inactive:label==raceKind?Style::selected:Style::soft);
    }
    s.text(317,309,"NO.     DRIVER",12,teal,Face::mono,347,Align::left,1);
    s.text(671,309,"ENTRANT",12,teal,Face::mono,315,Align::left,1);
    s.text(1002,309,"CONSTRUCTORS",12,teal,Face::mono,218,Align::left,1);
    for (int i=0;i<6;++i) {
        const auto person=item(sheet["people"],i).get<int>();
        const auto owner=item(sheet["owners"],i).get<int>();
        const auto paint=career::detail::toFixed<int,3>(item(reg["colours"],owner));
        const auto colour=(Colour(paint[0])<<16)|(Colour(paint[1])<<8)|Colour(paint[2]);
        const bool counts=item(sheet["nominated"],i).as_bool();
        const float y=345.f+38*i;
        s.b.rect({317,y-12,6,24},colour);
        s.text(336,y,digits(7+i),14);
        s.text(393,y,item(reg["names"],person).as_string(),15,ink,Face::bold,257);
        s.text(671,y,item(reg["teams"],owner).as_string(),14,ink,Face::body,309);
        if ((!frozen || practice) && plan.kind==career::EntryKind::Guest && owner==0) {
            auto next=plan;
            next.omitted=i;
            s.action("omit-"+std::to_string(i),{1002,y-15,218,31},counts?"NOMINATED":"DRIVER ONLY",
                [&f=s.f,next,i,practice]{
                    const auto note="Car "+digits(7+i)+" scores for the driver only.";
                    if (practice) f.edit([i](Book& book){journal::amendNomination(book,i);},note);
                    else saveEntry(f,next,note);
                },0,counts?Style::selected:Style::soft);
        } else s.text(1002,y,counts?"NOMINATED":"DRIVER ONLY",12,counts?teal:red);
        s.lineAt(y+18,317,990);
    }
    if (frozen) s.text(317,604,practice?"Select the car to omit from constructor scoring.":"Entry closed. The scoring cars cannot be changed.",14,ink,Face::bold,901);
    else if (plan.kind==career::EntryKind::Regular)
        s.text(317,604,"Lease number 12 to invite a guest or approve a one-off entrant.",14,ink,Face::body,901);
    else {
        const auto& choices=plan.kind==career::EntryKind::Local?locals:overflow;
        const auto& people=c.document()["market"]["drivers"];
        const auto pos=int(std::ranges::find(choices,plan.driver)-choices.begin());
        const auto step=[&f=s.f,plan,choices,pos](int n) {
            auto changed=plan;
            changed.driver=choices.at(wrap(pos+n,int(choices.size())));
            saveEntry(f,changed);
        };
        s.text(317,597,"NO. 12",12,teal);
        if (choices.size()>1) s.f.arrows("guest",{397,577,404,40},str(item(people,plan.driver),"name"),
                                        [step]{step(-1);},[step]{step(1);},VK_LEFT,VK_RIGHT);
        else s.text(599,597,str(item(people,plan.driver),"name"),14,ink,Face::bold,402,Align::centre);
        if (plan.kind==career::EntryKind::Guest) s.text(822,597,"Click a nomination to omit that car.",13,ink,Face::body,397);
        if (plan.kind==career::EntryKind::Customer) s.text(822,597,"Customer chassis and power unit.",13,ink,Face::body,397);
    }
    s.text(317,642,"Nominations close when qualifying starts. Every driver keeps their own points.",12,teal,Face::mono,904);
}
}

void constructorPage(Sheet& s) {
    if (s.f.page=="paddock-entries") entries(s);
    else freight(s);
}
}
