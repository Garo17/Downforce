#include "gl.hpp"
#include "hud.hpp"
#include "track_probe.hpp"
#include <format>

namespace df {
namespace {
using namespace gl;
constexpr unsigned ink=0x0b1b22, white=0xfffae3, amber=0xffbd3d, red=0xee5030, mist=0xadc6c7;
constexpr int cell=80, width=cell*16, height=cell*6;
constexpr auto vertex=R"(#version 330
layout(location=0) in vec2 point;
layout(location=1) in vec2 texcoord;
layout(location=2) in vec4 tint;
uniform vec2 size;
out vec4 shade;
out vec2 uv;
void main() {
    uv=texcoord;
    shade=tint;
    gl_Position=vec4(point/size*vec2(2,-2)+vec2(-1,1),0,1);
})";
constexpr auto fragment=R"(#version 330
in vec2 uv;
in vec4 shade;
out vec4 pixel;
uniform sampler2D atlas;
void main() {
    float coverage=uv.x<0 ? 1. : texture(atlas,uv).r;
    pixel=vec4(shade.rgb,shade.a*coverage);
})";

std::string clockText(double t)
{
    if (t<=0) return "-:--.---";
    int ms=int(t*1000+.5);
    return std::format("{}:{:02}.{:03}",ms/60000,ms/1000%60,ms%1000);
}
} // namespace

void Hud::load(Reader& in, const std::vector<Node>& nodes)
{
    shader=program(vertex,fragment);
    GenVertexArrays(1,&vao);
    BindVertexArray(vao);
    GenBuffers(1,&buffer);
    BindBuffer(arrayBuffer,buffer);
    attribute(0,2,8,0); attribute(1,2,8,2); attribute(2,4,8,4);
    ActiveTexture(texture0);
    glGenTextures(1,&atlas);
    glBindTexture(GL_TEXTURE_2D,atlas);
    glTexImage2D(GL_TEXTURE_2D,0,0x8229,width,height*3,0,GL_RED,GL_UNSIGNED_BYTE,nullptr);
    for (int i=0; i<3; ++i) {
        fonts[i]=in.read<Font>();
        Reader::require(fonts[i].height>0 && fonts[i].height<cell);
        auto pixels=in.blob(width*height);
        glTexSubImage2D(GL_TEXTURE_2D,0,0,height*i,width,height,GL_RED,GL_UNSIGNED_BYTE,pixels.data());
    }
    GenerateMipmap(GL_TEXTURE_2D);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR_MIPMAP_LINEAR);
    glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);

    auto [left,right]=std::minmax_element(nodes.begin(),nodes.end(),[](auto a,auto b){return a.x<b.x;});
    auto [top,bottom]=std::minmax_element(nodes.begin(),nodes.end(),[](auto a,auto b){return a.y<b.y;});
    minX=left->x; minY=top->y;
    scale=126/std::max({1.f,right->x-minX,bottom->y-minY});
    for (size_t i=0; i<nodes.size(); i+=7)
        map.push_back({(nodes[i].x-minX)*scale,(nodes[i].y-minY)*scale});
    map.push_back(map.front());
}

void Hud::rect(float x, float y, float w, float h, unsigned c, float a)
{
    auto point=[&](float u,float v) {
        vertices.push_back({x+u*w,y+v*h,-1,0,(c>>16)/255.f,(c>>8&255)/255.f,(c&255)/255.f,a});
    };
    point(0,0); point(1,0); point(1,1);
    point(1,1); point(0,1); point(0,0);
}

void Hud::line(float x, float y, float x2, float y2, float weight, unsigned c)
{
    float dx=x2-x, dy=y2-y, k=weight*.5f/std::max(.0001f,hypotf(dx,dy));
    auto point=[&](float u,float v) {
        vertices.push_back({x+u*dx-v*dy*k,y+u*dy+v*dx*k,-1,0,(c>>16)/255.f,(c>>8&255)/255.f,(c&255)/255.f,1});
    };
    point(0,-1); point(0,1); point(1,1);
    point(1,1); point(1,-1); point(0,-1);
}

void Hud::text(float x, float y, float size, std::string_view message, unsigned c, int face, float align)
{
    auto& f=fonts[face];
    float k=size/52.f;
    auto glyph=[](char ch) { return std::clamp(int(ch)-32,0,95); };
    if (align) for (char ch:message) x-=align*k*f.widths[glyph(ch)];
    for (char ch:message) {
        int i=glyph(ch);
        float w=float(f.widths[i]), h=float(f.height);
        auto point=[&](float dx,float dy) {
            float u=(i%16*cell+5+dx)/width, v=(face*height+i/16*cell+5+dy)/(3*height);
            vertices.push_back({x+dx*k,y+(dy-h*.5f)*k,u,v,(c>>16)/255.f,(c>>8&255)/255.f,(c&255)/255.f,1});
        };
        if (ch!=' ') {
            point(0,0); point(w,0); point(w,h);
            point(w,h); point(0,h); point(0,0);
        }
        x+=w*k;
    }
}

void Hud::circuit(float x, float y, Frame race, const View& view)
{
    float left=minX,top=minY,zoom=scale;
    const auto* probe=race.simulation?race.simulation->settings().track.get():nullptr;
    if (probe && probe->circuit && !probe->circuit->adelaide) {
        const auto& route=probe->circuit->route;
        const auto [l,r]=std::ranges::minmax_element(route,{},&CircuitPoint::x);
        const auto [a,b]=std::ranges::minmax_element(route,{},&CircuitPoint::y);
        left=float(l->x);top=float(a->y);
        zoom=126.f/std::max(1.f,float(std::max(r->x-l->x,b->y-a->y)));
        auto last=route.back();
        for (size_t i=0;i<route.size();i+=12) {
            const auto p=route[i];
            line(x+(float(last.x)-left)*zoom,y+(float(last.y)-top)*zoom,
                 x+(float(p.x)-left)*zoom,y+(float(p.y)-top)*zoom,3,white);
            last=p;
        }
    } else for (size_t i=1; i<map.size(); ++i)
        line(x+map[i-1][0],y+map[i-1][1],x+map[i][0],y+map[i][1],3,white);
    auto mark=[&](const Car& c, float size, unsigned color) {
        float px=x+(float(c.x)-left)*zoom, py=y+(float(c.y)-top)*zoom;
        rect(px-size-1,py-size-1,2*size+2,2*size+2,ink);
        rect(px-size,py-size,2*size,2*size,color);
    };
    for (auto& c:race.cars) mark(c,2,c.position==1 ? red:mist);
    mark(race.cars[view.focus],4,amber);
}

void Hud::draw(Frame race, const View& v, const Team& team, int w, int h)
{
    vertices.clear();
    const float sw=std::max(1280.f,768.f*float(w)/float(h)), sh=sw*float(h)/float(w);
    float center=sw*.5f;
    auto& car=race.cars[v.focus];
    bool solo=race.cars.size()==1;
    bool grid=v.phase==Phase::grid, paused=v.phase==Phase::paused, flag=v.phase==Phase::flag;
    if (grid || paused || flag) {
        float x=center-386, y=sh-194;
        rect(x,y,772,166,ink,.95f);
        rect(x,y,772,4,amber);
        for (int i=0;i<12;++i) rect(x+708+(i%6)*9,y+14+(i/6)*9,9,9,(i+i/6)%2 ? ink:white);
        const auto* probe=race.simulation?race.simulation->settings().track.get():nullptr;
        const bool japan=probe && probe->circuit && probe->circuit->suzuka();
        text(x+24,y+26,18,japan?"DOWNFORCE    /    SUZUKA    1989":"DOWNFORCE    /    ADELAIDE    1989",amber);
        text(x+24,y+69,46,paused ? "PAUSED" : flag ? "CHEQUERED FLAG" :
             solo ? "TIME TRIAL" : "GRAND PRIX SPRINT",white,1);
        if (flag) {
            text(x+740,y+67,30,std::format("P{:02}   {}",car.position,clockText(car.best)),amber,0,1);
        } else {
            text(x+740,y+69,20,solo ? (japan?"SOLO   /   5.859 KM":"SOLO   /   3.78 KM") :
                 std::format("26 CARS   /   {} LAPS",v.laps),white,0,1);
        }
        rect(x+24,y+98,724,1,0x50666a);
        text(x+24,y+117,17,flag ? "ENTER  Race again      TAB  Switch event      ESC  Exit" :
             paused ? "SPACE  Resume     ENTER  Restart     R  Recover     ESC  Exit" :
             "SPACE  Drive     ENTER  Watch     TAB  Switch event     ESC  Exit",amber);
        text(x+24,y+143,16,"WASD / ARROWS  Drive    C  Camera    F  Follow    P  Auto    M  Mute    F11  Fullscreen",mist,2);
    }
    rect(22,22,273,77,ink,.91f);
    rect(22,22,5,77,amber);
    text(42,45,22,solo ? "TIME TRIAL" : std::format("P{:02} / 26",car.position),white);
    text(277,45,19,solo ? std::format("LAP {:02}",car.lap) :
         std::format("LAP {}/{}",std::min(car.lap,v.laps),v.laps),amber,0,1);
    text(42,77,16,"LAP TIME",mist);
    text(277,77,22,clockText(car.lapTime),white,0,1);
    if (car.best>0) {
        rect(22,101,273,31,ink,.86f);
        text(42,117,15,"BEST",mist);
        text(277,117,19,clockText(car.best),amber,0,1);
    }
    if (v.stats) text(25,car.best>0 ? 151.f:120.f,21,std::format("{:.0f} FPS",v.fps),white);
    rect(sw-179,22,157,158,ink,.78f);
    circuit(sw-163,38,race,v);
    if (v.phase==Phase::lights) {
        rect(center-135,42,270,60,ink,.94f);
        for (int i=0;i<5;++i) rect(center-121+51.f*i,53,38,38,i<v.lights ? 0xff2912:0x4e2923);
    }
    if (!grid && !paused && !flag) {
        float x=22, y=sh-113;
        rect(x,y,269,91,ink,.92f);
        rect(x,y,6,91,team.trim);
        text(x+17,y+18,17,std::format("#{:02}  {}",car.number,team.name),white);
        text(x+250,y+18,15,v.automatic ? "AUTO":"DRIVE",amber,0,1);
        text(x+18,y+55,43,std::format("{:03}",int(std::abs(car.speed)*3.6+.5)),white,1);
        text(x+104,y+61,16,"KM/H",mist);
        text(x+186,y+61,16,"GEAR",mist);
        text(x+250,y+55,43,std::format("{}",car.gear),amber,1,1);
        for (int i=0;i<21;++i)
            rect(x+17+i*11.4f,y+80,9,5,car.rpm*21/car.redline > i ? i>=18 ? red:amber:0x3e5255);
        if (v.muted) text(sw-28,sh-35,16,"MUTED",white,0,1);
    }
    UseProgram(shader);
    Uniform2f(GetUniformLocation(shader,"size"),sw,sh);
    ActiveTexture(texture0);
    glBindTexture(GL_TEXTURE_2D,atlas);
    BindVertexArray(vao);
    BindBuffer(arrayBuffer,buffer);
    BufferData(arrayBuffer,vertices.size()*sizeof(Vertex),vertices.data(),streamDraw);
    glEnable(GL_BLEND);
    glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
    glDrawArrays(GL_TRIANGLES,0,GLsizei(vertices.size()));
    glDisable(GL_BLEND);
}
} // namespace df
