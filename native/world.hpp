#pragma once
#include "assets.hpp"
#include "coachwork.hpp"
#include "weekend.hpp"
#include <span>
#include <optional>

namespace df::personnel {struct Suppression;}
namespace df::graphics {
using Vertex=coachwork::Vertex;
using Vertices=std::vector<Vertex>;

inline Vec unit(Vec v) {return v*(1.f/std::sqrt(std::max(1.e-16f,v.dot(v))));}
inline Vec cross(Vec a,Vec b) {return {a.y*b.z-a.z*b.y,a.z*b.x-a.x*b.z,a.x*b.y-a.y*b.x};}
inline Vec asVec(const coachwork::Point& p) {return {p[0],p[1],p[2]};}
inline coachwork::Point components(Vec v) {return {v.x,v.y,v.z};}
inline Vec transform(const Matrix& m,Vec p) {return m.axis(0)*p.x+m.axis(1)*p.y+m.axis(2)*p.z;}
inline Matrix about(Matrix m,Vec pivot) {m.move(pivot-transform(m,pivot));return m;}

struct Geometry {
    GLuint vao=0,vbo=0,ibo=0;
    GLsizei count=0;
    Geometry()=default;
    Geometry(const Geometry&)=delete;
    Geometry& operator=(const Geometry&)=delete;
    Geometry(Geometry&& other) noexcept;
    Geometry& operator=(Geometry&& other) noexcept;
    ~Geometry();
    void upload(std::span<const Vertex> vertices,bool dynamic=false,std::span<const unsigned> indices={});
    void draw() const;
};
struct Picture:Texture {
    Picture()=default;
    Picture(const Picture&)=delete;
    Picture& operator=(const Picture&)=delete;
    ~Picture(){if (id) glDeleteTextures(1,&id);}
    void bytes(int w,int h,int channels,const unsigned char* data,bool mipmaps=true);
};
struct Land {
    std::shared_ptr<const Circuit> course;
    Terrain terrain;
    Picture grass,coverage,permanent;
    Geometry floor,fixtures;
    struct Sector {
        Vec center;
        float radius;
        int start,count;
        float range;
    };
    std::vector<Sector> sectors,groundTiles;
    void drawGround(const Camera&) const;
    void drawFixtures(const Camera&) const;
    Matrix light;
    int cars=0;
    GLuint shadow=0;
    Land(std::shared_ptr<const Circuit> survey,int entries);
    Land(const Land&)=delete;
    ~Land();
    void shadows(const Program& depth,Vec sun);
    void paint();
    void furnish();
    Picture lettering;
private:
    Vec previousSun{};
};
struct Surface {
    Picture film,deposits;
    bool dirty=false;
    int side=0;
    unsigned last=~0u;
    const Environment* source=nullptr;
    void bind(const Program& scene,const Environment* env,unsigned tick);
    void reset(){source=nullptr;last=~0u;dirty=false;side=0;}
};
struct Fleet {
    struct Cache;
    std::unique_ptr<Cache> cache;
    explicit Fleet(std::filesystem::path data={});
    ~Fleet();
    void pitOutfit(int choice);
    std::optional<Camera> intervention(float aspect,Vec& origin,std::string_view& label) const;
    void pose(Frame frame,const View& view,const Terrain& ground,std::span<Matrix> bases,bool historic);
    void drawAxles(const Program& shader,size_t seat,const Matrix& body,bool lit);
    bool visible(size_t seat) const;
    bool vacant(size_t seat) const;
    const coachwork::Damage& damage(size_t seat) const;
    std::span<const personnel::Suppression> suppression() const;
    bool packedWheel(size_t seat,int corner) const;
    const Matrix& wheel(size_t seat,int corner) const;
    void tread(const Program& shader,size_t seat,int corner) const;
    void draw(const Program& shader,Frame frame,const View& view,std::span<const Matrix> bases,
              const Camera* camera,Vec centre,float span);
};
Camera cameraFor(Frame frame,const View& view,const Terrain& terrain,const Matrix& car,float aspect,bool mirror);
} // namespace df::graphics
