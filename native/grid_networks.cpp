#include "grid_networks.hpp"
#include "inference.hpp"
#include "track_probe.hpp"

namespace df::drivers {
namespace {

void check(bool ok)
{
    if (!ok) throw std::runtime_error("Incompatible driver network dimensions, weights or identities.");
}

template<class T> std::vector<T> weights(const npz::Array& data,npz::Shape dims,int id=-1)
{
    std::size_t offset=0;
    auto n=data.count();
    if (id>=0) {
        check(id<26);
        dims.insert(dims.begin(),26);
        n/=26;
        offset=n*id;
    }
    data.validate();
    check(data.shape==dims && data.dtype==npz::type<T>());
    std::vector<T> out(n);
    std::memcpy(out.data(),data.bytes.data()+offset*sizeof(T),n*sizeof(T));
    for (auto x:out) check(std::isfinite(x));
    return out;
}

} // namespace

std::array<float,3> Dense::evaluate(std::span<const float> x,std::span<float> hidden) const
{
    check(x.size()==inputs && b.size()<=96 && c.size()<=96 && d.size()<=3 &&
          w.size()==inputs*b.size() && v.size()==b.size()*c.size() && u.size()==c.size()*d.size());
    std::array<float,96> h,k;
    std::array<float,3> result{};
    inference::product(x,w,b,h.data(),true);
    inference::product(std::span(h).first(b.size()),v,c,k.data(),true);
    if (!hidden.empty()) {
        check(hidden.size()>=c.size());
        std::copy_n(k.begin(),c.size(),hidden.begin());
    }
    inference::product(std::span(k).first(c.size()),u,d,result.data(),false);
    return result;
}

Dense Dense::from(const npz::Archive& data,std::string name,unsigned first,unsigned in,unsigned h,
                  unsigned k,unsigned out,int driver)
{
    auto get=[&](unsigned i,npz::Shape dims) {
        return weights<float>(data.at(name+std::to_string(i+first)),std::move(dims),driver);
    };
    check(in && h && k && out && h<=96 && k<=96 && out<=3);
    return {get(0,{in,h}),get(1,{h}),get(2,{h,k}),get(3,{k}),get(4,{k,out}),get(5,{out}),in};
}

PilotWeights PilotWeights::from(const npz::Archive& data,int driver)
{
    PilotWeights net;
    check(!data.at("p2").shape.empty());
    const bool small=data.at("p2").shape.back()==48;
    net.pedals=Dense::from(data,"p",1,20,small ? 48 : 96,small ? 48 : 96,2,driver);
    net.steer=Dense::from(data,"s",0,6,small ? 40 : 80,small ? 32 : 64,3,driver);
    const auto shifts=weights<double>(data.at("p0"),{12,2,3},driver);
    std::copy(shifts.begin(),shifts.end(),net.shifts.begin());
    return net;
}

int PilotWeights::shift(double speed,int gear,bool attack) const
{
    const int mode=std::clamp(gear,1,6)-1+6*int(attack);
    const auto* layer=shifts.data()+6*mode;
    std::array<double,3> votes{};
    for (int i=0;i<3;++i) votes[i]=speed*layer[i]+layer[i+3];
    return int(std::max_element(votes.begin(),votes.end())-votes.begin())-1;
}

std::array<float,20> PedalFeatures::encode() const
{
    std::array<float,20> result{float(std::clamp(delta/6,-8./6,1.)),float(load),
        float((1-lowGear)*10),float(risk*3),float(exitPush),float(exitPush*std::min(2.,slip*10)),
        float(exitPush*std::min(1.,speed/15)),float(std::clamp(-120*age,0.,1.))};
    result[8+std::clamp(gear,1,6)-1+6*int(attack)]=1;
    return result;
}

std::array<double,4> Manoeuvre::evaluate(std::span<const double> x) const
{
    check(inputs==x.size() && u.size() && outputs && outputs<=4);
    const std::size_t columns=u.size()/outputs;
    std::array<double,64> scores;
    check(columns<=scores.size() && b.size()*columns==v.size() && b.size()*inputs==w.size());
    std::fill_n(scores.begin(),columns,1.);
    for (std::size_t j=0;j<b.size();++j) {
        double z=0;
        for (unsigned i=0;i<inputs;++i) z+=x[i]*w[i*b.size()+j];
        if (z+b[j]>0) {
            for (std::size_t h=0;h<columns;++h) scores[h]+=v[j*columns+h];
        }
    }
    std::array<double,4> out{};
    for (std::size_t k=0;k<columns;++k)
        for (unsigned j=0;j<outputs;++j) out[j]+=std::max(0.,scores[k])*u[k*outputs+j];
    return out;
}

int Networks::challenge(double mid,double gap,double closing,double space,bool attack) const
{
    const auto votes=contests.front().evaluate(std::array{mid,gap,closing,space,double(attack)});
    const auto mode=std::max_element(votes.begin(),votes.end());
    return *mode>.5 ? int(mode-votes.begin())+1 : 0;
}

std::array<double,3> Networks::hold(int mode,double mid,double gap) const
{
    const auto scores=contests.at(mode).evaluate(std::array{mid,gap});
    return {double(scores[0]>.5),scores[1],scores[2]};
}

void Networks::loadPersonal(const npz::Archive& data)
{
    const auto& nums=data.at("numbers");
    std::array<bool,26> assigned{};
    auto index=[&] {
        if (nums.dtype=="<i2") {
            const auto ids=nums.values<std::int16_t>({26});
            return std::vector<std::int64_t>(ids.begin(),ids.end());
        }
        return nums.values<std::int64_t>({26});
    }();
    for (int slot=0;slot<26;++slot) {
        check(index[slot]>=7 && index[slot]<=32);
        const auto id=std::size_t(index[slot]-7);
        check(!assigned[id]);
        assigned[id]=true;
        individual[id]=PilotWeights::from(data,slot);
    }
}

void Networks::loadRoad(const npz::Archive& data)
{
    const auto samples=data.at("samples").scalar<std::int64_t>();
    const auto& spatial=data.at("spatial");
    check(samples>=3 && samples<=100000 && spatial.shape.size()==3);
    stations=std::size_t(samples);
    const auto units=spatial.shape.at(0);
    check(units>0 && units<=stations);
    const auto centres=weights<float>(spatial,{units,6,16});
    const auto scales=weights<double>(data.at("gains"),{3,14});
    const auto gateValues=weights<double>(data.at("gate"),{2});
    const auto traits=weights<double>(data.at("style"),{6,5});
    gate={gateValues[0],gateValues[1]};
    for (std::size_t profile=0;profile<6;++profile) {
        const auto t=traits.data()+5*profile;
        styles[profile]={t[0]!=0,t[1],t[2],t[3],t[4]};
        auto& rows=road[profile];
        rows.resize(stations);
        for (std::size_t i=0;i<stations;++i) {
            const double station=double(i)*(double(units)/double(stations));
            const int nearUnit=int(std::nearbyint(station));
            std::array<double,7> h{};
            double sum=0;
            for (int j=-3;j<=3;++j) {
                const double diff=(station-(nearUnit+j))/.75;
                sum+=(h[j+3]=std::exp(-.5*diff*diff));
            }
            std::array<double,16> encoded{};
            for (int j=-3;j<=3;++j) {
                const auto unit=std::size_t((nearUnit+j+int(units)*3)%int(units));
                const auto* src=centres.data()+(unit*6+profile)*16;
                for (unsigned k=0;k<16;++k) encoded[k]+=(h[j+3]/sum)*src[k];
            }
            auto& a=encoded;
            for (unsigned k=0;k<14;++k) {
                a[k]*=scales[k];
                if (a[14]>0) a[k]*=scales[14+k];
                if (a[15]>0) a[k]*=scales[28+k];
            }
            rows[i]={{a[0],a[1],a[2]},a[3],a[4],a[5],a[6],a[7],a[8],a[9],a[10],a[11],a[12],a[13]};
        }
    }
}

void Networks::loadPairs(const npz::Archive& data)
{
    for (unsigned i=0;i<5;++i) {
        const auto key=std::to_string(i)+"_";
        const auto a=data.at(key+"b").count(), b=data.at(key+"u").shape.at(0);
        check(a>0 && a<=256 && b>0 && b<=64);
        auto& net=contests[i];
        net.inputs=i ? 2 : 5;
        net.outputs=i ? 3 : 4;
        net.w=weights<double>(data.at(key+"w"),{net.inputs,a});
        net.b=weights<double>(data.at(key+"b"),{a});
        net.v=weights<double>(data.at(key+"v"),{a,b});
        net.u=weights<double>(data.at(key+"u"),{b,net.outputs});
    }
}

std::shared_ptr<Networks> Networks::load(const std::filesystem::path& folder)
{
    auto result=std::make_shared<Networks>();
    auto load=[&](std::string_view name,auto decode) {
        try { decode(npz::read(folder/name,32u<<20)); }
        catch (const std::out_of_range&) {
            throw std::runtime_error("Wrong model type or missing array in "+std::string(name)+".");
        }
    };
    load("grid_drivers.npz",[&](const auto& data){result->loadPersonal(data);});
    load("grid_road.npz",[&](const auto& data){result->loadRoad(data);});
    load("grid_racecraft.npz",[&](const auto& data){result->loadPairs(data);});
    auto& shared=result->teacher;
    load("grid_pedals.npz",[&](const auto& pedals){
        shared.pedals=Dense::from(pedals,"p",1,20,48,48,2);
        const auto shifts=weights<double>(pedals.at("p0"),{12,2,3});
        std::copy(shifts.begin(),shifts.end(),shared.shifts.begin());
    });
    load("driver.npz",[&](const auto& data){shared.steer=Dense::from(data,"p",0,6,40,32,3);});
    return result;
}

std::shared_ptr<brain::Model> loadModel(const std::filesystem::path& gru,const std::filesystem::path& data)
{
    return loadModel(gru,data,{});
}

std::shared_ptr<brain::Model> loadModel(const std::filesystem::path& gru,const std::filesystem::path& data,
                                      const std::filesystem::path& candidates)
{
    auto model=std::make_shared<brain::Model>(brain::Model::load(gru));
    model->controls=Networks::load(candidates.empty()?data:candidates);
    const auto circuit=std::filesystem::absolute(data).parent_path()/"circuits"/"Adelaide_1995.json";
    if (std::filesystem::exists(circuit)) {
        auto venue=Course::load(circuit,true);
        if (venue.nodes.size()!=model->controls->stations)
            throw std::runtime_error("The grid road network does not fit the Adelaide circuit.");
        model->adelaide=std::move(venue.physics);
    } else if (!candidates.empty()) {
        throw std::runtime_error("A grid candidate requires the original Adelaide circuit.");
    }
    return model;
}
} // namespace df::drivers
