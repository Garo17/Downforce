#pragma once
#include "front.hpp"

namespace df::ui {
enum class TeamReport { chassis, combustion, ignition };
bool teamReportPage(Front& f);
void openTeamReport(Front& f,TeamReport report);
void teamReportLink(Front& f,TeamReport report,Box bounds={},std::string caption={});
void hardwareReportKeys(Front& f);
bool hasStrainGauges(const Weekend& weekend);
std::string chassisCaption(const Weekend& weekend,int focus);
} // namespace df::ui
