#include "grid_train.hpp"
#include "drive_ui_internal.hpp"
#include "research_rng.hpp"
#include <cmath>
#include <iostream>

namespace df::grid_fit {
namespace {
using Lap=ui::driving::HotLap;
using Sample=std::array<double,96>; // 6 styles, 14 heads and two gates
constexpr std::array push{1.,.30,.70,.95,.55,.12};
double unit(double x) {return std::clamp(x,0.,1.);}

// Normal equations in a symmetric lower band. The road's seven adjacent
// Gaussian units overlap at most six others on either side. By alternating
// from the two ends of the lap we keep even the wraparound entries local.
template<int Width>
struct System {
    std::vector<std::array<double,Width+1>> rows;
    explicit System(std::size_t count):rows(count) {}
    double& at(int row,int col) { return rows.at(row).at(row-col); }
    void factor() {
        for (int i=0;i<int(rows.size());++i) {
            const int lo=std::max(0,i-Width);
            for (int j=lo;j<=i;++j) {
                double value=at(i,j);
                for (int k=lo;k<j;++k) value-=at(i,k)*at(j,k);
                if (i==j && !(value>1e-12)) throw std::runtime_error("Rank-deficient road fit.");
                at(i,j)=i==j?std::sqrt(value):value/at(j,j);
            }
        }
    }
    template<class Rhs> void solve(Rhs& rhs) {
        const int size=int(rows.size());
        auto subtract=[&](int i,int j,double weight) {
            for (std::size_t k=0;k<rhs[i].size();++k) rhs[i][k]-=weight*rhs[j][k];
        };
        for (int i=0;i<size;++i) {
            for (int j=std::max(0,i-Width);j<i;++j) subtract(i,j,at(i,j));
            for (auto& x:rhs[i]) x/=at(i,i);
        }
        for (int i=size-1;i>=0;--i) {
            for (int j=i+1;j<std::min(size,i+Width+1);++j) subtract(i,j,at(j,i));
            for (auto& x:rhs[i]) x/=at(i,i);
        }
    }
};

struct Traffic {
    std::array<std::array<double,7>,64> design;
    System<6> gram{7};
    Traffic() {
        research::EvolutionStream rng(1989);
        for (auto& row:design) {
            row={1,55*rng.unit(),-10+25*rng.unit(),-2.5+2.5*rng.unit(),90*rng.unit(),std::nearbyint(rng.unit()),0};
            row[6]=row[4]*row[5];
            for (int i=0;i<7;++i) for (int j=0;j<=i;++j) gram.at(i,j)+=row[i]*row[j];
        }
        gram.factor();
    }
    void fit(double* output,int s,double aggression) {
        std::array<std::array<double,1>,7> rhs{};
        for (const auto& row:design) {
            const bool free=row[5]==0;
            const bool narrow=s>270 && s<570 && free;
            const double room=narrow?7.8:8.2;
            const double delay=narrow?.055:(s>1490 && s<1860?.06:.12);
            double demand=(row[2]-.75*(row[1]-room-delay*row[4])-.08*9.81*row[3])*.15;
            if (s>300 && s<3100 && free) demand-=aggression*.08;
            for (int i=0;i<7;++i) rhs[i][0]+=row[i]*demand;
        }
        gram.solve(rhs);
        for (int i=0;i<7;++i) output[i]=rhs[i][0];
    }
};

std::vector<Sample> labels(const Lap& classic,const Lap& attack,int count) {
    Traffic traffic;
    std::vector<Sample> examples(count);
    for (int k=0;k<6;++k) {
        const bool fast=k%3==0;
        const auto& driver=fast?attack:classic;
        for (int s=0;s<count;++s) {
            auto* y=examples[s].data()+16*k;
            const double line=driver.offset(s);
            const bool pinch=s>=400 && s<780;
            y[0]=std::min(line,s>=3100?-3.45:pinch?-2.4:-2.65);
            y[1]=line;
            struct Cut { int apex; double metres,span; };
            for (auto [apex,metres,width]:std::array<Cut,5>{{{196,-1.60,20},{226,1.75,20},{1231,-1.65,45},
                                                           {1319,1.45,45},{1793,1.80,45}}})
                y[1]+=push[k]*metres*unit(1.5*(1-std::abs(s-apex)/width));
            y[2]=std::max(line,pinch?2.3:1.85-std::max(0,s-3460)*.009);
            y[3]=s<1100?classic.offset(s)-line:0;
            const int ahead=(s+(fast?6:7))%count;
            y[4]=driver.target(ahead);
            for (int apex:{651,1437}) y[4]+=.6*push[k]*unit(std::min(ahead-apex+120,apex+15-ahead)/25.);
            y[5]=s>=260 && s<1100 && (s<=270 || s>=570)?classic.target(ahead)-y[4]:0;
            if (push[k]>.5) for (int apex:{651,807,956,1437,2711,3451})
                if (s>=apex && s<=apex+10) y[6]=push[k];
            traffic.fit(y+7,s,push[k]);
            y[14]=58-y[4];
            y[15]=s>=470 && s<=740?1:-1;
        }
    }
    return examples;
}

struct Basis {
    std::array<int,7> units;
    std::array<double,7> weights;
    Basis(int s,int n,int size) {
        const double x=double(s)*(double(size)/n);
        const int centre=int(std::nearbyint(x));
        double total=0;
        for (int j=0;j<7;++j) {
            const auto i=centre-3+j;
            units[j]=(i+size)%size;
            const double z=(x-i)/.75;
            total+=(weights[j]=std::exp(-.5*z*z));
        }
        for (auto& w:weights) w/=total;
    }
};

std::vector<float> fitRoad(const std::vector<Sample>& examples) {
    const int n=int(examples.size()),size=n/3;
    auto index=[size](int i){return i<(size+1)/2?2*i:2*(size-1-i)+1;};
    System<12> gram(size);
    std::vector<Sample> rhs(size);
    for (int s=0;s<n;++s) {
        const Basis basis(s,n,size);
        for (int j=0;j<7;++j) {
            const int row=index(basis.units[j]);
            const auto w=basis.weights[j];
            for (int k=0;k<7;++k) {
                const int col=index(basis.units[k]);
                if (row>=col) gram.at(row,col)+=w*basis.weights[k];
            }
            for (int o=0;o<96;++o) rhs[row][o]+=examples[s][o]*w;
        }
    }
    gram.factor();
    gram.solve(rhs);
    std::vector<float> params;
    params.reserve(std::size_t(size)*96);
    for (int i=0;i<size;++i) for (double v:rhs[index(i)]) params.push_back(float(v));
    Sample mse{};
    for (int s=0;s<n;++s) {
        const Basis basis(s,n,size);
        for (int j=0;j<96;++j) {
            double y=0;
            for (int k=0;k<7;++k) y+=basis.weights[k]*params[96*basis.units[k]+j];
            const double e=y-examples[s][j];
            mse[j]+=e*e/n;
        }
    }
    double line=0,speed=0;
    for (int i=0;i<6;++i) {
        line=std::max(line,std::sqrt(mse[16*i+1]));
        speed=std::max(speed,std::sqrt(mse[16*i+4]));
    }
    std::cout<<n<<" stations, "<<size<<" Gaussian units. Maximum style RMSE "<<line<<" m, "<<speed<<" m/s.\n";
    return params;
}
} // namespace

npz::Archive trainRoad(const Options& options) {
    const auto course=academy::Course::load(options.assets,options.models);
    const df::Course route{course.nodes,course.specialists->adelaide};
    const auto data=options.assets/"data";
    if (!options.corners.empty()) {
        adelaide::setCornerCandidateDirectory(options.corners);
        adelaide::validateCornerCandidates(course.specialists);
    }
    auto lap=[&](Lap::Tune tune) {
        const auto plan=adelaide::playableCornerPlan(data,tune,course.specialists);
        return Lap(plan,course.specialists,route,std::nullopt,tune);
    };
    const int n=int(course.nodes.size());
    const auto spatial=fitRoad(labels(lap(Lap::Tune::classic),lap(Lap::Tune::attack),n));
    std::array<double,30> styles{};
    for (int k=0;k<6;++k) {
        const bool attack=k%3==0;
        const std::array style{double(attack),1.-.04*(k%3),(k%2?22:15)*tickSeconds,attack?.20:.10,attack?.25:.14};
        std::copy(style.begin(),style.end(),styles.begin()+5*k);
    }
    std::array<double,42> gains;
    gains.fill(1.);
    gains[6]=.70;gains[10]=1.6;gains[28+4]=.91;
    // The gap target is exactly affine, y=55-gap.
    const std::array gate{55.,-1.};
    npz::Archive result;
    result["samples"]=npz::Array::number<std::int64_t>(n);
    result["style"]=npz::Array::make<double>({6,5},styles);
    result["gains"]=npz::Array::make<double>({3,14},gains);
    result["gate"]=npz::Array::make<double>({2},gate);
    result["spatial"]=npz::Array::make<float>({std::size_t(n/3),6,16},spatial);
    drivers::Networks().loadRoad(result);
    return result;
}
} // namespace df::grid_fit
