#include "rig_glb.hpp"
#include "scene.hpp"

namespace df::rig {
namespace {
float dot(const Point& a,const Point& b) {
    return a[0]*b[0]+a[1]*b[1]+a[2]*b[2];
}
Point cross(const Point& a,const Point& b) {
    return {a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]};
}
Point axis(Point p) {
    const float length=std::sqrt(dot(p,p));
    check(std::isfinite(length) && length>1.e-7,"A bone has a collapsed local axis.");
    for (auto& component:p) component/=length;
    return p;
}
Rotation quaternion(const Point& x,const Point& y,const Point& z) {
    const float trace=x[0]+y[1]+z[2];
    Rotation q;
    if (trace>0) {
        const float s=2*std::sqrt(1+trace);
        q={(y[2]-z[1])/s,(z[0]-x[2])/s,(x[1]-y[0])/s,.25f*s};
    } else if(x[0]>=y[1] && x[0]>=z[2]) {
        const float s=2*std::sqrt(1+x[0]-y[1]-z[2]);
        q={.25f*s,(x[1]+y[0])/s,(x[2]+z[0])/s,(y[2]-z[1])/s};
    } else if(y[1]>z[2]) {
        const float s=2*std::sqrt(1+y[1]-x[0]-z[2]);
        q={(x[1]+y[0])/s,.25f*s,(y[2]+z[1])/s,(z[0]-x[2])/s};
    } else {
        const float s=2*std::sqrt(1+z[2]-x[0]-y[1]);
        q={(x[2]+z[0])/s,(y[2]+z[1])/s,.25f*s,(x[1]-y[0])/s};
    }
    float length=0;
    for(float v:q) length+=v*v;
    for(float& v:q) v/=std::sqrt(length);
    return q;
}
struct Pose {
    Point position;
    Rotation rotation;
    Point scale;
};

// Native clips use exact affine skinning matrices in Z-up space. glTF
// channels sample a Y-up rotation, scale and translation for each joint.
// Keep the native basis for unchanged keys, including any rig shear.
Pose separate(const float* bone) {
    const Point x{bone[0],bone[2],-bone[1]};
    const Point y{bone[6],bone[8],-bone[7]};
    const Point z{-bone[3],-bone[5],bone[4]};
    const auto a=axis(x), c=axis(cross(a,y)), b=cross(c,a);
    return {{bone[9],bone[11],-bone[10]},quaternion(a,b,c),{dot(x,a),dot(y,b),dot(z,c)}};
}
void merge(float* joint,const Pose& key) {
    const Pose base=separate(joint);
    joint[9]=key.position[0];joint[10]=-key.position[2];joint[11]=key.position[1];
    const auto [x,y,z,w]=key.rotation;
    check(std::abs(x*x+y*y+z*z+w*w-1.f)<.001f,"A keyframe rotation is not normalized.");
    float agreement=0;
    for (int i=0;i<4;++i) agreement+=key.rotation[i]*base.rotation[i];
    bool same=base.scale==key.scale;
    for (int i=0;i<4;++i)
        same &= std::abs(base.rotation[i]-(agreement<0?-key.rotation[i]:key.rotation[i]))<1.e-7f;
    if (same) return;
    const Point a{1-2*(y*y+z*z),2*(x*y+z*w),2*(x*z-y*w)};
    const Point b{2*(x*y-z*w),1-2*(x*x+z*z),2*(y*z+x*w)};
    const Point c{2*(x*z+y*w),2*(y*z-x*w),1-2*(x*x+y*y)};
    auto install=[&](int col,Point values,float scale) {
        check(std::abs(scale)>.00001f && std::abs(scale)<100,"Invalid character bone scale.");
        joint[col]=values[0]*scale;joint[col+1]=-values[2]*scale;joint[col+2]=values[1]*scale;
    };
    install(0,a,key.scale[0]);install(3,c,-key.scale[2]);install(6,b,key.scale[1]);
}
} // namespace

RigidPose separate(const Matrix& matrix)
{
    const auto point=[](Vec v){return Point{v.x,v.y,v.z};};
    const auto x=point(matrix.axis(0)),y=point(matrix.axis(1)),z=point(matrix.axis(2));
    const auto a=axis(x),c=axis(cross(a,y)),b=cross(c,a);
    return {point(matrix.axis(3)),quaternion(a,b,c),{dot(x,a),dot(y,b),dot(z,c)}};
}

void addClip(Container& glb,const Archive& a,Json& info) {
    const auto& skin=a.at("skin");
    const auto frames=skin.shape[0], joints=skin.shape[1];
    const auto matrices=skin.values<float>(), lids=a.at("lids").values<float>();
    auto motion=Json::object({{"rate",24},{"samples",frames}});
    for (const char* key:{"acting","follow","cloth"})
        motion[key]=glb.floats(a.at(key).values<float>(),3,false,0);
    motion["affine"]=glb.floats(matrices,3,false,0);
    info["motion"]=std::move(motion);
    Floats time(frames),weights(frames*4);
    for (std::size_t i=0;i<frames;++i) {
        time[i]=float(i)/24;
        weights[i*4]=lids[i];
    }
    const auto seconds=glb.floats(time,1,true,0);
    auto channels=Json::array(),samplers=Json::array();
    auto sample=[&](int index,const char* name,const Floats& values,int width){
        const auto target=Json::object({{"node",index},{"path",name}});
        channels.push_back(Json::object({{"target",target},{"sampler",samplers.size()}}));
        samplers.push_back(Json::object({{"input",seconds},{"output",glb.floats(values,width,false,0)},
                                         {"interpolation","LINEAR"}}));
    };
    sample(0,"weights",weights,1);
    for (std::size_t j=0;j<joints;++j) {
        Floats xyz,rotations,scales;
        for (std::size_t f=0;f<frames;++f) {
            Pose pose=separate(&matrices[(f*joints+j)*12]);
            if (f) {
                float product=0;
                for (int c=0;c<4;++c) product+=pose.rotation[c]*rotations[4*(f-1)+c];
                if (product<0) for (float& v:pose.rotation) v=-v;
            }
            xyz.insert(xyz.end(),pose.position.begin(),pose.position.end());
            rotations.insert(rotations.end(),pose.rotation.begin(),pose.rotation.end());
            scales.insert(scales.end(),pose.scale.begin(),pose.scale.end());
        }
        const int index=int(j)+2;
        sample(index,"translation",xyz,3);
        sample(index,"rotation",rotations,4);
        sample(index,"scale",scales,3);
    }
    glb.root["animations"]=Json::array({Json::object({{"name","Grid walk"},{"channels",std::move(channels)},
                                                       {"samplers",std::move(samplers)}})});
}

void bakeClip(const Container& glb,const Json& info,Archive& out) {
    const auto& motion=info["motion"];
    const auto frames=motion["samples"].get<std::size_t>();
    const auto& skin=glb.root["skins"].at(0);
    const auto joints=skin["joints"].size();
    check(frames>=2 && frames<=2400 && motion["rate"].get<int>()==24 &&
          joints && joints<=32 && glb.root["animations"].size()==1,"Invalid 24 Hz character clip.");
    const auto& anim=glb.root["animations"].at(0);
    const auto& streams=anim["channels"].as_array();
    check(streams.size()==joints*3+1,"Expected rotation, location and scale per bone and one expression channel.");
    auto keys=[&](std::size_t node,std::string_view path,int width,std::size_t count) {
        const auto channel=std::ranges::find_if(streams,[&](const auto& entry) {
            return entry["target"]["node"].as_unsigned()==node && entry["target"]["path"].as_string()==path;
        });
        check(channel!=streams.end(),"A required grid animation channel is missing.");
        const auto& sampler=anim["samplers"].at(channel->at("sampler").as_unsigned());
        check(!sampler.contains("interpolation") || sampler["interpolation"].as_string()=="LINEAR",
              "Grid clips require linear interpolation.");
        const auto timeline=glb.values(sampler["input"].get<int>(),frames,1);
        for (std::size_t f=0;f<frames;++f)
            check(std::abs(timeline[f]-float(f)/24)<.00001f,"Use one key per frame at 24 fps.");
        return glb.values(sampler["output"].get<int>(),count,width);
    };
    for (const auto [name,groups]:{std::pair{"acting",3u},std::pair{"follow",5u},std::pair{"cloth",7u}})
        out[name]=Array::make<float>({frames,groups,3},glb.values(motion[name].get<int>(),frames*groups,3));
    auto matrices=glb.values(motion["affine"].get<int>(),frames*joints*4,3);
    for (std::size_t j=0;j<joints;++j) {
        const auto node=skin["joints"].at(j).get<std::size_t>();
        check(node==j+2 && node<glb.root["nodes"].size(),"Grid bones are out of order.");
        const auto pos=keys(node,"translation",3,frames);
        const auto rot=keys(node,"rotation",4,frames);
        const auto sc=keys(node,"scale",3,frames);
        for (std::size_t f=0;f<frames;++f) {
            Pose pose;
            std::copy_n(&pos[3*f],3,pose.position.begin());
            std::copy_n(&rot[4*f],4,pose.rotation.begin());
            std::copy_n(&sc[3*f],3,pose.scale.begin());
            merge(&matrices[(f*joints+j)*12],pose);
        }
    }
    out["skin"]=Array::make<float>({frames,joints,4,3},matrices);
    const auto weights=keys(0,"weights",1,4*frames);
    Floats lids(frames);
    for (std::size_t f=0;f<frames;++f) {
        lids[f]=weights[f*4];
        check(weights[f*4+1]==0 && weights[f*4+2]==0 && weights[f*4+3]==0,
              "Use the region response tracks for cloth and hair weights.");
    }
    out["lids"]=Array::make<float>({frames},lids);
}
} // namespace df::rig
