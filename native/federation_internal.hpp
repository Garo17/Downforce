#pragma once

#include "federation.hpp"
#include "office_internal.hpp"

namespace df::federation::detail {

using namespace career::detail;

inline auto& chamber(auto& data) { return data["campaign"]["federation"]; }
inline auto& tribunal(auto& data) { return data["campaign"]["tribunal"]; }
inline auto& safety(auto& data) { return data["campaign"]["safety"]; }

inline int date(const Json& data) { return (year(data)-career::firstYear)*seasonRounds+count(season(data)["records"]); }

inline const Json& seasonAt(const Json& data,int at) {
    require(in(at,career::firstYear,year(data)),"Invalid federation season.");
    return at==year(data) ? season(data) : item(data["history"],at-career::firstYear)["season"];
}

inline void editable(const Json& data) {
    require(data.contains("campaign") && flag(data["campaign"],"founded") && !flag(data["campaign"]["legacy"],"retired"),
            "The federation office is closed.");
    require(!lockActive(data),"Finish the current weekend before returning to the federation office.");
}

inline void unique(const Json& list,std::string_view message) {
    std::set<std::string> values;
    for (const auto& value:list.as_array()) require(values.insert(value.dump()).second,message);
}

inline void textList(const Json& list) {
    for (const auto& value:list.as_array()) require(label(value.as_string(),2048),"Invalid federation notes.");
}

void validateDocket(const Json& data);
void validateSafety(const Json& data);

} // namespace df::federation::detail
