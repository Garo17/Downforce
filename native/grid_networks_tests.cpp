#include "grid_networks.hpp"
#include "driver_noise.hpp"
#include "inference.hpp"
#include "random_stream.hpp"
#include <iostream>
#include <limits>

namespace {
void near(double a,double b,double tolerance=1e-6) {
    if (!(std::abs(a-b)<=tolerance)) {
        std::cerr << "Expected " << b << " got " << a << '\n';
        throw std::runtime_error("Network comparison failed.");
    }
}

void noiseChecks() {
    using namespace df::drivers;
    RandomLehmer words{42};
    for (auto expected:{0xf8fb1724u,0x17af2a6eu,0xa8d39bf2u,0xf7cc3ebfu,0xedb02674u})
        if (words.rand32()!=expected) throw std::runtime_error("Wildcat rand32 sequence changed.");
    constexpr std::uint64_t seed=72;
    DriverNoise<124> sequential;
    for (auto tick:{0u,4u,36u,40u,72u,112u,3600u,8u}) {
        std::array<double,124> a,b;
        a.fill(1.); b.fill(1.);
        sequential.apply(tick,seed,Channel::memory,a,{3});
        DriverNoise<124>{}.apply(tick,seed,Channel::memory,b,{3});
        if (a!=b || a[3]!=1. || std::ranges::any_of(a,[](double x){return !(x>=.95 && x<=1.05);}))
            throw std::runtime_error("Driver noise changed on seek, touched a fixed input or exceeded bounds.");
    }
    DriverNoise<6> old;
    old.rng=df::DriverRng::legacy;
    std::array<double,3> v{1.,1.,1.};
    old.apply(36,seed,Channel::controls,v);
    df::RandomStream reference("72/controls/1");
    for (auto x:v) near(x,1+reference.uniform(-.05,.05),0.);
    DriverNoise<88> traffic;
    std::array<double,5> wide{1,1,1,1,1}, direct=wide;
    traffic.apply(4,seed,Channel::traffic,std::span(wide).first(1));
    wide[0]=1;
    traffic.apply(4,seed,Channel::traffic,wide);
    DriverNoise<88>{}.apply(4,seed,Channel::traffic,direct);
    if (wide!=direct) throw std::runtime_error("Traffic noise depended on first sensor width.");
}

void inferenceChecks(const std::filesystem::path& data)
{
    // Exercise both layouts, including the recurrent input's six-value tail.
    for (unsigned width : {3u, 64u, 126u, 128u}) {
        std::vector<float> input(width), rows(3*width), columns(3*width);
        std::array<float,3> bias{-.2f, .1f, .03f}, actual{};
        std::array<double,3> expected{};
        for (unsigned i=0; i<width; ++i) {
            input[i] = (int(i%13)-6)*.07f;
            for (unsigned j=0; j<3; ++j) {
                const float w = (int((i*7+j)%17)-8)*.03f;
                rows[j*width+i] = columns[i*3+j] = w;
                expected[j] += double(input[i])*w;
            }
        }
        df::inference::matrix(rows,input,{},actual);
        for (unsigned j=0; j<3; ++j) near(actual[j],expected[j]);
        df::inference::addInputs(rows,input,actual);
        for (unsigned j=0; j<3; ++j) near(actual[j],2*expected[j]);
        for (bool relu : {false,true}) {
            df::inference::matrix(rows,input,bias,actual,relu);
            std::array<float,3> grid{};
            df::inference::product(input,columns,bias,grid.data(),relu);
            for (unsigned j=0; j<3; ++j) {
                const double value = expected[j]+bias[j];
                near(actual[j],relu ? std::max(0.,value) : value);
                near(grid[j],relu ? std::max(0.,value) : value);
            }
        }
    }

    // A different horizontal sum changes the stored race, even when the
    // difference starts at one ULP. The last two values are the scalar tail.
    std::array<float,10> ones;
    ones.fill(1.f);
    constexpr std::array<float,10> row{1.f, 0x1p-24f, -1.f, 0x1p-25f, 0,0,0,0, .25f,-.25f};
    std::array<float,1> result{};
    df::inference::matrix(row,ones,{},result);
    near(result[0],0.,0.);

    auto archive = df::npz::read(data/"driver.npz");
    auto load = [&] { return df::drivers::Dense::from(archive,"p",0,6,40,32,3); };
    load();
    for (float bad : {std::numeric_limits<float>::quiet_NaN(),std::numeric_limits<float>::infinity()}) {
        std::memcpy(archive.at("p0").bytes.data(),&bad,sizeof bad);
        try { load(); }
        catch (const std::runtime_error&) { continue; }
        throw std::runtime_error("Accepted non-finite driver weight.");
    }
}
}
int main(int argc,char** argv)
{
    try {
        if (argc!=2) throw std::runtime_error("Supply the network directory.");
        using namespace df::drivers;
        noiseChecks();
        inferenceChecks(argv[1]);
        const auto net=Networks::load(argv[1]);
        near(net->road[5][630].speed,20.585319479718198,1e-11);
        near(net->road[0][69].queueOffset,-.46125449086164677,1e-12);
        near(net->road[0][69].line[0],-2.6499987259394713,1e-12);
        near(net->challenge(1850,12,4,29,true),3);
        for (int j=1;j<=4;++j) near(net->hold(j,132,6)[0],j==4 ? 0 : 1);
        constexpr int numbers[]={7,9,23,32};
        constexpr double wheel[]={.9546393752098083,.9596281051635742,.9578526616096497,.9636037945747375};
        constexpr double brake[]={.3420277535915375,.33651021122932434,.3407934904098511,.34054577350616455};
        constexpr double gas[]={.005952074192464352,.0020255539566278458,.00437057763338089,0};
        for (unsigned i=0;i<4;++i) {
            const auto& weight=net->individual[numbers[i]-7];
            PedalFeatures feature{-2.2,37,.9,.92,.1,.35,.018,4.1,true,2};
            auto pedal=weight.pedals.evaluate(feature.encode());
            near(std::max(0.f,pedal[0]),gas[i]);
            near(pedal[1],brake[i]);
            near(weight.shift(37,2,true),0);
            auto steer=weight.steer.evaluate(std::array{.33f,.25f,-.3f,1.f,.8f,.06f});
            near(steer[0],wheel[i]);
        }
        constexpr unsigned delay[]={22,24,17,22,19,17,22,18,19,17,24,22,24,22,19,19,21,22,19,20,22,19,22,22,21,24};
        for (unsigned i=0;i<26;++i)
            near(17+df::RandomStream("None/"+std::to_string(i)+"/reaction").below(8),delay[i]);
        near(df::RandomStream("987/controls/15").unit(),.2820435831598298,1e-15);
        near(df::RandomStream(42).unit(),.6394267984578837,1e-15);
        std::cout << "Legacy spatial profiles, pair decisions, pedal, shift, steering and 26 reaction clocks passed.\n";
    } catch (const std::exception& e) {
        std::cerr << e.what() << '\n'; return 1;
    }
}
