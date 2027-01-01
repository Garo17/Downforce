#include "grid_fit_internal.hpp"
#include <atomic>
#include <iostream>
#include <iomanip>
#include <mutex>
#include <thread>

namespace df::grid_fit {
namespace {
using drivers::Dense;
using drivers::PilotWeights;
using Rows=std::span<const Example>;

template<std::size_t I,std::size_t H,std::size_t K,std::size_t O>
Dense widen(const Dense& teacher,Rows examples,Stream& random,unsigned epochs,double strength) {
    constexpr std::size_t x0=I==20?0:20, y0=I==20?26:28;
    constexpr float minimum=O==1?-1.f:0.f;
    const std::size_t outputs=teacher.d.size();
    if (teacher.inputs!=I || teacher.b.size()!=H || teacher.c.size()!=K || outputs!=(O==1?3:2))
        throw std::invalid_argument("Personal fitting requires an original 48/48 pedal and 40/32 steering teacher.");
    struct Sample {
        std::array<float,I> x{};
        std::array<float,H> original{};
        std::array<float,O> residual{};
    };
    std::vector<Sample> data(examples.size());
    Layer<I,H> frozen;
    std::copy(teacher.w.begin(),teacher.w.end(),frozen.weights.begin());
    std::copy(teacher.b.begin(),teacher.b.end(),frozen.bias.begin());
    std::array<float,I> mean{};
    for (std::size_t i=0;i<data.size();++i) {
        auto& row=data[i];
        std::copy_n(examples[i].begin()+x0,I,row.x.begin());
        fitting::addScaled<I>(mean.data(),row.x.data(),1);
        row.original=forward<true>(frozen,row.x);
        const auto prior=teacher.evaluate(row.x);
        for (std::size_t j=0;j<O;++j)
            row.residual[j]=examples[i][y0+j]-std::clamp(prior[j],minimum,1.f);
    }
    // Start with nearly half the new units active and exactly zero correction.
    // The original path, including saturation margins, never receives gradients.
    Trainable<I,H> a;
    Trainable<2*H,K> k;
    Trainable<K,O> out;
    auto initialize=[&](auto& layer,auto& centre) {
        layer.initialize(random);
        for (auto& x:centre) x/=float(data.size());
        const auto shift=forward<false>(layer,centre);
        for (std::size_t j=0;j<shift.size();++j) layer.bias[j]=.05f-shift[j];
    };
    initialize(a.p,mean);
    auto combine=[&](const Sample& row) {
        std::array<float,2*H> hidden{};
        std::copy(row.original.begin(),row.original.end(),hidden.begin());
        const auto added=forward<true>(a.p,row.x);
        std::copy(added.begin(),added.end(),hidden.begin()+H);
        return hidden;
    };
    std::array<float,2*H> hiddenMean{};
    for (const auto& row:data) fitting::addScaled<2*H>(hiddenMean.data(),combine(row).data(),1);
    initialize(k.p,hiddenMean);
    unsigned step=0;
    std::vector<unsigned> order(data.size());
    for (unsigned epoch=0;epoch<epochs;++epoch) {
        fitting::shuffle(order,random);
        for (std::size_t start=0;start<data.size();start+=512) {
            const auto end=std::min(start+512,data.size());
            for (std::size_t i=start;i<end;++i) {
                const auto& row=data[order[i]];
                const auto hidden=combine(row);
                const auto features=forward<true>(k.p,hidden);
                auto error=forward<false>(out.p,features);
                for (std::size_t j=0;j<O;++j) error[j]=(error[j]-row.residual[j])/float(end-start);
                const auto dk=propagate(out.p,features,error,out.g);
                const auto dh=propagate(k.p,hidden,dk,k.g);
                std::array<float,H> da;
                std::copy_n(dh.begin()+H,H,da.begin());
                accumulate(a.g,row.x,da);
            }
            const Step schedule(epoch<.75*epochs?.002:.0004,++step,true);
            a.update(schedule); k.update(schedule); out.update(schedule,false);
        }
    }

    Dense trained=teacher;
    auto expand=[](auto& weights,const auto& extra,std::size_t cols) {
        const auto width=cols*2;
        std::vector<float> combined(extra.size()*2,0.f);
        for (std::size_t j=0;j<weights.size();++j) combined[(j/cols)*width+j%cols]=weights[j];
        for (std::size_t j=0;j<extra.size();++j) combined[(j/cols)*width+cols+j%cols]=extra[j];
        weights=std::move(combined);
    };
    expand(trained.w,a.p.weights,H);
    trained.b.insert(trained.b.end(),a.p.bias.begin(),a.p.bias.end());
    expand(trained.v,k.p.weights,K);
    trained.c.insert(trained.c.end(),k.p.bias.begin(),k.p.bias.end());
    trained.u.resize(2*K*outputs);
    for (std::size_t i=0;i<K;++i) for (std::size_t j=0;j<O;++j)
        trained.u[(K+i)*outputs+j]=float(strength)*out.p.weights[i*O+j];
    return trained;
}

double mse(const Dense& model,Rows rows) {
    const bool steering=model.inputs==6;
    const unsigned outputs=steering?1:2;
    double sum=0;
    for (const auto& row:rows) {
        auto response=model.evaluate(std::span(row).subspan(steering?20:0,model.inputs));
        for (unsigned j=0;j<outputs;++j) {
            const auto error=std::clamp(response[j],steering?-1.f:0.f,1.f)-row[(steering?28:26)+j];
            sum+=error*error;
        }
    }
    if (!std::isfinite(sum)) throw std::runtime_error("Non-finite validation loss.");
    return sum/double(rows.size()*outputs);
}

using Fleet=std::array<PilotWeights,26>;
npz::Archive models(const Fleet& result) {
    npz::Archive arrays;
    std::array<std::int64_t,26> numbers;
    std::iota(numbers.begin(),numbers.end(),7);
    arrays["numbers"]=npz::Array::make<std::int64_t>({26},numbers);
    std::vector<double> shifts;
    for (const auto& net:result) shifts.insert(shifts.end(),net.shifts.begin(),net.shifts.end());
    arrays["p0"]=npz::Array::make<double>({26,12,2,3},shifts);
    auto group=[&](auto member,std::string name,unsigned first) {
        const auto& one=result.front().*member;
        auto pack=[&](auto tensor,npz::Shape shape) {
            std::vector<float> data;
            for (const auto& net:result) {
                const auto& weights=(net.*member).*tensor;
                data.insert(data.end(),weights.begin(),weights.end());
            }
            arrays[name+std::to_string(first++)]=npz::Array::make<float>(std::move(shape),data);
        };
        pack(&Dense::w,{26,one.inputs,one.b.size()}); pack(&Dense::b,{26,one.b.size()});
        pack(&Dense::v,{26,one.b.size(),one.c.size()}); pack(&Dense::c,{26,one.c.size()});
        pack(&Dense::u,{26,one.c.size(),one.d.size()}); pack(&Dense::d,{26,one.d.size()});
    };
    group(&PilotWeights::pedals,"p",1);group(&PilotWeights::steer,"s",0);
    drivers::Networks().loadPersonal(arrays);
    return arrays;
}
} // namespace

npz::Archive fit(const academy::Course& course,const Options& options) {
    if (!options.validation.empty())
        for (const auto& path:options.practice) if (std::filesystem::equivalent(path,options.validation))
            throw std::invalid_argument("Exclude the validation race from training.");
    auto practice=options.practice.empty()?collect(course,options):readPractice(options.practice);
    Practice validation;
    if (options.validation.empty()) {
        for (std::size_t i=0;i<practice.size();++i) {
            auto& data=practice[i];
            const auto split=data.size()*2/3;
            if (split<=6) throw std::invalid_argument("Not enough rows for the final-third split and observation gap.");
            validation[i].assign(data.begin()+split,data.end());
            data.resize(split-6);
        }
    } else validation=readPractice({options.validation});

    drivers::Networks original;
    if (!options.teacher.empty()) original.loadPersonal(npz::read(options.teacher,32u<<20));
    Fleet result;
    std::array<std::array<double,4>,26> error{};
    std::atomic<unsigned> next=0;
    std::exception_ptr failure;
    std::mutex mutex;
    auto worker=[&] {
        try {
            for (unsigned i=next++;i<26;i=next++) {
                const auto& teacher=options.teacher.empty()?course.specialists->controls->teacher:original.individual[i];
                const std::array seed{1989u,7+i};
                Stream random(seed);
                auto& net=result[i];
                const auto strength=options.strength*(options.reduce[i]?.5:1.);
                net.shifts=teacher.shifts;
                net.pedals=widen<20,48,48,2>(teacher.pedals,practice[i],random,options.epochs,strength);
                net.steer=widen<6,40,32,1>(teacher.steer,practice[i],random,options.epochs,strength);
                for (std::size_t j=1;j<net.pedals.u.size();j+=2) net.pedals.u[j]*=float(options.brakeGain[i]);
                auto& test=validation[i];
                error[i]={mse(teacher.pedals,test),mse(net.pedals,test),mse(teacher.steer,test),mse(net.steer,test)};
            }
        } catch (...) {
            std::lock_guard guard(mutex);
            if (!failure) failure=std::current_exception();
            next=26;
        }
    };
    {
        std::vector<std::jthread> workers;
        for (unsigned i=0;i<options.workers;++i) workers.emplace_back(worker);
    }
    if (failure) std::rethrow_exception(failure);
    for (std::size_t i=0;i<result.size();++i) {
        std::cout<<'#'<<i+7<<" training "<<practice[i].size()<<" test "<<validation[i].size()<<" RMSE";
        for (double e:error[i]) std::cout<<' '<<std::sqrt(e);
        std::cout<<'\n';
    }
    for (int head=0;head<4;head+=2) {
        double before=0,after=0;
        unsigned improved=0;
        for (const auto& e:error) {
            before+=e[head];after+=e[head+1];
            improved+=e[head+1]<e[head];
        }
        std::cout<<(head?"Steering":"Pedals")<<" held-out RMSE "<<std::sqrt(before/26)<<" -> "<<std::sqrt(after/26)
                 <<", "<<improved<<"/26 improved.\n";
    }
    return models(result);
}
} // namespace df::grid_fit
