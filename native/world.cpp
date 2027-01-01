#include "world.hpp"
#include "adelaide_driver_view.hpp"
#include <utility>

namespace df::graphics {
Geometry::Geometry(Geometry&& rhs) noexcept {*this=std::move(rhs);}
Geometry& Geometry::operator=(Geometry&& rhs) noexcept {
    std::swap(vao,rhs.vao);std::swap(vbo,rhs.vbo);std::swap(ibo,rhs.ibo);std::swap(count,rhs.count);
    return *this;
}
Geometry::~Geometry() {
    if (vao) DeleteVertexArrays(1,&vao);
    if (vbo) DeleteBuffers(1,&vbo);
    if (ibo) DeleteBuffers(1,&ibo);
}
void Geometry::upload(std::span<const Vertex> vertices,bool dynamic,std::span<const unsigned> indices) {
    if (vertices.empty()) {count=0;return;}
    if (vertices.size()>32'000'000 || indices.size()>128'000'000) throw std::invalid_argument("Scene mesh is too large.");
    if (!vao) {
        GenVertexArrays(1,&vao);GenBuffers(1,&vbo);
        BindVertexArray(vao);BindBuffer(arrayBuffer,vbo);
        attribute(0,3,10,0);attribute(1,3,10,3);attribute(2,3,10,6);attribute(3,1,10,9);
    } else {BindVertexArray(vao);BindBuffer(arrayBuffer,vbo);}
    BufferData(arrayBuffer,vertices.size_bytes(),vertices.data(),dynamic?streamDraw:staticDraw);
    count=GLsizei(vertices.size());
    if (!indices.empty()) {
        if (!ibo) GenBuffers(1,&ibo);
        BindBuffer(elements,ibo);
        BufferData(elements,indices.size_bytes(),indices.data(),dynamic?streamDraw:staticDraw);
        count=GLsizei(indices.size());
    } else if (ibo) {
        BindBuffer(elements,0);DeleteBuffers(1,&ibo);ibo=0;
    }
}
void Geometry::draw() const {
    if (!count) return;
    BindVertexArray(vao);
    if (ibo) glDrawElements(GL_TRIANGLES,count,GL_UNSIGNED_INT,nullptr);
    else glDrawArrays(GL_TRIANGLES,0,count);
}
void Picture::bytes(int w,int h,int channels,const unsigned char* data,bool mipmaps) {
    if (!id) create();
    else bind(0);
    glPixelStorei(GL_UNPACK_ALIGNMENT,1);
    glTexImage2D(GL_TEXTURE_2D,0,channels==1?0x8229:GL_RGB8,w,h,0,channels==1?GL_RED:GL_RGB,GL_UNSIGNED_BYTE,data);
    setFilter(GL_TEXTURE_2D,false,false,mipmaps);
}
void Surface::bind(const Program& scene,const Environment* env,unsigned tick) {
    if (!env) {Uniform2f(scene.location("depositScale"),0,0);return;}
    auto [w,h]=env->waterSize();
    const bool replace=source!=env || tick<last || side!=std::max(w,h);
    if (replace || tick/12!=last/12) {
        if (!film.id) film.create();
        film.bind(4);
        glPixelStorei(GL_UNPACK_ALIGNMENT,1);
        if (w>0 && h>0 && env->waterMap().size()>=size_t(w)*h) {
            if (replace) {
                // The material shader uses a scalar metres-to-UV ratio.
                // Allocate a square map and upload only the surveyed cells.
                side=std::max(w,h);
                std::vector<float> clear(size_t(side)*side);
                glTexImage2D(GL_TEXTURE_2D,0,0x822e,side,side,0,GL_RED,GL_FLOAT,clear.data());
                setFilter(GL_TEXTURE_2D,false,false,false);
                dirty=false;
            }
            glTexSubImage2D(GL_TEXTURE_2D,0,0,0,w,h,GL_RED,GL_FLOAT,env->waterMap().data());
        }
        if (replace || last/60!=tick/60) {
            auto p=env->pixels();
            if (!p.empty()) {
                int nx=env->surfaceColumns(),ny=env->surfaceRows();
                if (p.size()!=size_t(nx)*ny*3) throw std::runtime_error("Wrong track surface size.");
                if (!dirty || replace) deposits.bytes(nx,ny,3,p.data(),false);
                else {
                    deposits.bind(14);
                    glTexSubImage2D(GL_TEXTURE_2D,0,0,0,nx,ny,GL_RGB,GL_UNSIGNED_BYTE,p.data());
                }
            }
            dirty=!p.empty();
        }
        source=env;last=tick;
    }
    film.bind(4);deposits.bind(14);
    float k=dirty?float(env->surfaceScale()):0;
    Uniform2f(scene.location("depositScale"),k/std::max(1,env->surfaceColumns()),k/std::max(1,env->surfaceRows()));
}
Camera cameraFor(Frame frame,const View& view,const Terrain& terrain,const Matrix& car,float aspect,bool mirror) {
    auto mode=view.lens;
    if (mode==Lens::rear || (mode==Lens::chase && view.zoom==1 && !frame.meeting) || mode==Lens::aerial)
        return Camera(car,mode,aspect,terrain,mirror);
    Camera cam;
    if (mode==Lens::freeCamera) {
        const auto& p=view.freeCamera;
        const auto basis=Matrix::rotate(float(p.yaw),float(-p.pitch));
        cam.eye={float(p.x),float(p.y),float(p.z)};
        cam.forward=basis.axis(0);
        cam.project(basis.axis(1),basis.axis(2),std::min(1.36f,2.15f/aspect),aspect,0,.08f);
        return cam;
    }
    const auto& c=frame.cars.at(view.focus);
    if (mode==Lens::cockpit) {
        const auto eye=car*adelaide_driver::eyePose(c.driverMotion.head);
        cam.eye=eye.axis(3); cam.forward=eye.axis(0);
        cam.project(eye.axis(1),eye.axis(2),.99f,aspect,.324f,.46f);
        return cam;
    }
    Vec centre=car.axis(3),along=car.axis(0),right=car.axis(1),up=car.axis(2);
    float zoom=std::clamp(view.zoom,.4f,4.f);
    float focal=1.36f,shift=0,nearClip=.19f;
    auto target=[&](Vec eye,Vec at) {
        cam.eye=eye;cam.forward=unit(at-eye);
        right=unit(cross(Vec{0,0,1},cam.forward));up=unit(cross(cam.forward,right));
    };
    if (mode==Lens::portrait) {
        const Vec aim=centre+along*.12f+up*.61f;
        const float distance=1.65f;
        cam.forward=unit(along*-.84f+right*-.47f+up*-.27f);
        cam.eye=aim-cam.forward*distance;
        right=unit(cross(up,cam.forward));
        up=cross(cam.forward,right);
        nearClip=.25f;
        focal=2*distance*zoom/1.43f;
    } else if (mode==Lens::inspection) {
        Vec arm=along*std::cos(view.orbit)+right*std::sin(view.orbit);
        auto aim=centre+up*.49f;
        target(aim+(arm*std::cos(view.elevation)+up*std::sin(view.elevation))*(5.45f/zoom),aim);
        nearClip=.065f;focal=1.98f;
    } else if (mode==Lens::onboard || mode==Lens::nose) {
        bool nose=mode==Lens::nose;
        cam.eye=centre+along*(nose?1.64f:-.74f)+up*(nose?.44f:1.24f);
        cam.forward=along;nearClip=.07f;focal=(nose?1.07f:1.26f)*zoom;shift=.18f;
    } else if (mode==Lens::trackside) {
        const auto* sim=frame.simulation;
        float radius=std::clamp(22.f+float(c.speed)*.6f,20.f,55.f);
        Vec eye=centre+along*radius+right*14.f;
        if (sim && sim->settings().track && sim->settings().track->circuit) {
            auto& path=sim->settings().track->circuit->route;
            if (path.size()>1) {
                int n=int(path.size());
                int sector=int(c.trackDistance/74.);
                int k=int(std::fmod((sector*74.+61.)*n/sim->length(),double(n))+n)%n;
                auto f=path[(k+1)%n]-path[(k+n-1)%n];
                auto p=path[k]+f.right()*((sector%2?-15.:15.)/std::max(.001,f.length()));
                eye.x=float(p.x);eye.y=float(p.y);
            }
        }
        eye.z=terrain.sample(eye.x,eye.y)+4.2f;
        auto delta=centre-eye;
        focal=std::clamp(std::sqrt(delta.dot(delta))*.13f,1.2f,10.f)*zoom;
        target(eye,centre+up*.52f+along*(float(c.speed)*.052f));
    } else if (mode==Lens::helicopter) {
        float angle=float(frame.elapsed)*.085f;
        Vec delta{std::cos(angle)*35,std::sin(angle)*35,27};
        target(centre+delta*(1/zoom),centre+along*4.f);
        focal=1.65f;
    } else if (mode==Lens::chase) {
        float d=.68f*914.f/(61.75f*zoom);
        auto trailing=centre-along*d;
        auto tilt=.2557963f+std::atan((terrain.sample(trailing.x,trailing.y)-centre.z)/d);
        Vec h=unit(Vec{along.x,along.y,0});
        target(centre-h*(d*std::cos(tilt))+Vec{0,0,d*std::sin(tilt)},centre);shift=-.44f;
    } else {
        // A long focal length preserves the scale of the lateral grandstand
        // and overhead views. The track, cars and shadows share one camera.
        const bool overhead=mode==Lens::overhead;
        const float angle=view.orbit!=0 ? -1.57079633f : float(c.heading)-(overhead?0.f:1.04f);
        Vec h{std::cos(angle),std::sin(angle),0};
        const float tilt=overhead?1.5707963f:.63079633f;
        right={-h.y,h.x,0};up=h*std::sin(tilt)+Vec{0,0,std::cos(tilt)};
        cam.forward=h*std::cos(tilt)-Vec{0,0,std::sin(tilt)};
        const float width=frame.meeting?914.f:1280.f;
        const float height=width/aspect;
        const float speed=std::abs(float(c.speed));
        float ppm=overhead?19*zoom/(1+std::min(.9f,std::max(0.f,speed-10)*.018f)):
                         32.68f*zoom/(1+std::min(.45f,speed*.008f));
        float ahead=overhead?std::min(130.f,66+speed*1.7f):std::min(width*.18f,80+speed*1.6f);
        float dx=along.dot(right)*ahead,dy=along.dot(up)*ahead;
        float lift=overhead?0.f:height*.05f;
        float wide=view.wide?1.f:0.f;
        if (frame.meeting && frame.meeting->report().run==Run::race && !frame.meeting->choice().seat && !frame.meeting->forming()) {
            const float blend=std::clamp(float((5.5-frame.elapsed)/3.5),0.f,1.f);
            wide=std::max(wide,blend*blend*(3-2*blend));
        }
        if (wide>0) {
            float lo=0,hi=0,top=0,bottom=0;
            for (auto& p:frame.cars) if (!p.retired && !p.finished) {
                Vec delta{float(p.x-c.x),float(p.y-c.y),float(p.z-c.z)};
                float x=delta.dot(right),y=delta.dot(up);
                lo=std::min(lo,x);hi=std::max(hi,x);
                top=std::min(top,y);bottom=std::max(bottom,y);
            }
            float fit=std::min({ppm,(width-(overhead?60.f:70.f))/(hi-lo+6),
                (height-(overhead?165.f:120.f))/(bottom-top+(overhead?6:4))});
            ppm=std::lerp(ppm,fit,wide);
            dx=std::lerp(dx,(lo+hi)*ppm*.5f,wide);
            dy=std::lerp(dy,(top+bottom)*ppm*.5f,wide);
            if (overhead) lift=wide*22.f;
        }
        Vec aim=Vec{float(c.x),float(c.y),float(c.z)}+right*(dx/ppm)+up*((dy+lift)/ppm);
        cam.eye=aim-cam.forward*180.f;
        float pixels=2*ppm/width;
        cam.project(right,up,1,aspect,0,1);
        auto row=[&](int i,Vec v,float bias) {
            auto& row0=cam.matrix.m[i];
            row0[0]=v.x;row0[1]=v.y;row0[2]=v.z;row0[3]=bias-aim.dot(v);
        };
        row(0,right*pixels,0);row(1,up*(pixels*aspect),0);row(2,cam.forward*(1/650.f),0);row(3,{},1);
        for(int i=0;i<3;i++) for(int j=0;j<4;j++) {
            cam.planes[2*i][j]=cam.matrix.m[3][j]+cam.matrix.m[i][j];
            cam.planes[2*i+1][j]=cam.matrix.m[3][j]-cam.matrix.m[i][j];
        }
        return cam;
    }
    cam.project(right,up,focal,aspect,shift,nearClip);
    return cam;
}
} // namespace df::graphics
