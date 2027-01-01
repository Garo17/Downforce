#include "coachwork_internal.hpp"

namespace df::coachwork::detail {
namespace {

void foil(Builder& mesh, Vec inner, Vec tip, double height, int setting, Colour colour,
          Colour stripe, bool alloy = false, std::string_view sponsor = {})
{
    const double angle = std::array{.08,.20,.34}[setting-1];
    constexpr std::array<std::array<double,2>,9> profile{{
        {0,0},{.30,.012},{.75,.018},{.94,.012},{1,-.011},{.95,-.044},{.75,-.075},
        {.52,-.079},{.21,-.042},
    }};
    auto point = [=](double v, double u, double h) {
        const auto [y,lead,chord] = inner+(tip-inner)*v;
        return Vec{lead-chord*(.25+(.75-u)*std::cos(angle)-h*std::sin(angle)),
                   y,height+chord*((.75-u)*std::sin(angle)+h*std::cos(angle))};
    };
    auto ring = [&](double v) {
        std::array<Vec,profile.size()> r{};
        for (std::size_t i = 0; i < r.size(); ++i) r[i] = point(v,profile[i][0],profile[i][1]);
        return r;
    };
    auto a = ring(0);
    const int sign = tip.x > 0 ? 1 : -1;
    auto oriented = [&](Colour col, auto p, bool reverse, double shine = .34) {
        if (reverse) std::reverse(p.begin(),p.end());
        mesh.face(col,p,shine);
    };
    if (inner.x != 0) oriented(ink,a,sign > 0);
    const struct { double span; Colour colour; } sections[] = {
        {.72,alloy?chrome:colour},{.74,gold},{.81,stripe},{.958,colour},{.975,chrome},{1,ink},
    };
    for (const auto [v,col] : sections) {
        const auto b = ring(v);
        for (std::size_t i = 0; i < a.size(); ++i) {
            const auto j = (i+a.size()-1)%a.size();
            oriented(i <= 5 ? col : gunmetal,std::array{a[j],a[i],b[i],b[j]},sign < 0,.62);
        }
        a = b;
    }
    oriented(ink,a,sign < 0);
    transfer(mesh,sponsor,[&](double u,double v,double lift) {
        const double span = .37+sign*.53*u, chord = .526-.334*v;
        return Surface{point(span,chord,.012+(chord-.30)*(.006/.45))+Vec{0,0,lift},
                       {std::sin(angle),0,std::cos(angle)}};
    },10,3,2);
}

constexpr Colour liner = 0x253136, seal = 0x151a1d;

void skirtSeal(Builder& mesh, int side, Skirt skirt, double width, double tail, double nose)
{
    const double length = nose-tail, mid = (nose+tail)/2, y = side*width;
    mesh.box({mid,y,.097},{length,.018,.13},seal,.11);
    mesh.box({mid,y+side*.01,.16},{length,.014,.023},nickel);
    if (skirt == Skirt::flexible) {
        for (int i = 0; i < 26; ++i) {
            const double x = tail+(i+.5)*length/26;
            mesh.box({x,y+side*.009,.089},{length/32,.006,.112},liner);
        }
    } else if (skirt == Skirt::sliding) {
        mesh.box({mid,y+side*.01,.044},{length,.013,.024},cream);
        for (int i = 0; i < 4; ++i) {
            const double x = tail+(i+.5)*length/4;
            mesh.box({x,y+side*.018,.143},{.042,.011,.128},steel);
            mesh.box({x,y+side*.025,.139},{.019,.009,.112},nickel);
        }
    } else {
        mesh.box({mid,y+side*.01,.068},{length,.008,.072},liner);
        for (int i = 0; i < 10; ++i) {
            const double x = tail+(i+.5)*length/10;
            mesh.box({x,y+side*.012,.122},{.016,.008,.016},nickel);
        }
    }
}

void pod(Builder& mesh, const Spec& spec, int side, Colour colour, Colour stripe)
{
    auto face = [&](Colour paint, auto points, double shine=.42) {
        if (side < 0) std::reverse(points.begin(),points.end());
        mesh.face(paint,points,shine);
    };
    const bool flexible = spec.skirt == Skirt::flexible;
    const double width = flexible ? .722 : (spec.skirt == Skirt::sliding ? .813 : .852);
    const double nose = flexible ? .821 : .994, tail = flexible ? -.589 : -.642;
    constexpr double inner = .232;
    const std::array<Vec,8> stations{{{tail,.416,.123},{-.46,.495,.082},{-.32,.521,.054},
        {-.16,.521,.042},{.035,.521,.046},{.35,.521,.067},{.59,.521,.098},{nose,.462,.155}}};
    auto section = [=](Vec p) {
        const auto [x,h,z] = p;
        return std::array<Vec,6>{{{x,side*inner,h},{x,side*(width-.055),h},
            {x,side*(width-.019),h-.012},{x,side*width,h-.046},{x,side*width,z},{x,side*inner,z}}};
    };
    auto a = section(stations.front());
    auto cap = section(stations.back());
    std::reverse(cap.begin(),cap.end());
    face(colour,a);
    face(colour,cap);
    const std::array paints{colour,stripe,colour,colour,steel,liner};
    for (std::size_t i = 1; i < stations.size(); ++i) {
        const auto b = section(stations[i]);
        for (std::size_t j = 0; j < a.size(); ++j) {
            const auto k = (j+1)%a.size();
            face(paints[j],std::array{a[j],b[j],b[k],a[k]});
        }
        for (double y : {inner+.037,width-.063}) {
            const Vec p = a.back(), q = b.back();
            face(nickel,std::array<Vec,4>{{{p.x,side*y,p.z-.002},{p.x,side*(y+.016),p.z-.002},
                {q.x,side*(y+.016),q.z-.002},{q.x,side*y,q.z-.002}}});
        }
        a = b;
    }
    const double end = flexible ? -1.232 : -1.578;
    const std::array<Vec,3> rows{{{end,.498,.255},{-.97,.47,.162},{tail,.515,.123}}};
    for (std::size_t i = 1; i < rows.size(); ++i) {
        const auto [x,w,h] = rows[i-1];
        const auto [u,v,k] = rows[i];
        face(steel,std::array<Vec,4>{{{x,side*w,h},{u,side*v,k},{u,side*inner,k},{x,side*inner,h}}});
        face(liner,std::array<Vec,4>{{{x,side*w,h},{u,side*v,k},{u,side*v,.054},{x,side*w,.054}}});
        face(liner,std::array<Vec,4>{{{x,side*inner,h},{x,side*inner,.058},
                                     {u,side*inner,.058},{u,side*inner,k}}});
    }
    mesh.box({end,side*.365,.255},{.022,.267,.013},nickel);

    // Rolled lip and radiator at the bottom of the sidepod intake.
    auto rim = [=](double u,double inset) {
        const double l = .365+inset, r = width-.045-inset;
        const double low = .224+inset, high = .417-inset, rad = .029-inset*.5;
        const double x = nose+u;
        return std::array<Vec,8>{{{x,l*side,low+rad},{x,(l+rad)*side,low},
            {x,(r-rad)*side,low},{x,r*side,low+rad},{x,r*side,high-rad},
            {x,(r-rad)*side,high},{x,(l+rad)*side,high},{x,l*side,high-rad}}};
    };
    const std::array rings{rim(0,0),rim(.035,.009),rim(.035,.025),rim(.003,.038)};
    const std::array finishes{colour,nickel,liner};
    for (std::size_t i = 1; i < rings.size(); ++i) {
        const auto& p = rings[i-1];
        const auto& q = rings[i];
        for (std::size_t j = 0; j < p.size(); ++j) {
            const auto k = (j+p.size()-1)%p.size();
            face(finishes[i-1],std::array{p[k],p[j],q[j],q[k]});
        }
    }
    face(ink,rings.back(),.04);
    for (int i = 0; i < 5; ++i)
        mesh.box({nose+.008,side*(width+.32)/2,.277+i*.022},{.006,width-.51,.004},steel);
    skirtSeal(mesh,side,spec.skirt,width,tail,nose);

    double y = side*(width-.226);
    mesh.box({.218,y,.522},{.49,.227,.005},ink);
    for (int j = 0; j < 8; ++j) {
        const double x = j*.058, low = y-.106, high = y+.106;
        mesh.face(colour,{{x,low,.548},{x+.044,low,.524},{x+.044,high,.524},{x,high,.548}});
        mesh.box({x,y,.547},{.007,.21,.006},nickel);
    }
    y = side*(width+.002);
    const struct { double z,thickness; Colour colour; } flashes[] = {
        {.294,.066,stripe},{.238,.012,stripe == cream ? gold : cream},
    };
    for (const auto [z,h,paint] : flashes)
        face(paint,std::array<Vec,4>{{{tail,y,z},{tail,y,z+h},{nose,y,z+h+.057},{nose,y,z+.057}}});
    roundel(mesh,spec.number,[=](double u,double v,double lift) {
        return Surface{{.192+side*v*.58,y+side*lift*.55,.32+(u-1.033)*.58},{0,double(side),0}};
    },.3,true,true);
    transfer(mesh,spec.sponsors[1],[=](double u,double v,double lift) {
        const double x = -.243+side*.43*u, slope = x < -.32 ? .026/.14 : 0;
        return Surface{{x,side*(width-.24+.144*v),.521+(x+.32)*slope+lift},Vec{-slope,0,1}.unit()};
    },8,10,1);
}

} // namespace

void makeWings(std::vector<Mesh>& parts, const Spec& spec, Colour colour, Colour stripe)
{
    const bool low = spec.wingStage == 3;
    Builder front(Part::frontWing), rear(Part::rearWing);
    for (const int s : {-1,1}) {
        if (spec.rearWing) {
            const double z = low ? .69 : 1.33;
            const Vec tip = low ? Vec{-1.66,.272*s,z} : Vec{-1.56,.477*s,z};
            rear.rod({-1.18,.128*s,.411},tip,.027);
            if (low) {
                rear.rod({-1.45,.113*s,.365},tip,.036,steel);
                rear.box({-1.69,.77*s,.713},{.50,.021,.166},ink);
                foil(rear,{0,-1.45,.46},{.765*s,-1.49,.42},z,spec.rearWing,colour,stripe,false,spec.sponsors[2]);
            } else {
                rear.rod({-1.05,.536*s,.34},tip,.027);
                rear.rod({-1.27,.12*s,.44},tip,.014,steel);
                foil(rear,{0,-1.415,.405},{.975*s,-1.415,.405},z,spec.rearWing,colour,stripe,
                     spec.wingStage == 1,spec.sponsors[2]);
            }
        }
        if (spec.frontWing) {
            const Vec tip = low ? Vec{.876*s,2.19,.34} : Vec{.804*s,2.115,.252};
            foil(front,{.248*s,2.278,.397},tip,.265,spec.frontWing,colour,stripe);
            front.rod({1.90,.218*s,.31},{2.238,.255*s,.24},.022,steel);
            front.rod({1.83,.18*s,.408},{2.02,.49*s,.272},.014);
        }
    }
    if (!front.empty()) parts.push_back(front.finish());
    if (!rear.empty()) parts.push_back(rear.finish());
}

void makeSidepods(Builder& mesh, const Spec& spec, Colour colour, Colour stripe)
{
    mesh.box({.045,0,.069},{1.836,.468,.064},liner);
    for (const int side : {-1,1}) {
        mesh.box({.045,side*.218,.038},{1.836,.027,.008},nickel);
        for (int i = 0; i < 7; ++i)
            mesh.box({-.75+i*.26,side*.182,.037},{.027,.027,.006},gold);
        pod(mesh,spec,side,colour,stripe);
    }
}

} // namespace df::coachwork::detail
