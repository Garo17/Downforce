#pragma once

#include "world.hpp"

namespace df::graphics::adelaide_driver {
class Films {
public:
    static constexpr int rows=7,columns=33;
    using Sheet=std::array<Vertex,rows*columns>;
    Films();
    ~Films();
    Films(const Films&)=delete;
    Films& operator=(const Films&)=delete;
    static Sheet sheet(int shell);
    static Sheet peel(const Sheet& fitted,int shell,float phase);
    void draw(Frame race,const View& view,const Camera& camera,const Fleet& fleet,
              std::span<const Matrix> chassis,float brightness,bool historic);
    void cockpit(const Car& car,float brightness,GLuint emptyVao);

private:
    Program world,screen;
    Picture marks;
    std::array<Sheet,3> fit;
    Geometry fixed[3],moving;
    std::array<unsigned,(rows-1)*(columns-1)*6> order{};
};
} // namespace df::graphics::adelaide_driver
