#include "grid_train.hpp"
#include "grid_driver.hpp"

#include <iostream>
#include <numeric>

namespace df::grid_fit {
namespace {
struct Situation { int lane; double queue,check; };
void validate(const Example& row) {
    for (const float v:row) if (!std::isfinite(v))
        throw std::runtime_error("Non-finite practice data.");
    if (row[26]<0 || row[26]>1 || row[27]<0 || row[27]>1 || std::abs(row[28])>1)
        throw std::runtime_error("Practice control target outside its physical range.");
}
}

Practice collect(const academy::Course& course,const Options& options)
{
    const auto order=options.seed?academy::lineup(*options.seed):academy::standardOrder;
    RaceSettings settings;
    settings.grid.assign(order.begin(),order.end());
    settings.delayTicks=0;
    settings.personal=false;
    settings.recurrent=false;
    settings.recoverStalled=false;
    settings.track=course.specialists->adelaide;
    Race race(course.nodes,26,3,course.specialists,std::move(settings));
    if (!race.gridField()) throw std::runtime_error("Adelaide driver field missing.");
    const auto& field=*race.gridField();
    Practice rows;
    drivers::Field::Pilots students{};
    for (unsigned i=0;i<26;++i) {
        if (race.cars[i].number!=int(i+7)) throw std::runtime_error("Unstable practice car order.");
        students[i].configureReaction(i,options.seed,options.delay);
    }
    // Each view is sampled at 120 Hz. Lane assignments change only at the
    // 30 Hz decision ticks, so round the observation time DOWN, never up.
    std::array<std::array<Situation,26>,7> traffic{};
    bool finished=false;
    while (race.ticks()<450*120 && !finished) {
        const unsigned tick=race.ticks();
        race.step({},true);
        finished=true;
        for (unsigned i=0;i<26;++i) {
            const auto& car=race.cars[i];
            if (car.retired || car.invalidLaps || car.impact>=20. || !std::isfinite(car.speed))
                throw std::runtime_error("Invalid teacher race for car "+std::to_string(car.number)+
                    " at tick "+std::to_string(tick)+", lap "+std::to_string(car.lap)+
                    ", speed "+std::to_string(car.speed)+" m/s, impact "+std::to_string(car.impact)+
                    " m/s, invalid laps "+std::to_string(car.invalidLaps)+
                    (car.retired?", retired.":".")+" No practice saved.");
            if (!car.finished) finished=false;
            if (tick%4) continue;
            const auto& teacher=field.pilot(i);
            traffic[(tick/4)%traffic.size()][i]={teacher.lane,teacher.queue,teacher.check};
            auto& student=students[i];
            if (car.finished || tick<student.delay) continue;
            const auto when=tick-student.delay;
            const auto& context=traffic[(when/4)%traffic.size()][i];
            student.lane=context.lane;
            student.queue=context.queue;
            student.check=context.check;
            const auto& vehicle=race.vehicle(i);
            const auto sample=field.inputs(student,field.snapshot(when)[i],tick,vehicle);
            const auto pedals=sample.features(vehicle.engine.gearCount()).encode();
            Example example{};
            std::copy(pedals.begin(),pedals.end(),example.begin());
            for (unsigned j=0;j<6;++j) example[20+j]=float(sample.wheel[j]);
            const auto& cmd=teacher.request;
            example[26]=float(cmd.gas); example[27]=float(cmd.brake); example[28]=float(cmd.steer);
            validate(example);
            rows[i].push_back(example);
        }
    }
    if (!finished) throw std::runtime_error("Incomplete teacher race after 450 seconds.");
    const auto count=std::accumulate(rows.begin(),rows.end(),std::size_t{},
        [](std::size_t sum,const auto& driver){ return sum+driver.size(); });
    std::cout<<"Recorded "<<count<<" delayed decisions for 26 drivers in "<<race.ticks()<<" ticks.\n";
    return rows;
}

npz::Archive pack(const Practice& data)
{
    npz::Archive result;
    for (std::size_t i=0;i<data.size();++i) {
        std::vector<float> values;
        values.reserve(data[i].size()*29);
        for (const auto& row:data[i]) values.insert(values.end(),row.begin(),row.end());
        result[std::to_string(i+7)]=npz::Array::make<float>({data[i].size(),29},values);
    }
    return result;
}

Practice readPractice(const std::vector<Path>& files)
{
    Practice data;
    for (const auto& path:files) {
        const auto archive=npz::read(path);
        for (std::size_t i=0;i<data.size();++i) {
            const auto& entry=archive.at(std::to_string(i+7));
            const auto count=entry.shape.at(0);
            if (count==0 || count>2'000'000-data[i].size()) throw std::runtime_error("Invalid practice size.");
            const auto rows=entry.values<float>({count,29});
            for (std::size_t j=0;j<count;++j) {
                auto& example=data[i].emplace_back();
                std::copy_n(rows.data()+j*29,29,example.begin());
                validate(example);
            }
        }
    }
    return data;
}
} // namespace df::grid_fit
