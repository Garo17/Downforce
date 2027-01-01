#include "office_internal.hpp"

namespace df::office {
using namespace detail;

void initialize(Json& data) {
    if (!data.contains("market")) { initializeSeason(data); return; }
    initializeStaff(data);
    if (isFounded(data)) openPress(data);
}

void validate(const Json& data) {
    if (!data.contains("market")) { validateSeason(data); return; }
    validateStaff(data);
    validateSessionForm(data);
    if (!data.contains("campaign")) return;
    validateCommercial(data);
    validateContracts(data);
    validatePress(data);
    validateProfiles(data);
}

void winter(Json& data) {
    if (!data.contains("market")) return;
    initializeStaff(data);
    winterStaff(data);
    if (!isFounded(data)) return;
    winterCommercial(data);
    winterContracts(data);
    winterProfiles(data);
    openPress(data);
}

void registerSeason(Json& data) {
    registerStaff(data);
    if (isFounded(data)) registerContracts(data);
}

void prepare(const Json& data,career::SessionSpec& session) {
    if (session.kind!=career::SessionKind::Championship) return;
    if (!data.contains("market")) { prepareSeason(data,session); return; }
    prepareStaff(data,session);
    prepareProfiles(data,session);
    if (isFounded(data)) prepareCommercial(data,session);
}

void classify(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    if (session.kind!=career::SessionKind::Championship) return;
    if (!data.contains("market")) { classifySeason(data,session,result); return; }
    classifyStaff(data,session,result);
    classifyProfiles(data,session,result);
    if (!isFounded(data)) return;
    classifyContracts(data,session,result);
    classifyCommercial(data,session,result);
}

void publishRound(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    if (isFounded(data) && session.kind==career::SessionKind::Championship) roundPress(data,session,result);
}

void settle(Json& data) {
    if (isFounded(data)) settleContracts(data);
}

void initializeSeason(Json& data) { initializeStaff(data); }

void validateSeason(const Json& data) {
    validateStaff(data);
    validateSessionForm(data);
}

void prepareSeason(const Json& data,career::SessionSpec& session) {
    prepareStaff(data,session);
    prepareProfiles(data,session);
}

void classifySeason(Json& data,const career::SessionSpec& session,const career::Classification& result) {
    classifyStaff(data,session,result);
    classifyProfiles(data,session,result);
}

namespace detail {

void draw(Json& data,int amount,std::string reason,bool mandatory) {
    require(amount>=0,"Invalid team expenditure.");
    if (!amount) return;
    const auto free=available(data);
    require(mandatory || free>=amount,"Insufficient funds after reserving wages.");
    const auto paid=std::clamp(free,0,amount);
    add(data,"funds",-paid);
    if (isFounded(data)) {
        add(treasury(data),"expenses",amount);
        add(treasury(data),"arrears",amount-paid);
    }
    note(data,reason+"   -£"+std::to_string(paid)+"k"+(paid<amount ? "   £"+std::to_string(amount-paid)+"k overdue" : ""));
}

void credit(Json& data,int amount,std::string reason,bool revenue) {
    require(amount>=0,"Invalid team receipts.");
    if (!amount) return;
    int payment=0;
    if (isFounded(data)) {
        auto& book=treasury(data);
        payment=std::min(integer(book,"arrears"),amount);
        add(book,"arrears",-payment);
        if (revenue) add(book,"income",amount);
    }
    add(data,"funds",amount-payment);
    note(data,reason+"   +£"+std::to_string(amount)+"k"+(payment ? "   £"+std::to_string(payment)+"k to creditors" : ""));
}

void goodwill(Json& data,int amount) { rating(treasury(data),"goodwill",amount); }

void reputation(Json& data,std::string_view name,int amount) {
    auto& values=sponsors(data)["reputation"];
    values[name]=std::clamp(values.value(name,0)+amount,-40,40);
}

std::string display(std::string track) { std::ranges::replace(track,'_',' '); return track; }

std::string roundTag(int round) { return "R"+std::string(round<10 ? "0" : "")+std::to_string(round); }

} // namespace detail
} // namespace df::office
