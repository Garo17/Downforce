#pragma once
#include "assets.hpp"
#include "adelaide_driver_controls.hpp"
#include "adelaide_pedals.hpp"
#include "hud.hpp"

namespace df::graphics {
class Cockpit {
    struct Tile {
        unsigned x, y, w, h;
        std::vector<unsigned char> variants;
        int shown=-1;
        void load(Reader& in, unsigned count)
        {
            x=in.count(348); y=in.count(184); w=in.count(348); h=in.count(184);
            Reader::require(w && h && x+w<=348 && y+h<=184);
            variants=in.array<unsigned char>(w*h*3*count);
        }
        void set(int index)
        {
            if (shown==index) return;
            glTexSubImage2D(GL_TEXTURE_2D,0,x,228+y,w,h,GL_RGB,GL_UNSIGNED_BYTE,
                            variants.data()+index*w*h*3);
            shown=index;
        }
    };
    struct Digit : Tile { unsigned field, divisor; };
    struct Instruments {
        Mesh panel, wheel, screen;
        Vec needle, luminous;
        float panes[12];
        Texture legends;
        std::vector<Digit> digits;
        bool arc;
        std::vector<Tile> bars;
        void load(Reader& in)
        {
            panel.load(in); wheel.load(in); screen.load(in);
            needle=in.read<Vec>();
            in.file.read(reinterpret_cast<char*>(panes),sizeof(panes));
            luminous=in.read<Vec>();
            // GL03 packs include the original table of 65 static grip poses.
            // Read past it because the wheel, wrist and sleeve now solve live.
            in.file.seekg(65*4*sizeof(Matrix),std::ios::cur);
            legends.load(in);
            digits.resize(in.count(12));
            for (auto& d:digits) {
                d.field=in.count(2); d.divisor=in.count(10000);
                Reader::require(d.divisor!=0);
                d.load(in,11);
            }
            arc=in.count(1)!=0;
            bars.resize(in.count(33));
            for (auto& b:bars) b.load(in,2);
        }
        void update(const Car& c)
        {
            legends.bind(0);
            int values[]={int(c.speed*3.6+.5),int(c.rpm+.5),c.gear};
            for (auto& d:digits) {
                auto value=values[d.field];
                d.set(value<0 || (d.field==1 && value<int(d.divisor)) ? 10:value/int(d.divisor)%10);
            }
            int count=1+int(32*(arc ? (c.rpm-6000)/8000:c.rpm/c.redline));
            for (int i=0; i<int(bars.size()); ++i) bars[i].set(i<count);
        }
    };
    std::array<Instruments,13> teams;
    Program shader;
    Mesh glove, sleeve, lever, pointer;
    Geometry paddleMount, paddleBlades[2], seatedFingers, movingFingers[2];
    PedalCamera pedalCamera;
    std::array<std::array<float,2>,2> fingerMotion{{{-1,-1},{-1,-1}}};
    Matrix knob, column, permanent;
    Texture mirror, mirrorDepth, localDepth;
    GLuint rearTarget=0, shadowTarget=0;
    static constexpr int shadowSize=768;

    static Vec colour(unsigned c) { return {(c>>16)/255.f,(c>>8&255)/255.f,(c&255)/255.f}; }
    static Matrix light(Vec sun)
    {
        Vec d=sun*(1/sqrtf(sun.dot(sun)));
        float a=1/(1+d.z);
        Vec axes[]={{1-a*d.x*d.x,-a*d.x*d.y,-d.x},{-a*d.x*d.y,1-a*d.y*d.y,-d.y},d*-1};
        Matrix camera;
        for (int i=0; i<3; ++i) {
            Vec n=axes[i]*2;
            auto& r=camera.m[i];
            r[0]=n.x; r[1]=n.y; r[2]=n.z; r[3]=-n.dot({.37f,0,.59f});
        }
        return camera;
    }
public:
    static constexpr int rearWidth=768, rearHeight=160;
    GLuint rearBuffer() const { return rearTarget; }
    const Texture& rearTexture() const { return mirror; }
    void load(Reader& in, const Matrix& staticLight)
    {
        for (int i=0; i<4; ++i) for (int j=0; j<4; ++j) permanent.m[i][j]=staticLight.m[j][i];
        auto vertex=in.text(), fragment=in.text();
        shader.id=program(vertex.c_str(),fragment.c_str());
        shader.use();
        shader.set("legends",0); shader.set("rear",1);
        shader.set("cockpitDepth",2); shader.set("sceneryDepth",6);
        shader.set("materialDetail",7);
        shader.set("brightness",1.f); shader.set("directSun",1.f); shader.set("scenery",1);
        shader.set("eye",Vec{.1f,0,.84f});
        glove.load(in); sleeve.load(in); lever.load(in); pointer.load(in);
        if (glove.count<=adelaide_driver::paddles::upperFingerVertices)
            throw std::runtime_error("The Adelaide cockpit glove is missing finger geometry.");
        paddleMount.upload(adelaide_driver::paddles::mount());
        paddleBlades[0].upload(adelaide_driver::paddles::blade(-1));
        paddleBlades[1].upload(adelaide_driver::paddles::blade(1));
        seatedFingers.upload(adelaide_driver::paddles::fingers(0,0));
        pedalCamera.load();
        knob=in.read<Matrix>(); column=in.read<Matrix>();
        for (auto& team:teams) team.load(in);
        mirror.create();
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGB8,rearWidth,rearHeight,0,GL_RGB,GL_UNSIGNED_BYTE,nullptr);
        setFilter(GL_TEXTURE_2D,false,false,false);
        mirrorDepth.create();
        mirrorDepth.shadow(rearWidth,rearHeight,nullptr);
        GenFramebuffers(1,&rearTarget);
        BindFramebuffer(framebuffer,rearTarget);
        FramebufferTexture2D(framebuffer,0x8CE0,GL_TEXTURE_2D,mirror.id,0);
        FramebufferTexture2D(framebuffer,depthAttachment,GL_TEXTURE_2D,mirrorDepth.id,0);
        if (CheckFramebufferStatus(framebuffer)!=complete)
            throw std::runtime_error("Cannot allocate the rear view.");
        localDepth.create();
        localDepth.shadow(shadowSize,shadowSize,nullptr);
        setFilter(GL_TEXTURE_2D,false,false,false);
        GenFramebuffers(1,&shadowTarget);
        BindFramebuffer(framebuffer,shadowTarget);
        FramebufferTexture2D(framebuffer,depthAttachment,GL_TEXTURE_2D,localDepth.id,0);
        glDrawBuffer(GL_NONE); glReadBuffer(GL_NONE);
        if (CheckFramebufferStatus(framebuffer)!=complete)
            throw std::runtime_error("Cannot allocate cockpit shadows.");
        BindFramebuffer(framebuffer,0);
    }

    void draw(const Car& car, const Team& team, const Matrix& body, Vec sun,
              Program depth, const Texture& staticMap, const Texture& material,const Vehicle* vehicle,
              adelaide_driver::Gesture action,float brightness,float directSun,
              int w, int h,int left=0,int bottom=0,
              GLuint destination=0)
    {
        auto& kit=teams[(car.number-7)/2];
        const float angle=vehicle ? adelaide_driver::rimAngle(car):float(car.steer)*5.5f;
        const bool paddles=vehicle ? vehicle->engine.hasPaddles():car.number==9 || car.number==10;
        const auto& shift=car.driverMotion.shift;
        const float reach=paddles ? 0:shift.reach();
        const float gate=shift.lever(car.gear);
        const Matrix gearLever=adelaide_driver::leverTurn(knob,gate);
        // Driver-eye coordinates in chassis space. Anchor the wheel to
        // the lower edge and keep it round at non-default aspect ratios.
        float aspect=std::min(float(w)/float(h),1.92f);
        const auto eye=adelaide_driver::eyePose(car.driverMotion.head);
        Camera cabin;
        cabin.eye=eye.axis(3); cabin.forward=eye.axis(0);
        cabin.project(eye.axis(1),eye.axis(2),.99f,aspect,1.324f*.6f*aspect-1,.12f);
        std::array<Matrix,4> arms;
        for (int i=0;i<2;++i) {
            const auto [hand,sleevePose]=adelaide_driver::cockpitArm(column,angle,i==0 ? -1:1,
                                                                    paddles,reach,gate,gearLever,action,cabin.matrix);
            arms[2*i]=hand; arms[2*i+1]=sleevePose;
        }
        Matrix wheel=column*Matrix::rotate(0,0,-angle);
        std::array<Matrix,2> blades;
        const Geometry* fingers[]={&seatedFingers,&seatedFingers};
        if (paddles) for (unsigned i=0;i<2;++i) {
            const float pull=shift.paddle(i),contact=shift.finger(i);
            blades[i]=adelaide_driver::paddles::bladePose(wheel,i==0 ? -1:1,pull);
            if (contact<=0) continue;
            const std::array value{contact,pull};
            if (value!=fingerMotion[i]) {
                movingFingers[i].upload(adelaide_driver::paddles::fingers(contact,pull),true);
                fingerMotion[i]=value;
            }
            fingers[i]=&movingFingers[i];
        }
        Matrix needle=Matrix::rotate(0,0,-float(2.61799388+4.1887902*std::min(car.rpm/14000.,1.)));
        needle.move(kit.needle);
        auto parts=[&](const Program& pass) {
            pass.set("model",Matrix{}); kit.panel.draw();
            pass.set("model",wheel); kit.wheel.draw();
            if (paddles) {
                paddleMount.draw();
                for (unsigned i=0;i<2;++i) {
                    pass.set("model",blades[i]); paddleBlades[i].draw();
                }
            } else { pass.set("model",gearLever); lever.draw(); }
            if (kit.needle.x) { pass.set("model",needle); pointer.draw(); }
            for (unsigned i=0;i<2;++i) {
                pass.set("model",arms[2*i]);
                if (paddles && (i!=0 || action.weight==0)) {
                    constexpr auto upper=adelaide_driver::paddles::upperFingerVertices;
                    BindVertexArray(glove.vao);
                    glove.range(upper,glove.count-upper);
                    fingers[i]->draw();
                } else glove.draw();
                pass.set("model",arms[2*i+1]); sleeve.draw();
            }
        };
        Vec local={body.axis(0).dot(sun),body.axis(1).dot(sun),body.axis(2).dot(sun)};
        Matrix lamp=light(local);
        BindFramebuffer(framebuffer,shadowTarget);
        glDisable(GL_SCISSOR_TEST);
        glViewport(0,0,shadowSize,shadowSize);
        glClear(GL_DEPTH_BUFFER_BIT);
        depth.use();
        depth.set("camera",lamp);
        parts(depth);
        BindFramebuffer(framebuffer,destination);
        glViewport(left,bottom,w,h);
        glScissor(left,bottom,w,h);glEnable(GL_SCISSOR_TEST);
        glClear(GL_DEPTH_BUFFER_BIT);

        shader.use();
        kit.update(car);
        mirror.bind(1); localDepth.bind(2); staticMap.bind(6); material.bind(7);
        shader.set("camera",cabin.matrix);
        shader.set("eye",cabin.eye);
        shader.set("brightness",brightness);
        shader.set("directSun",directSun);
        shader.set("sun",local);
        shader.set("cockpitLight",lamp);
        shader.set("sceneryLight",permanent*body);
        shader.set("paint",colour(team.base)); shader.set("trim",colour(team.trim));
        shader.set("suit",colour(car.number==7 ? 0x2f2c3a:team.base));
        shader.set("piping",colour(car.number==7 ? 0x48c2cf:team.trim));
        shader.set("sigma",car.number==7 ? 1:0);
        const auto* engine=vehicle ? &vehicle->engine:nullptr;
        const bool oil=engine && (engine->state.oil.pressure<engine->state.oil.required || engine->state.oil.warning ||
                                   engine->state.oil.leak>0 || car.rpm<engine->spec.idleRpm*.5);
        const bool temp=engine && (engine->state.cooling.coolant>=103 || engine->state.cooling.warning ||
                                    engine->state.cooling.protectedMode);
        shader.set("lamps",Vec{float(oil),float(car.rpm>=car.redline*.94),float(temp)});
        Uniform4fv(shader.location("apertures"),3,kit.panes);
        shader.set("emissive",kit.luminous);
        Uniform4f(shader.location("pointer"),kit.needle.y,kit.needle.z,needle.m[1][1],needle.m[2][1]);
        glEnable(GL_BLEND);
        glBlendFunc(GL_SRC_ALPHA,GL_ONE_MINUS_SRC_ALPHA);
        glDisable(GL_DEPTH_TEST);
        shader.set("model",Matrix{});
        kit.screen.draw();
        glEnable(GL_DEPTH_TEST);
        glDisable(GL_BLEND);
        parts(shader);
    }

    void drawPedals(const Car& car,const Team& team,const Vehicle* vehicle,const Texture& material,
                    bool sigma,int mode,float brightness,int left,int bottom,int w,int h)
    {
        material.bind(7);
        shader.use();
        shader.set("brightness",brightness);
        shader.set("paint",colour(team.base));
        shader.set("trim",colour(team.trim));
        shader.set("suit",colour(sigma ? 0x2f2c3a:team.base));
        shader.set("piping",colour(sigma ? 0x48c2cf:team.trim));
        shader.set("sigma",int(sigma));
        const bool paddles=vehicle ? vehicle->engine.hasPaddles():car.number==9 || car.number==10;
        const auto controls=vehicle ? car.driverMotion.pedals.pose()
                                    :adelaide::PedalPose{0,float(car.brake),float(car.gas),float(car.brake>0)};
        pedalCamera.draw(shader,mode,paddles,controls,left,bottom,w,h);
    }
};
} // namespace df::graphics
