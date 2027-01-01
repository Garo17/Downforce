#pragma once

#include <exception>
#include <functional>
#include <semaphore>
#include <stdexcept>
#include <system_error>
#include <thread>
#include <utility>

namespace df::graphics {

// One CPU job at a time. Only the render thread submits and joins work.
// The two semaphore handoffs publish the inputs and the resulting buffers.
class SceneWorker {
    std::binary_semaphore ready{0}, done{0};
    std::function<void()> work;
    std::exception_ptr error;
    bool busy=false;
    std::jthread thread;

    void run() {
        for (;;) {
            ready.acquire();
            if (!work) return;
            try { work(); }
            catch (...) { error=std::current_exception(); }
            done.release();
        }
    }

    std::exception_ptr join() {
        done.acquire();
        busy=false;
        work={};
        return std::exchange(error,{});
    }

public:
    explicit SceneWorker(unsigned minimumCores) {
        if (std::thread::hardware_concurrency()<minimumCores) return;
        try { thread=std::jthread([this]{run();}); }
        catch (const std::system_error&) {} // Run inline if a worker is unavailable.
    }
    ~SceneWorker() {
        if (thread.joinable()) ready.release(); // Empty work signals shutdown.
    }

    // Keep borrowed frame data alive even if another render step throws.
    class Job {
        SceneWorker* owner=nullptr;
    public:
        template<class F>
        Job(SceneWorker& worker,bool enabled,F&& fn) {
            if (!enabled) return;
            if (!worker.thread.joinable()) {fn();return;}
            if (worker.busy) throw std::logic_error("Scene worker already in use.");
            worker.work=std::forward<F>(fn);
            owner=&worker;
            worker.busy=true;
            worker.ready.release();
        }
        Job(const Job&)=delete;
        Job& operator=(const Job&)=delete;
        ~Job() {if (owner) owner->join();}
        void finish() {
            if (auto* worker=std::exchange(owner,nullptr))
                if (auto error=worker->join()) std::rethrow_exception(error);
        }
    };
};
} // namespace df::graphics
