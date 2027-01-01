#pragma once

#include "career.hpp"

namespace df::office {

// Run within the owning career transaction. classify runs before the existing
// GP1 world round hooks and publishRound after them. settle runs before closing
// the season. winter runs after opening it, including the historical handover.
void initialize(Json& document);
void validate(const Json& document);
void winter(Json& document);
void registerSeason(Json& document);
void prepare(const Json& document,career::SessionSpec& session);
void classify(Json& document,const career::SessionSpec& session,const career::Classification& result);
void publishRound(Json& document,const career::SessionSpec& session,const career::Classification& result);
void settle(Json& document);

// A season-only document shares the race office without a constructor market.
void initializeSeason(Json& season);
void validateSeason(const Json& season);
void prepareSeason(const Json& season,career::SessionSpec& session);
void classifySeason(Json& season,const career::SessionSpec& session,const career::Classification& result);

enum class BankAction { borrow, repay, withdraw, defend };
struct Equity { int shares=0, price=0; };
struct Freight { int staff=0, shipping=0; };
int interestRate(const career::Career& book);
Freight freight(const career::Career& book,int host);
void bank(career::Career& book,BankAction action);
Equity equityQuote(const career::Career& book,int investor,bool sell);
void trade(career::Career& book,int investor,bool sell);
int acquisitionQuote(const career::Career& book,int rival,bool hostile);
void acquire(career::Career& book,int rival,bool hostile);

struct SponsorOffer {
    int sponsor=0, panel=0, bonus=0;
    bool exclusive=false, alternative=false;
    int year=0, retainer=0, target=0;
    std::string condition, demand, issue;
    friend bool operator==(const SponsorOffer&,const SponsorOffer&)=default;
};
SponsorOffer sponsorQuote(const career::Career& book,int sponsor,int panel,bool exclusive,int bonus,bool alternative=false);
void signSponsor(career::Career& book,const SponsorOffer& offer);
void appearance(career::Career& book,int sponsor);
std::array<std::string,3> sponsorPanels(const career::Career& book);

struct Clauses {
    int starts=0, status=0, tests=0;
    bool first=false;
    int target=0;
    friend bool operator==(const Clauses&,const Clauses&)=default;
};
enum class TransferReply { accept, reject, counter };
Clauses termsFor(const career::Career& book,int seat,int driver);
career::Quote quote(const career::Career& book,int seat,int driver,int salary,int bonus,int years,const Clauses& terms);
career::Quote sign(career::Career& book,int seat,int driver,int salary,int bonus,int years,const Clauses& terms);
void setStatus(career::Career& book,int leader);
void substitute(career::Career& book,int seat,int driver);
void answerBid(career::Career& book,std::size_t bid,TransferReply reply);
void resolveClaim(career::Career& book,std::size_t claim,bool mediate=false);

enum class InterviewReply { records, crew, decline };
void answerPress(career::Career& book,InterviewReply reply);
void interviewDriver(career::Career& book,int driver,int question);

struct StaffOffer { int salary=0, cost=0; std::string issue; };
struct Recruit { Json person; std::string specialty; int fee=0; };
std::string raceEngineerName(const Json& person);
StaffOffer engineerQuote(const career::Career& book,int seat,int engineer,int years);
void hireEngineer(career::Career& book,int seat,int engineer,int years);
void swapEngineers(career::Career& book);
std::vector<Recruit> technicalMarket(const career::Career& book,std::string_view role);
void hireTechnical(career::Career& book,std::string_view role,std::string_view name);
std::vector<Recruit> strategistMarket(const career::Career& book);
void hireStrategist(career::Career& book,std::string_view name);

struct TyreSupply {
    std::string_view key, name;
    double dryGrip, wetGrip, dryWear, wetWear, evacuation;
};
std::vector<TyreSupply> tyreSuppliers(const career::Career& book);
void signTyres(career::Career& book,std::string_view key);
TyreSupply tyreSupply(const career::SessionSpec& session,std::size_t entry);

int chassisReplacementCost(const career::Career& book);
void sellChassis(career::Career& book,int seat,std::string_view buyer);
void rebuildChassis(career::Career& book,std::size_t frame);

} // namespace df::office
