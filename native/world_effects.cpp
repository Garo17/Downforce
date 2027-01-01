#include "world_effects.hpp"
#include <algorithm>

namespace df::graphics {
namespace {
// Rain and tyre wakes use the original procedural material. OpenGL renders
// directly to the window here, so invert only the screen-space strokes.
constexpr char mistVertex[]=R"glsl(#version 330
uniform mat4 camera;
uniform vec4 source[52];       // two rear contacts per car: x,y,z, water
uniform vec4 motion[52];       // heading x,y, speed, yaw rate
uniform vec2 slope[52];        // local road grade and banking
uniform vec2 viewport;
uniform vec2 centre;
uniform vec2 wind;
uniform float seconds, rain, ppm;
uniform int drops;
out vec2 coord;
out float alpha;

const vec2 quad[6]=vec2[6](vec2(-1,-1),vec2(1,-1),vec2(-1,1),
                           vec2(-1,1),vec2(1,-1),vec2(1,1));
float rand(float p) {
    vec3 a=fract(vec3(p)*vec3(.1031,.103,.0973));
    a+=dot(a,a.yzx+33.33);
    return fract((a.x+a.y)*a.z);
}
void main(){
    coord = quad[gl_VertexID];
    int i = gl_InstanceID;
    float seed = float(i);
    float u=rand(seed+.25), v=rand(seed+.76), w=rand(seed+1.13);
    if (drops==1) {
        // Nearby shutter streaks, with the storm's bearing in camera space.
        float y=fract(u+seconds*(.75+w*.81));
        float x=fract(v+(y-.5)*wind.x);
        vec2 span=vec2(.53 + .36*w, 3. + 8.*w);
        span *= max(.75,viewport.y/768.);
        vec2 offset=coord*span;
        offset.x += offset.y*(wind.x + .075*(u-.5));
        vec2 p=vec2(x,y)*(viewport+32.)-16.+offset;
        gl_Position=vec4((2.*p/viewport-1.)*vec2(1.,-1.),0.,1.);
        alpha=(.13+.23*w)*rain;
        return;
    }
    int j=i/80;
    float side=(j%2==0)?-1.:1.;
    vec4 jet=source[j];
    vec2 axis=motion[j].xy;
    float speed=motion[j].z, yaw=motion[j].w;
    float life=.44+.25*u;
    float t=fract(seconds/life+w);
    float distance=(.13+t*speed*life*.81)*(.8+.38*v);
    float spread=(.10+u*.53)*distance;
    float turn=.5*distance*distance*yaw/max(speed,1.);
    float drift=side*spread*(.83-v)+turn;
    float rise=(.16 + t*(.96+1.28*u))*(1.-.51*t);
    vec3 p=jet.xyz+vec3(-distance*axis+drift*vec2(-axis.y,axis.x),
                         rise-distance*slope[j].x+drift*slope[j].y);
    vec4 clip=camera*vec4(p,1.);
    float radius=.12+t*(.53+u*1.03)+distance*.057;
    float focus=length(jet.xy-centre);
    float strength=jet.w*smoothstep(1.5,25.,speed);
    alpha=(.08+.17*v)*strength*(1.-smoothstep(.10,1.,t));
    if (i%80>=65) {
        // Fine droplets thrown higher than the bulk of the water.
        radius=min(.055,.010+u*.024);
        clip=camera*vec4(p+vec3(0,0,.3*sin(t*3.14159)),1.);
        alpha*=3.7;
    }
    // Do not let a camera inside a cloud occlude the entire field.
    alpha*=smoothstep(.24,.88,clip.w);
    alpha*=mix(.52,1.,smoothstep(1.35,3.,focus));
    clip.xy+=coord*radius*ppm*2./viewport;
    gl_Position=clip;
}
)glsl";
constexpr char mistFragment[]=R"glsl(#version 330
uniform int drops;
in vec2 coord;
in float alpha;
out vec4 pixel;
void main(){
    float attenuation=max(0.,1.-dot(coord,coord));
    if (drops==0) attenuation*=attenuation;
    pixel=vec4(.85,.91,.94,alpha*attenuation);
}
)glsl";
constexpr char beadVertex[]=R"glsl(#version 330
uniform vec2 viewport;
uniform float seconds, rain, wind, speed;
out vec2 local, axis;
out float opacity, trail;

float hash(float seed) {
    vec3 p = fract(vec3(seed) * vec3(.1031,.103,.0973));
    p += dot(p,p.yzx+33.33);
    return fract((p.x+p.y)*p.z);
}
void main() {
    float id = float(gl_InstanceID);
    float clock = seconds*(.29+.43*hash(id+.18))+hash(id+.53);
    float age = fract(clock);
    float seed = id+floor(clock)*.713;
    vec2 uv = vec2(hash(seed+2.43), .78*hash(seed+3.71));
    float size = pow(hash(seed+6.7), 2.8);
    float air = smoothstep(5.,55.,speed);
    vec2 flow = vec2(air*(uv.x-.5)*1.8+wind, .50-.94*air);
    float run = smoothstep(.37,1.,age)*size;
    float scale = viewport.x/1280.;
    vec2 centre = uv*viewport + flow*run*run*130.*scale;
    // Keep the sight line through the apex clear, even in a downpour.
    float rim = length((centre/viewport-vec2(.5,.36))*vec2(2.8,4.));
    opacity = smoothstep(.42,.95,rim)*smoothstep(0.,.08,age)*(1.-smoothstep(.78,1.,age));
    opacity *= smoothstep(0.,.20,rain-.8*hash(seed+8.1));
    float radius = (1.6+5.1*size)*scale;
    axis = length(flow)>.001 ? normalize(flow) : vec2(0.,1.);
    trail = 4.*run*length(flow);
    vec2 corner = vec2(gl_VertexID&1, gl_VertexID>>1)*2.-1.;
    local = 1.35*mat2(axis.y,-axis.x,axis)*corner + axis*(corner.y-1.)*trail*.5;
    gl_Position = vec4((2.*(centre+radius*local)/viewport-1.)*vec2(1.,-1.),0.,1.);
}
)glsl";
constexpr char beadFragment[]=R"glsl(#version 330
in vec2 local, axis;
in float opacity, trail;
out vec4 pixel;
void main() {
    float back = max(0.,-dot(local,axis));
    float across = length(local+axis*back);
    float tail = (1.-smoothstep(.04,.34,across))*(1.-smoothstep(0.,trail+.01,back));
    // Surface tension keeps small beads round. Stretch the trailing edge
    // of a running drop along its path, leaving a fine wet thread behind.
    vec2 bead = local + axis*back*min(.44,.19*trail);
    float r = length(bead);
    float edge = 1.-smoothstep(.78,1.18,r);
    // Dark upper meniscus, inverted bright sky below, pin reflection above.
    float gleam = 1.-smoothstep(.06,.39,length(bead+vec2(.28,.47)));
    float sky = smoothstep(.04,.73,bead.y);
    vec3 colour = mix(vec3(.05,.10,.15),vec3(.91,.97,1.),max(sky,gleam));
    float alpha = edge*(.08+.36*r*r+.37*gleam+.17*sky);
    pixel = vec4(colour,opacity*max(alpha,.12*tail));
}
)glsl";
constexpr int mirrorWidth=640,mirrorHeight=384;
constexpr GLenum colourAttachment=0x8CE0;

void planes(Camera& cam) {
    for (int axis=0;axis<3;++axis) for (int k=0;k<4;++k) {
        cam.planes[2*axis][k]=cam.matrix.m[3][k]+cam.matrix.m[axis][k];
        cam.planes[2*axis+1][k]=cam.matrix.m[3][k]-cam.matrix.m[axis][k];
    }
}
}
WeatherEffects::~WeatherEffects() {
    if (target) DeleteFramebuffers(1,&target);
    if (spray.id) DeleteProgram(spray.id);
    if (visor.id) DeleteProgram(visor.id);
}

void WeatherEffects::prepare() {
    if (target) return;
    GenFramebuffers(1,&target);
    BindFramebuffer(framebuffer,target);
    for (auto* map:{&colour,&depth}) {
        const bool z=map==&depth;
        glGenTextures(1,&map->id);
        map->bind(5);
        glTexImage2D(GL_TEXTURE_2D,0,z?depth24:GL_RGBA8,mirrorWidth,mirrorHeight,0,
                     z?GL_DEPTH_COMPONENT:GL_RGBA,z?GL_FLOAT:GL_UNSIGNED_BYTE,nullptr);
        setFilter(GL_TEXTURE_2D,false,false,false);
        FramebufferTexture2D(framebuffer,z?depthAttachment:colourAttachment,GL_TEXTURE_2D,map->id,0);
    }
    glDrawBuffer(colourAttachment);glReadBuffer(colourAttachment);
    if (CheckFramebufferStatus(framebuffer)!=complete) {
        BindFramebuffer(framebuffer,0);
        throw std::runtime_error("Could not prepare the wet road reflection.");
    }
}

Camera WeatherEffects::reflection(const Program& scene,const Camera& cam,Frame frame,int focus) {
    prepare();
    const auto& c=frame.cars[focus];
    const auto& contact=frame.simulation->vehicle(focus).forces;
    const auto s=std::sin(c.heading),cs=std::cos(c.heading);
    const auto n=unit({float(s*contact.bank-cs*contact.grade),float(-s*contact.grade-cs*contact.bank),1});
    const Vec foot{float(c.x),float(c.y),float(c.z)};
    const float plane[]{n.x,n.y,n.z,-n.dot(foot)};
    Matrix flip;
    for (int i=0;i<3;++i) for (int j=0;j<4;++j) flip.m[i][j]-=2*plane[i]*plane[j];
    Camera reflected=cam;
    reflected.matrix=cam.matrix*flip;
    reflected.eye=cam.eye-n*(2*n.dot(cam.eye-foot));
    reflected.forward=cam.forward-n*(2*n.dot(cam.forward));
    planes(reflected);
    Uniform4fv(scene.location("plane"),1,plane);
    scene.set("mirror_camera",reflected.matrix);
    scene.set("camera",reflected.matrix);
    scene.set("surface",3);
    scene.set("has_mirror",0);
    // Never read from a texture still attached to the active framebuffer.
    ActiveTexture(texture0+5);glBindTexture(GL_TEXTURE_2D,0);
    BindFramebuffer(framebuffer,target);
    glDisable(GL_SCISSOR_TEST);
    glViewport(0,0,mirrorWidth,mirrorHeight);
    glClearColor(0,0,0,0);
    glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
    return reflected;
}

void WeatherEffects::surface(const Program& scene,const Camera& cam,const View& view,int w,int h,GLuint destination) {
    BindFramebuffer(framebuffer,destination);
    glViewport(view.left,view.bottom,w,h);
    glEnable(GL_SCISSOR_TEST);glScissor(view.left,view.bottom,w,h);
    scene.set("camera",cam.matrix);
    scene.set("model",Matrix{});
    scene.set("has_mirror",1);
    colour.bind(5);
}

void WeatherEffects::draw(const Camera& cam,Frame frame,const Fleet& fleet,const View& view,
                          float rain,float seconds,int width,int height,GLuint vao) {
    const auto& sim=*frame.simulation;
    const auto* env=sim.environment();
    if (!env) return;
    std::array<float,52*4> sources{},motion{};
    std::array<float,52*2> slope{};
    int count=0;
    for (size_t i=0;i<frame.cars.size();++i) {
        auto& c=frame.cars[i];
        if (!fleet.visible(i) || c.speed<1.5 || c.retired || sim.waiting(i)) continue;
        const auto& forces=sim.vehicle(i).forces;
        const float cs=float(std::cos(c.heading)),s=float(std::sin(c.heading));
        const auto& layer=sim.vehicle(i).wheels.state.film;
        for (int j=2;j<4;++j) {
            auto pos=fleet.wheel(i,j).axis(3);
            const auto water=std::clamp(.5*(layer[j]+env->waterAt(pos.x,pos.y)),0.,1.);
            if (water<=.015 || count>=52) continue;
            int n=count++;
            sources[n*4]=pos.x;sources[n*4+1]=pos.y;sources[n*4+2]=pos.z-.324f;sources[n*4+3]=float(water);
            motion[n*4]=cs;motion[n*4+1]=s;motion[n*4+2]=float(c.speed);motion[n*4+3]=float(sim.yawRate(i));
            slope[n*2]=float(forces.grade);slope[n*2+1]=float(forces.bank);
        }
    }
    if (!count && rain<=0) return;
    if (!spray.id) spray.id=program(mistVertex,mistFragment);
    if (!visor.id) visor.id=program(beadVertex,beadFragment);
    auto& c=frame.cars[view.focus];
    auto viewport=[&](const Program& p) {
        p.use();Uniform2f(p.location("viewport"),float(width),float(height));
        p.set("seconds",seconds);p.set("rain",rain);
    };
    viewport(spray);
    BindVertexArray(vao);
    glEnable(GL_BLEND);glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
    glDepthMask(GL_FALSE);glEnable(GL_DEPTH_TEST);
    if (count) {
        spray.set("drops",0);spray.set("camera",cam.matrix);
        Uniform2f(spray.location("centre"),float(c.x),float(c.y));
        auto& row=cam.matrix.m[0];
        spray.set("ppm",std::sqrt(row[0]*row[0]+row[1]*row[1]+row[2]*row[2])*width*.5f);
        Uniform4fv(spray.location("source"),count,sources.data());
        Uniform4fv(spray.location("motion"),count,motion.data());
        Uniform2fv(spray.location("slope"),count,slope.data());
        DrawArraysInstanced(GL_TRIANGLES,0,6,count*80);
    }
    if (rain>0) {
        glDisable(GL_DEPTH_TEST);
        auto& right=cam.matrix.m[0];
        double angle=std::atan2(right[1],right[0]);
        float wind=.15f*float(std::cos(env->forecast().bearing-angle));
        spray.set("drops",1);Uniform2f(spray.location("wind"),wind,0);
        DrawArraysInstanced(GL_TRIANGLES,0,6,GLsizei(std::lround(double(width)*height/1100)));
        if (view.lens==Lens::cockpit) {
            viewport(visor);visor.set("wind",wind);visor.set("speed",float(c.speed));
            DrawArraysInstanced(GL_TRIANGLE_STRIP,0,4,310);
        }
    }
    glDepthMask(GL_TRUE);glDisable(GL_BLEND);glEnable(GL_DEPTH_TEST);
}
} // namespace df::graphics
