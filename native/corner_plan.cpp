#include "corner_plan.hpp"
#include "arrays.hpp"
#include "circuit.hpp"
#include "grid_networks.hpp"
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iterator>

namespace df::adelaide {
namespace {
constexpr unsigned candidateVersion=1;
constexpr std::array<std::string_view,3> names{"v10","classic","attack"};
constexpr std::array<std::string_view,3> files{"adelaide_v10.npz","adelaide_1989.npz","adelaide_attack.npz"};
const npz::Shape planShape{cornerTurns.size(),5};

struct Candidate {
    CornerPlan plan;
    std::string course;
    std::uint32_t steering;
};

// Filled once by the optional command-line selector before a session starts.
std::array<std::optional<Candidate>,files.size()> selected;

CornerPlan decodePlan(const npz::Archive& archive) {
    const auto& array=archive.at("plan");
    CornerPlan plan;
    if (array.dtype==npz::type<double>()) std::ranges::copy(array.values<double>(planShape),plan.begin());
    else std::ranges::copy(array.values<float>(planShape),plan.begin());
    validateCornerPlan(plan);
    return plan;
}

void validateCandidate(const Candidate& candidate,const DriverModel& model) {
    if (!model || !model->adelaide || candidate.course!=model->adelaide->key || candidate.steering!=cornerSteeringKey(model))
        throw std::runtime_error("Adelaide corner candidate was validated on a different course or steering network.");
}

Candidate readCandidate(const std::filesystem::path& path,CornerModel kind) {
    const auto file=npz::read(path,1u<<20);
    if (file.at("corner_candidate").scalar<unsigned>()!=candidateVersion ||
        file.at("simulation_version").scalar<unsigned>()!=simulationVersion ||
        file.at("corner_model").scalar<unsigned>()!=unsigned(kind))
        throw std::runtime_error("Incompatible Adelaide corner candidate: "+std::string(cornerPlanName(kind)));
    return {decodePlan(file),file.at("course").text(),file.at("steering").scalar<std::uint32_t>()};
}
}

std::string_view cornerModelName(CornerModel kind) {return names.at(std::size_t(kind));}
std::string_view cornerPlanName(CornerModel kind) {return files.at(std::size_t(kind));}

bool originalAdelaide(const Circuit& c) {
    return c.adelaide && !c.reverse && c.spawn && !c.route.empty() && !c.baseRoute().empty() &&
        c.route.front()==c.baseRoute().front();
}

void validateCornerPlan(const CornerPlan& plan) {
    for (std::size_t i=0;i<plan.size();i+=5) {
        auto row=std::span(plan).subspan(i,5);
        if (!std::ranges::all_of(row,[](double value){return std::isfinite(value);}) || row[0]<=0 || row[1]<=0)
            throw std::invalid_argument("Invalid Adelaide corner plan.");
    }
}

CornerPlan readCornerPlan(const std::filesystem::path& path) {
    return decodePlan(npz::read(path,1u<<20));
}

std::uint32_t cornerSteeringKey(const DriverModel& model) {
    if (!model || !model->controls) throw std::invalid_argument("Adelaide requires its shared steering network.");
    const auto& net=model->controls->teacher.steer;
    npz::Bytes bytes;
    for (const auto* parameter:{&net.w,&net.b,&net.v,&net.c,&net.u,&net.d}) {
        const auto values=std::span(*parameter);
        const auto data=reinterpret_cast<const std::uint8_t*>(values.data());
        if (!values.empty()) bytes.insert(bytes.end(),data,data+values.size_bytes());
    }
    return npz::crc32(bytes);
}

std::string setCornerCandidateDirectory(const std::filesystem::path& directory) {
    if (!std::filesystem::is_directory(directory)) throw std::invalid_argument("Adelaide corner candidate directory does not exist.");
    std::array<std::optional<Candidate>,files.size()> staged;
    std::string sources;
    for (std::size_t i=0;i<files.size();++i) {
        const auto path=directory/files[i];
        if (std::filesystem::symlink_status(path).type()!=std::filesystem::file_type::not_found)
            staged[i]=readCandidate(path,CornerModel(i));
        if (i) sources+=", ";
        sources+=names[i];
        sources+=staged[i]?" candidate":" original";
    }
    if (std::ranges::none_of(staged,[](const auto& plan){return plan.has_value();}))
        throw std::invalid_argument("The directory contains no validated Adelaide corner candidates.");
    selected=std::move(staged);
    return sources;
}

void validateCornerCandidates(const DriverModel& model) {
    for (const auto& candidate:selected) if (candidate) validateCandidate(*candidate,model);
}

CornerPlan playableCornerPlan(const std::filesystem::path& data,CornerModel kind,const DriverModel& model) {
    if (const auto& candidate=selected.at(std::size_t(kind))) {
        validateCandidate(*candidate,model);
        return candidate->plan;
    }
    return readCornerPlan(data/cornerPlanName(kind));
}

void writeCornerCandidate(const std::filesystem::path& path,CornerModel kind,const DriverModel& model,
                          const CornerPlan& plan) {
    validateCornerPlan(plan);
    if (!model || !model->adelaide) throw std::invalid_argument("Cannot export a candidate without the Adelaide model.");
    if (std::filesystem::symlink_status(path).type()!=std::filesystem::file_type::not_found)
        validateCandidate(readCandidate(path,kind),model);
    const npz::Archive file{
        {"plan",npz::Array::make<double>(planShape,plan)},
        {"corner_candidate",npz::Array::number(candidateVersion)},
        {"simulation_version",npz::Array::number(simulationVersion)},
        {"corner_model",npz::Array::number(unsigned(kind))},
        {"course",npz::Array::strings({}, {model->adelaide->key})},
        {"steering",npz::Array::number(cornerSteeringKey(model))}
    };
    auto staging=path;
    staging+=".staging";
    npz::write(staging,file);
    try {
        std::ifstream input(staging,std::ios::binary);
        if (!input) throw std::runtime_error("Cannot read staged Adelaide corner candidate.");
        const std::string bytes((std::istreambuf_iterator<char>(input)),{});
        if (input.bad() || bytes.size()!=std::filesystem::file_size(staging))
            throw std::runtime_error("Cannot read complete Adelaide corner candidate.");
        input.close();
        write_file_atomic(path,bytes);
    } catch (...) {
        std::error_code error;
        std::filesystem::remove(staging,error);
        throw;
    }
    std::error_code error;
    std::filesystem::remove(staging,error);
}

} // namespace df::adelaide
