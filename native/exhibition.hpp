#pragma once
#include "career.hpp"

namespace df {
class Circuit;
career::SessionSpec exhibition(const Circuit& circuit,int year,unsigned seed,int laps,
                                std::string weather,std::string reliability="normal");
inline bool isExhibition(const career::SessionSpec& s) {return s.setup.value("exhibition",false);}
}
