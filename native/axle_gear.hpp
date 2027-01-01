#pragma once

#include "assets.hpp"
#include "axle_binding.hpp"

namespace df::graphics::axle_gear {

void augment(std::string& source,bool lit);

coachwork::Axle relative(const Matrix& body,const Matrix& hub,float spin,float glow);

struct Service {
    float lift, load;
    bool exposed;
    static Service at(double phase);
    static bool offHub(double cornerPhase);
};

struct Pose {
    std::array<Matrix,4> displacement;
    std::array<std::array<float,4>,4> brakes;
    explicit Pose(const std::array<coachwork::Axle,4>& axles = coachwork::restAxles());
};

class Shell {
public:
    Shell()=default;
    Shell(const Shell&)=delete;
    Shell& operator=(const Shell&)=delete;
    ~Shell();

    void draw(const Program& shader,const Matrix& body,const Pose& pose,int number,
              bool exposed,int missing,bool lit);

private:
    struct Mesh {
        GLuint vao=0,vbo=0;
        std::array<GLint,5> starts{};
        void load(int layout,bool exposed);
        void draw(int first,int end) const;
    };
    std::array<Mesh,8> meshes;
};

} // namespace df::graphics::axle_gear
