#include "adelaide_photo_internal.hpp"
#include "personnel_internal.hpp"

namespace df::adelaide::photo_detail {
namespace {
using personnel::detail::Builder;
using personnel::detail::xyz;
using personnel::detail::tau;
constexpr unsigned ivory=0xeee6cd, navy=0x1b3144, gold=0xffc232, amber=0xd68d1f;
constexpr unsigned black=0x10131a, body=0x252b35, grey=0x596674, steel=0xa2aeba, red=0xc52323;
constexpr std::array<unsigned,variants> skin{0xc78a65,0xe7a171,0xe8b188,0x9c6543,0xdc986a,0xebb992,0xb67451,0xdca284};
constexpr std::array<unsigned,variants> hair{0x36271c,0x693d31,0x5a534c,0x1c1716,0x372419,0xae703f,0x231816,0x4c3531};
constexpr std::array<unsigned,3> canvas{0x334866,0x3b4141,0x6b5743};

Builder lower(std::size_t index)
{
    Builder m;
    const auto trousers=canvas[index%canvas.size()];
    const double spread=index%3==0?.192:index%3==1?.155:.178;
    m.ball(xyz(0,.006,.877),xyz(.173,.109,.115),trousers,12,6);
    for (int side:{-1,1}) {
        const auto hip=xyz(side*.102,.008,.9),knee=xyz(side*(spread-.022),side*.071+.027,.485);
        const auto heel=xyz(side*spread,side*.108,.089);
        m.limb(hip,knee,{{0,.100,trousers},{.22,.103,trousers},{.63,.092,trousers},{1,.076,trousers}},10);
        m.limb(knee,heel,{{0,.078,trousers},{.37,.077,trousers},{.66,.066,trousers},{1,.059,trousers}},10);
        m.ball(heel+xyz(0,.066,-.025),xyz(.065,.147,.053),0x303138,12,5);
        m.box(heel+xyz(0,.055,-.076),xyz(.129,.227,.025),black);
        m.box(heel+xyz(side*.061,.073,-.044),xyz(.012,.118,.022),ivory);
        m.box(heel+xyz(0,-.058,-.034),xyz(.103,.025,.028),gold);
        for (int i=0;i<4;++i) m.rod(heel+xyz(-.034,.03+i*.018,.009),heel+xyz(.034,.033+i*.018,.010),.004,steel,6);
        const auto pocket=hip+xyz(side*.052,.075,-.129);
        m.box(pocket,xyz(.089,.046,.128),trousers);
        m.box(pocket+xyz(0,.021,.041),xyz(.094,.012,.029),0x30363e);
    }
    return m;
}

void stamp(Builder& m,int side)
{
    constexpr unsigned letters[][7]{{30,17,17,30,16,16,16},{30,17,17,30,20,18,17},
        {31,16,16,30,16,16,31},{15,16,16,14,1,1,30},{15,16,16,14,1,1,30}};
    const double y=side==1?.166:-.139;
    m.box(xyz(0,y,1.323),xyz(.269,.014,.092),navy);
    for (int l=0;l<5;++l) for (int row=0;row<7;++row) for (int col=0;col<5;++col) {
        if (!(letters[l][row]&(16u>>col))) continue;
        const auto x=side*((l-2)*6+col-2)*.0081;
        const auto z=1.323+(3-row)*.010;
        m.box(xyz(x,y+side*.008,z),xyz(.0083,.004,.0104),ivory);
    }
}

Builder upper(std::size_t index)
{
    Builder m;
    // Ring sections form the zippered vest rather than an exposed seam at the waist.
    const std::array rows{
        std::array{.879,.143,.087,-.002},std::array{.965,.160,.105,.007},
        std::array{1.056,.175,.117,.025},std::array{1.195,.177,.125,.029},
        std::array{1.305,.204,.127,.030},std::array{1.407,.194,.105,.057},
        std::array{1.482,.112,.073,.078},std::array{1.506,.073,.056,.094}};
    std::vector<Builder::Ring> rings;
    for (std::size_t i=0;i<rows.size();++i) {
        const auto [z,x,y,mid]=rows[i];
        auto& ring=rings.emplace_back(Builder::Ring{{},i==0?navy:gold});
        for (int p=0;p<12;++p) {
            const auto a=tau*p/12;
            ring.points.push_back(xyz(x*std::cos(a),mid+y*std::sin(a),z));
        }
    }
    m.loft(rings,.09f);
    m.rod(xyz(0,.096,1.457),xyz(0,.112,1.546),.061,skin[index],11,.09f);
    m.box(xyz(0,.143,1.153),xyz(.012,.011,.247),navy);
    m.box(xyz(0,.156,1.24),xyz(.025,.012,.031),steel);
    for (int side:{-1,1}) {
        stamp(m,side);
        const auto s=side<0?0u:1u;
        const auto shoulder=xyz(side*.146,side<0?.009:.131,1.392);
        m.limb(shoulder,elbows[s],{{0,.081,navy},{.20,.092,navy},{.53,.077,navy},{.88,.058,navy},{1.0,.055,grey}},11);
        m.rod(xyz(side*.069,.018,1.481),xyz(side*.129,.123,1.409),.022,navy,8);
        const std::array strap{xyz(side*.082,.084,1.446),xyz(side*.125,.185,1.39),
                               xyz(side*.136,.241,1.359),xyz(side*.105,.259,1.43)};
        for (std::size_t i=1;i<strap.size();++i) m.rod(strap[i-1],strap[i],.010,black,6);
    }
    m.box(xyz(-.081,.153,1.175),xyz(.083,.015,.101),ivory);
    m.box(xyz(-.081,.163,1.21),xyz(.080,.007,.019),red);
    m.box(xyz(-.098,.168,1.164),xyz(.028,.004,.032),grey);
    for (int i=0;i<3;++i) m.box(xyz(-.061,.165,1.175-.012*i),xyz(.027,.004,.004),black);
    for (double x:{.047,.11}) {
        m.box(xyz(x,.15,1.135),xyz(.056,.039,.110),amber);
        m.box(xyz(x,.161,1.177),xyz(.062,.039,.032),gold);
        m.box(xyz(x,.183,1.175),xyz(.024,.008,.012),steel);
    }
    m.box(xyz(.172,.005,.988),xyz(.086,.091,.115),navy);
    m.rod(xyz(.228,.014,.835),xyz(.228,.014,1.046),.06,body,14,.17f);
    m.rod(xyz(.228,.014,1.040),xyz(.228,.014,1.054),.065,red,14,.11f);
    m.rod(xyz(.228,.014,1.053),xyz(.228,.014,1.079),.066,black,14,.16f);
    return m;
}

Builder portrait(std::size_t index)
{
    Builder m;
    const auto face=skin[index], cut=hair[index];
    const Vec jaw=xyz(-.035,.102,1.501);
    const std::array rows{
        std::array{.00,.044,.061,.026},std::array{.024,.059,.076,.023},
        std::array{.050,.070,.086,.014},std::array{.080,.078,.096,.005},
        std::array{.108,.080,.102,.002},std::array{.139,.079,.104,-.003},
        std::array{.171,.078,.101,-.005},std::array{.205,.062,.077,-.007},
        std::array{.228,.038,.044,-.010}};
    std::vector<Builder::Ring> rings;
    for (const auto& [z,x,y,centre]:rows) {
        auto& ring=rings.emplace_back(Builder::Ring{{},face});
        for (int i=0;i<16;++i) {
            const auto a=tau*i/16;
            ring.points.push_back(jaw+xyz(x*std::cos(a),centre+y*std::sin(a),z));
        }
    }
    m.loft(rings,.09f);
    m.ball(jaw+xyz(0,.102,.098),xyz(.019,.031,.031),face,10,5);
    m.ball(jaw+xyz(0,-.031,.166),xyz(.082,.085,.071),cut,14,7);
    m.rod(jaw+xyz(-.023,.091,.049),jaw+xyz(.023,.091,.049),.003,0x814739,8);
    for (int side:{-1,1}) {
        m.ball(jaw+xyz(side*.079,-.010,.103),xyz(.017,.028,.032),face,10,5);
        m.ball(jaw+xyz(side*.034,.096,.125),xyz(.014,.008,.007),ivory,8,5);
        m.ball(jaw+xyz(side*.033,.101,.126),xyz(.006,.005,.006),0x2a2424,8,5);
        m.rod(jaw+xyz(side*.015,.104,.144),jaw+xyz(side*.054,.091,.143),.004,cut,6);
        if (index%3==0) m.rod(jaw+xyz(0,.110,.068),jaw+xyz(side*.033,.088,.060),.006,cut,6);
    }
    if (index%4==0 || index%4==3) {
        const bool longLens=index%2==0;
        m.ball(jaw+xyz(0,-.006,.186),xyz(.090,.108,.057),longLens?ivory:navy,14,6);
        m.ball(jaw+xyz(0,.100,.168),xyz(.083,.067,.008),longLens?navy:red,13,4);
        m.box(jaw+xyz(0,.098,.2),xyz(.028,.007,.017),gold);
    }
    return m;
}

Builder sleeve(std::size_t index)
{
    Builder m;
    m.limb({},xyz(0,.30),{{0,.055,navy},{.22,.053,navy},{.68,.040,navy},
                         {.83,.043,black},{.92,.036,grey},{1,.032,skin[index]}},10);
    return m;
}

void barrel(Builder& m,bool longLens)
{
    const auto shell=longLens?ivory:body;
    const double front=longLens?.58:.36,rim=longLens?.085:.064,glass=front-(longLens?.103:.066);
    struct Band { double y,r;unsigned paint; };
    std::vector<Band> bands{{.099,.046,steel},{.114,.046,steel},{.119,.049,body},{.135,.050,shell},
        {.162,.050,shell},{.164,.052,black},{.178,.052,black},{.181,.050,shell},{.250,.050,shell}};
    if (longLens) bands.insert(bands.end(),{{.271,.056,shell},{.278,.057,black},{.355,.057,black},
                                         {.360,.055,shell},{.384,.055,shell}});
    bands.insert(bands.end(),{{glass-.029,rim-.009,shell},{glass-.018,rim-.009,longLens?red:gold},
        {glass-.015,rim,black},{glass,rim,body},{front-.014,rim,shell},{front,rim,black},
        {front,rim-.007,grey},{glass,rim-.007,black},{glass,rim-.016,body},
        {glass+.002,rim-.018,0x275d6a},{glass+.004,rim-.026,0x1b3156},{glass+.005,rim*.48,0x402f58},
        {glass+.006,rim*.34,0x0a1126}});
    constexpr int sides=20;
    const auto p=[&](const Band& ring,int step) {
        const auto phase=tau*step/sides;
        return xyz(ring.r*std::cos(phase),ring.y,-ring.r*std::sin(phase));
    };
    for (std::size_t j=1;j<bands.size();++j) for (int i=0;i<sides;++i) {
        const auto a=bands[j-1],b=bands[j];
        m.face(b.paint,{p(a,i),p(a,i+1),p(b,i+1),p(b,i)},.19f);
    }
    std::array<Vec,sides> filter;
    for (int i=0;i<sides;++i) filter[i]=p(bands.back(),sides-i);
    m.face(0x080d15,filter,.82f);
    m.ball(xyz(.29*rim,glass+.007,.31*rim),xyz(.011,.001,.006),0xb2dfea,9,4);
    m.ball(xyz(.12*rim,glass+.008,.22*rim),xyz(.003,.001,.003),ivory,7,4);
    m.box(xyz(0,.212,.049),xyz(.035,.057,.005),body);
    for (int i=0;i<7;++i) m.box(xyz(0,.194+i*.006,.052),xyz(i%3==0?.021:.009,.002,.002),ivory);
}

Builder camera(bool longLens)
{
    Builder m;
    m.box(xyz(0,.071,-.01),xyz(.17,.068,.097),body);
    m.box(xyz(0,.069,-.068),xyz(.166,.066,.026),black);
    m.box(xyz(-.076,.084,-.012),xyz(.040,.073,.094),black);
    m.box(xyz(-.076,.110,.025),xyz(.039,.026,.009),red);
    m.rod(xyz(-.076,.094,.033),xyz(-.076,.094,.04),.009,steel,12,.1f);
    for (double x:{-.054,.060}) m.rod(xyz(x,.063,.036),xyz(x,.063,.050),.017,grey,12,.27f);
    m.box(xyz(0,.068,.044),xyz(.066,.078,.044),black);
    m.box(xyz(0,.018,.042),xyz(.042,.032,.033),black);
    m.box(xyz(0,.065,.072),xyz(.042,.041,.014),steel);
    m.box(xyz(0,.069,.126),xyz(.060,.054,.096),body);
    m.box(xyz(0,.098,.122),xyz(.046,.006,.037),0x7e1524);
    m.box(xyz(0,.081,.187),xyz(.093,.091,.059),black);
    m.box(xyz(0,.128,.187),xyz(.083,.006,.045),0xb4c3cb);
    for (int i=0;i<5;++i) m.box(xyz(0,.132,.170+i*.0085),xyz(.079,.002,.003),ivory);
    barrel(m,longLens);
    constexpr unsigned gloves=0x3c3d44;
    m.ball(grips[0],xyz(.036,.045,.053),gloves,9,6);
    m.ball(grips[1],xyz(.045,.052,.035),gloves,9,6);
    for (int i=0;i<4;++i) {
        const auto z=.031-i*.022;
        m.rod(xyz(-.110,.086,z),xyz(-.078,i==0?.094:.112,z),.011,gloves,8);
        const auto y=.191+i*.021;
        m.rod(xyz(.018,y,-.078),xyz(-.044,y,-.040),.011,gloves,8);
        m.rod(xyz(-.044,y,-.040),xyz(-.05,y,-.013),.011,gloves,8);
    }
    return m;
}

Builder flash(bool longLens)
{
    Builder m;
    m.ball(xyz(0,.151,.187),xyz(.056,.039,.035),0xffffff,12,6,.12f);
    for (int i=0;i<8;++i) {
        constexpr std::array ray{.17,.105,.143,.084};
        const auto a=tau*i/8+(longLens?.11:-.13);
        const auto c=std::cos(a),s=std::sin(a);
        const auto p=[&](double r,double d) {return xyz(c*r-s*d,.155,.187+s*r+c*d);};
        m.face(0xc6e9ff,{p(0,-.012),p(0,.012),p(ray[i%4],0)});
        m.face(0xc6e9ff,{p(0,.012),p(0,-.012),p(ray[i%4],0)});
    }
    for (auto& v:m.data) for (auto& channel:v.colour) channel*=2.5f;
    return m;
}
} // namespace

Cast::Cast()
{
    for (std::size_t i=0;i<figures.size();++i) {
        auto& figure=figures[i];
        figure.legs.upload(lower(i).data);
        figure.shirt.upload(upper(i).data);
        figure.head.upload(portrait(i).data);
        figure.forearm.upload(sleeve(i).data);
    }
    for (std::size_t i=0;i<lenses.size();++i) {
        lenses[i].upload(camera(i==0).data);
        flashes[i].upload(flash(i==0).data);
    }
}
} // namespace df::adelaide::photo_detail

namespace df::adelaide {

void Press::draw(const graphics::Program& shader,const Camera* camera,Vec origin,float span,bool drawFlash)
{
    if (!data->installed) return;
    const auto model=shader.location("model");
    const auto draw=[&](const graphics::Geometry& mesh,const Matrix& transform) {
        gl::UniformMatrix4fv(model,1,GL_TRUE,transform.m[0]);
        mesh.draw();
    };
    for (std::size_t i=0;i<data->poses.size();++i) {
        const auto& pose=data->poses[i];
        const auto centre=pose.legs.axis(3)+Vec{0,0,1};
        if (camera) {
            if (!camera->sphere(centre,1.5f) || camera->distance(centre)>240) continue;
        } else {
            const auto delta=centre-origin;
            if (delta.dot(delta)>(span+1.5f)*(span+1.5f)) continue;
        }
        if (!data->cast) data->cast=std::make_unique<photo_detail::Cast>();
        const auto& cast=*data->cast;
        const auto& actor=cast.figures[i%cast.figures.size()];
        draw(actor.legs,pose.legs);
        draw(actor.shirt,pose.torso);
        draw(actor.head,pose.head);
        for (const auto& forearm:pose.forearms) draw(actor.forearm,forearm);
        draw(cast.lenses[i%2],pose.lens);
        if (camera && drawFlash && pose.flash) draw(cast.flashes[i%2],pose.lens);
    }
}

} // namespace df::adelaide
