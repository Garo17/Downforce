#pragma once

namespace df::ui {
struct Front;

// Render the constructor's management desks, including their review sheets.
// Returns false for garage and championship pages or other departments.
bool staffPage(Front& front);
}
