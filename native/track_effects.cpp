#include "track_effects.hpp"
#include "track_effects_fire.hpp"
#include "track_effects_surface.hpp"
#include "live.hpp"

#include <deque>
#include <numbers>

namespace df::graphics {
namespace {
using namespace track_effects;
constexpr float tau=2*std::numbers::pi_v<float>, smokeLife=.66f, spacing=.38f;
constexpr float bounce=.17f,roll=.13f,gravity=9.81f;
constexpr size_t maxSmoke=1024,maxChips=192;

constexpr char effectVertex[]=R"glsl(#version 330
layout(location=0) in vec3 position;
layout(location=1) in vec3 detail;
layout(location=2) in vec3 colour;
layout(location=3) in float opacity;
uniform mat4 camera;
out vec3 material;
out vec4 paint;
void main() {
    gl_Position = camera * vec4(position,1.);
    material = detail;
    paint = vec4(colour,opacity);
}
)glsl";

constexpr char effectFragment[]=R"glsl(#version 330
in vec3 material;
in vec4 paint;
out vec4 pixel;
float hash(vec2 p) {
    vec3 h = fract(p.xyx*vec3(.1031,.1030,.0973));
    h += dot(h,h.yzx+33.33);
    return fract((h.x+h.y)*h.z);
}
float noise(vec2 p) {
    vec2 i=floor(p), t=fract(p);
    t=t*t*(3.-2.*t);
    return mix(mix(hash(i),hash(i+vec2(1,0)),t.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),t.x),t.y);
}
void main() {
    vec2 p=material.xy;
    float r2=dot(p,p);
    pixel=paint;
    if (material.z>=4.) {
        // Tint holds illumination, the height above the road and the puff
        // radius. Feather contact with the tarmac as well as the silhouette.
        if (r2>=1.) discard;
        vec2 q=2.2*p+vec2(material.z,-.73*material.z);
        vec2 curl=vec2(noise(q),noise(q+13.7))-.5;
        vec2 edge=p+.33*curl;
        float billow=noise(2.2*q+curl)+.43*noise(4.6*q)+.18*noise(9.1*q);
        float density=(1.-smoothstep(.01,.87,dot(edge,edge)))*(1.-smoothstep(.68,1.,r2));
        pixel.a*=density*(.24+.80*billow)*smoothstep(0.,.33*paint.b,paint.g);
        pixel.rgb=vec3(.89,.90,.91)*paint.r*(.90+.11*p.y+.11*billow);
    } else if (material.z>1.5) {
        // A broken iridescent film surrounding the actual leaked fluid.
        float rr=r2+.18*noise(p*8.)+.12*noise(p*13.)-.15;
        vec3 film=.39+.31*cos(vec3(0.,2.1,4.2)+38.*rr+2.*p.x);
        pixel.rgb+=smoothstep(.34,.65,rr)*film*.36;
        pixel.a*=1.-smoothstep(.69,.78,rr);
    } else if (material.z<.5) {
        if (r2>=1.) discard;
        vec2 offset=p*3.+material.z;
        float ripple=noise(offset)+.41*noise(offset*2.)+.26*noise(offset*5.)-.84;
        float fade=clamp(1.-r2+.27*ripple,0.,1.);
        pixel.a*=fade*fade;
        pixel.rgb*=1.+.16*p.y+.24*ripple;
    }
    if (pixel.a<=.001) discard;
}
)glsl";

constexpr char exhaustFragment[]=R"glsl(#version 330
uniform sampler2D scene;
uniform vec2 viewportOrigin;
in vec3 material;
in vec4 paint;
out vec4 pixel;
float hash(vec2 p) {
    vec3 q=fract(p.xyx*vec3(.1031,.1030,.0973));
    q+=dot(q,q.yzx+33.33);
    return fract((q.x+q.y)*q.z);
}
float field(vec2 p) {
    vec2 i=floor(p), t=fract(p);
    t=t*t*(3.-2.*t);
    return mix(mix(hash(i),hash(i+vec2(1,0)),t.x),
               mix(hash(i+vec2(0,1)),hash(i+1.),t.x),t.y);
}
void main() {
    float r2=dot(material.xy,material.xy);
    if (r2>=1. || paint.a<=0.) discard;
    float fade=paint.a*(1.-smoothstep(.20,1.,r2));
    vec2 size=vec2(textureSize(scene,0));
    vec2 point=gl_FragCoord.xy-viewportOrigin;
    vec2 t=point/size.y*vec2(54.,89.)+material.z*vec2(7.,12.);
    vec2 swirl=mat2(.8,.6,-.6,.8)*t+.6*field(t*.62);
    vec2 wave=vec2(field(t+field(swirl)),field(swirl*1.45+4.))-.5;
    vec3 bend=texture(scene,point/size+wave*vec2(.003,.006)*fade).rgb;
    pixel=vec4(bend+vec3(.036,.027,.018)*wave.y,fade);
}
)glsl";

struct ExhaustTarget {
    static constexpr GLenum readFramebuffer=0x8ca8,drawFramebuffer=0x8ca9;
    static constexpr GLenum readBinding=0x8caa,drawBinding=0x8ca6,colour=0x8ce0,activeTexture=0x84e0;
    Picture picture;
    GLuint framebuffer=0;
    GLsizei width=0,height=0;
    ~ExhaustTarget() {if (framebuffer) DeleteFramebuffers(1,&framebuffer);}

    struct TextureState {
        GLint active=0,texture=0;
        TextureState() {
            glGetIntegerv(activeTexture,&active);
            ActiveTexture(texture0);
            glGetIntegerv(GL_TEXTURE_BINDING_2D,&texture);
        }
        ~TextureState() {glBindTexture(GL_TEXTURE_2D,GLuint(texture));ActiveTexture(GLenum(active));}
    };
    std::array<GLint,4> capture() {
        std::array<GLint,4> viewport{};
        GLint read=0,draw=0;
        glGetIntegerv(GL_VIEWPORT,viewport.data());
        glGetIntegerv(readBinding,&read);glGetIntegerv(drawBinding,&draw);
        if (!framebuffer) {GenFramebuffers(1,&framebuffer);glGenTextures(1,&picture.id);}
        picture.bind(0);
        BindFramebuffer(drawFramebuffer,framebuffer);
        const auto [x,y,w,h]=viewport;
        if (width!=w || height!=h) {
            width=w;height=h;
            glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,w,h,0,GL_RGBA,GL_UNSIGNED_BYTE,nullptr);
            setFilter(GL_TEXTURE_2D,false,false,false);
            FramebufferTexture2D(drawFramebuffer,colour,GL_TEXTURE_2D,picture.id,0);
            if (CheckFramebufferStatus(drawFramebuffer)!=complete) {
                BindFramebuffer(drawFramebuffer,GLuint(draw));
                throw std::runtime_error("Cannot prepare the pit exhaust scene sample.");
            }
        }
        if (read!=draw) BindFramebuffer(readFramebuffer,GLuint(draw));
        const bool scissor=glIsEnabled(GL_SCISSOR_TEST)!=0;
        if (scissor) glDisable(GL_SCISSOR_TEST);
        BlitFramebuffer(x,y,x+w,y+h,0,0,w,h,GL_COLOR_BUFFER_BIT,GL_NEAREST);
        if (scissor) glEnable(GL_SCISSOR_TEST);
        BindFramebuffer(drawFramebuffer,GLuint(draw));
        if (read!=draw) BindFramebuffer(readFramebuffer,GLuint(read));
        return viewport;
    }
};

struct DrawState {
    static constexpr GLenum activeProgram=0x8b8d,vertexArray=0x85b5,arrayBinding=0x8894;
    static constexpr GLenum sourceRgb=0x80c9,destRgb=0x80c8,sourceAlpha=0x80cb,destAlpha=0x80ca;
    GLint shader=0,vao=0,buffer=0,src=0,dst=0,srcAlpha=0,dstAlpha=0;
    const GLboolean blending=glIsEnabled(GL_BLEND),depth=glIsEnabled(GL_DEPTH_TEST);
    GLboolean write=GL_TRUE;
    DrawState() {
        glGetIntegerv(activeProgram,&shader);glGetIntegerv(vertexArray,&vao);
        glGetIntegerv(arrayBinding,&buffer);glGetBooleanv(GL_DEPTH_WRITEMASK,&write);
        glGetIntegerv(sourceRgb,&src);glGetIntegerv(destRgb,&dst);
        glGetIntegerv(sourceAlpha,&srcAlpha);glGetIntegerv(destAlpha,&dstAlpha);
        glEnable(GL_DEPTH_TEST);glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
    }
    ~DrawState() {
        if (src==srcAlpha && dst==dstAlpha) glBlendFunc(GLenum(src),GLenum(dst));
        else {
            using BlendSeparate=void (APIENTRY *)(GLenum,GLenum,GLenum,GLenum);
            const auto restore=address<BlendSeparate>("glBlendFuncSeparate");
            restore(GLenum(src),GLenum(dst),GLenum(srcAlpha),GLenum(dstAlpha));
        }
        if (!blending) glDisable(GL_BLEND);
        if (!depth) glDisable(GL_DEPTH_TEST);
        glDepthMask(write);UseProgram(GLuint(shader));BindVertexArray(GLuint(vao));
        BindBuffer(arrayBuffer,GLuint(buffer));
    }
};

struct Puff {
    double born;
    Vec point,velocity,drift;
    float strength;
    unsigned seed;
};
struct Chip {
    double born;
    Vec point,velocity;
    float hop,radius,phase,spin;
    unsigned shape;
};
struct Slide {
    Vec point{};
    double started=0;
    float distance=0,strength=0;
    bool active=false,powered=false;
};
struct Tyre {
    Slide slide;
    float chipCredit=0;
    unsigned sequence=0;
};
struct Entry {
    std::array<Tyre,4> tyres;
    Vec position{};
    float carry=0;
    unsigned passes=0;
    double cornerUntil=-1,shifted=-10;
    int gear=0;
    bool launching=false,path=false;
};

struct Wisp {
    Vec point,colour;
    float radius,alpha,kind,depth;
};
struct Spark {
    Vec point,axis;
    float length,alpha;
};
struct Fragment {
    Vec point;
    float radius,yaw,roll,alpha;
    Part part;
    unsigned shape;
};
struct Spill {
    Vec point;
    float radius,angle,alpha;
    bool coolant;
};

float roadLevel(const Terrain& terrain,const Circuit* course,float x,float y,float reference) {
    const float base=terrain.sample(x,y);
    if (course && !course->decks.empty()) for (const auto& deck:course->decks) {
        const auto p=deck.local(x,y);
        if (std::abs(p.x)>deck.extent() || std::abs(p.y)>deck.halfWidth+.3) continue;
        const float top=float(deck.elevation(p.x));
        if (std::abs(top-reference)<std::abs(base-reference)+.25f) return top;
    }
    return base;
}
Vec tyrePoint(const Car& car,int corner,Vec axis) {
    const Vec side{-axis.y,axis.x,0};
    return Vec{float(car.x),float(car.y),float(car.z)}+axis*float(wheelLongitudinal[corner])
        +side*float(wheelLateral[corner]);
}
bool onRoad(const Circuit* course,Vec point) {
    return !course || course->surfaceAt(point.x,point.y,point.z)==DrivingSurface::road;
}
float treadWear(const WheelState& state,int corner) {
    const auto& strip=state.tyres[corner].tread;
    return float((strip[0].wear+strip[1].wear+strip[2].wear)/3);
}
void quad(Vertices& out,Vertex a,Vertex b,Vertex c,Vertex d) {
    out.insert(out.end(),{a,b,c,a,c,d});
}
Vertex vertex(Vec position,Vec detail,Vec tint,float opacity) {
    return {components(position),components(detail),components(tint),opacity};
}
void billboard(Vertices& out,const Wisp& w,Vec right,Vec up) {
    auto at=[&](float x,float y) {
        auto tint=w.colour;
        if (w.kind>=4) tint.y+=y*up.z*w.radius;
        return vertex(w.point+(right*x+up*y)*w.radius,{x,y,w.kind},tint,w.alpha);
    };
    quad(out,at(-1,-1),at(1,-1),at(1,1),at(-1,1));
}

constexpr std::array<Vec,3> lightTint{{{.16f,.17f,.16f},{.37f,.40f,.38f},{.83f,.81f,.72f}}};
constexpr std::array<Vec,4> shard{{{-.85f,-.28f,0},{.72f,-.61f,0},{.97f,.26f,0},{-.18f,.56f,0}}};
constexpr std::array<Vec,4> wing{{{-.27f,-1.09f,0},{.40f,-1,0},{.31f,.98f,0},{-.36f,1.15f,0}}};
constexpr std::array<Vec,4> panel{{{-.92f,-.63f,0},{.53f,-.7f,0},{.96f,.36f,0},{-.71f,.6f,0}}};
constexpr std::array<std::array<Vec,6>,3> crumbs{{
    {{{-.92f,-.29f,-.25f},{-.82f,.39f,-.16f},{-.70f,.03f,.33f},
      {.55f,-.36f,-.20f},{.95f,.20f,-.31f},{.72f,-.19f,.42f}}},
    {{{-.99f,-.24f,-.26f},{-.56f,.33f,-.16f},{-.85f,-.11f,.25f},
      {.88f,-.14f,-.23f},{.68f,.36f,-.07f},{.93f,.02f,.32f}}},
    {{{-.80f,-.28f,-.30f},{-.55f,.34f,-.15f},{-.58f,-.02f,.43f},
      {.84f,-.24f,-.31f},{.66f,.41f,-.19f},{.52f,.05f,.35f}}}
}};
constexpr std::array<std::array<int,3>,8> facets{{
    {{0,2,1}},{{3,4,5}},{{0,1,4}},{{0,4,3}},{{1,2,5}},{{1,5,4}},{{2,0,3}},{{2,3,5}}
}};

void debris(Vertices& out,const Fragment& f,const Terrain& terrain,const Circuit* course) {
    const bool isWing=f.part==Part::frontWing || f.part==Part::rearWing;
    const auto orientation=Matrix::rotate(f.yaw,0,f.roll);
    if (f.part==Part::rubber) {
        auto points=crumbs[f.shape%crumbs.size()];
        for (auto& p:points) p=f.point+transform(orientation,p)*f.radius;
        for (const auto& face:facets) {
            const auto p=points[face[0]],q=points[face[1]],r=points[face[2]];
            const auto normal=unit(cross(q-p,r-p));
            const float diffuse=std::max(0.f,normal.dot(Vec{-.37f,-.23f,.90f}));
            const float shade=.034f+.095f*diffuse+.04f*std::pow(diffuse,6.f);
            for (int n:face) out.push_back(vertex(points[n],{0,0,1},{shade,shade*.96f,shade*.91f},f.alpha));
        }
        return;
    }
    const auto& shape=isWing ? wing : f.part==Part::shard ? shard : panel;
    const auto at=[&](Vec p,Vec tint) {
        Vec pos=f.point+transform(orientation,p)*f.radius;
        pos.z=std::max(pos.z,roadLevel(terrain,course,pos.x,pos.y,f.point.z)+.02f);
        return vertex(pos,{0,0,1},tint,f.alpha);
    };
    constexpr Vec edges{.38f,.34f,.30f};
    quad(out,at(shape[0],lightTint[0]),at(shape[1],lightTint[1]),at(shape[2],lightTint[2]),at(shape[3],edges));
    if (isWing) for (int i:{0,2}) {
        auto a=shape[i],b=shape[i+1];
        quad(out,at(a,lightTint[0]),at(b,lightTint[1]),at(b+Vec{0,0,.26f},edges),
             at(a+Vec{0,0,.34f},lightTint[2]));
    }
}

void fluid(Vertices& out,const Spill& spill,const Terrain& ground,const Circuit* course) {
    const Vec x{std::cos(spill.angle),std::sin(spill.angle),0},y{-x.y,x.x,0};
    const auto tint=spill.coolant ? Vec{.12f,.21f,.19f} : Vec{.08f,.09f,.115f};
    const auto at=[&](float u,float v) {
        Vec p=spill.point+(x*u+y*(.8f*v))*spill.radius;
        p.z=roadLevel(ground,course,p.x,p.y,p.z)+.018f;
        return vertex(p,{u,v,2},tint,.89f*spill.alpha);
    };
    for (int i=-2;i<2;++i) for (int j=-2;j<2;++j)
        quad(out,at(i*.5f,j*.5f),at((i+1)*.5f,j*.5f),at((i+1)*.5f,(j+1)*.5f),at(i*.5f,(j+1)*.5f));
}

void spark(Vertices& out,const Spark& s) {
    Vec edge{s.axis.y*.008f,-s.axis.x*.008f,-.005f};
    out.push_back(vertex(s.point+edge,{0,0,1},{1,.93f,.69f},s.alpha));
    out.push_back(vertex(s.point-edge,{0,0,1},{1,.89f,.37f},s.alpha));
    out.push_back(vertex(s.point-s.axis*s.length+Vec{0,0,.032f},{0,0,1},{1,.36f,.04f},.6f*s.alpha));
}

} // namespace

struct TrackEffects::Data {
    const Race* race=nullptr;
    const Terrain* ground=nullptr;
    std::shared_ptr<const Circuit> course;
    unsigned tick=~0u;
    double now=0;
    bool standalone=false,active=false;
    std::array<Entry,26> entries{};
    std::deque<Puff> smoke;
    std::deque<Chip> chips;
    std::vector<Wisp> wisps,visible,heat;
    std::vector<Fragment> fragments;
    std::vector<Spill> spills;
    std::vector<Spark> sparks;
    Vertices vertices;
    Geometry batch;
    Program effects,fire,refraction;
    ExhaustTarget exhaustTarget;
    RubberAtlas rubber;
    MarbleMap marbles;

    ~Data() {
        if (effects.id) DeleteProgram(effects.id);
        if (fire.id) DeleteProgram(fire.id);
        if (refraction.id) DeleteProgram(refraction.id);
    }
    Vec height(Vec p) const {p.z=roadLevel(*ground,course.get(),p.x,p.y,p.z);return p;}
    void reset(const Race* sim,const Terrain& terrain,bool newCircuit,size_t count) {
        race=sim;ground=&terrain;tick=~0u;
        entries={};smoke.clear();chips.clear();
        wisps.clear();heat.clear();fragments.clear();spills.clear();sparks.clear();
        if (newCircuit) rubber.reset(terrain);
        marbles.reset(terrain,count);
    }
    void contact(Entry& entry,const Race& sim,size_t index,int corner,Vec point,Vec axis,Vec velocity,
                 const WheelContact& patch,bool historical,float water,Vec wind,double dt);
    void shed(Tyre& tyre,const Car& car,const Vehicle& rig,int corner,Vec point,Vec axis,float water,double dt);
    void pass(Entry& entry,const Car& car,const Vehicle& rig,Vec axis);
    void rim(Vec point,Vec axis,float speed,int corner);
    void damage(const Car& car,Vec axis,float intensity,double yaw);
    void exhaust(const Car& car,Vec axis,double shifted);
    void pitRelease(const Car& car,Vec axis,float age);
    void verge(Vec point,Vec axis,float speed,int corner);
    void assemble();
    void sceneHazards(const Live& live);
    void render(const Camera& camera,std::span<const personnel::Suppression> suppression,GLuint emptyVao);
};

void TrackEffects::Data::contact(Entry& entry,const Race& sim,size_t index,int corner,Vec point,Vec axis,
                                 Vec velocity,const WheelContact& patch,bool historical,float water,Vec wind,double dt) {
    auto& slide=entry.tyres[corner].slide;
    const Slide last=slide;
    slide.active=false;
    const auto& car=sim.cars[index];
    if (patch.surface!=DrivingSurface::road || patch.flat || patch.missing || patch.load<=0
        || !onRoad(course.get(),point)) return;
    const auto& rig=sim.vehicle(index);
    const float dry=std::max(0.f,1-3*water),speed=std::abs(float(patch.speed));
    if (!dry) return;
    const bool braking=rig.forces.brake>.02;
    const bool powered=!braking && corner>=2 && car.gear>0 && car.gas>.04 && patch.longitudinalDemand>1
        && (entry.launching || now<=entry.cornerUntil);
    float strength=0;
    if (powered) {
        float amount=std::min(1.f,float(patch.longitudinalDemand-1)/(entry.launching?.36f:.75f));
        if (!entry.launching) amount*=amount;
        strength=dry*std::sqrt(amount*std::min(1.f,float(patch.load)/1600));
    } else if (braking && speed>10 && patch.lock>.001) {
        const float work=std::min(1.f,float(patch.load)/1300)*std::min(1.f,(speed-10)/19);
        strength=dry*std::sqrt(float(patch.lock)*work);
    }
    const bool haze=strength>0 && (!historical || (corner>=2 && car.slip>.47));
    if (!strength && car.slip>=.36 && speed>=5 && (corner<2)==braking) {
        // The generic axle trail covers lateral sliding while the individual
        // 1989 contact supplies a stronger, independently timed lock or spin.
        const float lateral=std::abs(float(patch.lateralDemand));
        if (historical || lateral>.94f)
            strength=dry*std::min(.92f,(.43f+.55f*float(car.slip))*std::min(1.f,lateral));
    }
    if (strength<=.025f) return;
    const auto offset=point-last.point;
    const float distance=std::hypot(offset.x,offset.y);
    if (!last.active || last.powered!=powered || !(dt>0 && dt<=.05001) || distance>3) {
        slide={point,now,0,strength,true,powered};
        return;
    }
    const float advance=powered ? std::max(distance,6.3f*float(dt)) : distance;
    const float total=last.distance+advance;
    slide={point,last.started,total,strength,true,powered};
    if (distance>.0001f && std::abs(point.z-ground->sample(point.x,point.y))<.35f) {
        rubber.stroke(last.point,point,corner<2?.105f:.145f,last.strength*.918f,strength*.918f,
                      last.distance+float(13*index+41*corner));
        rubber.changed();
    }
    if (!haze || advance<=0) return;
    const float side=corner%2 ? 1.f : -1.f;
    const Vec across{-axis.y,axis.x,0};
    const int first=int(last.distance/spacing)+1,lastStep=int(total/spacing);
    for (int step=first;step<=lastStep;++step) {
        const float f=std::min(1.f,(step*spacing-last.distance)/advance);
        const double born=now-dt*(1-f);
        const float ramp=std::min(1.f,float((born-last.started-.026)/.105));
        const float weight=std::lerp(last.strength,strength,f)*ramp;
        if (weight<.035f) continue;
        const unsigned seed=(unsigned(step)*103+unsigned(corner)*173+unsigned(index)*271
                             +unsigned(std::max(0.,last.started)*120))%4093;
        const float drift=side*(.34f+.72f*std::sin(seed*1.19f));
        const float out=side*(.035f+.085f*std::sin(seed*2.23f));
        const float back=powered || patch.speed>0 ? .11f : -.11f;
        const float kick=powered ? 8*weight : 0;
        if (smoke.size()==maxSmoke) smoke.pop_front();
        smoke.push_back({born,last.point+offset*f-axis*back+across*out,velocity-axis*kick,
                         wind+across*drift,weight,seed});
    }
}

void TrackEffects::Data::shed(Tyre& tyre,const Car& car,const Vehicle& rig,int corner,
                              Vec point,Vec axis,float water,double dt) {
    const auto& patch=rig.forces.contacts[corner];
    const float speed=std::abs(float(car.speed));
    if (!(dt>0 && dt<=.05001) || patch.surface!=DrivingSurface::road || patch.flat || patch.missing
        || patch.load<120 || std::abs(patch.speed)<4 || speed<6) return;
    const float pace=std::min(1.f,(speed-6)/29);
    const bool rear=corner>=2;
    const auto square=[](float a){return a*a;};
    const float work=1.28f*square(std::min(1.3f,std::abs(float(patch.lateralDemand))))
                    +.35f*square(std::min(1.5f,std::abs(float(patch.longitudinalDemand))));
    const float rate=(.27f+work+.62f*float(car.slip)+.95f*float(car.pickup[corner]))
        *std::min(1.35f,float(patch.load)/(rear?1800:1450))*(rear?1.55f:1.f)
        *(1+.68f*treadWear(rig.wheels.state,corner))*(1-.86f*water)*pace;
    tyre.chipCredit+=float(dt)*rate;
    if (tyre.chipCredit<1) return;
    tyre.chipCredit-=1;
    const float delay=tyre.chipCredit/rate;
    const unsigned seed=++tyre.sequence*2047u+unsigned(car.number)*617u+unsigned(corner)*31u;
    const Vec across{-axis.y,axis.x,0};
    const float travel=patch.speed<0 ? -1.f : 1.f,side=corner%2 ? 1.f : -1.f;
    const float forward=travel*std::min(10.f,speed*std::lerp(.08f,.19f,random(seed)));
    const float outward=side*(.50f+.50f*std::min(1.f,speed/34))
        *(rear?std::lerp(4.75f,6.20f,random(seed+1)):std::lerp(3.10f,4.55f,random(seed+1)));
    point=point-axis*(travel*.24f+float(car.speed)*delay)+across*(side*(rear?.15f:.11f));
    if (chips.size()==maxChips) chips.pop_front();
    chips.push_back({now-delay,point,axis*forward+across*outward,std::lerp(.38f,.56f,random(seed+2)),
        .023f+.048f*std::pow(random(seed+3),1.5f),tau*random(seed+4),
        side*std::lerp(22.f,66.f,random(seed+5)),seed%3});
}

void TrackEffects::Data::pass(Entry& entry,const Car& car,const Vehicle& rig,Vec axis) {
    const Vec point{float(car.x),float(car.y),float(car.z)};
    const Vec travel=point-entry.position;
    const float distance=std::hypot(travel.x,travel.y);
    const bool continuity=entry.path && distance<=4;
    entry.position=point;entry.path=std::abs(car.speed)>=3;
    if (!entry.path || !continuity) {
        entry.carry=0;
        return;
    }
    if (!distance) return;
    entry.carry+=distance;
    const Vec right{-axis.y,axis.x,0};
    while (entry.carry>=1) {
        entry.carry-=1;++entry.passes;
        const Vec p=point-travel*(entry.carry/distance);
        if (!onRoad(course.get(),p)) continue;
        marbles.change(p.x,p.y,0);
        for (float lateral:{float(wheelLateral[2]),float(wheelLateral[3])}) {
            const Vec track=p+right*lateral;
            marbles.change(track.x,track.y,0);
        }
        for (int corner=0;corner<4;++corner) {
            const auto& t=rig.forces.contacts[corner];
            if (t.flat || t.missing || t.load<=0 || t.surface!=DrivingSurface::road) continue;
            const Vec contact=p+axis*float(wheelLongitudinal[corner])+right*float(wheelLateral[corner]);
            if (!onRoad(course.get(),contact)) continue;
            const float jitter=fraction(entry.passes*.618034f+corner*.381f+p.x*.027f+p.y*.043f);
            const float work=std::min(1.6f,float(std::abs(t.lateralDemand)+.7*std::abs(t.longitudinalDemand)));
            const float reach=(corner<2?1.48f:2.46f)+1.42f*jitter+.32f*work;
            const Vec scatter=contact+right*(corner%2 ? reach : -reach);
            if (!onRoad(course.get(),scatter)) continue;
            const float load=std::min(1.6f,float(t.load)/(corner<2?1550:1900));
            marbles.change(scatter.x,scatter.y,load*(.035f+.065f*work)*(1+.7f*treadWear(rig.wheels.state,corner)));
        }
    }
}

void TrackEffects::Data::rim(Vec point,Vec axis,float speed,int corner) {
    const Vec side{-axis.y,axis.x,0};
    const float sign=corner%2 ? 1.f : -1.f;
    for (int i=0;i<12;++i) {
        const float t=fraction(float(now)*(5.75f+.8f*std::sin(1.1f*i))+.088f*i);
        Vec p=height(point-axis*(.1f+std::min(45.f,speed)*.12f*t)
                     +side*(sign*(.10f+t*(.09f+.31f*std::cos(i*4.7f)))));
        p.z+=.032f+t*(1-t)*(.53f+.45f*std::sin(i*1.75f));
        sparks.push_back({p,axis,.46f*(1-t)+.035f,1-t});
    }
}

void TrackEffects::Data::damage(const Car& car,Vec axis,float intensity,double yaw) {
    const Vec origin{float(car.x),float(car.y),float(car.z)},right{-axis.y,axis.x,0};
    const float speed=std::abs(float(car.speed)),length=std::min(16.f,.49f*speed)+.28f;
    for (int i=0;i<40;++i) {
        const float t=fraction(float(now)*1.44f+float(i)/40);
        const float distance=length*std::pow(t,1.18f);
        const float bend=distance*distance*float(yaw)/(2*std::max(speed,7.f));
        const float drift=(.04f+.061f*distance)*std::sin(i*2.73f+t*5);
        Vec p=height(origin-axis*(1.71f+distance)+right*((i%2?.33f:-.33f)+drift+bend));
        p.z+=.34f+t*(1.7f+.29f*std::cos(i*3.5f));
        const float radius=(.40f+t*2.1f)*(.92f+.08f*std::sin(i*1.57f))*(.77f+.23f*intensity);
        const float alpha=std::pow(intensity,.72f)*std::pow(1-t,1.6f);
        const Vec colour=i%3==0?Vec{.19f,.21f,.26f}:Vec{.69f,.73f,.79f};
        wisps.push_back({p,colour,radius,alpha,-i-t,0});
    }
}

void TrackEffects::Data::exhaust(const Car& car,Vec axis,double shifted) {
    const float age=float(now-shifted);
    if (age<0 || age>=.51f) return;
    const Vec origin{float(car.x),float(car.y),float(car.z)},right{-axis.y,axis.x,0};
    const float smokeAmount=std::max(0.f,1-age/.51f),flash=std::max(0.f,1-age/.14f);
    for (int side:{-1,1}) for (int i=0;i<9;++i) {
        float t=fraction(float(now)*2.32f+i/9.f);
        Vec p=height(origin-axis*(1.9f+t*(.64f+std::min(5.f,std::abs(float(car.speed))*.14f)))
                     +right*(side*(.33f+.10f*std::sin(i*4.f)*t)));
        p.z+=.39f+t*.7f;
        wisps.push_back({p,{.51f,.57f,.59f},.13f+t*.53f,.42f*smokeAmount*(1-t),-i-t,0});
        if (!flash) continue;
        t=i/9.f;
        p=origin-axis*(1.82f+t*(.95f+.14f*std::sin(127*float(now)+side))*flash)+right*(side*.32f);
        p.z+=.37f-float(car.pitch)*1.82f+t*.08f;
        wisps.push_back({p,{1,.78f-.56f*t,.04f},.113f*(1-.61f*t),std::pow(flash,.4f),-i-t,0});
    }
}

void TrackEffects::Data::pitRelease(const Car& car,Vec axis,float age) {
    constexpr float spinTime=.55f,duration=4.f,spinDistance=.5f*7.8f*spinTime*spinTime;
    if (age<=0 || age>=duration) return;
    const float speed=std::max(0.f,float(car.speed)),air=ease(0,24,speed);
    const Vec origin{float(car.x),float(car.y),float(car.z)},right{-axis.y,axis.x,0};
    for (int side:{-1,1}) {
        const Vec pipe=origin-axis*1.60f+right*(side*.256f)+Vec{0,0,.251f};
        for (int i=0;i<10;++i) {
            const float a=(i+.5f)/10;
            const float pulse=age-.18f*a,blast=1-ease(.16f,.54f,pulse);
            const float wave=std::sin(14*a-15*age+side),reach=1.93f+.53f*blast+.87f*air;
            const Vec position=pipe-axis*(reach*a)+right*(a*(.04f+.044f*blast)*wave)
                +Vec{0,0,a*a*(.32f+.12f*blast-.15f*air)};
            const float radius=.11f+(.26f+.14f*blast-.07f*air)*a;
            const float strength=(.78f+.22f*blast-.41f*a)*(1-ease(.5f,1,a))*ease(0,.065f,pulse)
                *(1-ease(duration-.60f,duration,age));
            if (strength>.001f) heat.push_back({position,{},radius,strength,age,0});
        }
        if (age>=spinTime+.77f) continue;
        const Vec tyre=tyrePoint(car,side>0?3:2,axis)-axis*(.5f*speed*age);
        for (int i=0;i<14;++i) {
            const float a=(i+.5f+side*.23f)/14;
            const float time=std::max(0.f,age-spinTime*a);
            const float seed=(i+.5f)*2.4f+side*4,slip=6.75f*a*(1-a)*(1-a);
            const float wake=1-std::exp(-4*time);
            Vec p=height(tyre+axis*(spinDistance*a*a-.083f-wake*(.24f+.08f*std::cos(seed)))
                         +right*(side*(.064f+.27f*time+(.046f+.11f*time)*std::sin(seed))));
            p.z+=.03f+time*(.41f+.12f*std::cos(seed))+.026f*wake*std::sin(seed+8*time);
            const float radius=.098f+.53f*time+.035f*wake;
            const float alpha=.29f*slip*ease(0,.051f,time)*(1-ease(.080f,.77f,time));
            if (alpha>.001f) wisps.push_back({p,{.89f,.92f,.97f},radius,alpha,-std::abs(seed),0});
        }
    }
}

void TrackEffects::Data::verge(Vec point,Vec axis,float speed,int corner) {
    const Vec right{-axis.y,axis.x,0};
    const float side=corner%2 ? 1.f : -1.f;
    for (int i=0;i<35;++i) {
        const float seed=i*7.31f+side;
        const float t=fraction(float(now)*(1.79f+.52f*std::sin(seed))+.713f*i);
        Vec p=height(point-axis*(t*(.21f+.11f*std::sin(seed))*std::min(speed,40.f))
                     +right*(side*t*(.64f+std::sin(seed*2))));
        p.z+=.05f+t*(1-t)*(1.8f+1.45f*std::sin(seed*4))*std::min(1.f,speed/12);
        if (i<9) {
            p.z+=.07f;
            wisps.push_back({p,{.65f,.56f,.38f},.17f+t*.6f,.30f*(1-t),-i-t,0});
        } else {
            fragments.push_back({p,.024f+.017f*std::cos(seed),seed+t*31,seed-t*19,1-t,Part::rubber,unsigned(i)});
        }
    }
}

void TrackEffects::Data::sceneHazards(const Live& live) {
    for (const auto& hazard:live.hazards.objects) {
        const auto life=float(std::clamp(hazard.expires-now,0.,1.));
        if (!life || hazard.dropped>now) continue;
        const auto pose=hazard.pose(now);
        const float x=float(pose.point.x),y=float(pose.point.y);
        const float reference=hazard.flight ? float(hazard.flight->z) : ground->sample(x,y);
        Vec point=height({x,y,reference});
        if (hazard.liquid()) {
            spills.push_back({point,float(hazard.radius),x*8.61f+y,life,hazard.part==Part::coolant});
        } else {
            point.z+=.025f+float(pose.height);
            fragments.push_back({point,float(hazard.radius),float(pose.heading),float(pose.tumble),life,
                                 hazard.part,hazard.id});
        }
    }
}

void TrackEffects::Data::assemble() {
    while (!smoke.empty() && now-smoke.front().born>=smokeLife) smoke.pop_front();
    for (const auto& source:smoke) {
        const float age=float(now-source.born);
        if (age<0 || age>=smokeLife) continue;
        const float wake=.085f*(1-std::exp(-6*age)),spread=std::sqrt(age),seed=float(source.seed);
        const float lift=.076f+(.55f+.14f*std::sin(seed*2.9f))*age+.10f*spread;
        Vec p=height(source.point+source.velocity*wake+source.drift*age);
        p.z+=lift;
        const float radius=(.255f+.48f*spread+.72f*age)*(1+.14f*std::sin(seed*3.17f+age*4.7f));
        const float strength=source.strength*.40f*std::pow(1-age/smokeLife,1.55f);
        const float light=race && race->environment() ? .58f+.42f*float(race->environment()->brightness) : 1.f;
        wisps.push_back({p,{light,lift,radius},radius,strength,4+float(source.seed%251)+.54f*age,0});
    }
    while (!chips.empty() && now-chips.front().born>=.56f+bounce+roll) chips.pop_front();
    for (const auto& chip:chips) {
        const float age=float(now-chip.born),after=age-chip.hop;
        if (age<0 || after>=bounce+roll) continue;
        float lift,alpha=1,motion=age,spinAge=age;
        if (after<0) {
            lift=(1-age/chip.hop)*(.09f+gravity*age*chip.hop*.5f);
        } else {
            const float hop=std::min(bounce,after),progress=(after-hop)/roll;
            const float rolling=hop+roll*progress*(1-.5f*progress);
            lift=gravity*hop*(bounce-hop)*.5f;
            alpha=(1-progress)*(1-progress);motion=chip.hop+.57f*rolling;spinAge=chip.hop+.78f*rolling;
        }
        Vec p=height(chip.point+chip.velocity*motion);
        p.z+=lift+chip.radius*1.24f;
        const float spin=chip.spin*spinAge;
        fragments.push_back({p,chip.radius,chip.phase+spin,chip.phase*1.7f+spin*.63f,alpha,Part::rubber,chip.shape});
    }
}

void TrackEffects::Data::render(const Camera& camera,std::span<const personnel::Suppression> suppression,GLuint emptyVao) {
    if (wisps.empty() && heat.empty() && fragments.empty() && spills.empty() && sparks.empty() && suppression.empty()) return;
    DrawState saved;
    Vec right=unit(cross(camera.forward,{0,0,1}));
    if (right.dot(right)<.5f) right=unit({camera.rays[0],camera.rays[1],camera.rays[2]});
    const Vec up=unit(cross(right,camera.forward));
    auto drawBatch=[&]() {
        if (vertices.empty()) return;
        if (!effects.id) effects.id=program(effectVertex,effectFragment);
        effects.use();effects.set("camera",camera.matrix);
        batch.upload(vertices,true);batch.draw();vertices.clear();
    };
    // The opaque portion is depth-writing: sparks and smoke behind a detached
    // wing should not draw through it. Slicks and powder leave depth unchanged.
    glDepthMask(GL_TRUE);
    for (const auto& f:fragments)
        if (f.alpha>=.999f && camera.sphere(f.point,f.radius*1.9f)) debris(vertices,f,*ground,course.get());
    drawBatch();
    glDepthMask(GL_FALSE);
    for (const auto& f:fragments)
        if (f.alpha<.999f && camera.sphere(f.point,f.radius*1.9f)) debris(vertices,f,*ground,course.get());
    for (const auto& s:spills)
        if (camera.sphere(s.point,s.radius*1.4f)) fluid(vertices,s,*ground,course.get());
    for (const auto& s:sparks) if (camera.sphere(s.point,s.length)) spark(vertices,s);
    if (!heat.empty()) {
        drawBatch();
        for (const auto& p:heat) if (camera.sphere(p.point,p.radius*1.42f)) billboard(vertices,p,right,up);
        if (!vertices.empty()) {
            ExhaustTarget::TextureState texture;
            const auto viewport=exhaustTarget.capture();
            if (!refraction.id) refraction.id=program(effectVertex,exhaustFragment);
            refraction.use();refraction.set("camera",camera.matrix);refraction.set("scene",0);
            Uniform2f(refraction.location("viewportOrigin"),float(viewport[0]),float(viewport[1]));
            batch.upload(vertices,true);batch.draw();vertices.clear();
        }
    }
    visible.clear();
    for (auto p:wisps) {
        if (p.alpha<.005f || !camera.sphere(p.point,p.radius*1.42f)) continue;
        p.depth=camera.distance(p.point);
        const float nearFade=std::clamp((p.depth-.24f)/std::max(.30f,2.45f*p.radius),0.f,1.f);
        p.alpha*=nearFade;
        if (p.alpha>.005f) visible.push_back(p);
    }
    std::sort(visible.begin(),visible.end(),[](const auto& a,const auto& b) {return a.depth>b.depth;});
    for (const auto& p:visible) billboard(vertices,p,right,up);
    drawBatch();

    for (const auto& plume:suppression) {
        if (plume.heat<=0 && plume.spray<=0) continue;
        if (!camera.sphere(plume.target,8) && !camera.sphere(plume.muzzle,4)) continue;
        if (!fire.id) fire.id=program(fireVertex,fireFragment);
        fire.use();BindVertexArray(emptyVao);
        fire.set("camera",camera.matrix);fire.set("right",right);fire.set("up",up);
        fire.set("source",plume.target);fire.set("nozzle",plume.muzzle);
        const auto temperature=std::clamp(float(plume.heat),0.f,1.f),spray=std::clamp(float(plume.spray),0.f,1.f);
        fire.set("heat",temperature);fire.set("spray",spray);fire.set("seconds",float(plume.age));
        fire.set("first",temperature>0 ? 0 : fireCount);
        DrawArraysInstanced(GL_TRIANGLE_STRIP,0,4,(temperature>0?fireCount:0)+(spray>0?powderCount:0));
    }
}

TrackEffects::TrackEffects():data(std::make_unique<Data>()) {}
TrackEffects::~TrackEffects()=default;

void TrackEffects::sample(Frame frame,const Terrain& ground) {
    auto& state=*data;
    const auto* sim=frame.simulation;
    state.active=sim!=nullptr;
    if (!sim) {
        state.ground=&ground;
        return;
    }
    const auto* climate=sim->environment();
    auto course=sim->settings().track?sim->settings().track->circuit:nullptr;
    const unsigned tick=sim->ticks();
    const bool circuitChanged=state.course!=course || state.ground!=&ground;
    const bool sessionChanged=state.race!=sim;
    if (circuitChanged || sessionChanged || tick<state.tick) {
        state.course=std::move(course);
        // Standalone restarts retain the sharp rubber already on this road.
        // Transients and the standalone loose-rubber layer start clean.
        state.reset(sim,ground,circuitChanged || sessionChanged,frame.cars.size());
        for (size_t i=0;i<frame.cars.size();++i) {
            auto& slot=state.entries.at(i);
            slot.passes=unsigned(i)*37;
            for (int corner=0;corner<4;++corner)
                slot.tyres[corner].chipCredit=fraction(float(i)*.618f+corner*.381f);
        }
    }
    if (tick==state.tick) return;
    const double dt=state.tick==~0u ? 0 : sim->elapsed-state.now;
    const bool continuity=dt>0 && dt<=.05001;
    state.tick=tick;state.now=sim->elapsed;state.standalone=!climate;
    state.wisps.clear();state.heat.clear();state.fragments.clear();state.spills.clear();state.sparks.clear();
    const auto* live=sim->live();
    const Vec wind=climate ? Vec{float(climate->wind[0]),float(climate->wind[1]),0} : Vec{};
    if (live) state.sceneHazards(*live);
    for (size_t i=0;i<frame.cars.size();++i) {
        const auto& car=sim->cars[i];
        auto& slot=state.entries.at(i);
        const int oldGear=slot.gear;
        slot.gear=car.gear;
        if ((live && live->entries[i].recovered) || car.retired || sim->waiting(i) || !tick) {
            for (auto& tyre:slot.tyres) tyre.slide.active=false;
            slot.path=false;
            continue;
        }
        const auto& rig=sim->vehicle(i);
        const auto& contacts=rig.forces.contacts;
        const bool historical=!rig.setup.df89;
        const Vec axis{float(std::cos(car.heading)),float(std::sin(car.heading)),0};
        const Vec centre{float(car.x),float(car.y),float(car.z)};
        const float speed=std::abs(float(car.speed));
        const double yaw=sim->yawRate(i);
        if (car.gear!=1 || car.speed<-.5 || speed>35) slot.launching=false;
        else if (speed<5) slot.launching=true;
        if (speed<5 || car.gear<0) slot.cornerUntil=-1;
        else if (std::abs(yaw)>.16 || std::abs(car.steer)>.04 || std::abs(rig.forces.lateralG)>.5)
            slot.cornerUntil=state.now+.85;
        const Vec displacement=centre-slot.position;
        const Vec velocity=continuity && slot.path && std::hypot(displacement.x,displacement.y)<4
            ? Vec{displacement.x/float(dt),displacement.y/float(dt),0} : axis*float(car.speed);
        for (int corner=0;corner<4;++corner) {
            const auto pos=tyrePoint(car,corner,axis);
            const auto& contact=contacts[corner];
            const float wet=climate ? float(std::clamp(climate->waterAt(pos.x,pos.y),0.,1.)) : 0;
            state.contact(slot,*sim,i,corner,pos,axis,velocity,contact,historical,wet,wind,dt);
            if (!historical) state.shed(slot.tyres[corner],car,rig,corner,pos,axis,wet,dt);
            if (contact.flat && !contact.missing && contact.surface==DrivingSurface::road && speed>6)
                state.rim(pos,axis,speed,corner);
            if (corner>=2 && contact.surface==DrivingSurface::runoff && !contact.missing && speed>3)
                state.verge(pos,axis,speed,corner);
        }
        if (!historical && state.standalone) state.pass(slot,car,rig,axis);
        else {slot.position=centre;slot.path=true;}
        if (continuity && oldGear>0 && car.gear>0 && oldGear!=car.gear && car.rpm>6800) slot.shifted=state.now;
        state.exhaust(car,axis,slot.shifted);
        if (rig.engine.spec.year==1989 && sim->visiting(i) && frame.meeting && i<frame.meeting->pits().visits.size()) {
            const auto& pits=frame.meeting->pits();
            const auto& visit=pits.visits[i];
            if (visit && visit->phase==PitVisit::Phase::leave) {
                const auto& history=pits.crew[i/2].history;
                const auto report=std::find_if(history.rbegin(),history.rend(),
                    [i](const StopReport& row){return row.car==int(i);});
                const double skipped=report!=history.rend() ? report->skipped : 0;
                state.pitRelease(car,axis,float(state.now-visit->arrived-visit->entry-visit->wait
                                                -visit->tyreWait-visit->service+skipped));
            }
        }
        if (!live) continue;
        const auto& health=live->entries[i].health;
        const float intensity=float(std::clamp(std::max({1.6*(rig.engine.captureEngine().severity()-.50),
            (health[Work::oil]-.65)*1.5,(health[Work::pump]-.70)*1.6,(health[Work::radiator]-.35)*1.65,
            (health[Work::engine]-.27)*1.85,(health[Work::clutch]-.69)*2,
            (health[Work::gearbox]-.78)*1.7,(health[Work::differential]-.75)*1.6}),0.,1.));
        if (intensity>.001f) state.damage(car,axis,intensity,yaw);
    }
    state.assemble();
}

void TrackEffects::bindSurface(const Program& scene) {
    if (!data->active) {
        if (data->ground) scene.set("rubberLayout",Vec{std::max(data->ground->extentX,data->ground->extentY)+1,1,0});
        return;
    }
    data->rubber.bind(scene);
    if (data->standalone) data->marbles.bind(scene);
}

void TrackEffects::draw(const Camera& camera,std::span<const personnel::Suppression> suppression,GLuint emptyVao) {
    if (data->active) data->render(camera,suppression,emptyVao);
}

} // namespace df::graphics
