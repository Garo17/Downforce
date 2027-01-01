#pragma once
#include "grid_train.hpp"
#include "dense_fit.hpp"

namespace df::grid_fit {
using fitting::Layer, fitting::Stream, fitting::forward, fitting::propagate, fitting::accumulate;

// The shared coach and the personal residuals use different placements of epsilon.
struct Step {
    float scale,variance;
    explicit Step(double rate,unsigned count,bool residual) {
        const double bias=1-std::pow(.999,count);
        scale=float(rate*(residual?std::sqrt(bias):1.)/(1-std::pow(.9,count)));
        variance=residual?1.f:float(bias);
    }
};

template<std::size_t In,std::size_t Out>
struct Trainable {
    Layer<In,Out> p,m,s,g;
    void update(Step step,bool offset=true) {
        auto adjust=[&](auto& param,auto& mean,auto& square,auto& grad) {
            for (std::size_t i=0;i<param.size();++i) {
                const float d=grad[i];
                mean[i]=.9f*mean[i]+.1f*d;
                square[i]=.999f*square[i]+.001f*(d*d);
                param[i]-=step.scale*mean[i]/(std::sqrt(square[i]/step.variance)+1.e-8f);
            }
        };
        adjust(p.weights,m.weights,s.weights,g.weights);
        if (offset) adjust(p.bias,m.bias,s.bias,g.bias);
        g={};
    }
};

template<std::size_t In,std::size_t Out>
void packLayer(npz::Archive& archive,const Layer<In,Out>& layer,unsigned slot) {
    archive["p"+std::to_string(slot)]=npz::Array::make<float>({In,Out},layer.weights);
    archive["p"+std::to_string(slot+1)]=npz::Array::make<float>({Out},layer.bias);
}
} // namespace df::grid_fit
