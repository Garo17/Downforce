#include "gl.hpp"
#include "inspection.hpp"
#include "world.hpp"
#include "front.hpp"
#include "personnel_internal.hpp"
#include "supersampling.hpp"
#include <algorithm>
#include <numbers>
#include <tuple>

namespace df::ui {
namespace {
using namespace graphics;
using personnel::detail::Builder;
using personnel::detail::xyz;
constexpr float radians=std::numbers::pi_v<float>/180;
constexpr auto width=inspectionStage.w,height=inspectionStage.h;
constexpr int mapSize=2048;
const char* vertex=R"glsl(#version 330 core
in vec3 position,normal,colour;
in float polish;
uniform mat4 model,camera;
out vec3 point,N,paint;
out float shine;
void main(){
    vec4 p=model*vec4(position,1.);
    point=p.xyz;N=mat3(model)*normal;paint=colour;shine=polish;
    gl_Position=camera*p;
})glsl";
const char* fragment=R"glsl(#version 330 core
in vec3 point,N,paint;
in float shine;
uniform mat4 lighting;
uniform vec3 eye;
uniform sampler2D depth;
out vec4 pixel;
void main(){
    vec3 n=normalize(N);
    if(dot(n,eye)<0.) n=-n;
    vec3 sun=normalize(vec3(-.55,-.90,1.));
    vec3 clip=(lighting*vec4(point,1.)).xyz*.5+.5;
    float occlusion=0.;
    if(max(abs(clip.x-.5),abs(clip.y-.5))<.499) {
        for(int j=-1;j<=1;++j) for(int i=-1;i<=1;++i)
            occlusion+=step(texture(depth,clip.xy+vec2(i,j)/2048.).r+.0014,clip.z)/9.;
    }
    float sky=.5+.5*n.z;
    vec3 shade=mix(vec3(.31,.32,.34),vec3(.56,.59,.65),sky);
    float diffuse=max(0.,dot(n,sun));
    vec3 reflection=reflect(-eye,n);
    float strip=smoothstep(.89,.96,abs(reflection.z))+.36*smoothstep(.97,.992,abs(reflection.y));
    float specular=pow(max(0.,dot(n,normalize(eye+sun))),42.)*(1.-occlusion);
    vec3 result=paint*(shade+vec3(1.,.94,.83)*diffuse*.56*(1.-occlusion));
    result+=shine*(.075*strip+.24*specular)*vec3(.95,.985,1.);
    pixel=vec4(result,1.);
})glsl";
const char* shadowFragment=R"glsl(#version 330 core
void main(){}
)glsl";

void shop(Geometry& floor,unsigned paint,bool measuring) {
    Builder m;
    constexpr unsigned trim=0xf6ebc9,darkMetal=0x192c32,redMetal=0xbe3d1c;
    if (measuring) {
        m.box({0,0,-.061f},{34,30,.12f},0x17343b);
        for(int i=-70;i<=70;++i) {
            const float lineWidth=i%5?.003f:.009f;
            const unsigned shade=i%5?0x365a62:0x527984;
            m.box({i*.1f,0,0},{lineWidth,14,.003f},shade);
            m.box({0,i*.1f,0},{14,lineWidth,.004f},shade);
        }
        for (int i=-28;i<=28;++i)
            m.box({i*.25f,0,.005f},{.012f,i%4?.09f:.19f,.006f},trim);
    } else {
        m.box({0,6,-.065f},{42,38,.12f},0x5c625f,.05f);
        for(int i=-8;i<=8;++i) for(int j=-4;j<8;++j)
            m.box({i*1.25f,j*1.25f,-.031f},{1.243f,1.243f,.062f},0xacafa8+((i*19+j*17+900)%9)*0x010101,.13f);
        for(int side:{-1,1}) {
            m.box({0,2.41f*side,.002f},{25,.051f,.004f},trim);
            m.box({0,2.52f*side,.002f},{25,.132f,.004f},paint);
            for(float x:{2.45f,4.9f}) {
                m.box({x*side,0,.002f},{.044f,4.65f,.004f},trim);
                for(float y:{-2.07f,2.07f}) m.box({(x-.15f)*side,y,.002f},{.245f,.037f,.004f},trim);
            }
        }
        m.box({0,-4.75f,3},{40,.2f,6},0xdad6c5);
        m.box({0,-4.62f,.56f},{40,.1f,1.12f},paint);
        m.box({0,-4.62f,1.24f},{40,.1f,.07f},paint);
        for(int j=-3;j<=3;++j) {
            float x=j*5.f;
            m.box({x,-4.5f,2.4f},{4.78f,.11f,1.96f},darkMetal);
            for(int k=0;k<6;++k) for(int i=0;i<2;++i)
                m.box({x-1.95f+k*.78f,-4.43f,1.94f+i*.92f},{.73f,.04f,.87f},i?0xcddad5:0xa5bec0);
            m.box({x-.28f,-4.27f,.52f},{1.78f,.57f,.99f},darkMetal);
            m.box({x-.28f,-4.27f,1.05f},{1.84f,.62f,.08f},0xb67a49);
            for(int k=0;k<2;++k) {
                float ax=x-.72f+.875f*k;
                m.box({ax,-3.97f,.54f},{.85f,.042f,.91f},paint);
                m.box({ax,-3.931f,.85f},{.21f,.044f,.043f},0xb8c6c4);
            }
            m.box({x+1.25f,-4.23f,.54f},{.94f,.55f,.82f},darkMetal);
            for(int k=0;k<5;++k) {
                m.box({x+1.25f,-3.95f,.224f+.157f*k},{.9f,.034f,.14f},redMetal);
                m.box({x+1.25f,-3.925f,.249f+.157f*k},{.76f,.025f,.017f},0xb8c6c4);
            }
            for(float dx:{-.36f,.36f}) m.rod({x+1.25f+dx,-4.21f,.09f},{x+1.25f+dx,-3.995f,.09f},.09,darkMetal,12);
            for(int k=0;k<3;++k) {
                m.rod({x-1.76f,-4.27f,k*.30f},{x-1.76f,-4.27f,k*.30f+.29f},.34,0x24292b,28);
                m.rod({x-1.76f,-4.27f,k*.30f+.09f},{x-1.76f,-4.27f,k*.30f+.115f},.343,darkMetal,28);
            }
        }
    }
    floor.upload(m.data);
}
Matrix hinge(Vec axis,float angle,Vec pivot) {
    if (axis.dot(axis)<.01f) return {};
    axis=unit(axis);
    float x=axis.x,y=axis.y,z=axis.z,c=std::cos(angle),s=std::sin(angle),k=1-c;
    return about(Matrix{{{c+x*x*k,x*y*k-z*s,x*z*k+y*s,0},{y*x*k+z*s,c+y*y*k,y*z*k-x*s,0},
                         {z*x*k-y*s,z*y*k+x*s,c+z*z*k,0},{0,0,0,1}}},pivot);
}
struct Model {
    Geometry parts;
    std::array<Matrix,4> hubs;
    std::array<float,4> camber{},toe{};
    void assemble(const Inspection& s,int car) {
        const auto& fit=s.cars[car];
        coachwork::Spec spec;
        spec.year=s.year;spec.number=7+car;spec.paint=std::clamp(s.paint,0,3);
        spec.pigment=s.pigment;spec.sponsors=s.sponsors;
        spec.wingStage=fit.wing.stage;spec.frontWing=fit.wing.front;spec.rearWing=fit.wing.rear;
        spec.vacant=s.drivers[car]=="Vacant seat";
        spec.paddles=fit.engine.gearbox?fit.engine.gearbox->paddles:s.year>=1991;
        spec.manualLever=s.year>=1989 && !spec.paddles;
        using coachwork::Skirt;
        auto skirt=fit.floor.skirt();
        spec.skirt=skirt=="Flexible"?Skirt::flexible:skirt=="Sliding"?Skirt::sliding:skirt=="Fixed"?Skirt::fixed:Skirt::none;
        auto suspension=fit.wheels.suspension;
        auto& front=suspension.front;auto& rear=suspension.rear;
        float z=float(((front.height*1.03+rear.height*1.42)/2.45-(fit.floor.active?32:40))*.001);
        auto body=Matrix::rotate(0,std::atan((rear.height-front.height)/2450.f));
        body.move({0,0,z});
        WheelSystem wheels(fit.wheels);
        WheelInput input;input.steer=s.steer*radians;
        auto contact=wheels.step(input).contacts;
        std::array<coachwork::Axle,4> axles;
        Vertices vertices;
        const auto local=[&](Vec v) {return coachwork::Point{v.dot(body.axis(0)),v.dot(body.axis(1)),v.dot(body.axis(2))};};
        for(int n=0;n<4;++n) {
            auto& axle=axles[n];
            const float radius=n<2?.306f:.344f;
            const float a=float(contact[n].steer);
            const float lean=(n%2?-1.f:1.f)*float(contact[n].camber);
            camber[n]=float(contact[n].camber)/radians;
            toe[n]=float(contact[n].toe)/radians;
            const float rest=radius*std::cos(lean);
            const float edge=std::abs(std::sin(lean))*coachwork::tyreHalfWidth(n<2);
            const float support=std::max(rest+.64f*edge,.99f*rest+.81f*edge);
            const float compression=std::min(.038f,float(fit.spec.massKg*9.81*(n<2?1.03:1.42)/4.9/(n<2?82000:102000)));
            auto& hub=hubs[n];
            hub=Matrix::rotate(a,0,lean);
            hub.move(xyz(wheelLongitudinal[n],wheelLateral[n],support-compression));
            axle.translation=local(hub.axis(3)-body.axis(3));
            for(int k=0;k<3;++k) axle.axes[k]=local(hub.axis(k));
            const auto start=vertices.size();
            personnel::append(vertices,coachwork::wheel(spec,n).vertices,hub);
            for(auto i=start;i<vertices.size();++i) {
                auto& p=vertices[i].position;
                if (p[2]<.002f) p[2]=.002f;
            }
        }
        personnel::append(vertices,coachwork::suspension(spec,axles).vertices,body);
        for(const auto& mesh:coachwork::build(spec)) {
            using coachwork::Part;
            auto m=body;
            const auto rim=float(s.steer)*radians*float(Steering(fit.rack).ratio());
            if (mesh.part==Part::steering) m=m*hinge(asVec(mesh.axis),rim,asVec(mesh.pivot));
            else if (mesh.part==Part::armLeft || mesh.part==Part::armRight)
                m=m*about(Matrix::rotate(0,std::clamp(rim,-1.2f,1.2f)*(mesh.part==Part::armLeft?.22f:-.22f)),asVec(mesh.pivot));
            personnel::append(vertices,mesh.vertices,m);
        }
        parts.upload(vertices);
    }
};
} // namespace

struct Studio {
    SceneTarget output;
    Geometry bay,grid;
    std::array<Model,2> models;
    std::array<Matrix,2> placement;
    Program lighting,shadow;
    Matrix camera;
    GLuint fbo=0,texture=0,image=0;
    int lastStudy=-2;
    double lastSteer=0;
    float ppm=0;
    std::tuple<float,float,float,float,float,int,int,int,double,bool> last{};
    Studio() {
        using namespace gl;
        shadow.id=program(vertex,shadowFragment);
        lighting.id=program(vertex,fragment);
        GenFramebuffers(1,&fbo);BindFramebuffer(framebuffer,fbo);
        glGenTextures(1,&texture);glBindTexture(GL_TEXTURE_2D,texture);
        glTexImage2D(GL_TEXTURE_2D,0,depth24,mapSize,mapSize,0,GL_DEPTH_COMPONENT,GL_UNSIGNED_INT,nullptr);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,clampEdge);glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,clampEdge);
        FramebufferTexture2D(framebuffer,depthAttachment,GL_TEXTURE_2D,texture,0);
        glDrawBuffer(GL_NONE);glReadBuffer(GL_NONE);
        auto status=CheckFramebufferStatus(framebuffer);
        BindFramebuffer(framebuffer,0);
        if (status!=complete) throw std::runtime_error("Cannot allocate the garage shadow map.");
    }
    ~Studio() {
        gl::DeleteFramebuffers(1,&fbo);glDeleteTextures(1,&texture);
        gl::DeleteProgram(lighting.id);gl::DeleteProgram(shadow.id);
    }
    GLuint render(const Inspection& s,int level) {
        using namespace gl;
        const auto key=std::tuple{s.angle,s.tilt,s.zoom,s.pan.x,s.pan.y,s.selection,s.study,level,s.steer,s.under};
        if (image && key==last) return image;
        if (!bay.vao) shop(bay,s.pigment.value_or(0x12685a),false);
        if (s.under && !grid.vao) shop(grid,0,true);
        if (lastStudy!=s.study || lastSteer!=s.steer) {
            for(int i=0;i<2;++i) models[i].assemble(s,i);
            lastStudy=s.study;lastSteer=s.steer;
        }
        const float c=std::cos(s.angle*radians),a=std::sin(s.angle*radians);
        const float ct=std::cos(s.tilt*radians),st=std::sin(s.tilt*radians);
        const float offset=s.selection==2?2.45f:0.f;
        float roof=.97f;
        for (int i=0;i<2;++i) {
            if (s.selection!=2 && s.selection!=i) continue;
            if (s.cars[i].wing.rear && s.cars[i].wing.stage<3) roof=1.42f;
            auto m=Matrix::rotate(s.angle*radians,0);
            m.move({offset*(i*2-1)-.24f*c,-.24f*a,0});
            if (s.under) m=m*about(Matrix::rotate(0,0,std::numbers::pi_v<float>),{0,0,.5f});
            placement[i]=m;
        }
        const auto clearance=58*st*st*st*st;
        const auto extent=std::abs(c)*.93f+std::abs(a)*2.17f;
        const auto span=(extent*2-.30f*ct)*st+roof*ct;
        ppm=s.zoom*std::min((width-48)/(offset*2+4.8f),(height-46-clearance)/span);
        camera={{{2*ppm/width,0,0,2*s.pan.x/width},
                 {0,-2*ppm*st/height,2*ppm*ct/height,-(clearance+12*ct+ppm*roof*ct+2*s.pan.y)/height},
                 {0,-.045f*ct,-.045f*st,0},{0,0,0,1}}};
        Matrix sun={{{.17f,0,.55f*.17f,0},{0,.24f,.90f*.24f,0},{0,0,-.2f,0},{0,0,0,1}}};
        int w=int(width),h=int(height);
        output.level=level;
        const auto target=output.prepare(w,h,true);
        auto cars=[&](Program p) {
            for (int i=0;i<2;++i) if (s.selection==2 || s.selection==i) {
                p.set("model",placement[i]);models[i].parts.draw();
            }
        };
        glDisable(GL_BLEND);glDisable(GL_CULL_FACE);glDisable(GL_SCISSOR_TEST);glEnable(GL_DEPTH_TEST);glDepthMask(GL_TRUE);
        BindFramebuffer(framebuffer,fbo);glViewport(0,0,mapSize,mapSize);glClear(GL_DEPTH_BUFFER_BIT);
        shadow.use();shadow.set("camera",sun);cars(shadow);
        BindFramebuffer(framebuffer,target);glViewport(0,0,w,h);glClearColor(.31f,.35f,.34f,1);
        glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
        lighting.use();lighting.set("camera",camera);lighting.set("lighting",sun);
        lighting.set("eye",Vec{0,ct,st});
        ActiveTexture(texture0);glBindTexture(GL_TEXTURE_2D,texture);lighting.set("depth",0);
        lighting.set("model",Matrix{});(s.under?grid:bay).draw();
        cars(lighting);
        image=output.resolve();
        glDisable(GL_DEPTH_TEST);
        check("Workshop car inspection");
        last=key;
        return image;
    }
    Point pixel(const Matrix& m,float z=0,float x=0) const {
        auto matrix=camera*m;
        auto p=matrix.axis(3)+matrix.axis(2)*z+matrix.axis(0)*x;
        return {inspectionStage.x+(1+p.x)*width*.5f,inspectionStage.y+(1-p.y)*height*.5f};
    }
};

void inspectionModels(Front& f,Inspection& s) {
    if (f.b.software()) {
        auto& b=f.b;
        b.rect(inspectionStage,field);
        b.lattice(inspectionStage,22,teal);
        b.clip(inspectionStage);
        for (int i=0;i<2;++i) if (s.selection==i || s.selection==2) {
            const auto& car=s.cars[i];
            carPlan(b,{s.selection==2?350.f+580*i:640.f,inspectionStage.cy()},55,
                {7+i,s.pigment.value_or(i?liveries[1]:teal),car.wing.front!=0,car.wing.rear!=0,car.floor.active});
        }
        b.unclip();
        b.label(640,inspectionStage.bottom()-26,"CAR PLAN   /   SOFTWARE VIEW",12,dim,Face::mono,276,Align::centre);
        return;
    }
    if (!s.studio) s.studio=std::make_shared<Studio>();
    auto& studio=*s.studio;
    auto& b=f.b;
    b.scene(inspectionStage,studio.render(s,selectedQuality(f)));
    if (s.under) return;
    const bool end=s.tilt==5 && s.angle==90,back=s.tilt==9 && s.angle==270,top=s.tilt==90;
    const bool side=s.angle==180 && s.tilt==5;
    if ((!end && !back && !top && !side) || studio.ppm<87) return;
    b.clip(inspectionStage);
    for(int i=0;i<2;++i) {
        if (s.selection!=i && s.selection!=2) continue;
        const auto& model=studio.models[i];
        for(int n=0;n<4;++n) {
            if ((end && n>=2) || (back && n<2) || (side && n%2)) continue;
            auto hub=studio.placement[i]*model.hubs[n];
            const auto p=studio.pixel(hub);
            if (side && s.suspended[i] && studio.ppm*2.45f>=226) {
                const auto& pair=s.cars[i].wheels.suspension;
                const auto& axle=n<2?pair.front:pair.rear;
                auto ground=studio.placement[i];
                ground.move({hub.axis(3).x,hub.axis(3).y,0});
                const auto at=studio.pixel(ground);
                const auto x=at.x,y=at.y;
                if (x>=137 && x<=1143 && y>=79 && y<=467) {
                    b.rule({x,y+5},{x,y+22},dark,4);b.rule({x,y+5},{x,y+22},gold,2);
                    b.rect({x-108,y+22,216,35},dark);b.rect({x-108,y+22,32,35},gold);
                    b.label(x-92,y+33,n<2?"F":"R",12,dark,Face::mono,28,Align::centre);
                    b.label(x-66,y+33,std::to_string(axle.height)+" mm",11,white,Face::mono,66);
                    b.label(x+97,y+33,std::to_string(axle.spring)+" N/mm",11,gold,Face::mono,94,Align::right);
                }
            }
            const auto& angles=s.cars[i].wheels.suspension.geometry;
            if (!angles || (side && n!=0)) continue;
            auto direction=top?studio.pixel(hub,0,1)-p:studio.pixel(hub,1)-p;
            if (side) {
                const auto caster=angles->caster*.01f*radians;
                const auto& car=studio.placement[i];
                direction=studio.pixel(car,std::cos(caster),-std::sin(caster))-studio.pixel(car);
            }
            const float length=std::hypot(direction.x,direction.y);
            if (length<1) continue;
            const float lineSize=top?studio.ppm*(n<2?.39f:.43f):
                side?std::min(88.f,std::round(studio.ppm*.44f)):std::min(66.f,studio.ppm*.34f);
            const auto axis=direction*(lineSize/length);
            const float extent=side?lineSize:64.f;
            if (!top) for (float y=-extent;y<extent;y+=8) b.rule({p.x,p.y+y},{p.x,p.y+y+4},white,2);
            b.rule(p-axis,p+axis,dark,5);b.rule(p-axis,p+axis,gold,2);
            for(Point at:{p-axis,p+axis}) {b.ellipse(at,5,5,dark);b.ellipse(at,3,3,gold);}
            if (top && n%2) continue;
            if (!top && !side && studio.ppm*.72f<84) continue;
            const auto y=top?491.f:side?p.y-extent-41:482.f;
            if (p.x>107 && p.x<1173) {
                b.rect({p.x-81,y,162,32},dark);
                const auto value=top?model.toe[n]:model.camber[n];
                const auto tag=top?"TOE":std::array{"FL","FR","RL","RR"}[n];
                const auto text=side?"CASTER  "+fixed(angles->caster*.01,2):
                    std::string(tag)+"   "+(value>=0?"+":"")+fixed(value,2);
                b.label(p.x,y+10,text+"°",11,gold,Face::mono,156,Align::centre);
            }
        }
    }
    b.unclip();
}
} // namespace df::ui
