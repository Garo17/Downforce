#pragma once

// Windows exports only OpenGL 1.1 directly. Resolve the 3.3 entry points
// once against the current WGL context, before loading any game assets.
#define WIN32_LEAN_AND_MEAN
#define NOMINMAX
#include <windows.h>
#include <GL/gl.h>
#include <cstddef>
#include <stdexcept>
#include <string>

namespace df::gl {

class Error : public std::runtime_error {
public:
    using std::runtime_error::runtime_error;
};

constexpr GLenum vertexShader = 0x8B31, fragmentShader = 0x8B30, compileStatus = 0x8B81,
                 linkStatus = 0x8B82, arrayBuffer = 0x8892, elements = 0x8893,
                 staticDraw = 0x88E4, streamDraw = 0x88E0, texture0 = 0x84C0,
                 arrayTexture = 0x8C1A, clampEdge = 0x812F, compareMode = 0x884C,
                 compareRef = 0x884E, compareFunction = 0x884D, depth24 = 0x81A6,
                 framebuffer = 0x8D40, depthAttachment = 0x8D00, complete = 0x8CD5;

template<typename T>
T address(const char* name)
{
    PROC p = wglGetProcAddress(name);
    if (reinterpret_cast<uintptr_t>(p) <= 3 || reinterpret_cast<intptr_t>(p) == -1)
        throw Error(std::string("Missing OpenGL entry point ") + name);
    return reinterpret_cast<T>(p);
}

#define DF_GL_API(F) \
    F(const GLubyte*, GetStringi, GLenum, GLuint) \
    F(GLuint, CreateShader, GLenum) \
    F(void, ShaderSource, GLuint, GLsizei, const char* const*, const GLint*) \
    F(void, CompileShader, GLuint) \
    F(void, GetShaderiv, GLuint, GLenum, GLint*) \
    F(void, GetShaderInfoLog, GLuint, GLsizei, GLsizei*, char*) \
    F(GLuint, CreateProgram) \
    F(void, AttachShader, GLuint, GLuint) \
    F(void, DeleteShader, GLuint) \
    F(void, BindAttribLocation, GLuint, GLuint, const char*) \
    F(void, LinkProgram, GLuint) \
    F(void, GetProgramiv, GLuint, GLenum, GLint*) \
    F(void, GetProgramInfoLog, GLuint, GLsizei, GLsizei*, char*) \
    F(void, UseProgram, GLuint) \
    F(GLint, GetUniformLocation, GLuint, const char*) \
    F(void, Uniform1i, GLint, GLint) \
    F(void, Uniform1f, GLint, GLfloat) \
    F(void, Uniform2f, GLint, GLfloat, GLfloat) \
    F(void, Uniform2fv, GLint, GLsizei, const float*) \
    F(void, Uniform3f, GLint, GLfloat, GLfloat, GLfloat) \
    F(void, Uniform4f, GLint, GLfloat, GLfloat, GLfloat, GLfloat) \
    F(void, Uniform4fv, GLint, GLsizei, const float*) \
    F(void, UniformMatrix4fv, GLint, GLsizei, GLboolean, const float*) \
    F(void, UniformMatrix3fv, GLint, GLsizei, GLboolean, const float*) \
    F(void, GenBuffers, GLsizei, GLuint*) \
    F(void, DeleteBuffers, GLsizei, const GLuint*) \
    F(void, DeleteVertexArrays, GLsizei, const GLuint*) \
    F(void, DeleteProgram, GLuint) \
    F(void, DeleteFramebuffers, GLsizei, const GLuint*) \
    F(void, BindBuffer, GLenum, GLuint) \
    F(void, BufferData, GLenum, ptrdiff_t, const void*, GLenum) \
    F(void, GenVertexArrays, GLsizei, GLuint*) \
    F(void, BindVertexArray, GLuint) \
    F(void, EnableVertexAttribArray, GLuint) \
    F(void, VertexAttribPointer, GLuint, GLint, GLenum, GLboolean, GLsizei, const void*) \
    F(void, VertexAttribDivisor, GLuint, GLuint) \
    F(void, DrawElementsInstanced, GLenum, GLsizei, GLenum, const void*, GLsizei) \
    F(void, DrawArraysInstanced, GLenum, GLint, GLsizei, GLsizei) \
    F(void, ActiveTexture, GLenum) \
    F(void, TexImage3D, GLenum, GLint, GLint, GLsizei, GLsizei, GLsizei, GLint, GLenum, GLenum, const void*) \
    F(void, GenerateMipmap, GLenum) \
    F(void, GenFramebuffers, GLsizei, GLuint*) \
    F(void, BindFramebuffer, GLenum, GLuint) \
    F(void, GenRenderbuffers, GLsizei, GLuint*) \
    F(void, DeleteRenderbuffers, GLsizei, const GLuint*) \
    F(void, BindRenderbuffer, GLenum, GLuint) \
    F(void, RenderbufferStorageMultisample, GLenum, GLsizei, GLenum, GLsizei, GLsizei) \
    F(void, GetRenderbufferParameteriv, GLenum, GLenum, GLint*) \
    F(void, FramebufferRenderbuffer, GLenum, GLenum, GLenum, GLuint) \
    F(void, BlitFramebuffer, GLint, GLint, GLint, GLint, GLint, GLint, GLint, GLint, GLbitfield, GLenum) \
    F(void, FramebufferTexture2D, GLenum, GLenum, GLenum, GLuint, GLint) \
    F(GLenum, CheckFramebufferStatus, GLenum)

#define DF_DECLARE(ret, name, ...) inline ret (APIENTRY *name)(__VA_ARGS__);
DF_GL_API(DF_DECLARE)
#undef DF_DECLARE
inline void load()
{
#define DF_RESOLVE(ret, name, ...) name = address<decltype(name)>("gl" #name);
    DF_GL_API(DF_RESOLVE)
#undef DF_RESOLVE
}
#undef DF_GL_API

inline void check(const char* stage)
{
    if (auto e = glGetError())
        throw Error(std::string(stage) + " failed with OpenGL error " + std::to_string(e));
}

inline GLuint compile(GLenum type, const char* source)
{
    auto shader = CreateShader(type);
    ShaderSource(shader, 1, &source, nullptr);
    CompileShader(shader);
    GLint ok;
    GetShaderiv(shader, compileStatus, &ok);
    if (!ok) {
        char log[4096]{};
        GetShaderInfoLog(shader, sizeof(log), nullptr, log);
        DeleteShader(shader);
        throw Error(std::string("Shader compilation failed\n") + log);
    }
    return shader;
}

inline GLuint program(const char* vertex, const char* fragment)
{
    auto id = CreateProgram();
    for (GLuint shader : {compile(vertexShader, vertex), compile(fragmentShader, fragment)}) {
        AttachShader(id, shader);
        DeleteShader(shader);
    }
    constexpr const char* attributes[] = {"position", "normal", "colour", "polish", "seat",
        "stance", "wardrobe", "look", "watch", "reaction", "pointing", "exchange", "joint"};
    for (unsigned i = 0; i < std::size(attributes); ++i)
        BindAttribLocation(id, i, attributes[i]);
    BindAttribLocation(id, 3, "spacing"); // city program
    LinkProgram(id);
    GLint ok;
    GetProgramiv(id, linkStatus, &ok);
    if (!ok) {
        char log[4096]{};
        GetProgramInfoLog(id, sizeof(log), nullptr, log);
        DeleteProgram(id);
        throw Error(std::string("Shader link failed\n") + log);
    }
    return id;
}

inline void attribute(GLuint index, int components, int stride, int offset)
{
    EnableVertexAttribArray(index);
    VertexAttribPointer(index, components, GL_FLOAT, GL_FALSE, stride * 4,
                        reinterpret_cast<void*>(static_cast<uintptr_t>(offset * 4)));
}
} // namespace df::gl
