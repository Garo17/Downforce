#pragma once

#include "adelaide_driver_helmet.hpp"
#include "adelaide_driver_view.hpp"
#include "arrays.hpp"

namespace df::graphics::adelaide_driver {

inline Matrix transpose(Matrix m)
{
    for (int i=0;i<4;++i) for (int j=i+1;j<4;++j) std::swap(m.m[i][j],m.m[j][i]);
    return m;
}

inline Matrix armFrame(Vec from,Vec to)
{
    const auto [x,y,z]=to-from;
    return Matrix::rotate(0,std::atan2(-z,x))*Matrix::rotate(std::atan2(y,std::hypot(x,z)),0);
}

class Sigma {
    enum Bone : unsigned {
        fixed, upperLeft, lowerLeft, handLeft, upperRight, lowerRight, handRight,
        bobLeft, bobRight, lockLeft, lockRight, nape, fringe, crownFirst, crownSecond, bones
    };
    static constexpr std::array<std::string_view,bones> names{
        "fixed","upper_arm.L","forearm.L","hand.L","upper_arm.R","forearm.R","hand.R",
        "hair.bob.L","hair.bob.R","hair.lock.L","hair.lock.R","hair.nape","hair.fringe",
        "hair.crown.01","hair.crown.02"
    };
    std::array<Vec,bones> pivots;
    std::array<Matrix,2> upperBind,lowerBind;
    std::array<std::array<float,2>,2> lengths;
    GLuint sourceArray=0, poseArray=0, sourceBuffer=0, poseBuffer=0, indexBuffer=0;
    GLuint skinProgram=0;
    GLint boneUniform=-1;
    GLsizei vertexCount=0, faceEnd=0, bodyStart=0, indexCount=0;
    using FeedbackVaryings=void(APIENTRY*)(GLuint,GLsizei,const char* const*,GLenum);
    using BindBufferBase=void(APIENTRY*)(GLenum,GLuint,GLuint);
    using BeginFeedback=void(APIENTRY*)(GLenum);
    using EndFeedback=void(APIENTRY*)();
    BindBufferBase bindBufferBase=nullptr;
    BeginFeedback beginFeedback=nullptr;
    EndFeedback endFeedback=nullptr;
    Geometry shell,shield;

    static GLuint skinShader()
    {
        constexpr char source[]=R"GLSL(#version 330
layout(location=0) in vec3 vertex;
layout(location=1) in vec3 direction;
layout(location=2) in vec2 uv;
layout(location=3) in vec4 weights;
layout(location=4) in vec4 joints;
uniform mat4 bones[15];
out vec3 position, normal;
out vec4 material;
void main() {
    mat4 skin = weights.x*bones[int(joints.x)] + weights.y*bones[int(joints.y)]
              + weights.z*bones[int(joints.z)] + weights.w*bones[int(joints.w)];
    position = (skin*vec4(vertex,1.)).xyz;
    normal = normalize(mat3(skin)*direction);
    material = vec4(uv,0.,2.);
    gl_Position = vec4(0.,0.,0.,1.);
}
)GLSL";
        const GLuint program=CreateProgram(),shader=compile(vertexShader,source);
        AttachShader(program,shader);
        DeleteShader(shader);
        const char* varyings[]={"position","normal","material"};
        address<FeedbackVaryings>("glTransformFeedbackVaryings")(program,3,varyings,0x8C8C);
        LinkProgram(program);
        GLint linked=0;
        GetProgramiv(program,linkStatus,&linked);
        if (!linked) {
            char log[4096]{};
            GetProgramInfoLog(program,sizeof(log),nullptr,log);
            DeleteProgram(program);
            throw std::runtime_error(std::string("Cannot link seated driver skinning. ")+log);
        }
        return program;
    }

    void arm(std::array<Matrix,bones>& pose,unsigned index,float angle,const adelaide::ShiftMotion& shift,
             int gear,Gesture action) const
    {
        const auto upper=index==0 ? upperLeft:upperRight;
        const unsigned lower=upper+1,hand=upper+2;
        const int side=index==0 ? -1:1;
        const float shiftReach=side>0 ? shift.reach():0;
        const bool signal=side<0 && action.weight>0;
        if (!angle && !shiftReach && !signal) return;
        Matrix grip=wheelTurn(angle);
        const Vec a=pivots[upper],b=pivots[lower],c=pivots[hand];
        Vec pole=b-a;
        float reach=1-std::cos(std::max(0.f,side*angle));
        if (shiftReach) {
            const Vec rimGrip{.370f,.125f,.577f};
            const Vec onRim=transform(grip,rimGrip)+grip.axis(3);
            const Vec knob{.304f+.022f*shift.lever(gear),.147f,.525f};
            const Vec contact=onRim+(knob-onRim)*shiftReach-Vec{.18f*shiftReach*(1-shiftReach),0,0};
            grip=Matrix::rotate(.32f*shiftReach,.26f*shiftReach)*wheelTurn(angle*(1-shiftReach));
            grip.move(contact-transform(grip,rimGrip));
            reach*=1-shiftReach;
            pole=pole+(Vec{0,.025f,-.120f}-pole)*shiftReach;
        }
        const auto [first,second]=lengths[index];
        if (signal) {
            grip=action.kind==Gesture::peel ? tearoffHand(grip,{.387f,-.116f,.603f},action)
                                           : raisedHand(grip,c,action,a,first+second);
            pole=pole+Vec{-.04f,-.16f,.04f}*action.weight;
            reach*=1-action.weight;
        }
        const Vec shoulder=a+Vec{.050f,0,-.024f}*reach,wrist=transform(grip,c)+grip.axis(3);
        const Vec elbow=elbowFor(shoulder,wrist,first,second,pole);
        pose[hand]=grip;
        pose[upper]=armFrame(shoulder,elbow)*upperBind[index];
        pose[lower]=armFrame(elbow,wrist)*lowerBind[index];
        pose[upper].move(shoulder-transform(pose[upper],a));
        pose[lower].move(elbow-transform(pose[lower],b));
    }

    void hair(std::array<Matrix,bones>& pose,double speed,double seconds) const
    {
        const double pressure=speed*speed,wind=pressure/(pressure+26*26);
        const double gust=wind*(1+.08*std::sin(12.4*seconds)+.05*std::sin(29.1*seconds));
        auto bend=[&](Bone joint,double pitch,double roll,double lift=0.) {
            auto turn=about(Matrix::rotate(0,float(pitch),float(roll)),pivots[joint]);
            turn.m[2][3]+=float(lift);
            pose[joint]=turn;
        };
        for (const int side:{-1,1}) {
            const double ripple=wind*std::sin(34*seconds+side*1.2);
            const double flutter=wind*std::sin(46*seconds-side*.8);
            bend(side<0 ? bobLeft:bobRight,.89*gust+.11*ripple,side*(.29*gust+.09*flutter));
            bend(side<0 ? lockLeft:lockRight,.82*gust+.13*flutter,side*(.46*gust+.09*ripple));
        }
        bend(nape,.71*gust+.08*wind*std::sin(37*seconds),.12*wind*std::sin(22*seconds),.021*gust);
        bend(fringe,-.11*wind,.14*gust,.024*gust+.004*wind*std::sin(41*seconds));
        bend(crownFirst,-1.05*gust,.24*wind*std::sin(39*seconds));
        bend(crownSecond,-.58*gust,.22*wind*std::sin(32*seconds));
    }

    void draw(GLsizei begin,GLsizei end) const
    {
        BindVertexArray(poseArray);
        glDrawElements(GL_TRIANGLES,end-begin,GL_UNSIGNED_SHORT,
                       reinterpret_cast<const void*>(std::size_t(begin)*sizeof(std::uint16_t)));
    }
public:
    Sigma()=default;
    Sigma(const Sigma&)=delete;
    Sigma& operator=(const Sigma&)=delete;
    ~Sigma()
    {
        const GLuint arrays[]={sourceArray,poseArray},buffers[]={sourceBuffer,poseBuffer,indexBuffer};
        if (sourceArray) DeleteVertexArrays(2,arrays);
        if (sourceBuffer) DeleteBuffers(3,buffers);
        if (skinProgram) DeleteProgram(skinProgram);
    }

    bool load(const std::filesystem::path& assetPack)
    {
        auto directory=std::filesystem::absolute(assetPack).parent_path();
        auto path=directory/"data"/"sigma_1989.npz";
        // Existing development packs predate the packaged companion file.
        if (!std::filesystem::is_regular_file(path)) {
            for (;;) {
                path=directory/"downforce"/"data"/"sigma_1989.npz";
                if (std::filesystem::is_regular_file(path)) break;
                auto parent=directory.parent_path();
                if (parent==directory || parent.empty()) return false;
                directory=std::move(parent);
            }
        }
        const auto model=npz::read(path);
        const auto& rigNames=model.at("names");
        const auto verify=[](bool condition) {
            if (!condition) throw std::runtime_error("Invalid seated driver asset sigma_1989.npz.");
        };
        verify(rigNames.shape==npz::Shape{bones});
        for (unsigned i=0;i<bones;++i) verify(rigNames.text(i)==names[i]);
        const auto rest=model.at("pivots").values<float>({bones,3});
        for (unsigned i=0;i<bones;++i) pivots[i]={rest[3*i],rest[3*i+1],rest[3*i+2]};
        for (unsigned i=0;i<2;++i) {
            const unsigned first=i==0 ? upperLeft:upperRight;
            const auto a=pivots[first],b=pivots[first+1],c=pivots[first+2];
            upperBind[i]=transpose(armFrame(a,b));
            lowerBind[i]=transpose(armFrame(b,c));
            lengths[i]={std::sqrt((b-a).dot(b-a)),std::sqrt((c-b).dot(c-b))};
            verify(lengths[i][0]>0 && lengths[i][1]>0);
        }
        const auto& vertices=model.at("vertices");
        verify(vertices.shape.size()==2 && vertices.shape[1]==8 && vertices.shape[0]>0 && vertices.shape[0]<=65536);
        const auto count=vertices.shape[0];
        const auto positions=vertices.values<float>();
        const auto weights=model.at("weights").values<float>({count,4});
        const auto joints=model.at("joints").values<std::uint8_t>({count,4});
        const auto indices=model.at("indices").values<std::uint16_t>();
        const auto face=model.at("face_end").scalar<std::int64_t>(),body=model.at("body_start").scalar<std::int64_t>();
        verify(indices.size()<=2000000 && face>0 && body>face && body<std::int64_t(indices.size()) &&
               !(face%3 || body%3 || indices.size()%3));
        verify(*std::ranges::max_element(indices)<count);
        struct Input {float attributes[12]; std::uint8_t joints[4];};
        static_assert(sizeof(Input)==13*sizeof(float));
        std::vector<Input> packed(count);
        for (std::size_t i=0;i<count;++i) {
            std::copy_n(positions.data()+8*i,8,packed[i].attributes);
            std::copy_n(weights.data()+4*i,4,packed[i].attributes+8);
            for (std::size_t k=0;k<4;++k) {
                const auto slot=4*i+k;
                verify(std::isfinite(weights[slot]) && weights[slot]>=0 && (joints[slot]<bones || !weights[slot]));
                packed[i].joints[k]=joints[slot]<bones ? joints[slot]:0;
            }
        }
        vertexCount=GLsizei(count);
        faceEnd=GLsizei(face); bodyStart=GLsizei(body); indexCount=GLsizei(indices.size());
        skinProgram=skinShader();
        boneUniform=GetUniformLocation(skinProgram,"bones");
        bindBufferBase=address<BindBufferBase>("glBindBufferBase");
        beginFeedback=address<BeginFeedback>("glBeginTransformFeedback");
        endFeedback=address<EndFeedback>("glEndTransformFeedback");
        GenVertexArrays(1,&sourceArray); GenVertexArrays(1,&poseArray);
        GenBuffers(1,&sourceBuffer); GenBuffers(1,&poseBuffer); GenBuffers(1,&indexBuffer);
        BindVertexArray(sourceArray);
        BindBuffer(arrayBuffer,sourceBuffer);
        BufferData(arrayBuffer,packed.size()*sizeof(Input),packed.data(),staticDraw);
        attribute(0,3,13,0); attribute(1,3,13,3); attribute(2,2,13,6); attribute(3,4,13,8);
        EnableVertexAttribArray(4);
        VertexAttribPointer(4,4,GL_UNSIGNED_BYTE,GL_FALSE,sizeof(Input),reinterpret_cast<const void*>(offsetof(Input,joints)));
        BindVertexArray(poseArray);
        BindBuffer(arrayBuffer,poseBuffer);
        BufferData(arrayBuffer,count*sizeof(Vertex),nullptr,0x88EA); // GL_DYNAMIC_COPY
        attribute(0,3,10,0); attribute(1,3,10,3); attribute(2,3,10,6); attribute(3,1,10,9);
        BindBuffer(elements,indexBuffer);
        BufferData(elements,indices.size()*sizeof(std::uint16_t),indices.data(),staticDraw);
        shell.upload(adelaide::helmet::opaque());
        shield.upload(adelaide::helmet::visor());
        check("Seated driver upload");
        return true;
    }

    explicit operator bool() const { return poseArray!=0; }
    void pose(const Car& car,double time,bool helmet,Gesture action={}) const
    {
        std::array<Matrix,bones> transforms{};
        constexpr float limit=52*std::numbers::pi_v<float>/180,extra=16*std::numbers::pi_v<float>/180;
        float angle=rimAngle(car);
        // Feed parking lock through the palms as in the original rig.
        if (std::abs(angle)>limit)
            angle=std::copysign(limit+extra*std::tanh((std::abs(angle)-limit)/extra),angle);
        arm(transforms,0,angle,car.driverMotion.shift,car.gear,action);
        arm(transforms,1,angle,car.driverMotion.shift,car.gear,action);
        if (!helmet && car.speed>0) hair(transforms,car.speed,time);
        constexpr GLenum feedbackBuffer=0x8C8E,rasterizerDiscard=0x8C89;
        UseProgram(skinProgram);
        UniformMatrix4fv(boneUniform,bones,GL_TRUE,transforms[0].m[0]);
        BindVertexArray(sourceArray);
        bindBufferBase(feedbackBuffer,0,poseBuffer);
        glEnable(rasterizerDiscard);
        beginFeedback(GL_POINTS);
        glDrawArrays(GL_POINTS,0,vertexCount);
        endFeedback();
        glDisable(rasterizerDiscard);
        bindBufferBase(feedbackBuffer,0,0);
    }
    void body() const { draw(bodyStart,indexCount); }
    void head(bool helmet) const
    {
        if (helmet) shell.draw();
        draw(0,helmet ? faceEnd:bodyStart);
    }
    void visor() const { shield.draw(); }
};

} // namespace df::graphics::adelaide_driver
