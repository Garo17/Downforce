#include "grid_train.hpp"
#include "research_rng.hpp"
#include <cmath>
#include <iostream>

namespace df::grid_fit {
namespace {
using InputRow=std::array<double,5>;
using Target=std::array<double,4>;
using Bounds=std::array<std::array<double,2>,5>;

int teacher(int mode,const InputRow& x) {
    const auto [s,gap,closing,space,attack]=x;
    if (!mode) {
        if (s>=400 && s<585 && gap<11.5 && closing>3.2 && space>18 && attack>.5) return 1;
        if (s>=1320 && s<=1332 && gap<16.5 && closing>2 && closing<=3.2 && space>16 && attack>.5) return 2;
        if (s>=1850 && s<2400 && gap<26 && closing>1) return 3;
        if (s>=3300 && s<3390 && gap<17 && closing>1 && attack>.5) return 4;
        return 0;
    }
    if (mode==3) return std::abs(gap)<=30 && (s<=2530 || std::abs(gap)<=7) && s<=2740;
    int action=1;
    if (mode==4) {
        if (std::abs(gap)>36 || (s>3510 && std::abs(gap)>7) || s<3200) return 0;
        if (s>3620) action=4;
    } else {
        const int apex=mode==1?651:1437;
        if (gap< -8 || gap>30 || (s>apex-25 && gap>10) || (s>apex && std::abs(gap)>6)) return 0;
        if (s>apex+23) action=3;
        else if (s>apex+5) action=2;
    }
    return (gap>0 && action>1)?action+3:action;
}

Target label(int mode,int action) {
    if (mode==0) {
        Target result{};
        if (action) result.at(action-1)=1;
        return result;
    }
    constexpr std::array<Target,8> lift{{{}, {1}, {1,0,.12}, {1,0,.23}, {1,0,.13},
                                         {1,.12}, {1,.23}, {1,.13}}};
    return lift.at(action);
}

// Find the last representable input that gives a positive response. The
// deployed model uses strict threshold neurons even at closed boundaries.
template<class Match>
std::optional<double> margin(Match matches,double inside,double outside) {
    if (matches(outside)) return {};
    for (;;) {
        const double middle=(inside+outside)/2;
        if (middle==inside || middle==outside) return inside;
        if (matches(middle)) inside=middle; else outside=middle;
    }
}

struct Separator { int axis,sign,group; double edge; };
struct Head {
    int mode,width,outputs;
    Bounds limits{{{0,3780},{0,50},{-10,10},{0,80},{0,1}}};
    int groups=0;
    std::vector<Separator> units;
    std::vector<InputRow> probes,rows;
    std::vector<Target> targets;

    Head(int type,research::EvolutionStream& rng)
        : mode(type),width(mode?2:5),outputs(mode?3:4) {
        if (!mode) {
            for (int i=0;i<512;++i) probes.push_back(random(rng,false));
        } else {
            limits[1]={-50,50};
            for (int i=-50;i<=50;++i) probes.push_back({0,double(i)});
        }
    }

    InputRow random(research::EvolutionStream& rng,bool station) const {
        InputRow result{};
        for (int i=station?0:1;i<width;++i)
            result[i]=limits[i][0]+rng.unit()*(limits[i][1]-limits[i][0]);
        if (!mode) result[4]=std::nearbyint(result[4]);
        return result;
    }

    std::vector<int> responses(double station) const {
        std::vector<int> result;
        result.reserve(probes.size());
        for (auto row:probes) {
            row[0]=station;
            result.push_back(teacher(mode,row));
        }
        return result;
    }

    void interval(int first,int last,const std::vector<int>& response) {
        const double middle=(first+last)/2.;
        for (std::size_t i=0;i<probes.size();++i) {
            rows.push_back(probes[i]);rows.back()[0]=middle;
            targets.push_back(label(mode,response[i]));
        }
        for (int action=1;action<=(mode?7:4);++action) {
            InputRow anchor{};
            int count=0;
            for (std::size_t i=0;i<probes.size();++i) if (response[i]==action) {
                for (int k=1;k<width;++k) anchor[k]+=probes[i][k];
                ++count;
            }
            if (!count) continue;
            anchor[0]=middle;
            for (int k=1;k<width;++k) anchor[k]/=count;
            if (teacher(mode,anchor)!=action) throw std::runtime_error("Disjoint racecraft response.");
            auto add=[&](int axis,int sign,std::optional<double> edge) {
                if (edge) units.push_back({axis,sign,groups,*edge});
            };
            auto matches=[&](double v){return responses(v)==response;};
            add(0,-1,margin(matches,first,std::max(0,first-1)));
            add(0,1,margin(matches,last,std::min(3780,last+1)));
            for (int j=1;j<width;++j) {
                auto same=[&](double v){auto x=anchor;x[j]=v;return teacher(mode,x)==action;};
                add(j,-1,margin(same,anchor[j],limits[j][0]));
                add(j,1,margin(same,anchor[j],limits[j][1]));
            }
            ++groups;
        }
    }

    drivers::Manoeuvre fit() {
        int start=0;
        auto last=responses(0);
        for (int i=1;i<=3780;++i) {
            auto current=responses(i);
            if (current!=last) {
                interval(start,i-1,last);
                last=std::move(current);start=i;
            }
        }
        interval(start,3780,last);

        drivers::Manoeuvre result;
        result.inputs=unsigned(width);result.outputs=unsigned(outputs);
        result.w.resize(width*units.size());
        result.v.resize(groups*units.size());
        result.u.resize(std::size_t(groups)*outputs);
        for (std::size_t i=0;i<units.size();++i) {
            const auto& entry=units[i];
            result.w[entry.axis*units.size()+i]=entry.sign;
            result.b.push_back(-entry.sign*entry.edge);
            result.v[i*groups+entry.group]=-1.;
        }

        // The disjoint masks give a diagonal Gram matrix. Check that
        // invariant before using each group's mean as its least squares fit.
        std::vector<unsigned> counts(groups);
        std::vector<int> active(groups);
        for (std::size_t i=0;i<rows.size();++i) {
            std::fill(active.begin(),active.end(),1);
            for (const auto& unit:units)
                if ((rows[i][unit.axis]-unit.edge)*unit.sign>0) active[unit.group]=0;
            if (std::count(active.begin(),active.end(),1)>1)
                throw std::runtime_error("Racecraft fit produced overlapping groups.");
            for (int j=0;j<groups;++j) if (active[j]) {
                ++counts[j];
                for (int k=0;k<outputs;++k) result.u[std::size_t(j)*outputs+k]+=targets[i][k];
            }
        }
        for (int j=0;j<groups;++j) {
            if (!counts[j]) throw std::runtime_error("Unobserved racecraft group.");
            for (int k=0;k<outputs;++k) {
                auto& value=result.u[std::size_t(j)*outputs+k];
                value=std::round((value/counts[j])*1e12)/1e12;
            }
        }
        return result;
    }

    void check(const drivers::Manoeuvre& net,research::EvolutionStream& rng) const {
        auto validate=[&](const InputRow& row) {
            const auto expected=label(mode,teacher(mode,row));
            const auto actual=net.evaluate(std::span(row).first(width));
            for (int i=0;i<outputs;++i)
                if (!(std::abs(actual[i]-expected[i])<=1.e-6))
                    throw std::runtime_error("Racecraft head "+std::to_string(mode)+" disagrees with teacher.");
        };
        for (const auto& row:rows) validate(row);
        for (int i=0;i<50000;++i) validate(random(rng,true));
        std::cout<<"Head "<<mode<<": "<<units.size()<<" threshold units, "<<groups
                 <<" pools, 50,000 additional validation probes passed.\n";
    }
};
} // namespace

npz::Archive trainRacecraft(const academy::Course& course) {
    if (course.nodes.size()!=3780) throw std::runtime_error("Racecraft training requires the DF-89 Adelaide course.");
    npz::Archive result;
    research::EvolutionStream rng(198907);
    for (int mode=0;mode<5;++mode) {
        Head head(mode,rng);
        const auto weights=head.fit();
        head.check(weights,rng);
        const auto prefix=std::to_string(mode)+"_";
        const auto units=weights.b.size(),groups=std::size_t(head.groups);
        result[prefix+"w"]=npz::Array::make<double>({weights.inputs,units},weights.w);
        result[prefix+"b"]=npz::Array::make<double>({units},weights.b);
        result[prefix+"v"]=npz::Array::make<double>({units,groups},weights.v);
        result[prefix+"u"]=npz::Array::make<double>({groups,weights.outputs},weights.u);
    }
    drivers::Networks().loadPairs(result);
    return result;
}
} // namespace df::grid_fit
