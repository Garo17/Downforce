#pragma once
#include "render.hpp"
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <stdexcept>
#include <string>
#include <type_traits>
#include <vector>

namespace df {

// The pack is a versioned stream of little-endian fixed-width records, then
// size-prefixed shader text, texture data, triangle meshes and font atlases.
struct Reader {
    std::ifstream file;
    explicit Reader(const std::filesystem::path& path) : file(path, std::ios::binary)
    {
        if (!file) throw std::runtime_error("Adelaide.dfpack is missing beside the executable.");
        file.exceptions(std::ios::badbit | std::ios::failbit);
        require(read<std::array<char, 8>>() == std::array{'D','F','8','9','G','L','0','3'});
    }
    static void require(bool ok)
    {
        if (!ok) throw std::runtime_error("Invalid Adelaide.dfpack. Rebuild the native assets.");
    }
    template<class T> T read()
    {
        static_assert(std::is_trivially_copyable_v<T>);
        T value;
        file.read(reinterpret_cast<char*>(&value), sizeof(T));
        return value;
    }
    unsigned count(unsigned limit)
    {
        auto n = read<uint32_t>();
        require(n <= limit);
        return n;
    }
    template<class T> std::vector<T> array(size_t n)
    {
        static_assert(std::is_trivially_copyable_v<T>);
        std::vector<T> v(n);
        if (n) file.read(reinterpret_cast<char*>(v.data()), n * sizeof(T));
        return v;
    }
    auto blob(size_t expected)
    {
        require(count(256u << 20) == expected);
        return array<unsigned char>(expected);
    }
    std::string text()
    {
        auto data = array<char>(count(1 << 20));
        return {data.begin(), data.end()};
    }
};

struct Vec {
    float x, y, z;
    Vec operator+(Vec b) const { return {x+b.x, y+b.y, z+b.z}; }
    Vec operator-(Vec b) const { return {x-b.x, y-b.y, z-b.z}; }
    Vec operator*(float s) const { return {x*s, y*s, z*s}; }
    float dot(Vec b) const { return x*b.x + y*b.y + z*b.z; }
};

// Row major on the CPU, transposed when sent to OpenGL.
struct Matrix {
    float m[4][4] = {{1,0,0,0},{0,1,0,0},{0,0,1,0},{0,0,0,1}};
    Matrix operator*(const Matrix& b) const
    {
        Matrix out;
        for (int i = 0; i < 4; ++i)
            for (int j = 0; j < 4; ++j) {
                float x = 0;
                for (int k = 0; k < 4; ++k) x += m[i][k] * b.m[k][j];
                out.m[i][j] = x;
            }
        return out;
    }
    Vec axis(int i) const { return {m[0][i], m[1][i], m[2][i]}; }
    void move(Vec p) { m[0][3] = p.x; m[1][3] = p.y; m[2][3] = p.z; }
    static Matrix rotate(float heading, float pitch, float roll = 0)
    {
        const float a = cosf(heading), b = sinf(heading), c = cosf(pitch), d = sinf(pitch);
        const float e = cosf(roll), f = sinf(roll);
        return {{{a*c, a*d*f-b*e, a*d*e+b*f, 0}, {b*c, b*d*f+a*e, b*d*e-a*f, 0},
                 {-d, c*f, c*e, 0}, {0,0,0,1}}};
    }
};

struct Terrain {
    unsigned width, height;
    std::vector<float> field;
    float extentX, extentY;
    Terrain() : width(2),height(2),field(4),extentX(1),extentY(1) {}
    explicit Terrain(Reader& in)
    {
        width = in.count(4096);
        height = in.count(4096);
        Reader::require(width >= 2 && height >= 2);
        field = in.array<float>(width * height);
        extentX = in.read<float>();
        extentY = in.read<float>();
        Reader::require(extentX > 0 && extentY > 0);
    }
    float sample(float x, float y) const
    {
        float fx = std::clamp(x / extentX, 0.f, 1.f) * (width-1);
        float fy = std::clamp(y / extentY, 0.f, 1.f) * (height-1);
        unsigned i = std::min(unsigned(fx), width-2), j = std::min(unsigned(fy), height-2);
        auto p = field.data() + j*width + i;
        float u = fx-i, v = fy-j;
        // Use the same diagonal split as the indexed road mesh.
        if (u+v <= 1) return (1-u-v)*p[0] + u*p[1] + v*p[width];
        return (u+v-1)*p[width+1] + (1-u)*p[width] + (1-v)*p[1];
    }
    Matrix chassis(const Car& car) const
    {
        float x = float(car.x), y = float(car.y), heading = float(car.heading);
        float c = cosf(heading), s = sinf(heading);
        auto h = [&](float dx, float dy) { return sample(x+c*dx-s*dy, y+s*dx+c*dy); };
        float fl = h(1.42f,-.72f), fr = h(1.42f,.72f), rl = h(-1.03f,-.72f), rr = h(-1.03f,.72f);
        float pitch = atanf((fl+fr-rl-rr)/4.9f), roll = atanf((fr+rr-fl-rl)/2.88f);
        Matrix m = Matrix::rotate(heading, -pitch, roll);
        m.move({x,y,sample(x,y)});
        return m;
    }
};

struct Camera {
    Vec eye, forward;
    Matrix matrix;
    float rays[9];
    std::array<std::array<float,4>,6> planes;
    float distance(Vec p) const { return (p-eye).dot(forward); }
    Camera()=default;

    Camera(const Matrix& car, Lens lens, float aspect, const Terrain& terrain, bool mirror=false)
    {
        Vec origin = car.axis(3), up = car.axis(2), right = car.axis(1);
        forward = car.axis(0);
        float focal = 1.36f, shift = -.44f, nearClip = .25f;
        if (lens == Lens::cockpit || lens == Lens::rear) {
            bool rear = lens == Lens::rear;
            eye = origin + forward*.1f + up*.84f;
            if (rear) { forward = forward*-1; right = right*-1; }
            nearClip = rear ? .1f : .46f;
            focal = rear ? .78f : .99f;
            shift = mirror ? .2f : rear ? .12f : .324f;
            if (mirror) { up=up*-1; shift=-shift; }
        } else {
            bool aerial = lens == Lens::aerial;
            float distance = aerial ? 47.f : 1280.f*.68f/65;
            float h = atan2f(forward.y,forward.x);
            Vec along{cosf(h),sinf(h),0};
            right = {-along.y,along.x,0};
            auto back = origin - along*distance;
            float angle = aerial ? 1.03f : .2557963f + atanf((terrain.sample(back.x,back.y)-origin.z)/distance);
            forward = {along.x*cosf(angle),along.y*cosf(angle),-sinf(angle)};
            up = {along.x*sinf(angle),along.y*sinf(angle),cosf(angle)};
            eye = origin - forward*distance;
            if (aerial) shift = -.27f;
        }
        project(right,up,focal,aspect,shift,nearClip);
    }
    void project(Vec right,Vec up,float focal,float aspect,float shift,float nearClip)
    {
        // OpenGL presents bottom row first. The old offscreen projection
        // addressed a top-down pygame surface, so invert the vertical axis.
        Vec x = right*focal, y = up*(focal*aspect) + forward*shift;
        auto row = [&](int i, Vec n, float bias = 0) {
            auto& r = matrix.m[i];
            r[0]=n.x; r[1]=n.y; r[2]=n.z; r[3]=bias-n.dot(eye);
        };
        row(0,x); row(1,y); row(2,forward,-2*nearClip); row(3,forward);
        Vec axes[] = {right*(1/focal), up*(1/(focal*aspect)), forward-up*(shift/(focal*aspect))};
        for (int i=0; i<3; ++i) {
            rays[3*i]=axes[i].x; rays[3*i+1]=axes[i].y; rays[3*i+2]=axes[i].z;
            for (int j=0; j<4; ++j) {
                planes[2*i][j]=matrix.m[3][j]+matrix.m[i][j];
                planes[2*i+1][j]=matrix.m[3][j]-matrix.m[i][j];
            }
        }
    }
    bool visible(const std::array<float,6>& box, int count = 6) const
    {
        for (int i=0; i<count; ++i) {
            const auto& p = planes[i];
            if (p[0]*box[p[0]>0 ? 3:0] + p[1]*box[p[1]>0 ? 4:1] +
                p[2]*box[p[2]>0 ? 5:2] + p[3] < 0) return false;
        }
        return true;
    }
    bool sphere(Vec p, float r) const
    {
        return visible({p.x-r,p.y-r,p.z-r,p.x+r,p.y+r,p.z+r});
    }
};
} // namespace df
