#include "staff_ui_internal.hpp"
#include "career_internal.hpp"
#include <cctype>
#include <fstream>
#include <list>
#include <map>
#include <tuple>
#include <wincodec.h>
#include <wrl/client.h>

namespace df::ui::personnel {
namespace {

using career::detail::item;
using career::detail::optional;
using career::detail::str;
using career::detail::integer;
constexpr std::array<std::string_view,4> groups{"GP1 entry","Free agents","Retired / historic","Junior series"};
constexpr std::array<std::string_view,4> ambitions{"Fight for the championship","Build a team around me","Earn a full season","Race on equal terms"};
constexpr std::array<std::string_view,4> fears{"Standing water","Mechanical failure","Close traffic","Losing a place on orders"};
constexpr std::array<std::string_view,3> questions{"Career plans","Race concerns","Working together"};
constexpr int portraitWidth=240,portraitHeight=238;
constexpr std::uintmax_t portraitLimit=16'000'000;

struct Portrait {
    fs::path source;
    fs::file_time_type modified;
    std::uintmax_t bytes;
    int width=0,height=0;
    std::vector<unsigned char> pixels;
};
struct Portraits {std::list<Portrait> recent;};

struct ImagingApartment {
    HRESULT result=CoInitializeEx(nullptr,COINIT_MULTITHREADED);
    ~ImagingApartment() {if (SUCCEEDED(result)) CoUninitialize();}
};

void decodePortrait(Portrait& photo) {
    using Microsoft::WRL::ComPtr;
    std::ifstream input(photo.source,std::ios::binary);
    std::vector<unsigned char> png(static_cast<std::size_t>(photo.bytes));
    if (!input.read(reinterpret_cast<char*>(png.data()),static_cast<std::streamsize>(png.size()))) return;
    constexpr std::array<unsigned char,16> header{137,80,78,71,13,10,26,10,0,0,0,13,73,72,68,82};
    if (!std::equal(header.begin(),header.end(),png.begin())) return;
    const auto dimension=[&](std::size_t offset){
        unsigned result=0;
        for (std::size_t i=0;i<4;++i) result=result*256+png[offset+i];
        return result;
    };
    const auto columns=dimension(16),rows=dimension(20);
    if (!columns || !rows || columns>4096 || rows>4096 || columns*rows>8'000'000) return;
    ImagingApartment apartment;
    if (FAILED(apartment.result) && apartment.result!=RPC_E_CHANGED_MODE) return;
    ComPtr<IWICImagingFactory> factory;
    ComPtr<IWICStream> stream;
    ComPtr<IWICBitmapDecoder> decoder;
    ComPtr<IWICBitmapFrameDecode> frame;
    ComPtr<IWICBitmapScaler> scaler;
    ComPtr<IWICFormatConverter> converter;
    if (FAILED(CoCreateInstance(CLSID_WICImagingFactory,nullptr,CLSCTX_INPROC_SERVER,IID_PPV_ARGS(factory.GetAddressOf()))) ||
        FAILED(factory->CreateStream(&stream)) ||
        FAILED(stream->InitializeFromMemory(png.data(),static_cast<DWORD>(png.size()))) ||
        FAILED(factory->CreateDecoderFromStream(stream.Get(),nullptr,WICDecodeMetadataCacheOnDemand,&decoder)) ||
        FAILED(decoder->GetFrame(0,&frame)) ||
        FAILED(factory->CreateBitmapScaler(&scaler)) ||
        FAILED(factory->CreateFormatConverter(&converter))) return;
    const double scale=std::min(double(portraitWidth)/columns,double(portraitHeight)/rows);
    const auto width=std::max(1u,static_cast<unsigned>(std::lround(columns*scale)));
    const auto height=std::max(1u,static_cast<unsigned>(std::lround(rows*scale)));
    if (FAILED(scaler->Initialize(frame.Get(),width,height,WICBitmapInterpolationModeFant)) ||
        FAILED(converter->Initialize(scaler.Get(),GUID_WICPixelFormat32bppRGBA,WICBitmapDitherTypeNone,
            nullptr,0,WICBitmapPaletteTypeCustom))) return;
    std::vector<unsigned char> pixels(4*width*height);
    if (FAILED(converter->CopyPixels(nullptr,width*4,static_cast<UINT>(pixels.size()),pixels.data()))) return;
    photo.width=static_cast<int>(width);
    photo.height=static_cast<int>(height);
    photo.pixels=std::move(pixels);
}

bool inside(const fs::path& path,const fs::path& folder) {
    const auto within=path.lexically_relative(folder);
    return !within.empty() && !within.is_absolute() && *within.begin()!=L".." && *within.begin()!=L".";
}

bool customPortrait(Sheet& ui,std::string_view driver) {
    const auto& names=ui.c.campaign()["config"]["portraits"];
    const auto filename=names.value(driver,"");
    if (!filename.ends_with(".png") || filename.size()<5 || filename.size()>52 ||
        !std::ranges::all_of(std::string_view(filename).substr(0,filename.size()-4),[](char ch){
            return (ch>='A' && ch<='Z') || (ch>='a' && ch<='z') || (ch>='0' && ch<='9') || ch==' ' || ch=='_' || ch=='-';
        })) return false;
    std::error_code error;
    const auto home=fs::canonical(ui.f.home,error);
    if (error) return false;
    const auto folder=fs::canonical(home/"portraits",error);
    if (error || !inside(folder,home)) return false;
    const auto source=fs::canonical(folder/filename,error);
    if (error || !inside(source,folder) || !fs::is_regular_file(source,error) || error) return false;
    const auto bytes=fs::file_size(source,error);
    if (error || bytes<33 || bytes>portraitLimit) return false;
    const auto modified=fs::last_write_time(source,error);
    if (error) return false;
    auto& cached=ui.f.state<Portraits>("staff-portraits").recent;
    const auto old=std::ranges::find(cached,source,&Portrait::source);
    if (old!=cached.end() && old->bytes==bytes && old->modified==modified) cached.splice(cached.begin(),cached,old);
    else {
        if (old!=cached.end()) cached.erase(old);
        auto& fresh=cached.emplace_front(source,modified,bytes);
        decodePortrait(fresh);
        if (cached.size()>24) cached.pop_back();
    }
    const auto& photo=cached.front();
    if (photo.pixels.empty()) return false;
    ui.b.rect({326,307,portraitWidth,portraitHeight},0x1e2324);
    const auto x=326.f+float((portraitWidth-photo.width)/2),y=307.f+float((portraitHeight-photo.height)/2);
    ui.b.picture({x,y,float(photo.width),float(photo.height)},photo.width,photo.height,photo.pixels);
    return true;
}

struct Person {
    std::string name,role,team;
    int uid=-1,nation=0,age=0,starts=0,wins=0,podiums=0,titles=0;
    bool retired=false;
    const Json* cup=nullptr;
    std::string key() const {return std::to_string(uid)+"/"+name;}
};
struct Meeting {
    int date=0,car=0;
    std::string title;
    const Json* race=nullptr;
    const Json* reg=nullptr;
};

std::array<std::vector<Person>,4> people(const Book& c) {
    std::array<std::vector<Person>,4> roster;
    const auto drivers=c.roster(true);
    const auto& reg=c.season()["register"];
    const auto& filed=optional(reg,"filed");
    const auto teams=c.teams();
    for (const auto& d:drivers) {
        Person p{d.name,d.retired?"Retired":d.seat?"Contracted":"Available",d.seat?teams.at(*d.seat/2):"",
            d.id,d.nation,d.age,d.starts,d.wins,d.podiums,d.titles,d.retired};
        int group=d.retired?2:d.seat?0:1;
        if (!c.winter() && !c.complete() && filed.is_object()) {
            for (int i=0;i<6;++i) {
                const int licence=item(filed["people"],i).get<int>();
                if (item(reg["drivers"],licence)==Json(d.id)) {
                    p.team=teams.at(item(filed["owners"],i).get<int>());
                    p.role=d.seat==i?"Race driver":i==5?"Guest":"Relief driver";
                    group=0;
                    break;
                }
            }
        }
        if (!career::detail::medicallyFit(c.document(),d.id)) p.role="Medically unavailable";
        roster[group].push_back(std::move(p));
    }
    for (auto key:{"past","academy"}) {
        const auto& cup=c.campaign()[key];
        const bool junior=cup["junior"].get<bool>();
        for (const auto& d:cup["people"].as_array()) {
            const auto& name=d["name"].as_string();
            const int uid=integer(d,"market_id");
            const auto existing=std::ranges::find(drivers,uid,&career::Driver::id);
            if (existing!=drivers.end() && existing->name==name) continue;
            const int count=integer(d,"starts");
            if (!junior && !count) continue;
            roster[junior?3:2].push_back({name,junior?"Junior driver":"Pre-founding GP1",str(d,"last_team"),-1,
                integer(d,"country"),c.year()-integer(d,"born"),count,integer(d,"wins"),integer(d,"podiums"),
                integer(d,"titles"),!junior,&cup});
        }
    }
    for (auto& group:roster)
        std::ranges::sort(group,[](const auto& a,const auto& b){return std::tuple(a.uid<0,a.name)<std::tuple(b.uid<0,b.name);});
    return roster;
}

const Json& personalFile(const Book& c,const Person& p) {
    return optional(c.campaign()["profiles"]["people"],p.key());
}
const Json::Array& savedRows(const Json& info,std::string_view key) {
    static const Json::Array empty;
    const auto& rows=optional(info,key);
    return rows.is_array()?rows.as_array():empty;
}
std::string stamp(int value) {
    return value>0?std::to_string(career::firstYear+(value-1)/12)+" R"+digits((value-1)%12+1):"1967 winter";
}
void drawPortrait(Sheet& ui,const Person& person) {
    auto& b=ui.b;
    RandomStream rng("GP1 accreditation "+person.name);
    constexpr std::array<Colour,6> skins{0xd29a6b,0xbc7951,0xebb182,0x9b654a,0x714733,0xce8b70};
    constexpr std::array<Colour,5> hairs{0x201b1a,0x3d221a,0x704f2b,0x906b40,0x3d3835};
    constexpr std::array<Colour,6> uniforms{0x305c63,0x74352b,0x3c474e,0x736548,0x514161,0x354b3e};
    constexpr std::array<Colour,3> trims{0xc0a973,0xc6c19c,0xa6774f};
    const auto next=[&](int low,int high){return float(career::detail::integer(rng,low,high));};
    const float size=next(-7,10),cx=120+next(-7,8);
    const auto skin=skins[rng.below(unsigned(skins.size()))],hair=hairs[rng.below(unsigned(hairs.size()))],
        suit=uniforms[rng.below(unsigned(uniforms.size()))],trim=trims[rng.below(unsigned(trims.size()))];
    const auto adjusted=[](Colour color,int offset){
        const auto channel=[&](int shift){return Colour(std::clamp(int((color>>shift)&255)+offset,0,255));};
        return (channel(16)<<16)|(channel(8)<<8)|channel(0);
    };
    const bool modern=ui.c.year()>=1978;
    const auto shade=[&](Colour color) {
        if (modern) return color;
        const int gray=int(std::lround(.30*((color>>16)&255)+.52*((color>>8)&255)+.18*(color&255)));
        const auto sepia=(Colour(std::min(255,gray+10))<<16)|(Colour(gray)<<8)|Colour(std::max(0,gray-14));
        return mix(color,sepia,.57f);
    };
    const Point origin{326,307};
    const auto poly=[&](Colour col,std::initializer_list<Point> values){
        std::vector<Point> translated;
        translated.reserve(values.size());
        for (auto p:values) translated.push_back(origin+p);
        b.polygon(translated,shade(col));
    };
    const auto oval=[&](Colour col,float x,float y,float w,float h){
        b.ellipse(origin+Point{x+w*.5f,y+h*.5f},w*.5f,h*.5f,shade(col));
    };
    const auto stroke=[&](Colour col,Point from,Point to,float width=1){
        b.rule(origin+from,origin+to,shade(col),width);
    };
    const auto background=mix(0x576f71,suit,.4f),pale=mix(0xc3b999,background,.22f);
    for (int y=0;y<238;++y)
        b.rect({326,307.f+y,240,1},shade(mix(pale,background,std::pow(y/238.f,.8f))));
    oval(mix(pale,background,.27f),24,6,194,225);
    oval(mix(pale,background,.15f),48,7,145,191);
    oval(mix(pale,background,.06f),71,7,100,147);
    const float shoulder=182+next(-5,5);
    poly(adjusted(suit,-34),{{1,238},{17,214},{35,shoulder+14},{92,shoulder-1},
        {146,shoulder-3},{205,shoulder+17},{239,235},{239,238}});
    poly(suit,{{3,238},{33,205},{83,shoulder+2},{106,shoulder-9},{143,shoulder-7},{191,shoulder+11},{228,238}});
    poly(adjusted(suit,17),{{33,213},{83,shoulder+2},{104,191},{76,238},{26,238}});
    poly(adjusted(suit,-15),{{145,181},{188,195},{213,219},{225,238},{170,238}});
    stroke(adjusted(suit,29),{44,214},{76,203},2);
    stroke(adjusted(suit,-32),{31,235},{40,215},2);
    stroke(adjusted(suit,-30),{208,236},{192,207},2);
    if (modern) {
        poly(trim,{{54,204},{68,199},{61,238},{45,238}});
        poly(adjusted(trim,22),{{54,204},{57,203},{47,238},{44,238}});
        poly(trim,{{162,192},{173,196},{192,238},{179,238}});
    } else {
        poly(trim,{{39,207},{59,201},{56,209},{36,217}});
        poly(trim,{{180,199},{198,205},{204,215},{184,207}});
    }
    const float left=cx-37-size,right=cx+35+size,jaw=164+next(-4,6),cheek=112+next(-5,5);
    const auto shadow=adjusted(skin,-37),highlight=adjusted(skin,24);
    poly(shadow,{{cx-23,139},{cx+25,139},{cx+25,174},{cx+35,186},{cx+1,206},{cx-39,183},{cx-24,175}});
    poly(skin,{{cx-23,149},{cx+10,158},{cx+16,186},{cx-3,197},{cx-25,178}});
    const auto collar=adjusted(suit,-31);
    poly(collar,{{cx-43,179},{cx-17,190},{cx,207},{cx-6,216},{cx-39,195}});
    poly(collar,{{cx,207},{cx+19,187},{cx+35,178},{cx+43,194},{cx+5,216},{cx-6,216}});
    stroke(adjusted(trim,10),{cx,212},{cx+2,238},2);
    stroke(adjusted(suit,5),{cx-44,196},{cx-4,216},2);
    oval(skin,left-10,cheek-9,21,31);
    oval(shadow,right-8,cheek-8,20,33);
    oval(adjusted(skin,-28),left-6,cheek-4,9,15);
    oval(adjusted(skin,-57),right+1,cheek-4,7,16);
    const float top=42+next(-5,7);
    poly(skin,{{left+5,65},{cx-20,top+10},{cx+17,top+7},{right-3,65},{right,cheek+5},
        {right-7,145},{cx+23,jaw-4},{cx+5,jaw+9},{cx-12,jaw+8},{left+9,141},{left,cheek+8}});
    poly(shadow,{{cx+11,58},{right-3,65},{right,cheek+5},{right-7,145},
        {cx+23,jaw-4},{cx+5,jaw+9},{cx+14,147},{cx+19,cheek+9},{cx+17,90}});
    poly(highlight,{{left+11,71},{cx-16,top+19},{cx+10,64},{cx+11,88},
        {cx-2,112},{left+13,130},{left+8,cheek+6}});
    poly(hair,{{left-9,71},{left+6,top+1},{cx-2,top-6},{right-14,top+4},{right+3,63},
        {right-9,78},{cx+15,62},{cx-2,71},{left+12,70}});
    poly(hair,{{left-9,71},{left+12,70},{left+6,99},{left+5,cheek+6},{left-7,cheek}});
    poly(hair,{{right+3,63},{right+6,cheek-5},{right-7,cheek+4},{right-9,78}});
    const float part=rng.unit()<.55?-1.f:1.f;
    for (int i=0;i<11;++i) {
        const auto offset=static_cast<int>(next(-14,15));
        stroke(adjusted(hair,offset),{cx+part*(7+i),top+float(i/2)},{cx-part*(10+i),top+12.f+float(i/2)},1);
    }
    const float eyeY=cheek-12;
    for (const float side:{-1.f,1.f}) {
        const float x=cx+side*(18+std::floor(size/4));
        stroke(adjusted(hair,12),{x-7,eyeY-8},{x+7,eyeY-8+side},3);
        oval(adjusted(skin,-38),x-8,eyeY-2,16,6);
        oval(0xd3c6ad,x-6,eyeY,12,4);
        oval(0x3d3a2f,x-2+part,eyeY-1,5,5);
        oval(0xefe1bd,x+part,eyeY,1,1);
    }
    poly(highlight,{{cx-2,eyeY-3},{cx-8,cheek+12},{cx+2,cheek+13},{cx+2,eyeY+1}});
    stroke(shadow,{cx+2,eyeY+8},{cx+8,cheek+13},2);
    stroke(adjusted(skin,-49),{cx-6,cheek+15},{cx+7,cheek+15},2);
    if (rng.unit()<.31) poly(mix(hair,skin,.21f),{{cx-3,cheek+19},{cx+5,cheek+18},{cx+15,cheek+23},
        {cx+11,cheek+26},{cx-1,cheek+24},{cx-14,cheek+27},{cx-13,cheek+22}});
    stroke(adjusted(skin,-55),{cx-13,cheek+27},{cx+11,cheek+26},2);
    stroke(adjusted(skin,13),{cx-8,cheek+31},{cx+8,cheek+30},2);
    if (person.age>=33) {
        for (const float y:{78.f,82.f}) stroke(adjusted(skin,-18),{cx-13,y},{cx+9,y+1});
        stroke(shadow,{left+10,eyeY+8},{left+18,eyeY+11});
    }
    oval(adjusted(trim,-34),72,219,17,14);
    oval(adjusted(trim,24),75,220,11,11);
    stroke(adjusted(suit,-15),{78,226},{83,223},2);
    for (int i=0;i<880;++i) {
        const float x=326.f+float(rng.below(240)),y=307.f+float(rng.below(238));
        b.rect({x,y,1,1},i%2?dark:card,.11f);
    }
}

void profile(Sheet& ui,const Person& p) {
    auto& [f,s,c,b,gp]=ui;
    b.rect({317,298,259,346},card);b.border({317,298,259,346},line);
    if (!customPortrait(ui,p.name)) drawPortrait(ui,p);
    const auto& countries=c.campaign()["config"]["countries"];
    ui.text(332,567,p.nation>=0?str(item(countries,p.nation),"name"):"Nationality unlisted",19,ink,Face::bold,232);
    ui.text(332,597,p.role,16,teal,Face::mono,232);
    ui.text(332,623,"Age "+std::to_string(p.age)+(p.team.empty()?"":"  /  "+p.team),15,ink,Face::mono,232);
    ui.title(601,319,"Career record",27,ink,448);
    if (p.titles) ui.text(1221,320,std::to_string(p.titles)+(p.titles==1?" championship":" championships"),15,teal,Face::mono,188,Align::right);
    ui.metric({601,347,196,82},"Starts",std::to_string(p.starts));
    ui.metric({813,347,196,82},"Wins",std::to_string(p.wins));
    ui.metric({1025,347,196,82},"Podiums",std::to_string(p.podiums));
    if (p.cup) {
        ui.field(601,458,620,"Series",p.role);
        ui.field(601,496,620,"Championships",std::to_string(p.titles));
        ui.text(601,545,"Open Timesheets to review the recorded classifications.",17,ink,Face::body,620);
        return;
    }
    const auto& registry=c.campaign()["profiles"];
    const auto& info=personalFile(c,p);
    RandomStream rng("GP1 personal file "+c.document()["seed"].dump()+" "+p.name);
    const auto aim=rng.below(4), fear=rng.below(4);
    const double confidence=info.value("confidence",rng.uniform(.54,.67));
    ui.field(601,453,620,"Ambition",ambitions[aim]);
    ui.field(601,486,620,"Concern",fears[fear]);
    ui.field(601,519,620,"Confidence",confidence<.36?"Shaken":confidence<.53?"Cautious":confidence<.71?"Settled":"Confident");
    const auto& interviews=savedRows(info,"interviews");
    const bool available=registry["opened"].get<bool>() && !c.retired() && !p.retired && !locked(c) &&
        career::detail::medicallyFit(c.document(),p.uid);
    const int when=(c.year()-career::firstYear)*12+c.rounds();
    if (!interviews.empty()) {
        const auto& record=interviews.at(interviews.size()-1-wrap(s.meeting,int(interviews.size())));
        if (interviews.size()>1) {
            ui.button("profile-meeting-",{601,546,39,39},"<",0,[&s]{--s.meeting;});
            ui.button("profile-meeting+",{1182,546,39,39},">",0,[&s]{++s.meeting;});
        }
        ui.text(652,547,stamp(integer(record,"date"))+"   /   "+std::string(questions.at(integer(record,"question"))),
            13,dim,Face::mono,519);
        b.body({652,560,519,45},"“"+str(record,"answer")+"”",16,ink,Face::body,19);
    } else ui.text(601,559,available?"Ask a question to file the driver's account.":locked(c)?
        "Interview access resumes after this race weekend.":"No interview on file.",17,ink,Face::body,620);
    if (available) for (int i=0;i<3;++i) {
        const bool done=!interviews.empty() && interviews.back()["date"]==Json(when);
        ui.button("profile-interview-"+std::to_string(i),{601.f+212.f*i,601,196,40},upper(questions[i]),0,
            [&f,&s,uid=p.uid,i]{f.edit([uid,i](Book& book){office::interviewDriver(book,uid,i);},"Driver interview filed.");s.meeting=0;},
            done?Style::inactive:Style::soft);
    }
}

std::vector<Meeting> outings(const Book& c,const Person& p) {
    std::vector<Meeting> result;
    if (p.uid>=0) for (int year=c.year();year>=career::firstYear;--year) {
        const auto& season=c.season(year);
        const auto& reg=season["register"];
        const auto& records=season["records"].as_array();
        for (int n=int(records.size());n>0;--n) {
            const auto& race=records[n-1];
            const auto& entry=optional(race,"entry");
            if (entry.is_null()) continue;
            for (int car=0;car<6;++car)
                if (item(reg["drivers"],item(entry["people"],car).get<int>())==Json(p.uid))
                    result.push_back({(year-career::firstYear)*12+n,car,
                        std::to_string(year)+" R"+digits(n)+"   "+readable(str(race,"track")),&race,&reg});
        }
    }
    constexpr std::array juniorRounds{2,6,10};
    for (auto key:{"past","academy"}) {
        const auto& cup=c.campaign()[key];
        if (p.cup && p.cup!=&cup) continue;
        const bool junior=cup["junior"].get<bool>();
        const auto& rows=cup["races"].as_array();
        for (int i=0;i<int(rows.size());++i) {
            const auto& race=rows[i];
            const auto& names=race["names"].as_array();
            const auto car=std::ranges::find(names,Json(p.name));
            if (car==names.end()) continue;
            const int year=integer(race,"year");
            result.push_back({(year-career::firstYear)*12+(junior?juniorRounds[i%3]:1+i%2),int(car-names.begin()),
                std::to_string(year)+(junior?" Junior   ":" GP1   ")+readable(str(race,"track")),&race});
        }
    }
    std::ranges::stable_sort(result,std::greater<>{},&Meeting::date);
    return result;
}

const Json& debrief(const Book& c,int id,std::string_view name,int date) {
    const auto key=std::to_string(id)+"/"+std::string(name);
    const auto& logs=savedRows(optional(c.campaign()["profiles"]["people"],key),"debriefs");
    const auto note=std::ranges::find_if(logs,[date](const Json& row){return row["date"]==Json(date);});
    static const Json empty;
    return note==logs.end()?empty:*note;
}

void timesheet(Sheet& ui,const Person& p) {
    auto& [f,s,c,b,gp]=ui;
    const auto meetings=outings(c,p);
    if (meetings.empty()) {
        ui.title(317,328,"No timed meetings on file.",23);
        ui.text(317,375,"The timing sheet opens after a classified GP1 or junior start.",17,ink,Face::body,601);
        return;
    }
    s.outing=wrap(s.outing,int(meetings.size()));
    const auto& event=meetings[s.outing];
    ui.cycle("profile-outing",{317,299,598,40},event.title,s.outing,int(meetings.size()));
    ui.text(1221,319,std::to_string(s.outing+1)+" / "+std::to_string(meetings.size()),16,dim,Face::mono,127,Align::right);
    const auto& race=*event.race;
    const auto main=event.reg?std::optional(career::detail::RaceRecord::load(race)):std::nullopt;
    const auto& entry=optional(race,"entry");
    const auto& report=debrief(c,p.uid,p.name,event.date);
    std::string conditions;
    if (main) {
        const auto team=item((*event.reg)["teams"],item(entry["owners"],event.car).get<int>()).as_string();
        auto weather=main->result.weather;
        for (auto& letter:weather) letter=static_cast<char>(std::tolower(static_cast<unsigned char>(letter)));
        conditions=team+"  /  Race conditions "+weather;
    } else conditions=item(race["teams"],event.car/2).as_string();
    ui.text(317,366,conditions,16,teal,Face::mono,598);
    ui.text(328,400,"FIN.",14,dim);
    ui.text(376,400,"DRIVER",14,dim);
    if (main) ui.text(669,400,"QUALIFYING",14,dim,Face::mono,112,Align::right);
    ui.text(790,400,main?"RACE LAP":"RACE TIME",14,dim,Face::mono,112,Align::right);
    ui.text(901,400,main?"QUAL. Δ":"RACE Δ",14,dim,Face::mono,112,Align::right);
    const auto finish=main?main->result.finish:career::detail::readTimes(race["times"]);
    for (int i=0;i<6;++i) {
        const int car=main?main->result.order[i]:item(race["order"],i).get<int>();
        const bool chosen=car==event.car;
        const float y=429.f+32.f*i;
        if (chosen) b.rect({317,y-14,599,29},card);
        const auto col=chosen?teal:ink;
        const auto& reg=main?*event.reg:race;
        const int licence=main?item(entry["people"],car).get<int>():car;
        const auto name=item(reg["names"],licence).as_string();
        const auto actual=main?main->result.qualifying[car]:finish[car];
        const auto base=main?main->result.qualifying[event.car]:finish[event.car];
        const auto uid=main?item(reg["drivers"],licence).get<int>():-1;
        const auto& note=debrief(c,uid,name,event.date);
        const auto& lap=optional(note,"lap");
        const auto time=main?(lap.is_number()?clockText(lap.as_number()):
            main->result.fastest && main->result.fastest->first==car?clockText(main->result.fastest->second):"—"):
            finish[car]?clockText(*finish[car]):"—";
        const bool comparable=base && actual && (main || item(race["laps"],car)==item(race["laps"],event.car));
        ui.text(328,y,finish[car]?digits(i+1):"RET",15,col);
        ui.text(376,y,name,17,col,Face::bold,169);
        if (main) ui.text(669,y,actual?clockText(*actual):"—",16,col,Face::mono,112,Align::right);
        ui.text(790,y,time,16,col,Face::mono,112,Align::right);
        ui.text(901,y,comparable?((*actual>=*base?"+":"")+fixed(*actual-*base,3)+"s"):"—",16,col,Face::mono,112,Align::right);
        ui.lineAt(y+16,317,915);
    }
    ui.text(317,635,"Time differences from "+p.name,15,dim,Face::mono,598);
    b.rect({931,354,1,287},line);
    ui.text(950,377,"ENGINEER'S LOG",16,teal);
    if (report.is_null()) b.body({950,407,271,132},"Only the official classification was filed for this meeting.",13,ink,Face::body,23);
    else {
        const float y=b.body({950,407,271,128},str(report,"note"),13,ink,Face::body,23);
        ui.text(950,y+13,str(report,"engineer"),16,ink,Face::bold,271);
        ui.lineAt(y+28,950,1221);
        b.body({950,y+42,271,120},str(report,"memory")+".",13,teal,Face::body,22);
    }
}

void ties(Sheet& ui,const Person& p) {
    auto& [f,s,c,b,gp]=ui;
    struct Contact {std::string bond,detail;int meetings=0,garage=0;};
    std::map<std::string,Contact> contacts;
    for (const auto& event:outings(c,p)) if (!event.reg) {
        const auto& names=(*event.race)["names"].as_array();
        for (int i=0;i<int(names.size());++i) if (i!=event.car) {
            auto& contact=contacts[names[i].as_string()];
            ++contact.meetings;contact.garage+=i/2==event.car/2;
        }
    }
    for (auto& [name,row]:contacts) {
        row.bond=row.garage?"Former teammate":"Raced together";
        row.detail=std::to_string(row.meetings)+" shared starts";
    }
    if (p.uid>=0) for (const auto& other:c.roster(true)) if (other.id!=p.uid) {
        const auto key=std::to_string(other.id)+"/"+other.name;
        const auto own=p.key();
        const auto [from,to]=std::minmax(own,key);
        const auto& row=optional(optional(c.campaign()["profiles"]["bonds"],from),to);
        if (row.is_null()) continue;
        const double retention=std::pow(.982,std::max(0,(c.year()-career::firstYear)*12+c.rounds()-integer(row,"date")-1));
        const auto respect=.50+(row["respect"].as_number()-.50)*retention;
        const auto rivalry=row["rivalry"].as_number()*retention;
        const int clashes=integer(row,"clashes"),battles=integer(row,"battles"),assists=integer(row,"assists");
        auto& contact=contacts[other.name];
        contact.bond=clashes && respect<.38?"Grudge":rivalry>=.68?(respect<.6?"Fierce rivals":"Sporting rivals"):
            respect<.34?"Strained":rivalry>=.36?"Rivals":respect>=.74?"Friends":respect>=.57?"Respect":"Professional";
        contact.detail=clashes && respect<.52?std::to_string(clashes)+(clashes==1?" contact":" contacts"):
            assists?std::to_string(assists)+(assists==1?" team assist":" team assists"):
            battles?std::to_string(battles)+(battles==1?" close duel":" close duels"):"Shared GP1 entries";
        if (other.retired) contact.detail+=" · retired";
    }
    ui.text(328,365,"DRIVER",14,dim);ui.text(523,365,"RELATIONSHIP",14,dim);
    ui.text(911,365,"SHARED HISTORY",14,dim,Face::mono,190,Align::right);
    if (contacts.empty()) ui.text(328,404,"No shared race history has been filed.",18,ink,Face::body,550);
    else {
        const int pages=(int(contacts.size())+5)/6;
        s.relationship=wrap(s.relationship,pages);
        ui.cycle("profile-contacts",{317,299,598,40},std::to_string(contacts.size())+" contacts   ·   "+
            std::to_string(s.relationship+1)+"/"+std::to_string(pages),s.relationship,pages);
        using ContactRow=std::pair<const std::string,Contact>;
        std::vector<const ContactRow*> ordered;
        for (const auto& row:contacts) ordered.push_back(&row);
        constexpr std::array<std::string_view,10> status{"Grudge","Strained","Fierce rivals","Friends","Sporting rivals",
            "Rivals","Respect","Professional","Former teammate","Raced together"};
        std::ranges::stable_sort(ordered,{},[&](const auto* row){return std::ranges::find(status,row->second.bond)-status.begin();});
        auto row=std::next(ordered.begin(),s.relationship*6);
        for (int i=0;i<6 && row!=ordered.end();++i,++row) {
            const float y=396.f+i*39;
            if (i%2==0) b.rect({317,y-18,598,36},card);
            ui.text(328,y,(*row)->first,17,ink,Face::bold,174);
            ui.text(523,y,(*row)->second.bond,16,teal,Face::mono,160);
            ui.text(911,y,(*row)->second.detail,15,ink,Face::mono,223,Align::right);
            ui.lineAt(y+18,317,915);
        }
    }
    b.rect({931,299,1,343},line);
    if (p.cup) {
        ui.text(950,323,"LAST GARAGE",16,teal);
        ui.text(950,359,p.team.empty()?"No classified start":p.team,19,ink,Face::bold,271);
        return;
    }
    const auto team=c.teams().front();
    const auto& info=personalFile(c,p);
    const auto& trust=optional(optional(info,"trust"),team);
    const auto trustLevel=trust.is_number()?trust.as_number():-1.;
    ui.text(950,323,upper(team),16,teal,Face::mono,271);
    ui.field(950,359,271,"Pit wall trust",trustLevel<0?"No record":trustLevel<.22?"Broken":trustLevel<.45?"Strained":trustLevel>=.76?"Strong":"Steady");
    ui.text(950,405,"RECENT MEMORIES",15,teal);
    const auto& records=savedRows(info,"debriefs");
    if (records.empty()) ui.text(950,449,"No race debriefs on file.",17,ink,Face::body,271);
    for (int i=0;i<std::min(3,int(records.size()));++i) {
        const auto& row=records[records.size()-1-i];
        const float y=447.f+61.f*i;
        ui.text(950,y,stamp(integer(row,"date")),14,dim);
        b.body({950,y+13,271,45},str(row,"memory"),16,ink,Face::body,20);
    }
}

} // namespace

void profilePage(Sheet& ui) {
    auto& [f,s,c,b,gp]=ui;
    const auto roster=people(c);
    std::vector<int> choices;
    for (int i=0;i<4;++i) if (!roster[i].empty()) choices.push_back(i);
    if (s.dossier>=0) for (int i=0;i<4;++i) {
        const auto driver=std::ranges::find(roster[i],s.dossier,&Person::uid);
        if (driver==roster[i].end()) continue;
        s.profileGroup=int(std::ranges::find(choices,i)-choices.begin());
        s.profileIndex=int(driver-roster[i].begin());
        s.dossier=-1;
        s.outing=s.relationship=s.meeting=0;
        break;
    }
    s.profileGroup=wrap(s.profileGroup,int(choices.size()));
    const int group=choices[s.profileGroup];
    const auto& members=roster[group];
    s.profileIndex=wrap(s.profileIndex,int(members.size()));
    const auto reset=[&s]{s.outing=s.relationship=s.meeting=0;};
    ui.cycle("profile-role",{317,240,259,40},std::string(groups[group]),s.profileGroup,int(choices.size()),false,
        [&s,reset]{s.profileIndex=0;reset();});
    const auto& person=members[s.profileIndex];
    ui.cycle("profile-driver",{601,240,620,40},person.name,s.profileIndex,int(members.size()),true,reset);
    if (f.page=="staff-profile") profile(ui,person);
    else if (f.page=="staff-timesheets") timesheet(ui,person);
    else ties(ui,person);
}

} // namespace df::ui::personnel
