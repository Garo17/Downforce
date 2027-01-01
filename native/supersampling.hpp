#pragma once
#include "gl.hpp"
#include "display.hpp"
#include <algorithm>
#include <cmath>
#include <utility>

namespace df::graphics {
// Resolve MSAA before reducing the supersampled picture. The default window
// may itself be multisampled, so the second pass is a textured triangle.
class SceneTarget {
    static constexpr GLenum renderbuffer=0x8d41, draw=0x8ca9, read=0x8ca8, colour=0x8ce0;
    GLuint raster_=0,flat_=0,buffers_[2]{},texture_=0,program_=0;
    int width_=0,height_=0,samples_=0;
    void release() {
        if (raster_) gl::DeleteFramebuffers(1,&raster_);
        if (flat_) gl::DeleteFramebuffers(1,&flat_);
        if (buffers_[0]) gl::DeleteRenderbuffers(2,buffers_);
        if (texture_) glDeleteTextures(1,&texture_);
        texture_=flat_=raster_=buffers_[0]=buffers_[1]=0;
        width_=height_=samples_=0;
    }
    void allocate(int width,int height,int demand) {
        using namespace gl;
        if (!program_) program_=program(R"glsl(#version 330 core
out vec2 uv;
void main() {
    uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(uv*2.-1.,0.,1.);
})glsl",R"glsl(#version 330 core
in vec2 uv;
out vec4 pixel;
uniform sampler2D source;
uniform vec2 offsetUV;
void main() {
    vec2 d=offsetUV;
    pixel=(texture(source,uv+d)+texture(source,uv-d)+
           texture(source,uv+vec2(d.x,-d.y))+texture(source,uv+vec2(-d.x,d.y)))*.25;
})glsl");
        GenFramebuffers(1,&raster_);
        BindFramebuffer(framebuffer,raster_);
        GenRenderbuffers(2,buffers_);
        for (int k=0;k<2;++k) {
            BindRenderbuffer(renderbuffer,buffers_[k]);
            RenderbufferStorageMultisample(renderbuffer,demand,k?depth24:GL_RGBA8,width,height);
            FramebufferRenderbuffer(framebuffer,k?depthAttachment:colour,renderbuffer,buffers_[k]);
        }
        if (CheckFramebufferStatus(framebuffer)!=complete)
            throw std::runtime_error("The GPU could not allocate this multisampled scene. Choose a smaller window or a lower quality.");
        GetRenderbufferParameteriv(renderbuffer,0x8cab,&samples_);
        BindRenderbuffer(renderbuffer,0);
        GenFramebuffers(1,&flat_);
        BindFramebuffer(framebuffer,flat_);
        glGenTextures(1,&texture_);
        ActiveTexture(texture0);
        glBindTexture(GL_TEXTURE_2D,texture_);
        glTexImage2D(GL_TEXTURE_2D,0,GL_RGBA8,width,height,0,GL_RGBA,GL_UNSIGNED_BYTE,nullptr);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MIN_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_S,clampEdge);
        glTexParameteri(GL_TEXTURE_2D,GL_TEXTURE_WRAP_T,clampEdge);
        FramebufferTexture2D(framebuffer,colour,GL_TEXTURE_2D,texture_,0);
        if (CheckFramebufferStatus(framebuffer)!=complete)
            throw std::runtime_error("The GPU could not prepare supersampling. Reduce the resolution or choose Standard.");
        BindFramebuffer(framebuffer,0);
        check("Supersampling buffers");
        width_=width;height_=height;
    }
public:
    int level=0;
    int filtering=1;
    SceneTarget()=default;
    SceneTarget(const SceneTarget&)=delete;
    ~SceneTarget() {release();if (program_) gl::DeleteProgram(program_);}
    std::array<int,4> settings() const {return {width_,height_,samples_,filtering};}
    GLuint prepare(int& width,int& height,bool offscreen=false) {
        const auto& choice=presets.at(level);
        if (level==0 && !offscreen) {
            if (raster_) release();
            if (!width_) glGetIntegerv(0x80a9,&samples_);
            width_=width;height_=height;
            return 0;
        }
        int maxSide=0,limit=0;
        glGetIntegerv(0x84e8,&maxSide);
        glGetIntegerv(0x8d57,&limit);
        double scale=std::min({choice.percentage/100.,double(maxSide)/width,double(maxSide)/height});
        width=std::max(1,int(std::nearbyint(width*scale)));
        height=std::max(1,int(std::nearbyint(height*scale)));
        const int count=std::clamp(choice.samples,0,limit);
        if (raster_ && width_==width && height_==height && samples_==count) return raster_;
        release();
        try {allocate(width,height,count);}
        catch (...) {
            gl::BindFramebuffer(gl::framebuffer,0);
            release();
            while (glGetError()!=GL_NO_ERROR) {}
            throw;
        }
        return raster_;
    }
    GLuint resolve() const {
        if (!raster_) return 0;
        using namespace gl;
        glDisable(GL_SCISSOR_TEST);
        BindFramebuffer(read,raster_);
        BindFramebuffer(draw,flat_);
        BlitFramebuffer(0,0,width_,height_,0,0,width_,height_,GL_COLOR_BUFFER_BIT,GL_NEAREST);
        BindFramebuffer(framebuffer,0);
        return texture_;
    }
    void present(int x,int y,int w,int h,GLuint vao) const {
        if (!resolve()) return;
        using namespace gl;
        glViewport(x,y,w,h);
        glDisable(GL_BLEND);glDisable(GL_DEPTH_TEST);glDisable(GL_CULL_FACE);
        ActiveTexture(texture0);glBindTexture(GL_TEXTURE_2D,texture_);
        UseProgram(program_);
        Uniform1i(GetUniformLocation(program_,"source"),0);
        Uniform2f(GetUniformLocation(program_,"offsetUV"),.25f/w,.25f/h);
        BindVertexArray(vao);
        glDrawArrays(GL_TRIANGLES,0,3);
        check("Scene resolve");
    }
};
} // namespace df::graphics
