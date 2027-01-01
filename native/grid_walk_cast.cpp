#include "grid_walk_internal.hpp"
#include "arrays.hpp"

namespace df::adelaide::grid {
namespace {

constexpr GLenum feedbackBuffer=0x8C8E, interleaved=0x8C8C, rasterizerDiscard=0x8C89;
constexpr GLenum halfFloat=0x140B, dynamicCopy=0x88EA;

constexpr char skinSource[]=R"GLSL(#version 330
layout(location=0) in vec3 vertex;
layout(location=1) in vec3 direction;
layout(location=2) in vec4 material;
layout(location=3) in vec4 weights;
layout(location=4) in uvec4 joints;
layout(location=5) in vec4 strand;
layout(location=6) in vec3 lidPosition;
layout(location=7) in vec3 lidNormal;
layout(location=8) in uint region;
layout(location=9) in vec3 delta0;
layout(location=10) in vec3 change0;
layout(location=11) in vec3 delta1;
layout(location=12) in vec3 change1;
layout(location=13) in vec3 delta2;
layout(location=14) in vec3 change2;

uniform mat4x3 bones[32];
uniform float closure;
uniform vec3 acting[10], follow[5], halfway;
out vec3 position, normal;
out vec4 finish;

void main() {
    mat4x3 skin = weights.x * bones[joints.x] + weights.y * bones[joints.y]
                + weights.z * bones[joints.z] + weights.w * bones[joints.w];
    vec3 w = acting[region];
    if (region == 2u) {
        int i = clamp(int(strand.w), 0, 3);
        w = mix(follow[i], follow[i+1], strand.w - float(i));
    }
    vec3 p = vertex + closure * lidPosition + mat3(delta0, delta1, delta2) * w;
    vec3 n = direction + closure * lidNormal + mat3(change0, change1, change2) * w;
    position = skin * vec4(p, 1.);
    normal = normalize(mat3(skin) * n);
    finish = material;
    if (region == 2u) {
        vec3 t = mat3(skin) * strand.xyz;
        t -= normal * dot(normal, t);
        t *= inversesqrt(max(.0001, dot(t,t)));
        float facing = max(0., dot(normal, halfway));
        float h = dot(t, halfway);
        float high = h - .078 * facing, low = h + .16 * facing;
        finish.rgb += facing * (vec3(.125,.119,.115) * exp(-60.*high*high)
                              + material.rgb * .22 * exp(-18.*low*low));
    }
    gl_Position=vec4(position,1.);
}
)GLSL";

struct Feedback {
    void (APIENTRY *varyings)(GLuint,GLsizei,const char* const*,GLenum);
    void (APIENTRY *bind)(GLenum,GLuint,GLuint);
    void (APIENTRY *begin)(GLenum);
    void (APIENTRY *end)();
    void (APIENTRY *integer)(GLuint,GLint,GLenum,GLsizei,const void*);
    void (APIENTRY *matrices)(GLint,GLsizei,GLboolean,const GLfloat*);
    void (APIENTRY *vectors)(GLint,GLsizei,const GLfloat*);
    Program shader;
    GLint bones=-1, closure=-1, acting=-1, follow=-1, halfway=-1;

    Feedback()
        : varyings(gl::address<decltype(varyings)>("glTransformFeedbackVaryings")),
          bind(gl::address<decltype(bind)>("glBindBufferBase")),
          begin(gl::address<decltype(begin)>("glBeginTransformFeedback")),
          end(gl::address<decltype(end)>("glEndTransformFeedback")),
          integer(gl::address<decltype(integer)>("glVertexAttribIPointer")),
          matrices(gl::address<decltype(matrices)>("glUniformMatrix4x3fv")),
          vectors(gl::address<decltype(vectors)>("glUniform3fv"))
    {
        const GLuint vertex=gl::compile(gl::vertexShader,skinSource);
        shader.id=gl::CreateProgram();
        gl::AttachShader(shader.id,vertex);
        gl::DeleteShader(vertex);
        constexpr const char* names[]{"position","normal","finish"};
        varyings(shader.id,3,names,interleaved);
        gl::LinkProgram(shader.id);
        GLint linked=0;
        gl::GetProgramiv(shader.id,gl::linkStatus,&linked);
        if (!linked) {
            char log[4096]{};
            gl::GetProgramInfoLog(shader.id,sizeof(log),nullptr,log);
            gl::DeleteProgram(shader.id);
            throw std::runtime_error(std::string("Grid cast skin shader: ")+log);
        }
        bones=shader.location("bones"); closure=shader.location("closure");
        acting=shader.location("acting"); follow=shader.location("follow"); halfway=shader.location("halfway");
    }
    ~Feedback() { gl::DeleteProgram(shader.id); }
};

const npz::Array& expect(const npz::Archive& pack, const char* name, std::string_view type,
                         const npz::Shape& shape)
{
    const auto& a=pack.at(name);
    if (a.dtype!=type || a.shape!=shape) throw std::runtime_error(std::string("Invalid grid cast array: ")+name);
    return a;
}

struct Clip {
    std::size_t frames=0,joints=0;
    std::vector<float> skin,blink,acting,cloth,follow;

    explicit Clip(const npz::Archive& pack)
    {
        const auto& bones=pack.at("skin");
        if (bones.shape.size()!=4 || bones.shape[0]<2 || bones.shape[0]>2400 ||
            bones.shape[1]==0 || bones.shape[1]>32 || bones.shape[2]!=4 || bones.shape[3]!=3)
            throw std::runtime_error("Invalid grid cast clip.");
        frames=bones.shape[0]; joints=bones.shape[1];
        skin=bones.values<float>();
        blink=pack.at("lids").values<float>({frames});
        acting=pack.at("acting").values<float>({frames,3,3});
        cloth=pack.at("cloth").values<float>({frames,7,3});
        follow=pack.at("follow").values<float>({frames,5,3});
    }

    void send(const Feedback& feedback,double now,Vec half) const
    {
        const double f=std::clamp(now*24,0.,double(frames-1));
        const std::size_t a=std::size_t(f),b=std::min(a+1,frames-1);
        const float t=float(f-double(a));
        const auto mix=[&](std::span<float> out, const std::vector<float>& source) {
            const std::size_t n=out.size();
            for (std::size_t i=0;i<n;++i) out[i]=std::lerp(source[a*n+i],source[b*n+i],t);
        };
        std::array<float,32*12> matrices{};
        std::array<float,30> expressions;
        std::array<float,15> hair;
        mix(std::span(matrices).first(joints*12),skin);
        mix(std::span(expressions).first(9),acting);
        mix(std::span(expressions).subspan(9),cloth);
        mix(hair,follow);
        feedback.matrices(feedback.bones,GLsizei(joints),GL_FALSE,matrices.data());
        gl::Uniform1f(feedback.closure,std::lerp(blink[a],blink[b],t));
        feedback.vectors(feedback.acting,10,expressions.data());
        feedback.vectors(feedback.follow,5,hair.data());
        gl::Uniform3f(feedback.halfway,half.x,half.y,half.z);
    }
};

struct Actor {
    Geometry deformed;
    Clip clip;
    GLsizei count=0;
    GLuint input=0;
    std::array<GLuint,7> buffers{};

    Actor(const npz::Archive& a,const Feedback& feedback) : clip(a)
    {
        const auto& position=a.at("vertices");
        const auto& faces=a.at("indices");
        if (position.shape.size()!=2 || position.shape[1]!=10 || position.shape[0]==0 ||
            position.shape[0]>300'000 || position.dtype!="<f4" || faces.shape.size()!=2 ||
            faces.shape[1]!=3 || faces.shape[0]==0 || faces.shape[0]>1'000'000)
            throw std::runtime_error("Invalid grid cast mesh.");
        const std::size_t n=position.shape[0];
        const auto indices=faces.values<unsigned>();
        const auto& weights=expect(a,"weights","<f4",{n,4});
        const auto& joints=expect(a,"joints","|u1",{n,4});
        const auto& strand=expect(a,"strand","<f2",{n,4});
        const auto& blink=expect(a,"blink","<f4",{n,6});
        const auto& groups=expect(a,"group","|u1",{n});
        const auto& morph=expect(a,"morph","<f2",{n,3,6});
        if (std::ranges::max(indices)>=n || std::ranges::max(joints.bytes)>=clip.joints ||
            std::ranges::max(groups.bytes)>=10)
            throw std::runtime_error("Grid cast mesh references missing data.");

        count=GLsizei(n);
        gl::GenVertexArrays(1,&deformed.vao);
        gl::GenBuffers(1,&deformed.vbo);
        gl::GenBuffers(1,&deformed.ibo);
        gl::BindVertexArray(deformed.vao);
        gl::BindBuffer(gl::arrayBuffer,deformed.vbo);
        gl::BufferData(gl::arrayBuffer,position.bytes.size(),nullptr,dynamicCopy);
        gl::attribute(0,3,10,0); gl::attribute(1,3,10,3); gl::attribute(2,3,10,6); gl::attribute(3,1,10,9);
        gl::BindBuffer(gl::elements,deformed.ibo);
        gl::BufferData(gl::elements,indices.size()*sizeof(unsigned),indices.data(),gl::staticDraw);
        deformed.count=GLsizei(indices.size());

        gl::GenVertexArrays(1,&input);
        gl::BindVertexArray(input);
        gl::GenBuffers(GLsizei(buffers.size()),buffers.data());
        const auto upload=[&](std::size_t i,const npz::Array& array) {
            gl::BindBuffer(gl::arrayBuffer,buffers[i]);
            gl::BufferData(gl::arrayBuffer,array.bytes.size(),array.bytes.data(),gl::staticDraw);
        };
        const auto compact=[](GLuint i,GLint components,GLsizei stride,std::uintptr_t offset) {
            gl::EnableVertexAttribArray(i);
            gl::VertexAttribPointer(i,components,halfFloat,GL_FALSE,stride,reinterpret_cast<const void*>(offset));
        };
        upload(0,position);
        gl::attribute(0,3,10,0); gl::attribute(1,3,10,3); gl::attribute(2,4,10,6);
        upload(1,weights);
        gl::attribute(3,4,4,0);
        upload(2,joints);
        gl::EnableVertexAttribArray(4);
        feedback.integer(4,4,GL_UNSIGNED_BYTE,4,nullptr);
        upload(3,strand);
        compact(5,4,8,0);
        upload(4,blink);
        gl::attribute(6,3,6,0); gl::attribute(7,3,6,3);
        upload(5,groups);
        gl::EnableVertexAttribArray(8);
        feedback.integer(8,1,GL_UNSIGNED_BYTE,1,nullptr);
        upload(6,morph);
        for (unsigned i=0;i<6;++i) compact(9+i,3,36,6*i);
    }
    ~Actor()
    {
        if (input) gl::DeleteVertexArrays(1,&input);
        gl::DeleteBuffers(GLsizei(buffers.size()),buffers.data());
    }

    void deform(const Feedback& feedback,double now,Vec half) const
    {
        clip.send(feedback,now,half);
        gl::BindVertexArray(input);
        feedback.bind(feedbackBuffer,0,deformed.vbo);
        feedback.begin(GL_POINTS);
        glDrawArrays(GL_POINTS,0,count);
        feedback.end();
        feedback.bind(feedbackBuffer,0,0);
    }
};

} // namespace

struct Cast::Data {
    std::filesystem::path assets;
    std::unique_ptr<Feedback> skin;
    std::array<std::unique_ptr<Actor>,std::size(presenters)> actors;

    explicit Data(const std::filesystem::path& path) : assets(path) {}

    void load()
    {
        if (skin) return;
        auto feedback=std::make_unique<Feedback>();
        decltype(actors) meshes;
        for (std::size_t i=0;i<meshes.size();++i) {
            const auto file=assets/("grid_"+std::string(presenters[i].name)+".npz");
            meshes[i]=std::make_unique<Actor>(npz::read(file),*feedback);
        }
        gl::check("Grid cast upload");
        actors=std::move(meshes);
        skin=std::move(feedback);
    }
};

Cast::Cast(const std::filesystem::path& assets) : data(std::make_unique<Data>(assets)) {}
Cast::~Cast()=default;

void Cast::pose(const Car& car,double seconds,const Terrain& ground,const Camera& camera,Vec sun,
                std::vector<Instance>& figures)
{
    data->load();
    const Vec halfway=graphics::unit(graphics::unit(sun)-camera.forward);
    const auto c=float(std::cos(car.heading)),s=float(std::sin(car.heading));
    auto& skin=*data->skin;
    skin.shader.use();
    glEnable(rasterizerDiscard);
    for (std::size_t i=0;i<std::size(presenters);++i) {
        const auto& actor=presenters[i];
        const double t=std::max(0.,seconds-actor.delay);
        const float turn=float(std::clamp((t-6.)/.84,0.,1.));
        const float heading=float(car.heading)+std::lerp(actor.initial,actor.exit,turn*turn*(3-2*turn));
        const float ca=std::cos(heading),sa=std::sin(heading);
        const float x=float(car.x)+c*actor.front-s*actor.side,y=float(car.y)+s*actor.front+c*actor.side;
        const float dx=(ground.sample(x+1,y)-ground.sample(x-1,y))*.5f;
        const float dy=(ground.sample(x,y+1)-ground.sample(x,y-1))*.5f;
        const Matrix model{{{sa,-ca,-dx,x},{-ca,-sa,-dy,y},
                            {sa*dx-ca*dy,-ca*dx-sa*dy,1,ground.sample(x,y)},{0,0,0,1}}};
        const Vec half{model.axis(0).dot(halfway),model.axis(1).dot(halfway),model.axis(2).dot(halfway)};
        const auto& rig=*data->actors[i];
        rig.deform(skin,t,half);
        figures.push_back({&rig.deformed,model});
    }
    glDisable(rasterizerDiscard);
    gl::check("Grid cast pose");
}

} // namespace df::adelaide::grid
