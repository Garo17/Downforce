#include "personnel_internal.hpp"
#include "arrays.hpp"

#include <utility>

namespace df::personnel {
namespace {
coachwork::Point pack(Vec v) {return {v.x,v.y,v.z};}
Vec unpack(coachwork::Point v) {return {v[0],v[1],v[2]};}
}

void append(std::vector<Vertex>& world,std::span<const Vertex> mesh,const Matrix& model)
{
    using namespace detail;
    const auto x=model.axis(0),y=model.axis(1),z=model.axis(2);
    const auto a=cross(y,z),b=cross(z,x),c=cross(x,y);
    const bool mirror=x.dot(a)<0;
    const float sign=mirror ? -1.f : 1.f;
    for (std::size_t i=0;i+2<mesh.size();i+=3) {
        for (int j=0;j<3;++j) {
            auto vertex=mesh[i+(mirror ? 2-j : j)];
            const auto n=unpack(vertex.normal);
            vertex.position=pack(point(model,unpack(vertex.position)));
            vertex.normal=pack(unit((a*n.x+b*n.y+c*n.z)*sign));
            world.push_back(vertex);
        }
    }
}

void Kit::loadGarage(const std::filesystem::path& data)
{
    if (!garageIndex_.empty()) return;
    const auto archive=npz::read(data/"garage_1989.npz");
    auto index=archive.at("index").values<unsigned>({13,15,detail::rigParts});
    const auto props=archive.at("props").values<unsigned>({42});
    index.insert(index.end(),props.begin(),props.end());
    const auto offsets=archive.at("offsets").values<unsigned>();
    const auto& vertices=archive.at("vertices");
    if (offsets.size()<2 || offsets.front()!=0 || vertices.dtype!=npz::type<float>() ||
        vertices.shape!=npz::Shape{offsets.back(),10} || std::ranges::max(index)>=offsets.size()-1)
        throw std::runtime_error("Invalid Adelaide garage mesh index");
    std::vector<std::vector<Vertex>> meshes;
    for (size_t i=1;i<offsets.size();++i) {
        const auto first=offsets[i-1],end=offsets[i];
        if (end<=first || end>offsets.back() || (end-first)%3)
            throw std::runtime_error("Invalid Adelaide garage triangles");
        auto& mesh=meshes.emplace_back(end-first);
        std::memcpy(mesh.data(),vertices.bytes.data()+first*sizeof(Vertex),mesh.size()*sizeof(Vertex));
    }
    garageMeshes_=std::move(meshes);
    garageIndex_=std::move(index);
}

Model Kit::cacheKey(Model id) const
{
    if (id.variant>=detail::garageBase)
        id.variant=detail::garageBase+garageIndex_.at(id.variant-detail::garageBase);
    return id;
}

std::span<const Vertex> Kit::vertices(Model id) const
{
    if (id.variant>=detail::garageBase) return garageMeshes_.at(cacheKey(id).variant-detail::garageBase);
    return meshes_.at(id);
}

void Frame::clear()
{
    instances.clear();
    cloth.clear();
    loads.clear();
    suppression.clear();
    extracted.clear();
}

void sample(const Race& race,const Live& live,double at,Frame& frame,const Floor& floor,const View& view)
{
    frame.clear();
    if (!std::isfinite(at) || !race.settings().track || !race.settings().track->circuit) return;
    const detail::Scene scene{race,live,*race.settings().track->circuit,at,frame,floor,view};
    if (scene.track.baseRoute().size()<3) return;
    detail::cast(scene);
    if (scene.track.hasResponders() || scene.track.period) detail::garageActivity(scene);
    detail::responders(scene);
    detail::medical(scene);
    detail::recoveries(scene);
}

namespace detail {
namespace {
coachwork::Point colour(unsigned rgb)
{
    return {float((rgb>>16)&255)/255,float((rgb>>8)&255)/255,float(rgb&255)/255};
}
void triangle(std::vector<Vertex>& data,Vec a,Vec b,Vec c,unsigned paint,float shine,
              Vec na={},Vec nb={},Vec nc={})
{
    const auto flat=cross(b-a,c-a);
    if (flat.dot(flat)<1e-20f) return;
    if (na.dot(na)==0) na=nb=nc=unit(flat);
    if (flat.dot(na+nb+nc)<0) {std::swap(b,c);std::swap(nb,nc);}
    const auto rgb=colour(paint);
    data.push_back({pack(a),pack(na),rgb,shine});
    data.push_back({pack(b),pack(nb),rgb,shine});
    data.push_back({pack(c),pack(nc),rgb,shine});
}
Vec joint(Vec root,Vec target,double first,double second,Vec pole)
{
    const auto span=target-root;
    const double d=norm(span);
    if (d>=first+second) return blend(root,target,first/(first+second));
    if (d<1e-6) return root+unit(pole)*float(first);
    const auto axis=span*float(1/d);
    if (d<=std::abs(first-second)) return root+axis*float(first>=second ? first : -first);
    pole=pole-axis*pole.dot(axis);
    if (norm(pole)<1e-5) pole=cross(axis,std::abs(axis.z)<.9f ? xyz(0,0,1) : xyz(0,1,0));
    const double reach=(d*d+first*first-second*second)/(2*d);
    const double lift=std::sqrt(std::max(0.,first*first-reach*reach));
    return root+axis*float(reach)+unit(pole)*float(lift);
}
}

Matrix bone(Vec from,Vec to,double length,Vec across)
{
    const auto offset=to-from;
    const auto y=unit(offset);
    if (y.dot(y)==0) return at(from);
    if (std::abs(y.dot(across))>.98f) across=std::abs(y.z)<.9f ? xyz(0,0,1) : xyz(0,1,0);
    const auto z=unit(cross(across,y));
    return basis(cross(y,z),offset*float(1/length),z,from);
}

void Builder::face(unsigned paint,std::span<const Vec> points,float shine)
{
    for (std::size_t i=2;i<points.size();++i) triangle(data,points[0],points[i-1],points[i],paint,shine);
}

void Builder::box(Vec centre,Vec size,unsigned paint,float shine)
{
    const auto p=[&](double x,double y,double z){return centre+xyz(size.x*x*.5,size.y*y*.5,size.z*z*.5);};
    const std::array<Vec,8> v{p(-1,-1,-1),p(1,-1,-1),p(1,1,-1),p(-1,1,-1),
                              p(-1,-1,1),p(1,-1,1),p(1,1,1),p(-1,1,1)};
    face(paint,{v[4],v[5],v[6],v[7]},shine);
    face(paint,{v[3],v[2],v[1],v[0]},shine);
    for (int i=0;i<4;++i) {
        const int j=(i+1)%4;
        face(paint,{v[i],v[j],v[j+4],v[i+4]},shine);
    }
}

void Builder::rod(Vec from,Vec to,double radius,unsigned paint,int sides,float shine,bool caps)
{
    const auto d=unit(to-from);
    if (d.dot(d)==0) return;
    const auto u=unit(std::abs(d.z)<.99f ? xyz(d.y,-d.x) : xyz(0,d.z,-d.y));
    const auto v=cross(u,d);
    std::vector<Vec> a,b,n;
    for (int i=0;i<sides;++i) {
        const auto angle=tau*i/sides;
        const auto normal=u*float(std::cos(angle))+v*float(std::sin(angle));
        a.push_back(from+normal*float(radius));
        b.push_back(to+normal*float(radius));
        n.push_back(normal);
    }
    for (int i=0;i<sides;++i) {
        const int j=(i+1)%sides;
        triangle(data,a[i],b[i],b[j],paint,shine,n[i],n[i],n[j]);
        triangle(data,a[i],b[j],a[j],paint,shine,n[i],n[j],n[j]);
    }
    if (caps) {
        face(paint,a,shine);
        std::ranges::reverse(b);
        face(paint,b,shine);
    }
}

void Builder::ball(Vec centre,Vec radius,unsigned paint,int around,int rows,float shine)
{
    auto sphere=[&](int i,int j) {
        const double u=tau*i/around,v=pi*j/rows;
        const auto n=xyz(std::cos(u)*std::sin(v),std::sin(u)*std::sin(v),std::cos(v));
        return std::pair{centre+xyz(radius.x*n.x,radius.y*n.y,radius.z*n.z),
                         unit(xyz(n.x/radius.x,n.y/radius.y,n.z/radius.z))};
    };
    for (int j=0;j<rows;++j) for (int i=0;i<around;++i) {
        const auto [a,na]=sphere(i,j);
        const auto [b,nb]=sphere(i,j+1);
        const auto [c,nc]=sphere(i+1,j+1);
        const auto [d,nd]=sphere(i+1,j);
        if (j+1<rows) triangle(data,a,b,c,paint,shine,na,nb,nc);
        if (j>0) triangle(data,a,c,d,paint,shine,na,nc,nd);
    }
}

void Builder::loft(std::span<const Ring> rings,float shine)
{
    auto bottom=rings.front().points;
    std::ranges::reverse(bottom);
    face(rings[1].paint,bottom,shine);
    for (std::size_t i=1;i<rings.size();++i) {
        const auto& a=rings[i-1].points;
        const auto& b=rings[i].points;
        for (std::size_t j=0;j<a.size();++j) {
            const auto k=(j+1)%a.size();
            face(rings[i].paint,{a[j],a[k],b[k],b[j]},shine);
        }
    }
    face(rings.back().paint,rings.back().points,shine);
}

void Builder::limb(Vec from,Vec to,std::initializer_list<Limb> rows,int sides)
{
    const auto axis=to-from,d=unit(axis);
    const auto u=unit(cross(d,std::abs(d.x)<.9f ? xyz(1,0,0) : xyz(0,1,0)));
    const auto v=cross(d,u);
    std::vector<Ring> rings;
    for (const auto& row:rows) {
        auto& ring=rings.emplace_back(Ring{{},row.paint});
        for (int j=0;j<sides;++j) {
            const auto angle=tau*j/sides;
            ring.points.push_back(blend(from,to,row.along)+(u*float(std::cos(angle))+v*float(std::sin(angle)))*float(row.radius));
        }
    }
    loft(rings);
}

unsigned variant(Outfit outfit,unsigned value) {return unsigned(outfit)*figuresPerRole+value;}

bool Stage::visible(Vec p,double margin) const
{
    return !view.eye || norm(p-*view.eye)<=view.range+margin;
}

double Stage::ground(CircuitPoint p) const
{
    return floor ? floor(p.x,p.y) : track.drivingHeight(p.x,p.y,0);
}

Step stride(double gait)
{
    const double t=cycle(gait);
    if (t<.5) return {(.25-t)*strideLength,-.11*std::max(0.,1-8*t)+.42*std::max(0.,8*t-3),0};
    const double u=2*t-1,swing=u*u*(3-2*u);
    return {.5*strideLength*(swing-.5-u*(1-u)*(1-2*u)),
            .42*(1-swing)-.11*swing,.126*std::pow(std::sin(pi*u),2)};
}

Matrix foot(int side,double gait,double walk)
{
    const auto step=stride(gait+(side>0?.5:0));
    const auto pitch=step.pitch*walk;
    return at(xyz(side*(.181-.069*walk),.078*side*(1-walk)+.84*step.forward*walk,
               step.rise*walk+std::max(.212*std::sin(pitch),-.08*std::sin(pitch))),
              -side*(.18-.14*walk),0,-pitch);
}

Actor walking(double distance,double weight,double bend)
{
    const auto gait=distance/(.84*strideLength);
    const auto phase=std::cos(tau*gait),swing=phase*weight;
    Actor pose;
    pose.hip=xyz(.023*swing,-.091*bend,.902+(.009-.026*phase*phase)*weight-.253*bend);
    pose.lean=.063+.095*weight+.59*bend;
    pose.twist=.12*swing;
    for (int i=0;i<2;++i) {
        const int s=2*i-1;
        pose.boots[i]=foot(s,gait,weight);
        pose.hands[i]=xyz(s*.311,.13+s*.22*swing,.797+.11*std::abs(swing));
    }
    return pose;
}

// crew_rig._bone swings +Y onto the segment. Starting legs and carriers'
// sleeves hanging down avoids a half-turn when a hand swings behind the hip.
static Matrix summerBone(Vec from,Vec to,double length,bool hanging=false)
{
    const auto delta=to-from,d=unit(delta);
    const double p=d.x,q=hanging?-d.z:d.y,r=hanging?d.y:d.z;
    const double k=p*p+r*r>0?(1-q)/(p*p+r*r):0;
    const double u=1-p*p*k,v=-p*r*k,w=k==0?q:1-r*r*k;
    return basis(xyz(u,hanging?v:-p,hanging?p:v),delta*float(1/length),
                 xyz(v,hanging?w:-r,hanging?r:w),from);
}

void actor(const Stage& scene,const Matrix& base,const Actor& pose,Outfit outfit,unsigned faceIndex,Role role,unsigned subject,int garageJob)
{
    const bool summer=garageJob>=0,carrier=summer && garageJob<12 && garageJob%3!=0;
    unsigned stream=summer?garageBase+(subject/2*15+unsigned(garageJob))*rigParts:0;
    auto part=[&](Part mesh,const Matrix& m,unsigned detail=0) {
        scene.push(mesh,summer?stream++:variant(outfit,detail),base*m,role,subject);
    };
    const auto torso=at(pose.hip,pose.twist,0,-pose.lean);
    part(Part::torso,torso);
    part(Part::head,at(point(torso,xyz(0,.038,.612)),pose.yaw,0,pose.pitch),faceIndex%figuresPerRole);
    for (int i=0;i<2;++i) {
        const int s=2*i-1;
        const auto hip=pose.hip+xyz(s*.10,0);
        const auto ankle=point(pose.boots[i],xyz(0,0,.086));
        const auto knee=joint(hip,ankle,thigh,shin,xyz(s*.28,1));
        part(Part::shoe,pose.boots[i]);
        part(Part::shin,summer?summerBone(knee,ankle,shin,true):bone(ankle,knee,shin));
        part(Part::thigh,summer?summerBone(hip,knee,thigh,true):bone(knee,hip,thigh));
        const auto shoulder=point(torso,xyz(s*.206*pose.breadth,0,.493));
        const auto wrist=pose.hands[i];
        const auto pole=summer?direction(at({},pose.twist),xyz(s*(carrier?1.:.58)*.52,-.6,carrier?-.605:-1.155)):xyz(s*.58,0,-1);
        const auto elbow=pose.elbows[i].value_or(joint(shoulder,wrist,upperArm,forearm,pole));
        part(Part::upperArm,summer?summerBone(shoulder,elbow,upperArm,carrier):bone(shoulder,elbow,upperArm));
        const auto lower=summer?summerBone(elbow,wrist,forearm):bone(elbow,wrist,forearm);
        part(Part::forearm,lower);
        auto glove=at(wrist,face(wrist-elbow));
        if (summer && (garageJob==12 || garageJob==13)) {
            const auto bar=pose.hands[1]-pose.hands[0],arm=wrist-elbow;
            glove=at(wrist,std::atan2(bar.y,bar.x),0,std::atan2(arm.z,std::hypot(arm.x,arm.y)));
        } else if (summer && !(garageJob==14 && i==0))
            glove=basis(lower.axis(0),unit(lower.axis(1)),lower.axis(2),wrist);
        if (pose.wrists[i]) glove=*pose.wrists[i];
        part(Part::glove,glove,unsigned(i));
    }
}

} // namespace detail
} // namespace df::personnel
