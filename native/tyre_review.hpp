#pragma once

namespace df {class Weekend;}
namespace df::ui {
struct Front;
enum class TyrePage {tread,condition,pressure};
bool tyreReviewAvailable(const Weekend&);
void openTyreReview(Front&,TyrePage page=TyrePage::tread);
bool tyreReviewPage(Front&);
}
