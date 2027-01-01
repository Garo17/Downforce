#include "adelaide_tv_scene.hpp"

#include "board.hpp"
#include "world.hpp"

#include <algorithm>
#include <array>
#include <cmath>

namespace df::tv {
namespace {

using namespace scene;
using graphics::Geometry;
using graphics::Program;

constexpr char vertex[]=R"GLSL(#version 330 core
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec3 colour;
layout(location=3) in float polish;
uniform mat4 view, lightView;
out vec3 world, n, albedo;
out float finish;
out vec4 projected;
void main() {
    world=position;
    n=normal;
    albedo=colour;
    finish=polish;
    projected=lightView*vec4(world,1);
    gl_Position=view*vec4(world,1);
}
)GLSL";

constexpr char fragment[]=R"GLSL(#version 330 core
uniform vec3 eye, key, fill, roomTint;
uniform sampler2DShadow shadows;
uniform int outside;
in vec3 world, n, albedo;
in float finish;
in vec4 projected;
out vec4 pixel;
float shade(float slope) {
    vec3 p=projected.xyz*.5+.5;
    if (any(lessThan(p,vec3(0))) || any(greaterThan(p,vec3(1)))) return 1.;
    float hit=0.;
    vec2 tap=1.25/vec2(textureSize(shadows,0));
    for (int x=-1;x<=1;++x) for (int y=-1;y<=1;++y)
        hit+=texture(shadows,vec3(p.xy+vec2(x,y)*tap,p.z-.0006-.0011*(1.-slope)));
    return hit/9.;
}
void main() {
    vec3 norm=normalize(n);
    vec3 gaze=normalize(eye-world);
    float lamp=max(dot(norm,key),0.);
    float back=max(dot(norm,fill),0.);
    float shadow=shade(lamp);
    float glint=pow(max(dot(norm,normalize(key+gaze)),0.),18.+finish*46.);
    float grain=fract(52.9829189*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))-.5;
    vec3 pigment=albedo*(vec3(.52,.53,.56)+lamp*shadow*vec3(.61,.55,.47)+back*.16*roomTint);
    pigment+=glint*shadow*finish*vec3(.38,.36,.33);
    pigment+=vec3(.012,.014,.015)*(1.-abs(norm.z));
    if (finish>1.) pigment=albedo*(.94+.22*(finish-1.))+.016;
    if (outside>0) {
        float haze=clamp((length(eye-world)-8.)*.020,0.,.32);
        pigment=mix(pigment,vec3(.59,.68,.71),haze);
    }
    pixel=vec4(clamp(pigment+grain*.021,0.,1.),1.);
}
)GLSL";

constexpr char depthVertex[]=R"GLSL(#version 330 core
layout(location=0) in vec3 position;
uniform mat4 view;
void main() { gl_Position=view*vec4(position,1); }
)GLSL";

constexpr char depthFragment[]=R"GLSL(#version 330 core
void main() {}
)GLSL";

struct Shot {Vec eye,target;double span;};

Shot shot(const Frame& f)
{
    const auto index=std::max(0,f.shot);
    switch (f.channel) {
    case Channel::pit: {
        constexpr Shot shots[]{
            {{.11f,5.96f,1.76f},{-.36f,-.12f,1.11f},6.95},
            {{-.72f,2.55f,1.70f},{-.027f,-.46f,1.30f},1.92},
            {{-2.54f,3.50f,1.97f},{-1.99f,.53f,1.16f},2.68},
        };
        return shots[std::min(index,2)];
    }
    case Channel::booth: {
        constexpr Shot shots[]{
            {{.19f,4.20f,1.67f},{0,.33f,1.115f},3.71},
            {{.02f,2.25f,1.48f},{-.568f,.025f,1.205f},1.22},
            {{-.058f,2.25f,1.48f},{.568f,.025f,1.205f},1.22},
        };
        return shots[std::min(index,2)];
    }
    case Channel::control: {
        constexpr Shot shots[]{
            {{.30f,3.65f,2.08f},{.18f,-.69f,1.52f},5.22},
            {{2.49f,1.85f,1.73f},{1.38f,-.132f,1.36f},2.37},
            {{-1.99f,1.02f,1.64f},{-.81f,-.55f,1.15f},1.86},
        };
        return shots[std::min(index,2)];
    }
    case Channel::press: {
        constexpr Shot shots[]{
            {{-.37f,5.28f,2.065f},{-.53f,.395f,1.22f},5.60},
            {{-.35f,2.02f,1.44f},{0,.026f,1.111f},1.76},
            {{-1.36f,2.02f,1.44f},{-1.10f,.026f,1.111f},1.76},
            {{.83f,2.02f,1.44f},{1.10f,.026f,1.111f},1.76},
            {{-2.24f,1.89f,1.39f},{-2.16f,-.027f,1.114f},1.62},
        };
        return shots[std::min(index,4)];
    }
    }
    return {};
}

Camera camera(const Frame& f,float aspect)
{
    auto position=shot(f);
    const bool wide=f.shot==0;
    const auto clock=f.time;
    const double sway=wide?.023:.013;
    position.eye=position.eye+xyz(sway*std::sin(clock*.66),sway*std::sin(clock*.41),sway*.45*std::cos(clock*1.30));
    Camera view;
    view.eye=position.eye;
    const auto delta=position.target-position.eye;
    view.forward=unit(delta);
    // Stage X is screen-right when looking towards the set from its +Y side.
    const auto right=unit(cross(xyz(0,0,1),view.forward));
    const auto up=unit(cross(view.forward,right));
    view.project(right,up,float(2*norm(delta)/position.span),aspect,0,.045f);
    return view;
}

Matrix lightCamera(Vec direction)
{
    const Vec target{0,-.62f,.9f};
    const auto side=unit(cross(direction,xyz(0,0,1)))*.151f;
    const auto up=unit(cross(direction,side))*.185f;
    const auto z=direction*-.071f;
    return {{{side.x,side.y,side.z,-side.dot(target)},{up.x,up.y,up.z,-up.dot(target)},
             {z.x,z.y,z.z,-z.dot(target)},{0,0,0,1}}};
}

std::string carTag(int number)
{
    return "#"+ui::digits(number);
}

void checks(ui::Board& b,float x,float y,float width)
{
    constexpr float cell=3.2f;
    const int count=int(width/cell);
    for (int row=0;row<2;++row) for (int i=0;i<count;++i)
        b.rect({x+i*cell,y+row*cell,cell,cell},(i+row)%2?0xeee6d3:0x182231,.89f);
}

void panel(ui::Board& b,int width,int height,const Frame& f,bool muted)
{
    constexpr auto bg=0x131b28,edge=0x394654,dim=0xb3c1c7;
    const bool press=f.channel==Channel::press;
    const auto graphic=f.status==Status::red?0xff685e:f.status==Status::racing?0xc5f2da:gold;
    b.begin(width,height,false);

    const std::string titleText=std::string(title(f.channel))+(f.channel==Channel::pit?"  /  "+carTag(f.number):"");
    const float titleWidth=std::max(280.f,108.f+b.measure(titleText,18,ui::Face::mono,1));
    b.rect({24,26,titleWidth,44},bg,.96f);
    b.label(35,35,"GP1",27,gold,ui::Face::title,65);
    b.rect({95,35,3,24},gold);
    b.label(111,39,titleText,18,white,ui::Face::mono,titleWidth-100,ui::Align::left,1);
    checks(b,24,70,titleWidth);

    const auto tag=press?"RESULTS":title(f.status);
    const float statusWidth=b.measure(tag,18,ui::Face::mono,1)+45;
    b.rect({1256-statusWidth,26,statusWidth,40},bg,.96f);
    b.rect({1256-statusWidth,26,3,40},graphic);
    b.label(1239,38,tag,18,graphic,ui::Face::mono,statusWidth-29,ui::Align::right,1);
    if (muted) {
        b.rect({1161,71,95,28},bg,.85f);
        b.label(1244,79,"MUTED",13,white,ui::Face::mono,70,ui::Align::right,1);
    }

    if (!f.caption.line.empty()) {
        const float x=press?titleWidth+38:24.f,y=press?26.f:650.f;
        const float nameWidth=std::max(155.f,b.measure(f.caption.name,17,ui::Face::mono,1)+30);
        const float maximum=press?(1248-statusWidth-x-nameWidth):690.f;
        const float lineWidth=std::clamp(b.measure(f.caption.line,20,ui::Face::bold)+34,225.f,maximum);
        b.rect({x,y,nameWidth,44},0x172c46,.99f);
        b.rect({x,y,3,44},gold);
        b.rect({x+nameWidth,y,lineWidth,44},bg,.95f);
        b.label(x+15,y+13,f.caption.name,17,gold,ui::Face::mono,nameWidth-27,ui::Align::left,1);
        b.label(x+nameWidth+14,y+11,f.caption.line,20,white,ui::Face::bold,lineWidth-25);
    }

    b.rect({0,727,1280,41},bg,.97f);
    b.rect({0,727,1280,1},edge);
    if (press) {
        std::string order;
        for (int i=0;i<f.count;++i) order+="P"+std::to_string(i+1)+"  "+carTag(f.leaders[i].number)+"     ";
        b.label(25,740,order,16,white,ui::Face::mono,618,ui::Align::left,1);
    } else {
        constexpr std::string_view tabs[]{"1  PIT LANE","2  COMMENTARY","3  TV CONTROL"};
        constexpr float widths[]{143,165,155};
        float x=24;
        for (unsigned i=0;i<3;++i) {
            const bool selected=i==static_cast<unsigned>(f.channel);
            if (selected) b.rect({x-8,729,widths[i]-9,37},0x273b53,.99f);
            b.label(x,740,tabs[i],16,selected?gold:white,ui::Face::mono,widths[i]-15,ui::Align::left,.75f);
            x+=widths[i];
        }
        if (f.channel==Channel::pit) b.label(x+6,740,"[ ]  DRIVER",16,dim,ui::Face::mono,153,ui::Align::left,1);
    }
    const auto controls=press?"SPACE  CUT    M  SOUND    ESC / F10  RETURN":"SPACE  CUT    M  SOUND    F10  RETURN";
    b.label(1254,740,controls,16,gold,ui::Face::mono,547,ui::Align::right,1);
    b.end();
}

} // namespace

struct Stage::Graphics {
    static constexpr int shadowSize=1536;
    Program lit{gl::program(vertex,fragment)},depth{gl::program(depthVertex,depthFragment)};
    std::array<Geometry,8> rooms;
    Geometry moving;
    Builder mesh;
    Cast cast;
    GLuint map=0,buffer=0;

    Graphics()
    {
        gl::GenFramebuffers(1,&buffer);
        glGenTextures(1,&map);
        gl::ActiveTexture(gl::texture0);
        glBindTexture(GL_TEXTURE_2D,map);
        glTexImage2D(GL_TEXTURE_2D,0,gl::depth24,shadowSize,shadowSize,0,GL_DEPTH_COMPONENT,GL_FLOAT,nullptr);
        glTexParameteri(GL_TEXTURE_2D,gl::compareMode,gl::compareRef);
        glTexParameteri(GL_TEXTURE_2D,gl::compareFunction,GL_LEQUAL);
        graphics::setFilter(GL_TEXTURE_2D,false,false,false);
        gl::BindFramebuffer(gl::framebuffer,buffer);
        gl::FramebufferTexture2D(gl::framebuffer,gl::depthAttachment,GL_TEXTURE_2D,map,0);
        glDrawBuffer(GL_NONE);
        glReadBuffer(GL_NONE);
        const auto result=gl::CheckFramebufferStatus(gl::framebuffer);
        gl::BindFramebuffer(gl::framebuffer,0);
        if (result!=gl::complete) throw std::runtime_error("Unable to create GP1 TV shadow map.");
        mesh.data.reserve(85'000);
    }

    ~Graphics()
    {
        gl::DeleteFramebuffers(1,&buffer);
        glDeleteTextures(1,&map);
        gl::DeleteProgram(lit.id);
        gl::DeleteProgram(depth.id);
    }

    void draw(const Frame& f,int width,int height)
    {
        auto& stage=rooms[static_cast<unsigned>(f.channel)+(f.japan?4:0)];
        if (!stage.count) stage.upload(room(f.channel,f.japan).data);
        mesh.data.clear();
        dress(mesh,f);
        cast.draw(mesh,f);
        moving.upload(mesh.data,true);

        const bool outside=f.channel==Channel::pit;
        const auto key=unit(outside?xyz(-.41,.73,.67):xyz(-.33,.76,.72));
        const auto fill=unit(xyz(.78,-.53,.43));
        const auto light=lightCamera(key);
        const auto viewport=ui::Board::viewport(width,height);
        const auto view=camera(f,viewport.w/viewport.h);

        glDisable(GL_SCISSOR_TEST);
        glDisable(GL_CULL_FACE);
        glDisable(GL_BLEND);
        glEnable(GL_DEPTH_TEST);
        glDepthMask(GL_TRUE);
        glDepthFunc(GL_LEQUAL);
        glClearDepth(1.);
        gl::BindFramebuffer(gl::framebuffer,buffer);
        glViewport(0,0,shadowSize,shadowSize);
        glClear(GL_DEPTH_BUFFER_BIT);
        depth.use();
        depth.set("view",light);
        stage.draw();
        moving.draw();

        gl::BindFramebuffer(gl::framebuffer,0);
        glClearColor(.031f,.045f,.057f,1.f);
        glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
        const auto bottom=height-int(viewport.y+viewport.h);
        glViewport(int(viewport.x),bottom,int(viewport.w),int(viewport.h));
        if (outside) {
            glEnable(GL_SCISSOR_TEST);
            glScissor(int(viewport.x),bottom,int(viewport.w),int(viewport.h));
            glClearColor(.57f,.70f,.77f,1);
            glClear(GL_COLOR_BUFFER_BIT);
            glDisable(GL_SCISSOR_TEST);
        }
        lit.use();
        lit.set("view",view.matrix);
        lit.set("lightView",light);
        lit.set("eye",view.eye);
        lit.set("key",key);
        lit.set("fill",fill);
        lit.set("outside",outside?1:0);
        lit.set("roomTint",f.channel==Channel::control?xyz(.72,.94,1.12):xyz(.79,1.,1.04));
        lit.set("shadows",0);
        gl::ActiveTexture(gl::texture0);
        glBindTexture(GL_TEXTURE_2D,map);
        stage.draw();
        moving.draw();
    }
};

Stage::Stage()=default;
Stage::~Stage()=default;

void Stage::draw(const Frame& frame,ui::Board& board,int width,int height,bool muted)
{
    if (width<=0 || height<=0) return;
    if (!graphics_) graphics_=std::make_unique<Graphics>();
    graphics_->draw(frame,width,height);
    panel(board,width,height,frame,muted);
}

} // namespace df::tv
