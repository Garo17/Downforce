#include "adelaide_wall_internal.hpp"

namespace df::adelaide::wall {
using personnel::detail::ease;

namespace {

constexpr Vec nib{-.039f,.070f,-.073f},dial{0,.017f,.043f};

double window(double age,double start,double end)
{
    return ease(age,start,start+.44)-ease(age,end-.51,end);
}

double personal(int first,int role,double now)
{
    const unsigned id=unsigned(first*101+role*59);
    return now*(.94+.017*(id%8))+double(id%113)/4.25;
}

Vec joint(Vec root,Vec reach,double first,double second,Vec pole)
{
    const auto diff=reach-root;
    const double distance=norm(diff);
    if (distance<1.e-6) return root+unit(pole)*float(first);
    if (distance>=first+second) return blend(root,reach,first/(first+second));
    const auto line=diff*float(1/distance);
    if (distance<=std::abs(first-second)) return root+line*float(first>=second?first:-first);
    const double along=(distance*distance+first*first-second*second)/(2*distance);
    const double height=std::sqrt(std::max(0.,first*first-along*along));
    return root+line*float(along)+unit(pole-line*pole.dot(line))*float(height);
}

Skeleton rig(const Actor& pose,bool crew=false,bool carrier=false)
{
    Skeleton bones;
    auto& trunk=bones[grid::torso];
    trunk=at(pose.hip,pose.twist,0,-pose.lean);
    bones[grid::head]=at(point(trunk,xyz(0,.038,.612)),pose.yaw,0,pose.pitch);
    for (int i=0;i<2;++i) {
        const int side=2*i-1,index=grid::leftShoe+6*i;
        const auto ankle=point(pose.boots[i],xyz(0,0,.086));
        const auto hip=pose.hip+xyz(side*.100,0);
        const auto knee=joint(hip,ankle,thigh,shin,xyz(side*.28,1));
        const auto shoulder=point(trunk,xyz(side*.206,0,.493));
        const auto palm=pose.hands[i];
        const auto elbow=joint(shoulder,palm,upperArm,forearm,xyz(side*(carrier?.65:.58),-.18,carrier?-.68:-1.));
        bones[index]=pose.boots[i];
        bones[index+1]=crew?bone(knee,ankle,shin):bone(ankle,knee,shin);
        bones[index+2]=crew?bone(hip,knee,thigh):bone(knee,hip,thigh);
        bones[index+3]=bone(shoulder,elbow,upperArm);
        bones[index+4]=bone(elbow,palm,forearm);
        bones[index+5]=pose.wrists[i].value_or(at(palm,face(palm-elbow)));
        bones[index+5].move(palm);
    }
    return bones;
}

void writing(Actor& pose,double t,double active,double cheer,double look,double loss)
{
    const double page=cycle(t/2.6);
    const double stroke=page-ease(page,.80,1),lift=std::sin(pi*ease(page,.75,1));
    const auto tip=xyz(.18*stroke-.078,.386+.028*std::sin(1.14*t)+.009*std::cos(25*t),
                       1.014+.027*lift+.004*std::pow(std::sin(10*t),8));
    pose.hands={xyz(-.164,.134,1.21+.097*look+.083*cheer-.041*loss),
                blend(tip-nib,xyz(.21,.126,1.16+.29*cheer),active)};
    pose.wrists={at({},.20,0,.65),at({},0,0,.79*cheer)};
}

struct Pace {
    Matrix model;
    std::array<Matrix,2> feet;
    double sway;
};

Pace walk(double age,int side)
{
    constexpr double bay=.87,mark=3.12;
    const double angle=side*.49,x=side<0?-1.84:1.79;
    struct Step {double y,yaw;};
    std::array<Step,17> steps{};
    for (int i=0;i<=6;++i) steps[i]={std::lerp(bay,mark,std::min(i,5)/5.),i>=5?angle:0};
    for (int i=7;i<=10;++i) steps[i]={mark,std::lerp(angle,-pi,std::min(i-6,3)/3.)};
    for (int i=11;i<=16;++i) steps[i]={std::lerp(mark,bay,std::min(i-10,5)/5.),-pi};
    const double go=.65+.069*(side<0),back=6.18+.074*(side>0);
    const double step=std::clamp((age-go)/.363,0.,6.)+std::clamp((age-back)/.226,0.,4.)+
                      std::clamp((age-back-.904)/.303,0.,6.);
    const int n=int(step);
    const auto advance=[](double p) {
        p=std::clamp(p,0.,6.);
        return p<1 ? p*p/10 : p>5 ? 1-(6-p)*(6-p)/10 : (p-.5)/5;
    };
    const double y=bay+(mark-bay)*(advance(step)-advance(step-10));
    const double yaw=angle*ease(step,4.22,6)-(pi+angle)*ease(step,6,10);
    Pace pace{at(xyz(x,y),yaw),{},side*std::sin(pi*step)};
    for (int i=0;i<2;++i) {
        const int s=2*i-1;
        const bool swing=s==(n%2?-side:side);
        const int before=std::max(0,n-int(swing)),after=swing?std::min(16,n+1):before;
        const double f=ease(step-n,0,1);
        const double turn=std::lerp(steps[before].yaw,steps[after].yaw,f);
        const double path=std::lerp(steps[before].y,steps[after].y,f);
        const double lift=swing?std::sin(pi*f):0;
        pace.feet[i]=at({},-yaw)*at(xyz(s*.164*std::cos(turn),path-y+s*.164*std::sin(turn),.074*lift),
                                  turn-s*.094,0,-.182*lift);
    }
    return pace;
}

std::array<Matrix,10> supply(const Matrix& load,const Matrix& body)
{
    const auto tap=point(load,xyz(0,-.285,-.165));
    const auto forward=body.axis(1);
    std::array<Vec,11> path;
    for (int i=0;i<8;++i) {
        const double angle=pi*i/14,s=std::sin(angle);
        path[i]=xyz(tap.x+.25*forward.x*s+.85*(1-std::cos(angle)),tap.y+.25*forward.y*s,.016+(tap.z-.016)*(1-s));
    }
    path[8]=xyz(2.93,.79,.016);
    path[9]=xyz(2.98,.64,.089);
    path[10]=xyz(2.98,.584,.286);
    std::array<Matrix,10> segments;
    for (size_t i=0;i<segments.size();++i) segments[i]=bone(path[i],path[i+1],1.);
    return segments;
}

} // namespace

Cue event(const WallReading& reading)
{
    if (reading.status==WallStatus::win && reading.age<victory) return {Action::win,reading.age};
    if (reading.age>=reaction) return {};
    if (reading.status==WallStatus::retired) return {Action::loss,reading.age};
    if (reading.status==WallStatus::box) return {Action::call,reading.age};
    if (reading.status==WallStatus::pass) return {Action::pass,reading.age};
    return {};
}

const WallReading* priority(const std::array<WallReading,2>& pair)
{
    const WallReading* recent=nullptr;
    for (const auto& row:pair) {
        const auto action=event(row).action;
        if (action==Action::watch) continue;
        const auto rank=[](Action a) {
            return a==Action::win?4:a==Action::loss?3:a==Action::call?2:1;
        };
        const auto previous=recent?rank(event(*recent).action):0;
        if (!recent || rank(action)>previous || (rank(action)==previous && row.age<recent->age)) recent=&row;
    }
    return recent;
}

std::array<Cue,4> cues(const std::array<WallReading,2>& pair,const std::array<Vec,2>& cars,
                       const Matrix& station,double now)
{
    std::array<Cue,2> approach{};
    std::array<double,2> along{1000.,1000.};
    for (size_t i=0;i<cars.size();++i) {
        if (now<=0 || !pair[i].number || pair[i].status==WallStatus::retired || pair[i].status==WallStatus::finished ||
            pair[i].status==WallStatus::win) continue;
        const auto local=inverse(station,cars[i]);
        if (local.y<1 || local.y>22 || std::abs(local.x)>=98) continue;
        along[i]=std::abs(local.x);
        approach[i]={Action::approach,(98-local.x)/196.*reaction,local.x/std::hypot(local.x,11.)};
    }
    std::array<Cue,4> out;
    const auto* recent=priority(pair);
    for (int i=0;i<int(out.size());++i) {
        const bool engineer=i==1 || i==2;
        const auto* own=engineer?&pair[i-1]:nullptr;
        if (recent && (!engineer || recent==own || recent->status==WallStatus::win || recent->status==WallStatus::retired))
            out[i]=event(*recent);
        else if (own && event(*own).action!=Action::watch) out[i]=event(*own);
        else {
            out[i]=approach[engineer?i-1:along[0]<along[1]?0:1];
            if (engineer && out[i].action==Action::watch && own->status!=WallStatus::grid &&
                own->status!=WallStatus::retired && own->status!=WallStatus::finished && own->status!=WallStatus::win) {
                const double t=std::fmod(personal(own->number,i,now),11.63);
                if (t<reaction) out[i]={Action::radio,t};
            }
        }
    }
    return out;
}

StaffPose gesture(int first,int role,double now,Cue cue)
{
    const auto [action,age,gaze]=cue;
    const bool engineer=role==1 || role==2;
    const double t=personal(first,role,now),idle=std::sin(t*1.61),scan=std::sin(t*1.37);
    double activity=action==Action::watch?0.:window(age,0,action==Action::win?victory:reaction);
    if (action==Action::loss) activity=window(age,.06+.62*cycle(personal(first,role,0)),
                                               reaction-.55*cycle(personal(first,role,1)));
    const double cheer=action==Action::pass || action==Action::win?activity:0.;
    const double loss=action==Action::loss?activity:0.;
    const double signal=action==Action::call && role==0?activity:0.;
    const double lean=action==Action::approach?activity:0.;
    const double radio=action==Action::radio || action==Action::call?activity:0.;
    const double free=1-activity,listen=std::clamp(radio+loss+.14*free*std::max(0.,idle),0.,1.);
    const double look=activity+free*.48*(1+std::sin(t*.72))*.5;
    const double pump=cheer || signal?.5+.5*std::cos(8.8*age+.8*role):0.;
    const double chat=free*window(std::fmod(t,13.78),8.05,10.71);
    const int speaker=role%2? -1 : 1;

    Actor pose;
    pose.hip=xyz(.021*free*idle,-.23-.041*lean,.901-.037*loss+.026*cheer*pump);
    pose.lean=.195+.028*free*idle-.22*cheer+.13*loss+(role==0?.24:.17)*lean;
    if (role==3) pose.lean+=.09*(1-look);
    pose.twist=-.21*gaze*lean+.078*std::sin(2.2*t)-.16*signal-.20*speaker*chat;
    pose.yaw=.24*scan*free*(role==0?1:look)-.89*gaze*lean+.29*cheer*std::sin(t*3.7)+
             .26*radio-.23*loss-.73*speaker*chat;
    pose.pitch=.048*std::sin(3.15*t)+.082*listen*std::sin(10.1*t)-.47*loss+.14*cheer-
               .12*lean-(1-look)*(role==0?.13:engineer?.54:.80)+.17*chat;
    for (int i=0;i<2;++i) {
        const int side=2*i-1;
        pose.boots[i]=at(xyz(side*.145,-.229+side*.062),-side*.14);
    }
    if (role==3) writing(pose,t,activity,cheer,look,loss);
    else {
        const auto torso=at(pose.hip,pose.twist,0,-pose.lean);
        const auto head=at(point(torso,xyz(0,.038,.612)),pose.yaw,0,pose.pitch);
        auto left=blend(xyz(engineer?-.37:-.28,.174,1.038),point(head,xyz(-.146,-.018,.111)),listen);
        left.x-=float(.036*std::sin(pi*listen));
        const double both=action==Action::win?cheer:0.;
        left=blend(left,xyz(-.348,.047,1.837+.115*pump),both);
        auto right=engineer?xyz(.400,.139,1.065+.055*(1-radio)):xyz(.28,.19,1.05);
        right=blend(right,xyz(.367,.07,1.747+.214*pump),cheer);
        right=blend(right,point(head,xyz(.146,-.018,.111)),loss);
        right.x+=float(.036*std::sin(pi*loss));
        right=blend(right,xyz(.422,.169+.195*pump,1.78-.26*pump),signal);
        if (!engineer) right=blend(right,xyz(.29,.398,1.103),lean);
        if (role==0 || role==2) right=blend(right,xyz(.39,.08,1.31+.066*std::sin(t*6.1)),chat);
        pose.hands={left,right};
        pose.wrists={at({},-.09*listen,-1.43*listen,1.25*both+.28*listen),
                     at({},.18*chat,.48*cheer+1.43*loss,1.34*cheer+signal*(.81-.92*pump)+.28*loss+.62*chat)};
    }
    StaffPose result;
    result.bones=rig(pose);
    const auto wire=point(result.bones[grid::torso],xyz(.130,-.140,.108));
    const auto cup=point(result.bones[grid::head],xyz(.115,-.018,.076));
    result.cord=bone(wire,cup,1.);
    result.watchHand=result.bones[grid::leftHand]*at(dial,-tau*now/60);
    return result;
}

Mechanic rehearse(double age,bool carrier)
{
    const auto pace=walk(age,carrier?-1:1);
    const double down=ease(age,2.96,3.61)-ease(age,5.45,6.12);
    const double waiting=ease(age,3.5,3.99)-ease(age,5.0,5.48);
    const double breath=.007*std::cos(age*4.25),sway=pace.sway;
    const double scan=.091*std::sin(3.69*age),x=sway*.026;
    double z=.905+breath-.028*sway*sway-(carrier?.262:.105)*down;
    for (int i=0;i<2;++i) {
        const auto shoe=point(pace.feet[i],xyz(0,0,.086));
        const double lateral=x+(2*i-1)*.1-shoe.x;
        z=std::min(z,shoe.z+std::sqrt(std::max(0.,.854*.854-lateral*lateral-shoe.y*shoe.y)));
    }
    Actor pose;
    pose.boots=pace.feet;
    pose.hip=xyz(x,0,z);
    pose.twist=.038*sway;
    pose.lean=(carrier?.173:.141)+(carrier?.551:.303)*down;
    pose.yaw=scan-(carrier?.79:1.06)*waiting+(carrier?0:.28*(down-waiting));
    pose.pitch=carrier?-.19-.52*down+.591*waiting:-.234+.192*waiting-.24*(down-waiting);
    Mechanic result;
    result.position=pace.model;
    if (carrier) {
        constexpr double radius=.344;
        result.tool=at(xyz(x*.72,.495+.144*down,radius+(z-radius+.072)*(1-down)));
        const double grip=.36+.56*down;
        for (int i=0;i<2;++i) {
            const int side=2*i-1;
            pose.hands[i]=point(result.tool,xyz(side*.353*std::cos(grip),0,.353*std::sin(grip)));
            pose.wrists[i]=at({},0,-side*grip,-.087);
        }
    } else {
        result.tool=at(xyz(.027+x,.59+.081*down,z+.199+.032*sway),-.45+.27*down,0,-.234-.17*down);
        pose.hands={point(result.tool,xyz(-.028,-.277,-.084)),point(result.tool,xyz(.020,-.14,-.055))};
        const double wave=ease(age,3.72,4.14)-ease(age,4.94,5.34);
        pose.hands[1]=blend(pose.hands[1],xyz(.41+.074*std::sin(age*12.8),.41,1.74+breath),wave);
        pose.hands[1].x+=float(.143*std::sin(pi*wave));
        pose.wrists={result.tool*at({},0,-.28,.20),result.tool*at({},0,.74-.5*wave,.25+1.53*wave)};
    }
    result.bones=rig(pose,true,carrier);
    if (!carrier) result.hose=supply(result.position*result.tool,result.position*result.bones[grid::torso]);
    return result;
}

} // namespace df::adelaide::wall
