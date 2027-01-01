#include "career_internal.hpp"
#include <cctype>

namespace df::career {
namespace detail {
namespace {

bool asciiAlnum(char c) {
    return (c>='A' && c<='Z') || (c>='a' && c<='z') || (c>='0' && c<='9');
}

} // namespace

bool label(std::string_view value,std::size_t max) {
    if (value.empty() || value.front()==' ' || value.back()==' ') return false;
    std::size_t length=0;
    for (const unsigned char c:value) {
        if (c<32 || c==127) return false;
        if ((c&0xc0u)!=0x80u) ++length;
    }
    return length<=max;
}

bool teamName(std::string_view value) {
    return value.size()>=2 && label(value,14) && asciiAlnum(value.front()) &&
        std::ranges::all_of(value,[](char c) { return asciiAlnum(c) || std::string_view(" &'.,-").find(c)!=std::string_view::npos; });
}

bool circuitStem(std::string_view value) {
    return label(value,36) && asciiAlnum(value.front()) &&
        std::ranges::all_of(value,[](char c) { return asciiAlnum(c) || c==' ' || c=='_' || c=='-'; });
}

std::vector<std::string> strings(const Json& data) {
    std::vector<std::string> result;
    for (const auto& value:data.as_array()) result.push_back(value.get<std::string>());
    return result;
}

} // namespace detail

namespace {
using namespace detail;

const Json& defaults() {
    // Mirrors downforce/data/campaign.json. The first-party rules are available
    // when the game is launched without the source tree or a local data pack.
    static const auto data=Json::parse(R"GP1({
        "countries": [
            {"name":"Umbra","capital":"Umbra City","east":0,"north":260,"industry":5,"tradition":5,"bloc":"Coast"},
            {"name":"Vesper","capital":"Vila","east":640,"north":120,"industry":3,"tradition":5,"bloc":"Coast"},
            {"name":"Aster","capital":"Levin","east":405,"north":890,"industry":5,"tradition":3,"bloc":"North"},
            {"name":"Korin","capital":"Kora","east":5110,"north":-290,"industry":4,"tradition":3,"bloc":"Pacific"},
            {"name":"Meridia","capital":"Azelia","east":6840,"north":-2480,"industry":2,"tradition":4,"bloc":"Pacific"},
            {"name":"Solana","capital":"Del Lago","east":-4660,"north":-2310,"industry":2,"tradition":5,"bloc":"Atlantic"},
            {"name":"Norvik","capital":"Sandwort","east":-185,"north":1280,"industry":3,"tradition":4,"bloc":"North"},
            {"name":"Altair","capital":"Marin","east":-3290,"north":480,"industry":4,"tradition":2,"bloc":"Atlantic"}
        ],
        "calendar": ["Goldstone","Aleph_Park","Farang","Villa","Clementine","Sandwort",
                     "Mozarelli","Marin_Beach","Azelia","Del_Lago","Mizuki","Jasmine"],
        "venues": {"Goldstone":0,"Aleph_Park":4,"Farang":3,"Villa":1,"Clementine":2,"Sandwort":6,
                   "Mozarelli":1,"Marin_Beach":7,"Azelia":4,"Del_Lago":5,"Mizuki":3,"Jasmine":7,"High_Tor":0},
        "roster": [], "rivals": [], "liveries": [], "portraits": {},
        "sponsors": [
            {"name":"Sonitec","trade":"Audio","nation":2,"retainer":26,"condition":"driver"},
            {"name":"Turfmaster","trade":"Garden","nation":0,"retainer":22,"condition":"appearance"},
            {"name":"Autologic","trade":"Audio","nation":3,"retainer":29,"condition":"supplier"},
            {"name":"Riviera","trade":"Travel","nation":5,"retainer":24,"condition":"entry"},
            {"name":"Curva","trade":"Clothing","nation":1,"retainer":31,"condition":"person"}
        ],
        "engines": {"works_hp":12,"lease_cost":9,"factory_cost":48,"customer_fee":22,"wear_percent":102},
        "components": {"mass_kg":0,"grip_per_mille":0,"batch_risk":12},
        "technology": [
            {"name":"Variable intake","target":"Power","hp":11,"kg":2,"grip":0,"wear":4},
            {"name":"Torsion linkage","target":"Corners","hp":0,"kg":-2,"grip":16,"wear":2},
            {"name":"Twin oil pickup","target":"Endurance","hp":-2,"kg":1,"grip":0,"wear":-12},
            {"name":"Flexible skirt","target":"Corners","hp":-3,"kg":4,"grip":27,"wear":7},
            {"name":"Pulse exhaust","target":"Power","hp":16,"kg":4,"grip":-3,"wear":8},
            {"name":"Ceramic coating","target":"Endurance","hp":3,"kg":-1,"grip":0,"wear":-9}
        ],
        "rules": {"refuelling":"period","safety":1,"testing_limit":4,"points":[9,6,4,3,2,1],"drop":2}
    })GP1");
    return data;
}

void fields(const Json& row,std::initializer_list<std::string_view> keys) {
    require(row.is_object() && row.size()==keys.size() &&
            std::ranges::all_of(keys,[&](auto key) { return row.contains(key); }),"Unknown or missing data pack field.");
}

void bounded(const Json& row,std::string_view key,int low,int high) {
    require(in(integer(row,key),low,high),"Number outside GP1 data pack limits.");
}

void namesBound(const Json& row,std::initializer_list<std::string_view> keys,std::size_t max) {
    for (auto key:keys) require(label(str(row,key),max),"Invalid label in GP1 data pack.");
}

void validateConfig(const Json& data) {
    fields(data,{"countries","calendar","venues","roster","rivals","liveries","portraits","sponsors","engines","components","technology","rules"});
    const auto& countries=array(data,"countries");
    require(countries.size()>=4 && countries.size()<=24,"Supply 4 to 24 countries.");
    std::set<std::string> unique;
    const int lastCountry=static_cast<int>(countries.size())-1;
    for (const auto& country:countries) {
        fields(country,{"name","capital","east","north","industry","tradition","bloc"});
        namesBound(country,{"name","capital","bloc"},20);
        require(unique.insert(str(country,"name")).second,"Duplicate country name.");
        for (auto key:{"east","north"}) bounded(country,key,-20000,20000);
        for (auto key:{"industry","tradition"}) bounded(country,key,1,5);
    }

    const auto& venues=data["venues"].as_object();
    require(in(static_cast<int>(venues.size()),12,36),"Supply 12 to 36 venues.");
    for (const auto& [stem,host]:venues)
        require(circuitStem(stem) && in(host.get<int>(),0,lastCountry),"Invalid venue or host country.");
    const auto list=strings(data["calendar"]);
    unique.clear();
    require(list.size()==seasonRounds,"Supply a 12-round calendar.");
    for (const auto& stem:list)
        require(venues.contains(stem) && unique.insert(stem).second,"Calendar venue is unknown or repeated.");

    auto rivals=strings(data["rivals"]);
    require(rivals.empty() || (rivals.size()==2 && rivals[0]!=rivals[1] &&
            std::ranges::all_of(rivals,teamName)),"Supply two different rival team names.");
    auto roster=strings(data["roster"]);
    require(roster.empty() || roster.size()==12,"Supply 12 driver names.");
    unique.clear();
    for (const auto& name:roster)
        require(label(name,30) && name.find(' ')!=std::string::npos && unique.insert(surname(name)).second,
                "Each roster name needs a distinct surname.");

    const auto& colours=array(data,"liveries");
    require(colours.empty() || colours.size()==3,"Supply three team colours.");
    for (const auto& row:colours)
        for (int channel:toFixed<int,3>(row)) require(in(channel,0,255),"Livery channels must be 0 to 255.");
    for (const auto& [name,value]:data["portraits"].as_object()) {
        const auto& file=value.as_string();
        require(label(name) && file.ends_with(".png") && file.size()>4 && file.size()<=52,"Invalid portrait filename.");
        const auto stem=std::string_view(file).substr(0,file.size()-4);
        require(std::ranges::all_of(stem,[](char c) {
            return std::string_view("0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz _-").find(c)!=std::string_view::npos;
        }),"Invalid portrait filename.");
    }

    unique.clear();
    const auto& sponsors=array(data,"sponsors");
    require(in(static_cast<int>(sponsors.size()),1,24),"Supply one to 24 sponsors.");
    constexpr std::array<std::string_view,5> conditions{"driver","appearance","entry","supplier","person"};
    for (const auto& sponsor:sponsors) {
        fields(sponsor,{"name","trade","nation","retainer","condition"});
        namesBound(sponsor,{"name"},20);
        namesBound(sponsor,{"trade"},16);
        bounded(sponsor,"nation",0,lastCountry);
        bounded(sponsor,"retainer",5,80);
        require(unique.insert(str(sponsor,"name")).second,"Duplicate sponsor name.");
        require(std::ranges::find(conditions,str(sponsor,"condition"))!=conditions.end(),"Invalid sponsor condition.");
    }

    const auto& engines=data["engines"];
    fields(engines,{"works_hp","lease_cost","factory_cost","customer_fee","wear_percent"});
    bounded(engines,"works_hp",0,40);
    bounded(engines,"wear_percent",65,150);
    for (auto key:{"lease_cost","factory_cost","customer_fee"}) bounded(engines,key,1,120);
    const auto& parts=data["components"];
    fields(parts,{"mass_kg","grip_per_mille","batch_risk"});
    for (auto key:{"mass_kg","grip_per_mille"}) bounded(parts,key,-100,100);
    bounded(parts,"batch_risk",0,100);

    unique.clear();
    std::set<std::string> targets;
    const auto& technology=array(data,"technology");
    require(in(static_cast<int>(technology.size()),3,48),"Supply three to 48 technology concepts.");
    for (const auto& part:technology) {
        fields(part,{"name","target","hp","kg","grip","wear"});
        namesBound(part,{"name"},24);
        require(unique.insert(str(part,"name")).second,"Duplicate technology name.");
        targets.insert(str(part,"target"));
        for (auto key:{"hp","kg","grip","wear"}) bounded(part,key,-35,35);
    }
    require(targets==std::set<std::string>{"Power","Corners","Endurance"},"Supply Power, Corners and Endurance concepts.");

    const auto& settings=data["rules"];
    fields(settings,{"refuelling","safety","testing_limit","points","drop"});
    const auto refuelling=str(settings,"refuelling");
    require(refuelling=="period" || refuelling=="allowed" || refuelling=="banned","Invalid refuelling rule.");
    bounded(settings,"safety",1,5);
    bounded(settings,"testing_limit",1,20);
    bounded(settings,"drop",0,11);
    const auto scale=toFixed<int>(settings["points"]);
    require(scale.front()>=1 && scale.front()<=50 && scale.back()>=0 && std::ranges::is_sorted(scale,std::greater{}),
            "Invalid points scale.");
}

} // namespace

Config::Config() : data_(defaults()) {}

Config::Config(Json complete) : data_(std::move(complete)) { validateConfig(data_); }

Config Config::load(const std::filesystem::path& home) {
    const auto path=home/"gp1.json";
    auto data=defaults();
    if (home.empty() || !std::filesystem::exists(path)) return Config(std::move(data));
    try {
        const auto overrides=read_json(path,511999);
        for (const auto& [key,value]:overrides.as_object()) {
            if (key=="rules" || key=="engines" || key=="components") {
                for (const auto& [setting,field]:value.as_object()) data[key][setting]=field;
            } else data[key]=value;
        }
        return Config(std::move(data));
    } catch (const std::exception& error) {
        throw std::runtime_error("Invalid gp1.json. "+std::string(error.what()));
    }
}

int Config::nation(std::uint32_t seed,int driver) const {
    require(driver>=0,"Invalid driver ID.");
    return static_cast<int>((std::uint64_t(seed)*89+(std::uint64_t(driver)+1)*31+unsigned(driver)/7)%data_["countries"].size());
}

int Config::host(std::string_view circuit) const { return integer(data_["venues"],circuit); }

int Config::distance(int first,int second) const {
    const auto& a=item(data_["countries"],first);
    const auto& b=item(data_["countries"],second);
    return roundEven(std::hypot(integer(a,"east")-integer(b,"east"),integer(a,"north")-integer(b,"north")));
}

std::filesystem::path circuitPath(const std::filesystem::path& assets,std::string_view stem,
                                  const std::filesystem::path& home) {
    require(circuitStem(stem),"Invalid circuit name.");
    const std::array folders{home.empty() ? std::filesystem::path{} : home/"circuits",assets};
    std::error_code error;
    for (const auto& folder:folders) {
        if (folder.empty()) continue;
        const auto directory=std::filesystem::canonical(folder,error);
        if (error) continue;
        for (const auto ext:{".png",".json"}) {
            const auto path=folder/(std::string(stem)+ext);
            if (!std::filesystem::is_regular_file(path,error) || error) continue;
            const auto resolved=std::filesystem::canonical(path,error);
            if (!error && resolved.parent_path()==directory) return resolved;
        }
    }
    throw std::runtime_error("Missing circuit "+std::string(stem)+".");
}

} // namespace df::career
