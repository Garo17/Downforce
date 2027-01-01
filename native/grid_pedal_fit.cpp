#include "grid_fit_internal.hpp"
#include <iostream>

namespace df::grid_fit {
namespace {
// Lemire's bounded draws match the uint32 path used for the original examples.
unsigned bounded(Stream& rng,unsigned width) {
    const unsigned minimum=(0u-width)%width;
    std::uint64_t product;
    do product=std::uint64_t(rng.next32())*width; while (unsigned(product)<minimum);
    return unsigned(product>>32);
}

struct Sample {
    std::array<float,20> x;
    std::array<float,2> y;
};
std::vector<Sample> examples(Stream& rng,std::size_t count) {
    std::vector<drivers::PedalFeatures> fields(count);
    for (auto& f:fields) {
        const unsigned mode=bounded(rng,12);
        f.gear=int(mode%6)+1;
        f.attack=mode>=6;
    }
    for (auto& f:fields) f.lowGear=std::array{1.,.96,.92}[bounded(rng,3)];
    for (auto& f:fields) f.delta=std::clamp(9*rng.normal<double>(),-8.,6.);
    for (auto& f:fields) f.load=1.6*rng.unit();
    for (auto& f:fields) { const double u=rng.unit(); f.risk=u*u; }
    for (auto& f:fields) if (rng.unit()>=.5) f.risk=0;
    for (auto& f:fields) f.exitPush=std::array{.55,.7,.95,1.}[bounded(rng,4)];
    for (auto& f:fields) if (rng.unit()>=.4) f.exitPush=0;
    for (auto& f:fields) f.slip=.2*rng.unit();
    for (auto& f:fields) f.speed=70*rng.unit();
    std::vector<Sample> result;
    result.reserve(count);
    for (auto& f:fields) {
        const bool hold=rng.unit()<.035;
        f.age=hold?-1:0;
        constexpr double caps[][7]={{0,.52,.75,.96,1,1,1},{0,.624,.9,1,1,1,1}};
        double gas=std::clamp(.13+(f.attack?.17:.15)*f.delta,0.,caps[f.attack][f.gear]);
        gas*=1-(f.attack?.25:.38)*f.load;
        double brake=std::clamp(-(f.attack?.16:.125)*f.delta,0.,f.attack?1.:.88);
        if (f.gear<=2 && f.exitPush>0 && gas>.02 && brake<.10 && f.slip<.118 && f.speed>10)
            gas=std::max(gas,.62+.30*f.exitPush);
        gas*=std::max(0.,1-3*f.risk)*(f.gear<=3?f.lowGear:1.);
        brake=std::max(brake,f.risk);
        result.push_back({f.encode(),{float(hold?-.03:gas==0?-.006:gas),float(hold?1.03:brake==0?-.006:brake)}});
    }
    return result;
}

std::array<double,72> gearbox() {
    // Signed shift margins are affine. Solve the original two-column least
    // squares problem in closed form over the 201 equally spaced speeds.
    constexpr double ratios[]{0,31,43,54,65,75,88};
    std::array<double,72> result{};
    for (int mode=0;mode<12;++mode) {
        const int gear=mode%6+1;
        const bool attack=mode>=6;
        for (int vote:{0,2}) {
            double sy=0,sxy=0;
            for (int i=0;i<=200;++i) {
                const double speed=i*.5;
                const double down=gear>1?ratios[gear-1]*(attack?.882:.82)-speed:-1.;
                const double up=gear<6?speed-ratios[gear]*(attack?.977:.96):-1.;
                const double target=vote?up:down;
                sy+=target; sxy+=(speed-50)*target;
            }
            const double slope=sxy/169175.;
            result[mode*6+vote]=slope;
            result[mode*6+vote+3]=sy/201-50*slope;
        }
    }
    return result;
}
} // namespace

void comparePedals(const drivers::Dense& source,const drivers::Dense& candidate) {
    Stream validation(198927);
    const auto test=examples(validation,16384);
    std::array<double,3> errors{};
    for (const auto& row:test) {
        const auto a=source.evaluate(row.x),b=candidate.evaluate(row.x);
        for (int i=0;i<2;++i) {
            errors[0]+=std::pow(a[i]-row.y[i],2);
            errors[1]+=std::pow(b[i]-row.y[i],2);
            errors[2]+=std::pow(a[i]-b[i],2);
        }
    }
    for (auto& value:errors) value=std::sqrt(value/(2*test.size()));
    std::cout<<"16,384 held-out pedal examples, RMSE packaged "<<errors[0]<<", candidate "<<errors[1]
             <<", prediction difference "<<errors[2]<<'\n';
}

npz::Archive trainPedals(unsigned epochs,unsigned seed) {
    Stream rng(seed);
    const auto rows=examples(rng,131072);
    Trainable<20,48> a;
    Trainable<48,48> b;
    Trainable<48,2> c;
    a.p.initialize(rng);b.p.initialize(rng);c.p.initialize(rng);
    unsigned step=0;
    std::vector<unsigned> order(rows.size());
    for (unsigned epoch=0;epoch<epochs;++epoch) {
        fitting::shuffle(order,rng);
        double loss=0;
        for (std::size_t start=0;start<rows.size();start+=512) {
            for (std::size_t i=start;i<start+512;++i) {
                const auto& row=rows[order[i]];
                const auto h=forward<true>(a.p,row.x);
                const auto k=forward<true>(b.p,h);
                auto error=forward<false>(c.p,k);
                for (int j=0;j<2;++j) {
                    error[j]-=row.y[j];
                    loss+=error[j]*error[j];
                    error[j]/=512;
                }
                const auto dk=propagate(c.p,k,error,c.g);
                const auto dh=propagate(b.p,h,dk,b.g);
                accumulate(a.g,row.x,dh);
            }
            const Step schedule(epoch<50?.003:epoch<75?.001:.0002,++step,false);
            a.update(schedule); b.update(schedule); c.update(schedule);
        }
        if (!std::isfinite(loss)) throw std::runtime_error("Non-finite pedal loss.");
        if ((epoch+1)%10==0 || epoch+1==epochs)
            std::cout<<epoch+1<<" epochs, training RMSE "<<std::sqrt(loss/(2*rows.size()))<<'\n'<<std::flush;
    }
    npz::Archive result;
    result["p0"]=npz::Array::make<double>({12,2,3},gearbox());
    packLayer(result,a.p,1);packLayer(result,b.p,3);packLayer(result,c.p,5);
    const auto net=drivers::Dense::from(result,"p",1,20,48,48,2);
    Stream heldOut(198927);
    const auto test=examples(heldOut,16384);
    double loss=0;
    for (const auto& row:test) {
        const auto prediction=net.evaluate(row.x);
        for (int j=0;j<2;++j) loss+=std::pow(prediction[j]-row.y[j],2);
    }
    std::cout<<"16,384 held-out examples, pedal RMSE "<<std::sqrt(loss/(2*test.size()))<<'\n';
    return result;
}
} // namespace df::grid_fit
