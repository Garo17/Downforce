#include "export_baking.hpp"

#ifdef _WIN32
#include "assets.hpp"

namespace df::asset_export {
namespace {
using namespace gl;
using graphics::Program;
constexpr GLenum colorAttachment = 0x8CE0;

class Context {
    HWND window_{};
    HDC dc_{};
    HGLRC context_{};
    HGLRC previous_ = wglGetCurrentContext();
    HDC previousDc_ = wglGetCurrentDC();

    void close() noexcept
    {
        wglMakeCurrent(previousDc_, previous_);
        if (context_) wglDeleteContext(context_);
        if (dc_) ReleaseDC(window_, dc_);
        if (window_) DestroyWindow(window_);
    }
public:
    Context()
    {
        try {
            window_ = CreateWindowExW(0, L"STATIC", L"", WS_POPUP, 0, 0, 32, 32,
                                      nullptr, nullptr, GetModuleHandleW(nullptr), nullptr);
            if (!window_ || !(dc_ = GetDC(window_))) throw std::runtime_error("Cannot create offscreen OpenGL context.");
            PIXELFORMATDESCRIPTOR descriptor{};
            descriptor.nSize = sizeof(descriptor);
            descriptor.nVersion = 1;
            descriptor.dwFlags = PFD_DRAW_TO_WINDOW | PFD_SUPPORT_OPENGL;
            descriptor.iPixelType = PFD_TYPE_RGBA;
            descriptor.cColorBits = 32;
            descriptor.cDepthBits = 24;
            const auto format = ChoosePixelFormat(dc_, &descriptor);
            if (!format || !SetPixelFormat(dc_, format, &descriptor) ||
                !(context_ = wglCreateContext(dc_)) || !wglMakeCurrent(dc_, context_))
                throw std::runtime_error("Cannot establish the asset baker pixel format.");
            using Create = HGLRC (WINAPI*)(HDC, HGLRC, const int*);
            const auto create = address<Create>("wglCreateContextAttribsARB");
            constexpr int core[] = {0x2091,3,0x2092,3,0x9126,1,0};
            auto context = create(dc_, nullptr, core);
            if (!context || !wglMakeCurrent(dc_, context)) {
                if (context) wglDeleteContext(context);
                throw std::runtime_error("Adelaide asset baking requires OpenGL 3.3 core.");
            }
            wglDeleteContext(context_);
            context_ = context;
            gl::load();
            glPixelStorei(GL_PACK_ALIGNMENT, 1);
            glPixelStorei(GL_UNPACK_ALIGNMENT, 1);
        } catch (...) {
            close();
            throw;
        }
    }
    Context(const Context&) = delete;
    Context& operator=(const Context&) = delete;
    ~Context() { close(); }
};

class Surface {
    GLuint fbo_{}, depth_{}, color_{};
    int columns_, rows_;
    GLenum format_;
public:
    Surface(int width, int height, GLenum format, GLint storage) : columns_(width), rows_(height), format_(format)
    {
        ActiveTexture(texture0 + 16);
        GenFramebuffers(1, &fbo_);
        BindFramebuffer(framebuffer, fbo_);
        glGenTextures(1, &depth_);
        glBindTexture(GL_TEXTURE_2D, depth_);
        glTexImage2D(GL_TEXTURE_2D, 0, depth24, width, height, 0, GL_DEPTH_COMPONENT, GL_FLOAT, nullptr);
        FramebufferTexture2D(framebuffer, depthAttachment, GL_TEXTURE_2D, depth_, 0);
        glGenTextures(1, &color_);
        glBindTexture(GL_TEXTURE_2D, color_);
        glTexImage2D(GL_TEXTURE_2D, 0, storage, width, height, 0, format, GL_UNSIGNED_BYTE, nullptr);
        FramebufferTexture2D(framebuffer, colorAttachment, GL_TEXTURE_2D, color_, 0);
        glDrawBuffer(colorAttachment);
        glReadBuffer(colorAttachment);
        if (CheckFramebufferStatus(framebuffer) != complete)
            throw std::runtime_error("Cannot allocate Adelaide baking framebuffer.");
        glViewport(0, 0, width, height);
        glDisable(GL_BLEND);
        glDisable(GL_DITHER);
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LESS);
        glClearDepth(1);
        glClearColor(0, 0, 0, 0);
        glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
        check("Initialise shadow or reflection framebuffer");
    }
    Texture pixels(bool repeat = false) const
    {
        const unsigned channels = format_ == GL_RGBA ? 4 : 1;
        Texture result{unsigned(columns_), unsigned(rows_), 1, channels, false, repeat, repeat, repeat,
                       std::vector<Byte>(std::size_t(columns_) * rows_ * channels)};
        glReadPixels(0, 0, columns_, rows_, format_, GL_UNSIGNED_BYTE, result.pixels.data());
        check("Read baked scenery colour");
        return result;
    }
    Texture depth() const
    {
        Texture result{unsigned(columns_), unsigned(rows_), 1, 1, true, false, false, false,
                       std::vector<Byte>(std::size_t(columns_) * rows_ * sizeof(float))};
        glReadPixels(0, 0, columns_, rows_, GL_DEPTH_COMPONENT, GL_FLOAT, result.pixels.data());
        check("Read baked scenery depth");
        return result;
    }
};

void upload(const Texture& input, int unit)
{
    graphics::Texture texture;
    if (input.layers > 1) texture.target = arrayTexture;
    texture.create();
    texture.bind(unit);
    constexpr GLenum format[]{0, GL_RED, 0x8227, GL_RGB, GL_RGBA};
    constexpr GLint storage[]{0, 0x8229, 0x822B, GL_RGB8, GL_RGBA8};
    if (input.layers > 1) {
        TexImage3D(texture.target, 0, storage[input.channels], input.width, input.height, input.layers, 0,
                   format[input.channels], GL_UNSIGNED_BYTE, input.pixels.data());
    } else {
        glTexImage2D(texture.target, 0, storage[input.channels], input.width, input.height, 0,
                     format[input.channels], GL_UNSIGNED_BYTE, input.pixels.data());
    }
    graphics::setFilter(texture.target, input.repeatX, input.repeatY, input.mips);
}

Matrix probeCamera(std::array<float, 3> placement, unsigned face)
{
    constexpr float scale = 44.f / 48;
    constexpr double nearPlane = .35, farPlane = 100.;
    constexpr float perspective = float((farPlane + nearPlane) / (farPlane - nearPlane));
    constexpr Vec directions[][3]{
        {{1,0,0},{0,1,0},{0,0,1}}, {{-1,0,0},{0,-1,0},{0,0,1}},
        {{0,1,0},{-1,0,0},{0,0,1}}, {{0,-1,0},{1,0,0},{0,0,1}},
        {{0,0,1},{1,0,0},{0,1,0}}
    };
    const auto* axis = directions[face];
    const Vec position{placement[0], placement[1], placement[2]};
    const Vec rows[]{axis[1] * scale, axis[2] * scale, axis[0] * perspective, axis[0]};
    Matrix camera;
    for (int i = 0; i < 4; ++i) {
        const auto n = rows[i];
        camera.m[i][0] = n.x;
        camera.m[i][1] = n.y;
        camera.m[i][2] = n.z;
        camera.m[i][3] = -n.dot(position);
    }
    camera.m[2][3] -= float(2 * nearPlane * farPlane / (farPlane - nearPlane));
    return camera;
}

class Visible {
    std::vector<bool> visible_;
public:
    explicit Visible(std::size_t count) : visible_(count) {}
    void draw(const Mesh& mesh, const Matrix& camera)
    {
        std::array<std::array<float, 4>, 6> planes{};
        for (unsigned i = 0; i < 3; ++i) for (unsigned j = 0; j < 4; ++j) {
            planes[i][j] = camera.m[3][j] + camera.m[i][j];
            planes[i + 3][j] = camera.m[3][j] - camera.m[i][j];
        }
        for (std::size_t i = 0; i < mesh.bounds.size(); ++i) {
            const auto& box = mesh.bounds[i];
            visible_[i] = std::ranges::all_of(planes, [&](auto p) {
                return p[0] * box[p[0] < 0 ? 0 : 3] + p[1] * box[p[1] < 0 ? 1 : 4] +
                       p[2] * box[p[2] < 0 ? 2 : 5] >= -p[3];
            });
        }
        std::size_t first = 0;
        while (first < visible_.size()) {
            if (!visible_[first]) { ++first; continue; }
            auto end = first + 1;
            while (end < visible_.size()) {
                if (visible_[end]) ++end;
                else if (end + 1 < visible_.size() && visible_[end + 1]) end += 2;
                else break;
            }
            glDrawArrays(GL_TRIANGLES, mesh.starts[first], mesh.starts[end] - mesh.starts[first]);
            first = end;
        }
    }
};
} // namespace

SceneLighting bakeLighting(const Course& course, const Mesh& scenery, const Texture& signs,
                           const Texture& sprays, const Texture& noise)
{
    if (scenery.stride != 10 || scenery.bounds.empty() || !scenery.indices.empty())
        throw std::runtime_error("Scenery bake requires bounded world-space triangles.");
    Context context;
    auto sunSources = treeShaders();
    auto sceneSources = sceneShaders();
    const Program shadow{program(sunSources[0].data(), sunSources[1].data())};
    const Program world{program(sceneSources[0].data(), sceneSources[1].data())};
    GLuint vao, buffer;
    GenVertexArrays(1, &vao);
    BindVertexArray(vao);
    GenBuffers(1, &buffer);
    BindBuffer(arrayBuffer, buffer);
    BufferData(arrayBuffer, scenery.vertices.size() * sizeof(float), scenery.vertices.data(), staticDraw);
    attribute(0, 3, 10, 0);
    attribute(1, 3, 10, 3);
    attribute(2, 3, 10, 6);
    attribute(3, 1, 10, 9);
    upload(signs, 7);
    upload(sprays, 11);
    upload(noise, 8);
    SceneLighting result;
    {
        const Surface target(4096, 2560, GL_RED, 0x8229);
        shadow.use();
        shadow.set("sprays", 11);
        UniformMatrix4fv(shadow.location("camera"), 1, GL_FALSE, course.sunMatrix.data());
        glDrawArrays(GL_TRIANGLES, 0, GLsizei(scenery.vertices.size() / scenery.stride));
        result.depth = target.depth();
        result.canopy = target.pixels();
    }
    {
        constexpr int faceSize = 48, columns = 12;
        const int rows = (int(course.probeOrigins.size()) + columns - 1) / columns;
        const Surface target(5 * columns * faceSize, rows * faceSize, GL_RGBA, GL_RGBA8);
        world.use();
        constexpr const char* samplers[] = {"grass", "permanent", "moving", "coverage", "film", "reflection",
            "rubber", "posters", "turbulence", "surrounds", "paving", "sprays", "decals", "canopy", "deposits", "fan_flags"};
        for (int i = 0; i < 16; ++i) world.set(samplers[i], i);
        world.set("adelaide", 1);
        world.set("has_canopy", 1);
        world.set("surface", 3);
        world.set("model", Matrix{});
        Uniform4f(world.location("plane"), 0, 0, 0, 1);
        Uniform2f(world.location("extent"), course.extent[0], course.extent[1]);
        Visible visible(scenery.bounds.size());
        for (unsigned face = 0; face < 5; ++face) {
            for (std::size_t i = 0; i < course.probeOrigins.size(); ++i) {
                const int row = int(i) / columns, column = int(i) % columns;
                const auto camera = probeCamera(course.probeOrigins[i], face);
                glViewport((column * 5 + face) * faceSize, row * faceSize, faceSize, faceSize);
                world.set("camera", camera);
                visible.draw(scenery, camera);
            }
        }
        result.reflections = target.pixels(true);
    }
    BindFramebuffer(framebuffer, 0);
    return result;
}
} // namespace df::asset_export
#else
namespace df::asset_export {
SceneLighting bakeLighting(const Course&, const Mesh&, const Texture&, const Texture&, const Texture&)
{
    throw std::runtime_error("Adelaide asset baking requires a native Windows OpenGL context.");
}
}
#endif
