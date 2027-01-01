#include "adelaide_photo.hpp"
#include "board.hpp"
#include "gl.hpp"

#include <format>

namespace df::adelaide {
namespace {
using namespace ui;
constexpr Box print{20,64,960,640}, emptyPrint{20,64,1240,640}, map{1012,451,244,218};

bool duel(PhotoSubject subject) {return subject==PhotoSubject::battle || subject==PhotoSubject::overtake;}
bool incident(PhotoSubject subject) {return subject>=PhotoSubject::crash;}

std::string metres(int n)
{
    auto text=std::to_string(n);
    if (text.size()>3) text.insert(text.size()-3,1,',');
    return text;
}

void routeMap(Board& b,std::span<const Node> route,int at)
{
    if (route.size()<=std::size_t(at)) return;
    float left=route.front().x,right=left,top=route.front().y,bottom=top;
    for (const auto& n:route) {
        left=std::min(left,n.x);right=std::max(right,n.x);
        top=std::min(top,n.y);bottom=std::max(bottom,n.y);
    }
    if (left==right || top==bottom) return;
    const auto scale=std::min((map.w-16)/(right-left),(map.h-16)/(bottom-top));
    const auto spot=[&](const Node& n) {
        return Point{map.cx()+(n.x-.5f*(left+right))*scale,map.cy()+(n.y-.5f*(top+bottom))*scale};
    };
    auto previous=spot(route.back());
    for (std::size_t j=0;j<route.size();j+=8) {
        const auto p=spot(route[j]);
        b.rule(previous,p,teal,2.1f);
        previous=p;
    }
    b.rule(previous,spot(route.back()),teal,2.1f);
    const auto p=spot(route[std::size_t(at)]);
    b.ellipse(p,10,10,paper);
    b.ellipse(p,7.8f,7.8f,red);
    b.ellipse(p,2.8f,2.8f,white);
}

void caption(Board& b,const PhotoCaption& caption,std::span<const Node> route)
{
    constexpr float x=1008;
    b.rect({x,66,252,5},red);
    if (incident(caption.subject)) {
        b.label(x,94,"INCIDENT",18,dim,Face::mono,252,Align::left,2);
        b.title(x,140,upper(photoSubjectName(caption.subject)),62,ink,252);
    } else if (duel(caption.subject)) {
        b.label(x,94,upper(photoSubjectName(caption.subject)),18,dim,Face::mono,252,Align::left,2);
        b.title(x,140,std::format("{:02} / {:02}",caption.number,caption.rival),69,ink,252);
    } else {
        b.label(x,94,"CAR",18,dim,Face::mono,252,Align::left,2);
        b.title(x,123,digits(caption.number),107,ink,252);
    }
    b.rect({x,242,252,1},line);
    b.label(x,263,"SESSION TIME",16,dim,Face::mono,252,Align::left,2);
    const auto milliseconds=std::llround(caption.elapsed*1000.);
    const auto duration=std::format("{:02}:{:02}.{:03}",milliseconds/60000,(milliseconds/1000)%60,milliseconds%1000);
    b.label(x,290,duration,33,teal,Face::mono,252);
    b.label(x,349,"LENS",16,dim,Face::mono,252,Align::left,2);
    b.label(x,377,caption.longLens?"Long telephoto":"Short zoom",26,ink,Face::bold,252);
    b.rect({x,438,252,1},line);
    routeMap(b,route,caption.station);
    b.label(x,676,"PHOTO POST   "+metres(caption.station)+" m",18,red,Face::mono,252,Align::left,1);
}
} // namespace

std::string_view photoSubjectName(PhotoSubject subject)
{
    switch (subject) {
    case PhotoSubject::battle:return "Close Battle";
    case PhotoSubject::overtake:return "Overtake";
    case PhotoSubject::crash:return "Crash";
    case PhotoSubject::fire:return "Fire";
    case PhotoSubject::rescue:return "Rescue";
    case PhotoSubject::oil:return "Oil Spill";
    case PhotoSubject::debris:return "Debris";
    default:return "Car";
    }
}

std::string photoStem(const PhotoCaption& caption)
{
    auto kind=std::string(photoSubjectName(caption.subject));
    std::replace(kind.begin(),kind.end(),' ','-');
    std::string subject;
    if (duel(caption.subject)) subject=std::format("{}-{:02}-{:02}",kind,caption.number,caption.rival);
    else if (incident(caption.subject)) subject="Incident-"+kind;
    else subject=std::format("{:02}",caption.number);
    return std::format("{}-{}-{:07}-{:04}m",caption.japan?"Suzuka":"Adelaide",subject,std::llround(caption.elapsed*1000.),caption.station);
}

void Gallery::open(const Press& press)
{
    opened=true;
    selected=press.size()?press.size()-1:0;
    status.clear();failed=false;
}

void Gallery::close()
{
    opened=false;
    status.clear();failed=false;
}

void Gallery::key(Press& press,unsigned value)
{
    if (!opened) return;
    if (value==VK_ESCAPE || value==VK_F8) {close();return;}
    const auto count=press.size();
    if (count==0) return;
    if (selected>=count) selected=count-1;
    if (count>1 && (value==VK_LEFT || value==VK_RIGHT)) {
        selected=(selected+(value==VK_LEFT?count-1:1))%count;
        status.clear();failed=false;
    }
    if (value=='S') {
        try {
            const auto path=press.save(selected);
            status="Saved to Photos / "+path.filename().string();
            failed=false;
        } catch (const std::exception&) {
            status="Could not save the photograph to Photos.";
            failed=true;
        }
    }
}

void Gallery::click(Press& press,const Board& board,int width,int height,int x,int y)
{
    const auto id=board.action(Board::virtualPoint(width,height,x,y));
    if (id=="press-previous") key(press,VK_LEFT);
    if (id=="press-next") key(press,VK_RIGHT);
    if (id=="press-save") key(press,'S');
    if (id=="press-return") key(press,VK_ESCAPE);
}

void Gallery::draw(const Press& press,Board& b,std::span<const Node> route,int width,int height) const
{
    b.begin(width,height);
    b.rect({0,0,1280,768},paper);
    for (int y=0;y<3;++y) for (int x=0;x<5;++x)
        b.rect({20.f+x*7,23.f+y*7,7,7},(x+y)%2?ink:paper);
    b.title(70,10,"PRESS PHOTOS",42,ink,282);
    b.label(383,21,route.size()==5859?"SUZUKA  /  1989":"ADELAIDE  /  1995",19,red,Face::mono,262,Align::left,2);
    const auto count=press.size();
    if (count) {
        const auto index=std::min(selected,count-1);
        const auto& image=press.photo(index);
        b.label(1260,20,std::format("FRAME   {:02} / {:02}",index+1,count),20,ink,Face::mono,270,Align::right,1);
        b.scene(print,image.texture);
        caption(b,image.caption,route);
    } else {
        b.rect(emptyPrint,dark);
        b.title(emptyPrint.cx(),316,"NO PHOTOS YET",46,white,820,Align::centre);
        b.label(emptyPrint.cx(),389,"Return to the 3D view and drive past a photographer.",22,paper,Face::bold,1010,Align::centre);
    }
    if (count>1) {
        b.button("press-previous",{20,718,147,36},"←  PREVIOUS",VK_LEFT,Style::normal,{},16);
        b.button("press-next",{177,718,147,36},"NEXT  →",VK_RIGHT,Style::normal,{},16);
    }
    if (count) b.button("press-save",{334,718,159,36},"SAVE PNG  S",'S',Style::normal,{},16);
    b.button("press-return",{1095,718,165,36},"RETURN  ESC",VK_ESCAPE,Style::normal,{},16);
    if (!status.empty()) b.label(516,728,status,16,failed?red:teal,Face::mono,548);
    b.end();
}

} // namespace df::adelaide
