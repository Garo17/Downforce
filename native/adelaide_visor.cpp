#include "adelaide_visor.hpp"
#include "adelaide_driver_view.hpp"
#include "research_rng.hpp"

namespace df::graphics::adelaide_driver {
namespace {
constexpr auto worldVertex=R"glsl(#version 330
uniform mat4 camera, model;
in vec3 position;
layout(location=1) in vec2 uv;
out vec2 sheet;
void main() {
    gl_Position = camera * model * vec4(position,1.);
    sheet = uv;
})glsl";
constexpr auto screenVertex=R"glsl(#version 330
out vec2 sheet;
void main() {
    sheet = vec2((gl_VertexID << 1) & 2, gl_VertexID & 2);
    gl_Position = vec4(2.*sheet-1.,0.,1.);
})glsl";
constexpr auto fragment=R"glsl(uniform sampler2D marks;
uniform vec2 coverage;
uniform float seed, pull, flight, brightness;
in vec2 sheet;
out vec4 pixel;
void main() {
    vec2 uv = sheet;
    float gleam = 0.;
    float scale = 1.;
#ifdef DRIVER
    // The left corner lifts first. The right post then lets go and
    // the film slips out of the field of view with the left hand.
    float bend = smoothstep(.0, .55, pull);
    float slide = smoothstep(.39,1.,pull);
    float edge = sheet.x - 1.19*pull + .12 + .14*sheet.y;
    uv.x += .15*bend*(1.-sheet.x) + 1.18*slide;
    uv.x += slide*(1.-slide)*(.45*(uv.y-.32)+.13*sin(6.*uv.y+4.*pull));
    uv.y += .04*bend*sin(5.*edge) + .16*slide*(sheet.x-.3);
    gleam = bend * (.19*exp(-abs(edge)*15.) + .41*exp(-abs(edge)*170.));
    gleam += bend*.31*smoothstep(.99,1.,uv.x);
    if (uv.x>1. || uv.y<0. || uv.y>1.) discard;
    // The eye focuses down the road. Leave the racing line and gauges clear.
    vec2 centre = (sheet-vec2(.5,.36))*vec2(1.,.74);
    scale = (.18+.66*smoothstep(.05,.47,length(centre))) *
            (1.-.89*smoothstep(.61,.91,sheet.y));
    uv = .5+(uv-.5)*vec2(.73,1.64);
#else
    float edge = min(min(uv.x,1.-uv.x),min(uv.y,1.-uv.y));
    float lift = smoothstep(.0,.38,pull);
    float curl = sin(13.*uv.x - 8.*pull + .9*uv.y);
    gleam = lift*(.095+.23*pow(abs(curl),8.)+.46*(1.-smoothstep(0.,.03,edge)));
#endif
    vec2 coord = vec2(.618034,.41421)*seed + uv*vec2(.534,.254);
    vec4 sampleMark = texture(marks,coord);
    float age = sampleMark.b/max(.005,sampleMark.r+sampleMark.g);
    vec2 spots = sampleMark.rg*smoothstep(vec2(-.01),vec2(.21),coverage-.78*age);
    float dust = spots.x + coverage.x*(.014+.05*sampleMark.a);
    float chip = spots.y;
    vec3 mud = mix(vec3(.27,.19,.104),vec3(.78,.68,.51),sampleMark.a);
    vec3 tint = mix(mud,vec3(.045,.043,.04),smoothstep(.0,.16,chip));
    float opacity = min(.96,scale*(dust+chip*1.26));
    vec3 colour = mix(tint,vec3(.75,.88,1.),gleam/max(.001,opacity+gleam));
    pixel = vec4(colour * brightness, min(.96,opacity+gleam)*(1.-smoothstep(.48,.98,flight)));
})glsl";

constexpr int width=1024,height=512,pixels=width*height;
std::vector<unsigned char> tile()
{
    // PCG64, four planes of 24-bit floats, in the source atlas order.
    research::EvolutionStream stream(897);
    std::vector<float> data(pixels*4);
    for (auto& v:data) v=float(stream.next32()>>8)*0x1p-24f;
    const auto *noise=data.data(),*age=noise+pixels,*seed=age+pixels,*size=seed+pixels;
    using Mark=std::array<float,4>;
    std::vector<Mark> marks(pixels);
    auto unitRange=[](float t){return std::clamp(t,0.f,1.f);};
    struct Spot {int x,y; float radius,age; bool rubber;};
    std::vector<Spot> spots;
    for (int i=0;i<pixels;++i) {
        const float dust=unitRange((seed[i]-.993f)*2000)*(.28f+.54f*noise[i]);
        marks[i]={dust,0,dust*age[i],noise[i]};
        if (seed[i]>.9983f)
            spots.push_back({i%width,i/width,.9f+2.8f*size[i]*size[i]*size[i],age[i],noise[i]>.57f});
    }
    for (int dy=-4;dy<=4;++dy) for (int dx=-4;dx<=6;++dx) {
        const float distance=std::hypot(float(dx),float(dy)),tear=std::abs(dx-.4f*dy)+1.6f*std::abs(dy);
        for (const auto& spot:spots) {
            const int i=((spot.y+dy+height)%height)*width+(spot.x+dx+width)%width;
            const float r=distance/spot.radius;
            const float ring=unitRange(2.6f-2.2f*r)*(.33f+.48f*std::min(r,1.f));
            const float chip=unitRange(1.95f-tear/spot.radius+.7f*noise[i]);
            const float opacity=(spot.rubber?chip:ring)*(.63f+.37f*noise[i]);
            auto& m=marks[i];
            if (opacity>m[0]+m[1])
                m={spot.rubber?0.f:opacity,spot.rubber?opacity:0.f,opacity*spot.age,noise[i]};
        }
    }
    std::vector<unsigned char> bytes(pixels*4);
    for (int i=0;i<pixels;++i) for (int j=0;j<4;++j)
        bytes[4*i+j]=static_cast<unsigned char>(std::nearbyint(255*marks[i][j]));
    return bytes;
}

void state(Program pass,const Car& car,float brightness)
{
    const auto& v=car.driverMotion.visor;
    const auto t=v.phase;
    const bool released=t>=v.release;
    pass.set("seed",float(car.number+31*(v.layer-int(released))));
    Uniform2f(pass.location("coverage"),float(released?v.discardedDirt:v.dirt),
             float(released?v.discardedRubber:v.rubber));
    pass.set("pull",float(std::clamp((t-v.pinch)/(v.release-v.pinch),0.,1.)));
    pass.set("flight",float(std::max(0.,(t-v.release)/(1-v.release))));
    pass.set("brightness",brightness);
}
struct Blend {
    GLint program,active,sampler,vao;
    GLboolean depthWrite,cull;
    Blend(const Picture& texture,Program pass)
    {
        glGetIntegerv(0x8B8D,&program);
        glGetIntegerv(0x84E0,&active);
        glGetIntegerv(0x85B5,&vao);
        glGetBooleanv(GL_DEPTH_WRITEMASK,&depthWrite);
        cull=glIsEnabled(GL_CULL_FACE);
        ActiveTexture(texture0+6);
        glGetIntegerv(GL_TEXTURE_BINDING_2D,&sampler);
        texture.bind(6);
        pass.use();
        glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
        glDepthMask(GL_FALSE);glDisable(GL_CULL_FACE);
    }
    ~Blend()
    {
        glDepthMask(depthWrite);
        if (cull) glEnable(GL_CULL_FACE);
        glDisable(GL_BLEND);
        glBindTexture(GL_TEXTURE_2D,sampler);
        ActiveTexture(active);BindVertexArray(vao);
        UseProgram(program);
    }
};
} // namespace

Films::Sheet Films::sheet(int shell)
{
    Sheet out{};
    for (int i=0;i<rows;++i) for (int j=0;j<columns;++j) {
        const double u=double(j)/(columns-1),v=double(i)/(rows-1),angle=(2*u-1)*1.02;
        const double c=std::cos(angle),s=std::sin(angle);
        Vec point;
        if (!shell) {
            const double lat=(.5-v)*1.82;
            point={float(.144+.060*c*std::cos(lat)),float(.114*s*std::cos(lat)),float(.748+.053*std::sin(lat))};
        } else {
            const double t=.748-.676*v,z=.737-.043*c+t*(.026+.066*c)-(shell==2?.010*c*(1-t):0.);
            point={float(.028+(.157-.2*(z-.743))*c),float((.139-.003*t)*s),float(z)};
            if (shell==2) point=point*.92f+Vec{.017f,0,.097f};
        }
        auto& vertex=out[i*columns+j];
        vertex.position=components(point);
        vertex.normal={float(u),float(v),0};
    }
    return out;
}

Films::Sheet Films::peel(const Sheet& fitted,int shell,float phase)
{
    auto film=fitted;
    const auto progress=(phase-float(adelaide::Visor::pinch))/float(adelaide::Visor::release-adelaide::Visor::pinch);
    const auto flight=std::max(0.f,(phase-float(adelaide::Visor::release))/float(1-adelaide::Visor::release));
    const auto lift=adelaide::ease(progress*1.8f);
    const auto tab=tabs[shell];
    const auto grip=tearoffContact(tab,phase)+Vec{-1.85f*flight*std::sqrt(flight),-.56f*flight,.42f*flight};
    for (int i=0;i<rows;++i) {
        const int row=i*columns;
        auto edge=asVec(fitted[row].position)+(grip-tab);
        edge.z-=(edge.z-grip.z)*.15f*lift;
        film[row].position=components(edge);
    }
    for (int j=1;j<columns;++j) {
        const float u=float(j)/(columns-1),opening=adelaide::ease(2*progress-.92f*u);
        const Vec flat{.47f*std::sin(7*u-8*progress)-1.2f*flight,1-flight,
                       .27f*std::sin(13*u-11*progress)+flight*std::sin(19*u-32*flight)};
        for (int i=0;i<rows;++i) {
            const int k=i*columns+j;
            const auto segment=asVec(fitted[k].position)-asVec(fitted[k-1].position);
            const float length=std::sqrt(segment.dot(segment));
            const auto direction=segment*((1-opening)/length)+flat*opening;
            const float scale=length/std::max(.01f,std::sqrt(direction.dot(direction)));
            film[k].position=components(asVec(film[k-1].position)+direction*scale);
        }
    }
    return film;
}

Films::Films()
{
    const auto image=tile();
    marks.create();
    glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,width,height,0,GL_RGBA,GL_UNSIGNED_BYTE,image.data());
    setFilter(GL_TEXTURE_2D,true,true,true);
    world.id=program(worldVertex,(std::string("#version 330\n")+fragment).c_str());
    screen.id=program(screenVertex,(std::string("#version 330\n#define DRIVER\n")+fragment).c_str());
    for (auto p:{world,screen}) {
        p.use();
        p.set("marks",6);
    }
    size_t k=0;
    for (unsigned i=0;i<rows-1;++i) for (unsigned j=0;j<columns-1;++j) {
        unsigned a=i*columns+j,b=a+columns;
        for (auto index:{a,a+1,b,b,a+1,b+1}) order[k++]=index;
    }
    for (int i=0;i<3;++i) {
        fit[i]=sheet(i);
        fixed[i].upload(fit[i],false,order);
    }
}

Films::~Films()
{
    if (screen.id) DeleteProgram(screen.id);
    if (world.id) DeleteProgram(world.id);
}

void Films::draw(Frame race,const View& view,const Camera& camera,const Fleet& fleet,
                 std::span<const Matrix> chassis,float brightness,bool historic)
{
    std::optional<Blend> blend;
    for (size_t i=0;i<race.cars.size();++i) {
        const auto& car=race.cars[i];
        const auto& lens=car.driverMotion.visor;
        if (!lens.visible() || !fleet.visible(i) || fleet.vacant(i)) continue;
        if (int(i)==view.focus && (view.lens==Lens::cockpit || view.lens==Lens::rear)) continue;
        const bool sigma=!historic && car.number==7;
        if (sigma && !view.helmet) continue;
        const auto& body=chassis[i];
        if (!camera.sphere(body.axis(3),3) || camera.distance(body.axis(3))>160) continue;
        if (!blend) {
            blend.emplace(marks,world);
            world.set("camera",camera.matrix);
        }
        const int shell=historic?0:sigma?2:1;
        state(world,car,brightness);
        world.set("model",historic?body:body*aroundNeck(car.driverMotion.head,sigma));
        if (lens.phase>lens.pinch) {
            const auto strip=peel(fit[shell],shell,float(lens.phase));
            moving.upload(strip,true,order);
            moving.draw();
        } else fixed[shell].draw();
    }
}

void Films::cockpit(const Car& car,float brightness,GLuint emptyVao)
{
    if (!car.driverMotion.visor.visible()) return;
    Blend blend(marks,screen);
    state(screen,car,brightness);
    BindVertexArray(emptyVao);
    glDrawArrays(GL_TRIANGLES,0,3);
}
} // namespace df::graphics::adelaide_driver
