#include "gl.hpp"
#include "pit_desk.hpp"
#include "tyre_review.hpp"
#include <cmath>
#include <numeric>
#include <ranges>

namespace df::ui {
namespace {
using pit::corner;
using pit::name;
using pit::pct;
constexpr Colour blue=0x246788;
constexpr std::array headings{"TREAD HEAT & WEAR","RUBBER CONDITION","TYRE PRESSURES"};
struct Review {
    std::string parent;
    TyrePage page=TyrePage::tread;
    int selection=2;
};
struct Diagnosis {
    std::string title,detail;
    Colour shade=teal;
};
double surface(const WheelTyreState& tyre) {
    return (tyre.tread[0].temperature+tyre.tread[1].temperature+tyre.tread[2].temperature)/3.;
}
double peak(const WheelTyreState& tyre,double WheelTread::*metric) {
    return std::ranges::max(tyre.tread|std::views::transform([metric](const auto& band){return band.*metric;}));
}
int worst(const WheelSystem& w,auto reading) {
    return int(std::ranges::max_element(w.state.tyres,{},reading)-w.state.tyres.begin());
}
Diagnosis damaged(const WheelSystem& w,bool race) {
    const auto punctured=std::ranges::find_if(w.state.tyres,[](const auto& tyre){return tyre.punctured || tyre.pressure<=0;});
    if (punctured!=w.state.tyres.end())
        return {std::string(corner[punctured-w.state.tyres.begin()])+" PUNCTURE",
            race?"Box now for fresh tyres.":"Replace the damaged set.",red};
    const auto i=worst(w,&WheelTyreState::leak);
    if (w.state.tyres[i].leak>0) return {std::string(corner[i])+" AIR LEAK","Losing "+fixed(w.state.tyres[i].leak,2)+
        " PSI/s. "+(race?"Box for fresh tyres.":"Replace the damaged set."),red};
    return {};
}
Diagnosis treadDiagnosis(const WheelSystem& w) {
    if (w.state.tyreAge<.1) return {"TREAD WARMING","Too little running to diagnose the tread pattern.",blue};
    std::array<double,3> temperatures{};
    double mostWear=0;
    for (const auto& tyre:w.state.tyres) for (int j=0;j<3;++j) {
        temperatures[j]+=tyre.tread[j].temperature/4.;
        mostWear=std::max(mostWear,tyre.tread[j].wear);
    }
    if (mostWear>=.8) return {"TREAD WEAR",mostWear>=1?"A section is at the wear limit.":"A section has entered the last 20% of its life.",red};
    const auto [inner,middle,outer]=temperatures;
    const auto crown=middle-(inner+outer)/2;
    if (crown>4) return {"HOT MIDDLE","Try lowering cold pressure on the next set.",red};
    if (crown< -4) return {"HOT SHOULDERS","Try raising cold pressure on the next set.",red};
    if (inner-outer>7) return {"INNER EDGES HOT","Try less negative camber on the next run.",red};
    if (outer-inner>7) return {"OUTER EDGES HOT","Check camber under load.",red};
    const auto [low,high]=treadWindow(w.setup.tyres.compound);
    const auto temp=(inner+middle+outer)/3;
    if (temp<low) return {"BELOW WORKING RANGE","Allow more warm-up.",blue};
    if (temp>high) return {"ABOVE WORKING RANGE","Ease the pace to bring temperatures down.",red};
    return {"EVEN TREAD TEMPERATURE","The average is within the compound’s working range."};
}
Diagnosis rubberDiagnosis(const WheelSystem& w) {
    const auto& tyres=w.state.tyres;
    const auto casing=worst(w,&WheelTyreState::risk);
    if (tyres[casing].risk>=.75) return {std::string(corner[casing])+" CASING DAMAGE","Replace this set before it fails.",red};
    auto blisters=[](const auto& t){return peak(t,&WheelTread::blister);};
    auto grains=[](const auto& t){return peak(t,&WheelTread::grain);};
    const auto b=worst(w,blisters),s=worst(w,&WheelTyreState::spot),g=worst(w,grains);
    const auto blister=blisters(tyres[b]),spot=tyres[s].spot,grain=grains(tyres[g]);
    if (std::max({blister,spot,grain})<.05) return {"NO SIGNIFICANT RUBBER DAMAGE",""};
    if (grain>std::max(blister,spot) && std::max(blister,spot)<.65)
        return {std::string(corner[g])+" GRAINING","Avoid sliding as the tread warms up.",blue};
    if (blister>=spot) return {std::string(corner[b])+" BLISTERING","Ease the pace. Fresh tyres clear the damage.",red};
    return {std::string(corner[s])+" FLAT SPOT","Reduce brake lock-ups. Fit fresh tyres for a smooth ride.",red};
}
std::string_view pressureStatus(const WheelTyreState& t,bool wet) {
    if (t.punctured || t.pressure<=0) return "FLAT";
    if (t.leak>0) return "AIR LEAK";
    if (t.air<(wet?45:60)) return "WARMING";
    if (t.pressure>t.targetPressure+2) return "ABOVE TARGET";
    if (t.pressure<t.targetPressure-2) return "BELOW TARGET";
    return "ON TARGET";
}
Colour pressureColour(std::string_view status) {
    if (status=="WARMING") return blue;
    return status=="ON TARGET"?teal:red;
}
Diagnosis pressureDiagnosis(const WheelSystem& w) {
    const bool wet=w.setup.tyres.compound==TyreCompound::wet;
    double margin=2;
    std::optional<int> worstCorner;
    bool warming=false;
    for (int i=0;i<4;++i) {
        const auto& t=w.state.tyres[i];
        const auto status=pressureStatus(t,wet);
        warming|=status=="WARMING";
        const auto delta=std::abs(t.pressure-t.targetPressure);
        if ((status=="ABOVE TARGET" || status=="BELOW TARGET") && delta>margin) {margin=delta;worstCorner=i;}
    }
    if (worstCorner) {
        const auto i=*worstCorner;
        const auto& t=w.state.tyres[i];
        const auto low=t.pressure<t.targetPressure;
        return {std::string(corner[i])+(low?" BELOW TARGET":" ABOVE TARGET"),
            std::string(low?"Raise ":"Lower ")+std::string(corner[i])+" cold pressure on the next set.",red};
    }
    if (warming) return {"PRESSURE WARMING","Allow the air to warm before adjusting cold pressures.",blue};
    return {"PRESSURES ON TARGET","All four tyres are within 2 PSI of their targets."};
}
Colour heatColour(double temp,TyreCompound compound) {
    const auto [low,high]=treadWindow(compound);
    return temp<low?blue:temp>high?red:teal;
}
std::string signedPsi(double psi) {return (psi>0?"+":"")+fixed(psi,1);}
void readings(Board& b,Box area,const WheelSystem& wheels,TyrePage page,bool compare) {
    const auto compound=wheels.setup.tyres.compound;
    const bool wet=compound==TyreCompound::wet;
    const std::array tread{"INNER","MIDDLE","OUTER"};
    const std::array condition{"GRAIN","BLISTER","FLAT SPOT","CASING"};
    const std::array pressures{"COLD","LIVE","RISE","TARGET","AIR °C","CARCASS °C"};
    auto labels=page==TyrePage::tread?std::span<const char* const>(tread):
        page==TyrePage::condition?std::span<const char* const>(condition):std::span<const char* const>(pressures);
    const float gutter=compare?52.f:79.f;
    auto cell=Box{area.x+gutter,area.y,area.w-gutter,1};
    for (int col=0;col<int(labels.size());++col) {
        const auto c=cell.column(col,int(labels.size()),6);
        b.label(c.cx(),area.y,labels[col],10,dim,Face::mono,c.w,Align::centre);
    }
    for (int i=0;i<4;++i) {
        const auto row=Box{area.x,area.y+28+i*63,area.w,57};
        b.rect(row,i%2?paper:field);
        const auto& tyre=wheels.state.tyres[i];
        b.label(row.x+12,row.y+15,corner[i],15,ink);
        for (int col=0;col<int(labels.size());++col) {
            const auto c=cell.column(col,int(labels.size()),6);
            if (page==TyrePage::tread) {
                const auto& band=tyre.tread[col];
                const auto shade=heatColour(band.temperature,compound);
                b.rect({c.x+4,row.y+5,c.w-8,28},mix(card,shade,.22f));
                b.label(c.cx(),row.y+12,fixed(band.temperature,1)+"°",15,shade,Face::mono,c.w-8,Align::centre);
                b.label(c.cx(),row.y+38,pct(band.wear,1)+" used",10,dim,Face::mono,c.w,Align::centre);
            } else if (page==TyrePage::condition) {
                const auto values=std::array{peak(tyre,&WheelTread::grain),peak(tyre,&WheelTread::blister),tyre.spot,tyre.risk};
                const auto shade=std::array{blue,red,0x995c18u,red}[col];
                b.label(c.cx(),row.y+11,pct(values[col]),14,values[col]>=.05?shade:dim,Face::mono,c.w,Align::centre);
                b.meter({c.x+8,row.y+31,c.w-16,4},values[col],shade);
                if (!compare && col<2) {
                    const auto metric=col==0?&WheelTread::grain:&WheelTread::blister;
                    b.label(c.cx(),row.y+41,pct(tyre.tread[0].*metric)+"  /  "+pct(tyre.tread[1].*metric)+"  /  "+pct(tyre.tread[2].*metric),
                        10,dim,Face::mono,c.w-10,Align::centre);
                }
            } else {
                const auto status=pressureStatus(tyre,wet);
                const std::array values{fixed(tyre.cold),fixed(tyre.pressure),signedPsi(tyre.pressure-tyre.cold),
                    fixed(tyre.targetPressure),fixed(tyre.air,0),fixed(tyre.carcass,0)};
                const auto shade=pressureColour(status);
                b.label(c.cx(),row.y+11,values[col],14,col==1?shade:ink,Face::mono,c.w-4,Align::centre);
                if (col==1) b.label(c.cx(),row.y+36,status,9,shade,Face::mono,c.w+21,Align::centre);
            }
        }
    }
}
void cardFor(Front& f,Box area,int i,TyrePage page,bool compare) {
    const auto& w=f.recording->weekend();const auto& r=w.race();
    const auto& wheels=r.vehicle(i).wheels;
    const auto compound=wheels.setup.tyres.compound;
    auto& b=f.b;
    b.panel(area);
    b.rect({area.x,area.y,area.w,83},dark);
    b.title(area.x+15,area.y+13,digits(r.cars[i].number),28,gold,43);
    b.label(area.x+70,area.y+17,w.spec().grid[i].name,18,card,Face::bold,area.w-250);
    const auto id=w.stock().fitted[i];
    b.label(area.right()-15,area.y+17,id>=0?std::string(setCodes[id]):"",14,pit::mint,Face::mono,132,Align::right);
    b.label(area.x+70,area.y+48,std::string(pit::type[int(compound)])+"   /   "+fixed(wheels.state.tyreAge,1)+" LAPS ON SET",11,pit::mint);
    const auto [low,high]=treadWindow(compound);
    const auto temp=std::accumulate(wheels.state.tyres.begin(),wheels.state.tyres.end(),0.,
        [](double sum,const auto& tyre){return sum+surface(tyre)/4.;});
    std::string detail;
    if (page==TyrePage::tread) detail="WORKING RANGE  "+fixed(low,0)+"–"+fixed(high,0)+" °C    /    AVERAGE  "+fixed(temp,1)+" °C";
    if (page==TyrePage::condition) detail=compare?"PEAK BY TYRE":"TREAD BANDS   /   INNER, MIDDLE, OUTER";
    if (page==TyrePage::pressure) detail="PSI    /    COLD AT 20 °C    /    LIVE RISE FROM COLD";
    name(b,area.x+16,area.y+101,detail,area.w-30,teal);
    readings(b,{area.x+13,area.y+133,area.w-26,280},wheels,page,compare);
    auto diagnosis=damaged(wheels,!w.done() && w.report().run==Run::race);
    if (diagnosis.title.empty()) {
        switch (page) {
        case TyrePage::tread:diagnosis=treadDiagnosis(wheels);break;
        case TyrePage::condition:diagnosis=rubberDiagnosis(wheels);break;
        case TyrePage::pressure:diagnosis=pressureDiagnosis(wheels);break;
        }
    }
    const auto at=area.bottom()-80;
    b.rect({area.x+13,at,area.w-26,65},mix(card,diagnosis.shade,.08f));
    b.rect({area.x+13,at,3,65},diagnosis.shade);
    b.label(area.x+25,at+12,diagnosis.title,12,diagnosis.shade,Face::mono,area.w-50);
    b.label(area.x+25,at+35,diagnosis.detail,14,ink,Face::body,area.w-50);
}
}
bool tyreReviewAvailable(const Weekend& w) {return w.started() && (w.done() || w.liveTelemetry());}
void openTyreReview(Front& f,TyrePage page) {
    if (!f.recording || !tyreReviewAvailable(f.recording->weekend())) return;
    auto& review=f.state<Review>("tyre review");
    if (f.page!="tyre-review") review={f.page,page,2};
    else review.page=page;
    f.held.fill(false);
    f.go("tyre-review");
}
bool tyreReviewPage(Front& f) {
    if (f.page!="tyre-review") return false;
    const auto& w=f.recording->weekend();const auto& spec=w.spec();
    auto& review=f.state<Review>("tyre review");
    auto& b=f.b;
    pit::top(b,w,w.done()?"TYRE DEBRIEF":"TYRE TELEMETRY",upper(readable(spec.track)));
    b.title(51,106,headings[int(review.page)],36,ink,498);
    for (int i=0;i<3;++i) {
        f.select("review-tyres-"+std::to_string(i),Box{627,100,600,44}.column(i,3,8),
            std::array{"TREAD   Y","CONDITION   U","PRESSURE   O"}[i],std::array{'Y','U','O'}[i],i==int(review.page),
            [&review,i]{review.page=TyrePage(i);});
    }
    const auto& race=w.race();
    for (int i=0;i<3;++i)
        f.select("review-driver-"+std::to_string(i),Box{51,703,587,43}.column(i,3,9),
            (i==2?"COMPARE":"CAR "+digits(race.cars[i].number))+"   "+char('7'+i),'7'+i,i==review.selection,
            [&review,i]{review.selection=i;});
    if (review.selection==2) {
        for (int i=0;i<2;++i) cardFor(f,Box{51,166,1176,512}.column(i,2,20),i,review.page,true);
    } else cardFor(f,{179,166,922,512},review.selection,review.page,false);
    f.button({"close-tyre-review","BACK   ESC",VK_ESCAPE,Style::soft},{1022,703,205,43},[&f,&review]{f.go(review.parent);});
    return true;
}
}
