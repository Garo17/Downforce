#pragma once

#include "adelaide_tv.hpp"

#include <condition_variable>
#include <mutex>
#include <optional>
#include <thread>

namespace df::tv {

struct Programme::Voice {
    struct Cue {
        std::uint64_t sequence;
        Caption caption;
        double slot;
    };

    Voice();
    ~Voice();
    void request(Cue cue);
    std::shared_ptr<const Speech> ready(std::uint64_t sequence);

private:
    void run();
    std::mutex mutex_;
    std::condition_variable wake_;
    std::optional<Cue> pending_;
    std::shared_ptr<const Speech> recording_;
    std::uint64_t published_=0;
    bool stopping_=false;
    std::thread worker_;
};

} // namespace df::tv
