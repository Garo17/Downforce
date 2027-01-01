#include "paddock_ui_internal.hpp"
#include "paddock_capture.hpp"
#include <algorithm>

namespace df::ui::paddock {
namespace {
using namespace paddock_capture;
constexpr int width=576,height=300;
constexpr double ppm=76;
constexpr Point focus{width*.455f,height*.5f};

struct Print {
    std::string key;
    std::vector<unsigned char> rgba;
    Plate car;
};

int nibble(char c) {
    if (c>='0' && c<='9') return c-'0';
    return c>='a' && c<='f'?10+c-'a':-1;
}

const Json* exposure(const Meeting& m,int car) {
    if (!m.file) return nullptr;
    const auto* plates=m.file->find("exposures");
    if (!plates || !plates->is_array() || plates->size()!=career::gridSize) return nullptr;
    const auto& record=item(*plates,car);
    const auto* terrain=record.find("terrain");
    const auto* paint=record.find("paint");
    const auto* wing=record.find("wing");
    const auto* heading=record.find("heading");
    if (!terrain || !terrain->is_string() || terrain->as_string().size()!=columns*rows/2 ||
        !paint || !paint->is_array() || paint->size()!=3 || !wing || !wing->is_array() || wing->size()!=3 ||
        !heading || !heading->is_number()) return nullptr;
    return &record;
}

void develop(Print& print,const Json& record,const Meeting& meeting,int car) {
    constexpr std::array<std::array<Colour,4>,2> inks{{
        {0x51633c,0x565750,0x2d3129,0xb8b39a},{0x394e3e,0x464e53,0x263031,0xb8b39a}}};
    const auto& terrain=record["terrain"].as_string();
    std::array<int,columns*rows/4> codes{};
    for (size_t i=0;i<codes.size();++i) {
        int high=nibble(terrain[i*2]),low=nibble(terrain[i*2+1]);
        if (high<0 || low<0) return;
        codes[i]=(high<<4)|low;
    }
    const auto palette=inks[meeting.race.result.weather!="DRY"];
    const auto heading=record["heading"].as_number()*.001;
    const auto angle=-.18+.13*std::sin(heading),f=std::cos(angle),d=std::sin(angle);
    print.car=Plate{car+7,teal,item(record["wing"],1).get<int>()>0,item(record["wing"],2).get<int>()>0};
    print.car.yaw=float(angle);
    const auto paint=career::detail::toFixed<unsigned,3>(record["paint"]);
    print.car.paint=((paint[0]&255)<<16)|((paint[1]&255)<<8)|(paint[2]&255);
    if (const auto* panels=record.find("panels");panels && panels->is_array() && panels->size()==3)
        print.car.sponsors=career::detail::toFixed<std::string,3>(*panels);
    constexpr Colour silverBase=0xa9a699;
    const double blend=meeting.year<1970?.82:meeting.year<1978?.31:0;
    auto silver=[](Colour c) {
        const float luma=.27f*float((c>>16)&255)+.56f*float((c>>8)&255)+.17f*float(c&255);
        const auto cast=[](float v){return Colour(std::clamp(std::lround(v),0l,255l));};
        return cast(1.12f*luma+10)<<16|cast(1.07f*luma+5)<<8|cast(.92f*luma+2);
    };
    print.car.paint=mix(print.car.paint,mix(silver(print.car.paint),silverBase,.07f),float(blend));
    print.rgba.resize(width*height*4);
    std::uint32_t seed=meeting.race.seed*89u+(car+1);
    for (int y=0;y<height;++y) for (int x=0;x<width;++x) {
        const auto u=(x-focus.x)/(ppm*metres),v=(y-focus.y)/(ppm*metres);
        const int col=std::clamp(int(columns*.5+u*f+v*d),0,columns-1);
        const int row=std::clamp(int(rows*.5-u*d+v*f),0,rows-1);
        const auto cell=row*columns+col;
        const auto pixelColour=palette[(codes[cell/4]>>(2*(cell%4)))&3];
        const auto colour=mix(pixelColour,silver(pixelColour),float(blend));
        const auto xx=x*2./(width-1)-1,yy=y*2./(height-1)-1;
        const auto exposure=1-.19*(xx*xx+yy*yy);
        seed=1664525u*seed+1013904223u;
        const auto grain=(int(seed>>27)-16)*(meeting.year<1978?.5:.25);
        const auto channel=[&](int shift){return static_cast<unsigned char>(std::clamp(std::lround(((colour>>shift)&255)*exposure+grain),0l,255l));};
        const auto pixel=4*(y*width+x);
        print.rgba[pixel]=channel(16);print.rgba[pixel+1]=channel(8);print.rgba[pixel+2]=channel(0);print.rgba[pixel+3]=255;
    }
}
}

void paintPhoto(Sheet& s,Box frame,const Meeting& m,int car) {
    auto& print=s.f.state<Print>("paddock-film");
    if (const auto* shot=exposure(m,car)) {
        const auto key=s.v.identity+"/"+std::to_string(m.year)+"/"+std::to_string(m.round)+"/"+std::to_string(car)+"/"+shot->dump();
        if (print.key!=key) {
            print={};print.key=key;
            develop(print,*shot,m,car);
        }
        if (!print.rgba.empty()) {
            s.b.picture(frame,width,height,print.rgba);
            s.b.clip(frame);
            carPlan(s.b,{frame.x+focus.x,frame.y+focus.y},float(ppm),print.car);
            s.b.unclip();
            s.b.border(frame,ink);
            return;
        }
    }
    s.b.panel(frame,field);
    s.text(frame.cx(),frame.cy(),"No race photograph on file",22,ink,Face::title,530,Align::centre);
}
}
