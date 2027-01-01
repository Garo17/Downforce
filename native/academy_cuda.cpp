#include "academy_cuda.hpp"
#include "academy_cuda_layout.hpp"
#include "random_stream.hpp"

#include <bit>
#include <numeric>

#ifdef _WIN32
#define NOMINMAX
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#elif defined(__linux__)
#include <dlfcn.h>
#endif

namespace df::academy {

#if defined(_WIN32) || defined(__linux__)
namespace {

constexpr std::string_view ptxParts[]{
#include "academy_cuda_ptx.inc"
};
static_assert(gpu::inputs == brain::nInputs && gpu::outputs == brain::nOutputs && gpu::window == brain::window &&
              gpu::legacyOutputs == legacyOutputs && brain::hidden == 128);
static_assert(sizeof(Sequence) == gpu::window * (gpu::inputs + gpu::outputs) * sizeof(float));

struct Context;
struct Function;
struct Module;
using Address = unsigned long long;

#ifdef _WIN32
template<class... Args> using Entry = int (WINAPI*)(Args...);
#else
template<class... Args> using Entry = int (*)(Args...);
#endif

class Library {
public:
    Library() {
        if (!handle_) throw std::runtime_error("NVIDIA CUDA driver library is unavailable.");
    }
    ~Library() {
#ifdef _WIN32
        FreeLibrary(handle_);
#else
        dlclose(handle_);
#endif
    }
    Library(const Library&) = delete;
    Library& operator=(const Library&) = delete;

    template<class T> T load(const char* name) const {
#ifdef _WIN32
        const auto symbol = GetProcAddress(handle_, name);
#else
        const auto symbol = dlsym(handle_, name);
#endif
        if (!symbol) throw std::runtime_error(std::string("NVIDIA CUDA driver is missing ") + name);
        return std::bit_cast<T>(symbol);
    }

private:
#ifdef _WIN32
    HMODULE handle_ = LoadLibraryExW(L"nvcuda.dll", nullptr, LOAD_LIBRARY_SEARCH_SYSTEM32);
#else
    void* handle_ = dlopen("libcuda.so.1", RTLD_NOW | RTLD_LOCAL);
#endif
};

struct Driver {
    Library library;
    Entry<unsigned> init = library.load<decltype(init)>("cuInit");
    Entry<int*> deviceCount = library.load<decltype(deviceCount)>("cuDeviceGetCount");
    Entry<int*, int> device = library.load<decltype(device)>("cuDeviceGet");
    Entry<char*, int, int> deviceName = library.load<decltype(deviceName)>("cuDeviceGetName");
    Entry<Context**, unsigned, int> create = library.load<decltype(create)>("cuCtxCreate_v2");
    Entry<Context*> destroy = library.load<decltype(destroy)>("cuCtxDestroy_v2");
    Entry<Module**, const void*> loadModule = library.load<decltype(loadModule)>("cuModuleLoadData");
    Entry<Function**, Module*, const char*> kernel = library.load<decltype(kernel)>("cuModuleGetFunction");
    Entry<Address*, std::size_t> allocate = library.load<decltype(allocate)>("cuMemAlloc_v2");
    Entry<Address> free = library.load<decltype(free)>("cuMemFree_v2");
    Entry<Address, const void*, std::size_t> upload = library.load<decltype(upload)>("cuMemcpyHtoD_v2");
    Entry<void*, Address, std::size_t> download = library.load<decltype(download)>("cuMemcpyDtoH_v2");
    Entry<Function*, unsigned, unsigned, unsigned, unsigned, unsigned, unsigned, unsigned, void*, void**, void**>
        launch = library.load<decltype(launch)>("cuLaunchKernel");
    Entry<int, const char**> errorName = library.load<decltype(errorName)>("cuGetErrorName");

    void check(int result, std::string_view operation) const {
        if (!result) return;
        const char* name = nullptr;
        errorName(result, &name);
        throw std::runtime_error(std::string(operation) + ": " + (name ? name : std::to_string(result)));
    }
};

struct Session {
    Driver driver;
    Context* context = nullptr;
    std::string name;

    Session() {
        driver.check(driver.init(0), "initializing CUDA");
        int count = 0, device = 0;
        driver.check(driver.deviceCount(&count), "checking CUDA devices");
        require(count > 0, "No visible CUDA GPU.");
        driver.check(driver.device(&device, 0), "selecting CUDA device 0");
        char buffer[256]{};
        driver.check(driver.deviceName(buffer, sizeof(buffer), device), "identifying CUDA device 0");
        name = buffer;
        driver.check(driver.create(&context, 0, device), "creating the CUDA context");
    }
    ~Session() { driver.destroy(context); }

    template<class T> void send(Address address, std::span<const T> data) const {
        driver.check(driver.upload(address, data.data(), data.size_bytes()), "uploading DF-89 CUDA data");
    }

    template<class T> void receive(Address address, std::span<T> data) const {
        driver.check(driver.download(data.data(), address, data.size_bytes()), "reading DF-89 CUDA results");
    }

    template<class... Args>
    void run(Function* kernel, unsigned x, unsigned y, unsigned tx, unsigned ty, Args... args) const {
        void* parameters[]{&args...};
        driver.check(driver.launch(kernel, x, y, 1, tx, ty, 1, 0, nullptr, parameters, nullptr),
                     "launching a DF-89 CUDA kernel");
    }
};

class Buffers {
public:
    explicit Buffers(const Driver& driver) : driver_(driver) { allocations_.reserve(20); }
    ~Buffers() { for (auto address : allocations_) driver_.free(address); }
    Buffers(const Buffers&) = delete;
    Buffers& operator=(const Buffers&) = delete;

    template<class T = float> Address allocate(std::size_t count) {
        allocations_.push_back(0);
        driver_.check(driver_.allocate(&allocations_.back(), count * sizeof(T)), "allocating DF-89 CUDA buffers");
        return allocations_.back();
    }

private:
    const Driver& driver_;
    std::vector<Address> allocations_;
};

constexpr unsigned blocks(unsigned size, unsigned blockSize = gpu::threads) {
    return (size + blockSize - 1) / blockSize;
}

struct Phase {
    Buffers storage;
    gpu::Layout layout;
    Transfer mode;
    unsigned samples, batch;
    Address sequences, order, trainable, weights, first, second;
    Address x, y, projection, transpose, states, tape, di, dr, dy, gradient, squares, clip;

    Phase(const Session& session, std::span<const Sequence* const> examples, unsigned width, unsigned limit, Transfer transfer)
        : storage(session.driver), layout(width), mode(transfer), samples(static_cast<unsigned>(examples.size())),
          batch(std::min(samples, limit)), sequences(storage.allocate<Sequence>(samples)),
          order(storage.allocate<unsigned>(samples)), trainable(storage.allocate<unsigned char>(layout.count)),
          weights(storage.allocate(layout.count)), first(storage.allocate(layout.count)), second(storage.allocate(layout.count)),
          x(storage.allocate(batch * gpu::window * gpu::inputs)), y(storage.allocate(batch * gpu::window * gpu::outputs)),
          projection(storage.allocate(batch * gpu::window * layout.gates)), transpose(storage.allocate(layout.gates * width)),
          states(storage.allocate(batch * gpu::window * width)), tape(storage.allocate(batch * gpu::window * 4 * width)),
          di(storage.allocate(batch * gpu::window * layout.gates)), dr(storage.allocate(batch * gpu::window * layout.gates)),
          dy(storage.allocate(batch * gpu::window * gpu::outputs)), gradient(storage.allocate(layout.count)),
          squares(storage.allocate<double>(blocks(layout.count))), clip(storage.allocate(1)) {
        std::vector<Sequence> data;
        data.reserve(samples);
        for (const auto* sequence : examples) data.push_back(*sequence);
        session.send(sequences, std::span<const Sequence>(data));

        std::vector<unsigned char> mask;
        mask.reserve(layout.count);
        const Network model(width);
        for (std::size_t block = 0; block < model.weights.size(); ++block)
            for (std::size_t index = 0; index < model.weights[block].size(); ++index)
                mask.push_back(!frozenParameter(block, index, width, mode));
        session.send(trainable, std::span<const unsigned char>(mask));
    }
};

std::vector<float> pack(const Network& model, unsigned count) {
    std::vector<float> result;
    result.reserve(count);
    for (const auto& block : model.weights) result.insert(result.end(), block.begin(), block.end());
    require(result.size() == count, "Invalid DF-89 CUDA parameter layout.");
    return result;
}

void unpack(Network& model, std::span<const float> values) {
    for (auto& block : model.weights) {
        std::copy_n(values.begin(), block.size(), block.begin());
        values = values.subspan(block.size());
    }
}

} // namespace

class CudaTraining::Impl {
public:
    Impl() {
        Module* module = nullptr;
        auto& api = session.driver;
        std::string ptx;
        for (const auto part : ptxParts) ptx.append(part);
        api.check(api.loadModule(&module, ptx.c_str()), "loading CUDA 13.1 DF-89 kernels for compute capability 7.5 or newer");
        for (const auto& [name, kernel] : std::array{
                 std::pair{"academyGather", &gather}, std::pair{"academyProject", &project},
                 std::pair{"academyTranspose", &transpose}, std::pair{"academyRecurrent", &recurrent},
                 std::pair{"academyGradient", &gradient}, std::pair{"academyNorm", &norm},
                 std::pair{"academyClip", &clip}, std::pair{"academyAdam", &adam}})
            api.check(api.kernel(kernel, module, name), name);
    }

    void update(unsigned begin, unsigned length, float rate, std::uint64_t step) const {
        const auto& p = *phase;
        const auto& layout = p.layout;
        const unsigned rows = length * gpu::window, parameterBlocks = blocks(layout.count);
        session.run(gather, blocks(rows * (gpu::inputs + gpu::outputs)), 1, gpu::threads, 1,
                    p.sequences, p.order + begin * sizeof(unsigned), p.x, p.y, length);
        session.run(project, blocks(layout.gates, gpu::tile), blocks(rows, gpu::tile), gpu::tile, gpu::tile,
                    p.weights, p.x, p.projection, rows, layout.width);
        session.run(transpose, blocks(layout.gates * layout.width), 1, gpu::threads, 1,
                    p.weights, p.transpose, layout.width);
        session.run(recurrent, length, 1, gpu::threads, 1,
                    p.weights, p.transpose, p.projection, p.y, p.states, p.tape, p.di, p.dr, p.dy,
                    layout.width, static_cast<int>(p.mode == Transfer::expand));
        const auto derivatives = [&](Address inputs, Address delta, unsigned columns, unsigned channels,
                                     unsigned weights, unsigned bias, int previous) {
            session.run(gradient, blocks(columns + 1, gpu::tile), blocks(channels, gpu::tile), gpu::tile, gpu::tile,
                        inputs, delta, p.gradient, rows, columns, channels, weights, bias, previous);
        };
        derivatives(p.x, p.di, gpu::inputs, layout.gates, 0, layout.bi, 0);
        derivatives(p.states, p.dr, layout.width, layout.gates, layout.wh, layout.bh, 1);
        derivatives(p.states, p.dy, layout.width, gpu::outputs, layout.out, layout.bias, 0);
        const float inverse = 1.f / static_cast<float>(length);
        session.run(norm, parameterBlocks, 1, gpu::threads, 1, p.gradient, p.trainable, p.squares, layout.count, inverse);
        session.run(clip, 1, 1, gpu::threads, 1, p.squares, p.clip, parameterBlocks, inverse);
        const double steps = static_cast<double>(step);
        const double correctFirst = 1. - std::pow(.9, steps), correctSecond = std::sqrt(1. - std::pow(.999, steps));
        const float decay = p.mode == Transfer::full ? 1.f - .001f * rate : 1.f;
        session.run(adam, parameterBlocks, 1, gpu::threads, 1,
                    p.weights, p.first, p.second, p.gradient, p.trainable, p.clip, layout.count, decay, rate / correctFirst, correctSecond);
    }

    Session session;
    std::unique_ptr<Phase> phase;
    Function* gather{}, *project{}, *transpose{}, *recurrent{}, *gradient{}, *norm{}, *clip{}, *adam{};
};

CudaTraining::CudaTraining() : impl_(std::make_unique<Impl>()) {}
CudaTraining::~CudaTraining() = default;
const std::string& CudaTraining::deviceName() const { return impl_->session.name; }

void CudaTraining::beginPhase(std::span<const Sequence* const> examples, unsigned width, unsigned batch, Transfer mode) {
    require(!examples.empty() && examples.size() <= std::numeric_limits<unsigned>::max() &&
            (width == 64 || width == 128) && batch > 0 && std::min(examples.size(), std::size_t{batch}) <= 1024,
            "DF-89 CUDA requires width 64 or 128 and up to 1024 sequences per batch.");
    impl_->phase.reset();
    impl_->phase = std::make_unique<Phase>(impl_->session, examples, width, batch, mode);
}

void CudaTraining::trainEpoch(Network& model, Optimizer& optimizer, float rate, unsigned seed) {
    auto& state = *impl_;
    require(state.phase && rate > 0 && model.width == state.phase->layout.width, "Invalid DF-89 CUDA training epoch.");
    const auto& phase = *state.phase;
    const auto count = phase.layout.count;
    auto weights = pack(model, count), first = pack(optimizer.first, count), second = pack(optimizer.second, count);
    std::vector<unsigned> order(phase.samples);
    std::iota(order.begin(), order.end(), 0u);
    RandomStream(seed).shuffle(order);
    state.session.send(phase.order, std::span<const unsigned>(order));
    state.session.send(phase.weights, std::span<const float>(weights));
    state.session.send(phase.first, std::span<const float>(first));
    state.session.send(phase.second, std::span<const float>(second));
    auto steps = optimizer.steps;
    for (unsigned begin = 0; begin < phase.samples;) {
        const unsigned length = std::min(phase.batch, phase.samples - begin);
        state.update(begin, length, rate, ++steps);
        begin += length;
    }

    // Commit the host checkpoint only after the complete epoch succeeds.
    // Auto mode can therefore retry the same epoch on the CPU.
    state.session.receive(phase.weights, std::span(weights));
    state.session.receive(phase.first, std::span(first));
    state.session.receive(phase.second, std::span(second));
    const auto finite = [](float value) { return std::isfinite(value); };
    require(std::ranges::all_of(weights, finite) && std::ranges::all_of(first, finite) &&
            std::ranges::all_of(second, [&](float value) { return finite(value) && value >= 0; }),
            "DF-89 CUDA fitting produced non-finite weights or invalid Adam moments.");
    unpack(model, weights);
    unpack(optimizer.first, first);
    unpack(optimizer.second, second);
    optimizer.steps = steps;
}

#else

class CudaTraining::Impl {};
CudaTraining::CudaTraining() { throw std::runtime_error("CUDA is unavailable on this platform."); }
CudaTraining::~CudaTraining() = default;
const std::string& CudaTraining::deviceName() const { throw std::logic_error("No CUDA device."); }
void CudaTraining::beginPhase(std::span<const Sequence* const>, unsigned, unsigned, Transfer) { throw std::logic_error("No CUDA device."); }
void CudaTraining::trainEpoch(Network&, Optimizer&, float, unsigned) { throw std::logic_error("No CUDA device."); }

#endif

} // namespace df::academy
