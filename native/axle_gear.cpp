#include "axle_gear.hpp"
#include "pit_crew.hpp"
#include "world.hpp"

namespace df::graphics::axle_gear {
namespace {

void replace(std::string& source,std::string_view anchor,std::string_view code)
{
    const auto where=source.find(anchor);
    if (where==std::string::npos) throw std::runtime_error("Missing suspension anchor in the Adelaide vertex shader.");
    source.replace(where,anchor.size(),code);
}

} // namespace

void augment(std::string& source,bool lit)
{
    replace(source,"vec4 placeVertex(mat4 model, inout vec3 axis) {",R"glsl(
layout(location=13) in vec4 axleAnchor;
layout(location=14) in vec3 axleVertex;
uniform bool axleGeometry;
uniform mat4 axleMotion[4];

vec4 placeVertex(mat4 model, inout vec3 axis) {
    if (axleGeometry) {
        mat4 motion = axleMotion[int(axleVertex.x)];
        axis += axleVertex.y * (mat3(motion) * axis);
        vec3 local = position + (motion * axleAnchor).xyz;
        return vec4((model * vec4(local,1.)).xyz,1.);
    }
)glsl");
    if (!lit) return;
    replace(source,"void main() {",R"glsl(
uniform vec4 axleBrakes[4];

void main() {
)glsl");
    replace(source,"rotor = vec4(polish-8.,colour.xz,3.+colour.y);",R"glsl(
        if (axleGeometry) {
            vec4 brake = axleBrakes[int(axleVertex.x)];
            vec2 coordinates = mat2(brake.x,brake.y,-brake.y,brake.x) * colour.xz;
            rotor = vec4(brake.z,coordinates,3.+colour.y);
        } else rotor = vec4(polish-8.,colour.xz,3.+colour.y);
)glsl");
    replace(source,"brakeMaterial(position, normal, polish, model[3].w);",R"glsl(
        brakeMaterial(position, normal, polish, model[3].w);
        if (axleGeometry) {
            float heat = axleBrakes[int(axleVertex.x)].z;
            paint += vec3(.53,.105,.014) * (heat*heat*axleVertex.z);
        }
)glsl");
}

coachwork::Axle relative(const Matrix& body,const Matrix& hub,float spin,float glow)
{
    auto local=[&](Vec p) {return coachwork::Point{p.dot(body.axis(0)),p.dot(body.axis(1)),p.dot(body.axis(2))};};
    coachwork::Axle axle;
    axle.translation=local(hub.axis(3)-body.axis(3));
    for (int col=0;col<3;++col) axle.axes[col]=local(hub.axis(col));
    axle.spin=spin;
    axle.brakeGlow=std::clamp(glow,0.f,1.f);
    return axle;
}

Service Service::at(double phase)
{
    const auto raised=ServiceSchedule::liftFraction(phase);
    return {float(.055*raised),float(1-raised),phase>=0};
}

bool Service::offHub(double cornerPhase)
{
    // Match the apron crew's handoff of the outgoing and incoming wheels.
    return cornerPhase>=.235 && cornerPhase<.75;
}

Pose::Pose(const std::array<coachwork::Axle,4>& axles)
{
    static const auto rest=coachwork::restAxles();
    for (std::size_t i=0;i<axles.size();++i) {
        const auto& axle=axles[i];
        auto& matrix=displacement[i].m;
        for (std::size_t row=0;row<3;++row) {
            for (std::size_t col=0;col<3;++col)
                matrix[row][col]=axle.axes[col][row]-float(row==col);
            matrix[row][3]=axle.translation[row]-rest[i].translation[row];
        }
        brakes[i]={std::cos(axle.spin),std::sin(axle.spin),axle.brakeGlow,0};
    }
}

Shell::~Shell()
{
    for (const auto& mesh:meshes) {
        if (mesh.vao) DeleteVertexArrays(1,&mesh.vao);
        if (mesh.vbo) DeleteBuffers(1,&mesh.vbo);
    }
}

void Shell::Mesh::load(int layout,bool exposed)
{
    using Source=coachwork::AxleVertex;
    static_assert(sizeof(Source)==17*sizeof(float));
    std::vector<Source> vertices;
    const auto corners=coachwork::df89Bindings(layout,exposed);
    for (std::size_t i=0;i<corners.size();++i) {
        vertices.insert(vertices.end(),corners[i].begin(),corners[i].end());
        starts[i+1]=GLint(vertices.size());
    }
    GenVertexArrays(1,&vao);
    GenBuffers(1,&vbo);
    BindVertexArray(vao);
    BindBuffer(arrayBuffer,vbo);
    BufferData(arrayBuffer,vertices.size()*sizeof(Source),vertices.data(),staticDraw);
    attribute(0,3,17,0);attribute(1,3,17,3);attribute(2,3,17,6);attribute(3,1,17,9);
    attribute(13,4,17,10);attribute(14,3,17,14);
}

void Shell::Mesh::draw(int first,int end) const
{
    if (first==end) return;
    BindVertexArray(vao);
    glDrawArrays(GL_TRIANGLES,starts[first],starts[end]-starts[first]);
}

void Shell::draw(const Program& shader,const Matrix& body,const Pose& pose,int number,
                 bool exposed,int missing,bool lit)
{
    const int layout=coachwork::df89Layout(number);
    auto get=[&](bool open)->const Mesh& {
        auto& mesh=meshes[layout+4*int(open)];
        if (!mesh.vao) mesh.load(layout,open);
        return mesh;
    };
    shader.set("model",body);
    const auto on=shader.location("axleGeometry");
    Uniform1i(on,1);
    UniformMatrix4fv(shader.location("axleMotion[0]"),4,GL_TRUE,pose.displacement[0].m[0]);
    if (lit) {
        shader.set("carFinish",1);
        Uniform4fv(shader.location("axleBrakes[0]"),4,pose.brakes[0].data());
    }
    const auto& shell=get(exposed);
    if (exposed || missing<0) shell.draw(0,4);
    else {
        shell.draw(0,missing);
        get(true).draw(missing,missing+1);
        shell.draw(missing+1,4);
    }
    Uniform1i(on,0);
}

} // namespace df::graphics::axle_gear
