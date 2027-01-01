#pragma once

#include "adelaide_driver_view.hpp"
#include "adelaide_pedals_mesh.hpp"

namespace df::graphics {

class PedalCamera {
public:
    struct Feet {
        std::array<Matrix,3> pedals;
        std::array<Matrix,2> boots;
    };
    static constexpr Vec ankle{-.073f,0,.063f};

    static Matrix pedalPose(unsigned index,float lateral,float pressure)
    {
        constexpr float travel[]={.35f,.19f,.36f};
        auto model=Matrix::rotate(0,.14f+travel[index]*pressure);
        model.move(Vec{1.016f,lateral,.101f}-model.axis(0)*.015f);
        return model;
    }

    static Feet pose(bool paddles,adelaide::PedalPose controls)
    {
        using adelaide::pedal_mesh::manual;
        if (paddles) {
            const auto& spacing=adelaide::pedal_mesh::paddles;
            const auto brake=pedalPose(1,spacing[1],controls.brake);
            const auto gas=pedalPose(2,spacing[2],controls.gas);
            return {{Matrix{},brake,gas},{brake,gas}};
        }

        const auto contact=[](float reach) {return adelaide::ease((reach-.7f)/.3f);};
        const float reach=controls.brakeReach,onBrake=contact(reach);
        const auto clutch=pedalPose(0,manual[0],controls.clutch);
        const auto brake=pedalPose(1,manual[1],controls.brake*onBrake);
        const auto gas=pedalPose(2,manual[2],controls.gas*(contact(1-reach)+onBrake));
        auto boot=reach>.5f ? brake:gas;
        boot.m[1][3]=std::lerp(manual[2],manual[1],reach);
        const float overlap=onBrake*std::min(1.f,controls.gas*5);
        const float lean=reach*.155f*(1-overlap);
        const float relative=brake.axis(0).dot(gas.axis(2));
        const float pitch=.5f*overlap*std::atan2(relative,brake.axis(2).dot(gas.axis(2)));
        const float twist=-overlap*std::atan2(.165f*relative,.040f);
        boot=boot*Matrix::rotate(0,pitch,lean)*Matrix::rotate(twist,0);
        const float crossing=(reach-.5f)/.30f,lift=std::max(0.f,1-crossing*crossing);
        boot.m[0][3]-=.016f*overlap*std::abs(relative)+.026f*lift;
        boot.m[1][3]+=reach*.039f+overlap*.015f;
        boot.m[2][3]+=.012f*lift;
        return {{clutch,brake,gas},{clutch,boot}};
    }

    static Matrix pushrod(const Matrix& pedal)
    {
        const auto head=transform(pedal,{.021f,0,.153f})+pedal.axis(3);
        const float dx=1.130f-head.x,dz=.251f-head.z;
        Matrix rod=Matrix::rotate(0,-std::atan2(dz,dx));
        const float length=std::hypot(dx,dz);
        for (int row=0;row<3;++row) rod.m[row][0]*=length;
        rod.move(head);
        return rod;
    }

    static std::array<Matrix,2> leg(int side,const Matrix& boot)
    {
        const Vec hip{.146f,side*.082f,.246f};
        const Vec foot=transform(boot,ankle)+boot.axis(3);
        const Vec knee=adelaide_driver::elbowFor(hip,foot,adelaide::pedal_mesh::thighLength,
                                                 adelaide::pedal_mesh::shinLength,{0,side*.14f,1});
        const auto link=[](Vec from,Vec to) {
            const auto along=unit(to-from),across=unit(Vec{-along.y,along.x,0}),up=cross(along,across);
            return Matrix{{{along.x,across.x,up.x,from.x},{along.y,across.y,up.y,from.y},
                           {along.z,across.z,up.z,from.z},{0,0,0,1}}};
        };
        return {link(hip,knee),link(knee,foot)};
    }

    static Camera projection(int width,int height)
    {
        Camera camera;
        camera.eye={.540f,-.084f,.605f};
        camera.forward=unit(Vec{.978f,0,.257f}-camera.eye);
        const auto right=unit(Vec{-camera.forward.y,camera.forward.x,0});
        const auto up=cross(camera.forward,right);
        const float lens=std::min(float(width),1.64f*height);
        camera.project(right,up,2*lens/width,float(width)/height,0,.02f);
        return camera;
    }

    void load()
    {
        using namespace adelaide::pedal_mesh;
        thigh.upload(adelaide::pedal_mesh::leg(true));
        shin.upload(adelaide::pedal_mesh::leg(false));
        boot.upload(adelaide::pedal_mesh::boot());
        tubes[0].upload(tub(false)); tubes[1].upload(tub(true));
        rod.upload(adelaide::pedal_mesh::pushrod());
        for (unsigned i=0;i<3;++i) pedals[i].upload(pedal(i));
        wideBrake.upload(pedal(1,true));
    }

    void draw(const Program& shader,int mode,bool paddleShift,adelaide::PedalPose controls,
              int left,int bottom,int width,int height) const
    {
        int x=left,y=bottom,w=width,h=height,rim=0;
        if (mode==1) {
            w=std::max(1,int(std::lround(.24*width)));
            h=std::max(1,int(std::lround(.6*w)));
            x+=int(std::lround(.014*width));
            y+=height-int(std::lround(.905*height));
            rim=std::max(2,int(std::lround(width*.0025)));
        }
        glEnable(GL_SCISSOR_TEST);
        glEnable(GL_DEPTH_TEST);
        glDepthMask(GL_TRUE);
        glDisable(GL_BLEND);
        GLfloat clear[4];
        glGetFloatv(GL_COLOR_CLEAR_VALUE,clear);
        glScissor(x-rim,y-rim,w+2*rim,h+2*rim);
        glClearColor(.045f,.062f,.082f,1);
        glClear(GL_COLOR_BUFFER_BIT|GL_DEPTH_BUFFER_BIT);
        glClearColor(clear[0],clear[1],clear[2],clear[3]);
        glViewport(x,y,w,h);
        glScissor(x,y,w,h);

        const auto camera=projection(w,h);
        const auto [plates,shoes]=pose(paddleShift,controls);
        shader.use();
        shader.set("footwell",1);
        shader.set("camera",camera.matrix);
        shader.set("eye",camera.eye);
        shader.set("sun",Vec{-.34f,-.48f,.82f});
        shader.set("leftFoot",transform(shoes[0],ankle)+shoes[0].axis(3));
        shader.set("rightFoot",transform(shoes[1],ankle)+shoes[1].axis(3));
        const auto part=[&](const Geometry& mesh,const Matrix& model) {
            shader.set("model",model); mesh.draw();
        };
        part(tubes[paddleShift ? 1:0],Matrix{});
        for (unsigned i=paddleShift ? 1:0;i<3;++i) {
            part(i==1 && paddleShift ? wideBrake:pedals[i],plates[i]);
            part(rod,pushrod(plates[i]));
        }
        for (unsigned i=0;i<2;++i) {
            const auto [upper,lower]=leg(i==0 ? -1:1,shoes[i]);
            part(thigh,upper); part(shin,lower); part(boot,shoes[i]);
        }
        shader.set("footwell",0);
        glViewport(left,bottom,width,height);
        glScissor(left,bottom,width,height);
    }
private:
    Geometry thigh,shin,boot,tubes[2],rod,pedals[3],wideBrake;
};

} // namespace df::graphics
