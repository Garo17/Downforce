#pragma once
#include "gl.hpp"
#include "scene.hpp"

namespace df::graphics {
using namespace gl;
struct Program {
    GLuint id = 0;
    void use() const { UseProgram(id); }
    GLint location(const char* name) const { return GetUniformLocation(id,name); }
    void set(const char* name, int value) const { Uniform1i(location(name),value); }
    void set(const char* name, float value) const { Uniform1f(location(name),value); }
    void set(const char* name, Vec v) const { Uniform3f(location(name),v.x,v.y,v.z); }
    void set(const char* name, const Matrix& value) const
    {
        UniformMatrix4fv(location(name),1,GL_TRUE,value.m[0]);
    }
};

inline float maximumAnisotropy()
{
    GLint count=0;
    glGetIntegerv(0x821D,&count);
    for (int i=0; i<count; ++i) {
        std::string_view extension(reinterpret_cast<const char*>(GetStringi(GL_EXTENSIONS,i)));
        if (extension=="GL_EXT_texture_filter_anisotropic" || extension=="GL_ARB_texture_filter_anisotropic") {
            GLfloat limit=1;
            glGetFloatv(0x84FF,&limit);
            return limit;
        }
    }
    return 1;
}

inline void setFilter(GLenum target, bool repeatX, bool repeatY, bool mips)
{
    glTexParameteri(target,GL_TEXTURE_WRAP_S,repeatX ? GL_REPEAT : clampEdge);
    glTexParameteri(target,GL_TEXTURE_WRAP_T,repeatY ? GL_REPEAT : clampEdge);
    glTexParameteri(target,GL_TEXTURE_MIN_FILTER,mips ? GL_LINEAR_MIPMAP_LINEAR : GL_LINEAR);
    glTexParameteri(target,GL_TEXTURE_MAG_FILTER,GL_LINEAR);
    if (mips) {
        GenerateMipmap(target);
        static const auto level=std::min(8.f,maximumAnisotropy());
        if (level>1) glTexParameterf(target,0x84FE,level);
    }
}

struct Texture {
    GLenum target = GL_TEXTURE_2D;
    GLuint id = 0;
    void bind(int unit) const
    {
        ActiveTexture(texture0 + unit);
        glBindTexture(target,id);
    }
    void create()
    {
        glGenTextures(1,&id);
        bind(0);
    }
    void shadow(int w, int h, const void* data)
    {
        glTexImage2D(target,0,depth24,w,h,0,GL_DEPTH_COMPONENT,GL_FLOAT,data);
        glTexParameteri(target,compareMode,compareRef);
        glTexParameteri(target,compareFunction,GL_LEQUAL);
    }
    void load(Reader& in)
    {
        unsigned w=in.count(16384), h=in.count(16384), layers=in.count(256), channels=in.count(4);
        bool depth=in.count(1), repeatX=in.count(1), repeatY=in.count(1), mips=in.count(1);
        Reader::require(w && h && layers && channels && (!depth || (layers == 1 && channels == 1)));
        auto pixels = in.blob(size_t(w)*h*layers*channels*(depth ? 4:1));
        constexpr GLenum format[] = {0, GL_RED, 0x8227, GL_RGB, GL_RGBA};
        constexpr GLenum storage[] = {0,0x8229,0x822B,GL_RGB8,GL_RGBA8};
        if (layers>1) target=arrayTexture;
        create();
        if (depth) shadow(w,h,pixels.data());
        else if (layers>1)
            TexImage3D(target,0,storage[channels],w,h,layers,0,format[channels],GL_UNSIGNED_BYTE,pixels.data());
        else
            glTexImage2D(target,0,storage[channels],w,h,0,format[channels],GL_UNSIGNED_BYTE,pixels.data());
        setFilter(target,repeatX,repeatY,mips);
        check("Texture upload");
    }
};

struct Mesh {
    GLuint vao = 0;
    unsigned count = 0;
    bool indexed = false;
    std::vector<unsigned> starts;
    std::vector<std::array<float,6>> bounds;

    template<class Visitor=std::nullptr_t>
    void load(Reader& in,Visitor inspect=nullptr)
    {
        unsigned stride = in.count(10);
        Reader::require(stride == 10 || stride == 6);
        GenVertexArrays(1,&vao);
        BindVertexArray(vao);
        unsigned bytes = in.count(256u << 20);
        Reader::require(bytes && bytes % (stride*4) == 0);
        count = bytes / (stride*4);
        GLuint buffer;
        GenBuffers(1,&buffer);
        BindBuffer(arrayBuffer,buffer);
        {
            auto vertices=in.array<float>(bytes/4);
            if constexpr (!std::is_same_v<Visitor,std::nullptr_t>) inspect(vertices,stride);
            BufferData(arrayBuffer,bytes,vertices.data(),staticDraw);
        }
        attribute(0,3,stride,0);
        attribute(1,3,stride,3);
        if (stride == 10) {
            attribute(2,3,stride,6);
            attribute(3,1,stride,9);
        }
        bytes = in.count(64u << 20);
        if (bytes) {
            Reader::require(bytes%4 == 0);
            auto indices = in.array<unsigned>(bytes/4);
            Reader::require(*std::max_element(indices.begin(),indices.end()) < count);
            GenBuffers(1,&buffer);
            BindBuffer(elements,buffer);
            BufferData(elements,bytes,indices.data(),staticDraw);
            indexed = true;
            count = bytes/4;
        }
        if (unsigned groups=in.count(100000)) {
            starts = in.array<unsigned>(groups+1);
            Reader::require(starts.back() == count && std::is_sorted(starts.begin(),starts.end()));
            bounds = in.array<std::array<float,6>>(groups);
        }
        check("Mesh upload");
    }
    void range(unsigned first, unsigned n) const
    {
        if (indexed) glDrawElements(GL_TRIANGLES,n,GL_UNSIGNED_INT,reinterpret_cast<void*>(size_t(first)*4));
        else glDrawArrays(GL_TRIANGLES,first,n);
    }
    void draw() const { BindVertexArray(vao); range(0,count); }
    void draw(const Camera& cam, int planeCount=6,unsigned skip=0) const
    {
        if (skip>=count) return;
        BindVertexArray(vao);
        if (bounds.empty()) return range(skip,count-skip);
        // Coalesce neighbouring visible blocks, preserving the order of
        // coplanar logos and the road markings inside each original draw.
        unsigned first=count, end=0;
        for (size_t i=0; i<bounds.size(); ++i) {
            if (starts[i+1]<=skip || !cam.visible(bounds[i],planeCount)) continue;
            if (first<count && starts[i]>end+1152) {
                range(first,end-first);
                first=count;
            }
            first=std::min(first,std::max(skip,starts[i]));
            end=starts[i+1];
        }
        if (first<count) range(first,end-first);
    }
};

} // namespace df::graphics
