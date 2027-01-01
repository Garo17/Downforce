#include "coachwork_internal.hpp"

#include <cctype>
#include <sstream>

namespace df::coachwork::detail {
namespace {

struct Mark { std::string_view text; int width; std::string_view rows; };

// One hexadecimal bit row per line of the original monochrome transfers.
// The complete sponsor marks retain their original spacing and kerning.
constexpr Mark masks[] = {
    {"AUTO",34,"0f1fd8c381fdfd8c3838c618c28304618c6c306618c64304618c7c38c618cfe1fc60fcc60f06078c3"},
    {"AUTOLOG",59,"1e0f018f1fd8c383f9fc19fdfd8c3831b8c1b8c618c2878b041b04618c6c78f061b06618c6460b041b04618c7c71b8c1b8c618cfe7f9fdf9fc60fcc66e0f1f8f06078c3"},
    {"AUTOLOGI",62,"31e0f018f1fd8c3833f9fc19fdfd8c38331b8c1b8c618c28378b041b04618c6c378f061b06618c64360b041b04618c7c371b8c1b8c618cfe37f9fdf9fc60fcc636e0f1f8f06078c3"},
    {"AUTOLOGIC",70,"0f31e0f018f1fd8c381fb3f9fc19fdfd8c3831b31b8c1b8c618c2830b78b041b04618c6c00b78f061b06618c6430b60b041b04618c7c31b71b8c1b8c618cfe1f37f9fdf9fc60fcc60e36e0f1f8f06078c3"},
    {"CASH",33,"18c78381e18cc4383f18c0428631fc3c6c611fcfc640118de07c6118d80fe6318c8ec63e18c7cc31c"},
    {"CURV",34,"30cfcc61e119fcc63f1998cc6631998cc661090fcc6010f1fcc6610f18cc6630618c7e3e0618c3c1c"},
    {"CURVA",41,"0730cfcc61e07119fcc63f051998cc6630d9998cc6610c890fcc6010f8f1fcc6611fcf18cc66318c618c7e3e186618c3c1c"},
    {"ML",16,"0ce70ce70ca70ca70caf0cbf0cbbfc9bfc9b"},
    {"RIVI",22,"361e3f32367f33366333366331263f31e67f31e66330c66330c663"},
    {"RIVIERA",48,"381f9fb61e3f383f9fb2367f283181b336636c319fb33663641f9fb1263f7c3f81b1e67ffe3181b1e663c6319fb0c663c3319fb0c663"},
    {"RJ",14,"303f307f30633063303f337f33633e631e63"},
    {"SHIT",28,"fecc63cfecc66230cc60230cfe1e30cfe7e30cc6f030cc6c030cc64730cc63e"},
    {"SHITYEA",53,"0707ec7fecc63c0707e66fecc662050066430cc6020d87e3c30cfe1e0c87e3830cfe7e0f8061830cc6f01fc061830cc6c018c7e1830cc6471867e1830cc63e"},
    {"SHITYEAR",62,"1f8707ec7fecc63c3f8707e66fecc66231850066430cc602318d87e3c30cfe1e1f8c87e3830cfe7e3f8f8061830cc6f0319fc061830cc6c03198c7e1830cc647319867e1830cc63e"},
    {"SONI",29,"198c783c199cfe62199dc60219bd821e19ad837e19ed82f019cdc6c019ccfe47198c783e"},
    {"SONITEC",54,"0f1f9fd98c783c1f9f9fd99cfe62318186199dc602309f8619bd821e009f8619ad837e30818619ed82f031818619cdc6c01f1f8619ccfe470e1f86198c783e"},
    {"SOTT",31,"7ffe783c7ffefe621831c6021831821e1831837e183182f01831c6c01830fe471830783e"},
    {"SOTTO",40,"3c7ffe783c7f7ffefe62e31831c602c11831821ec19831837ec1183182f0e31831c6c07f1830fe473c1830783e"},
    {"SW",19,"6633c67262676022561e3d67e3d4f019cc019c4718c3e"},
    {"TORO",34,"0f07e3c7f1fcfe7f7f38cc6e318304c6c1183067ec198304fec11838cc6e3181fcc67f180f0c63c18"},
    {"TURF",32,"fc7e637ffcfe637f0cc66318fcc66318fc7e63180cfe63180cc663180cc63f180cc61e18"},
    {"TURFMAS",59,"1e0e1cefc7e637f310e1cefcfe637f010a14e0cc663180f1b14efcc663183f1915efc7e6318781f17e0cfe6318603f9760cc6631823b19360cc63f181f30d360cc61e18"},
    {"TURFMAST",66,"3f9e0e1cefc7e637f3fb10e1cefcfe637f0c010a14e0cc663180c0f1b14efcc663180c3f1915efc7e63180c781f17e0cfe63180c603f9760cc663180c23b19360cc63f180c1f30d360cc61e18"},
    {"TURFMASTER",83,"3f3f3f9e0e1cefc7e637f7f3f3fb10e1cefcfe637f63030c010a14e0cc66318633f0c0f1b14efcc663183f3f0c3f1915efc7e63187f030c781f17e0cfe631863030c603f9760cc66318633f0c23b19360cc63f18633f0c1f30d360cc61e18"},
    {"A",8,"3838286c647cfec6c3"},{"B",7,"3f7f633f3f63637f3f"},{"C",7,"1e3f63610161633e1c"},
    {"D",7,"1f3f63636363633f1f"},{"E",6,"3f3f033f3f03033f3f"},{"F",6,"3f3f033f3f03030303"},
    {"G",9,"0780fe0c61e21e31821c61fe1b8"},{"H",7,"6363637f7f63636363"},{"I",2,"333333333"},
    {"J",6,"303030303033333e1e"},{"K",8,"63331b0f0f1b3333e3"},{"L",6,"030303030303033f3f"},
    {"M",8,"e7e7a7a7afbfbb9b9b"},{"N",7,"6367676f6b7b737363"},{"O",9,"0780fe1c61821831821c60fe078"},
    {"P",7,"3f3f63633f3f030303"},{"Q",8,"3c7fe3c1c1d1737ffc40"},{"R",7,"3f7f63633f7f636363"},
    {"S",8,"3c62021e7ef0c0473e"},{"T",7,"7f7f18181818181818"},{"U",7,"636363636363633f1e"},
    {"V",8,"c3466666243c3c1818"},{"W",11,"6636726762563d63d419c19c18c"},
    {"X",8,"e7663c3c183c3c66e7"},{"Y",8,"c766643c3818181818"},{"Z",7,"7f7f3038180c067f7f"},
    {"0",6,"1c3233232333321c"},{"1",4,"cefcccccc"},{"2",6,"1e323330180c063e3f"},
    {"3",6,"1e3231183030331e"},{"4",6,"18181c1412123f1010"},{"5",6,"3e3e021e3220331e"},
    {"6",6,"1c36021f3323321c"},{"7",6,"3f3f3018080c0c0404"},{"8",6,"1e32321e3223331e"},
    {"9",6,"1e3233322e30331e"},{"&",7,"1e121e0e6b39336e"},{"-",4,"ff"},{".",2,"33"},
    {"_",7,"7f"},{"+",5,"0404041f0404"},{"/",3,"444222211"},{"?",6,"1e3331180c04000c0c"},
};

struct Sponsor { std::string_view name; Colour paper, lettering, rule; };
constexpr Sponsor sponsors[] = {
    {"SHITYEAR",0x182441,0xf8e994,0xc44e2c},{"SLICK WILLIES",0xab2a35,0xf9f0da,0xefe2ad},
    {"RUBBER JOHNNY",0x194a57,0xfff3c9,0xedd35e},{"SONITEC",0x0b2037,0xf1f5f6,0x00d2ca},
    {"AUTOLOGIC",0xeff2f6,0x253362,0xbc2d44},{"MONARCH LIGHTS",0x173b2f,0xf7e5a9,0xc19944},
    {"TURFMASTER",0xd4e455,0x102f26,0x143a29},{"CASH",0xece4c4,0x245241,0x377461},
    {"CURVA",0x195a72,0xfbf3dd,0xef8141},{"SOTTO",0x6e1a34,0xfae7da,0xdfa38c},
    {"RIVIERA",0xffe3a5,0xb34c28,0xdf822c},{"TORO",0x201e23,0xf5e0be,0xa5363b},
};

struct Span { int x0,y0,x1; };
struct Text { int width = 0, height = 0; std::vector<Span> strokes; };

const Mark* labelMask(std::string_view label)
{
    const auto mark = std::find_if(std::begin(masks),std::end(masks),[=](const Mark& m) { return m.text == label; });
    return mark != std::end(masks) ? mark : nullptr;
}

void readMask(Text& lettering, const Mark& mark, int x, int y)
{
    const int digits = (mark.width+3)/4;
    const int rows = int(mark.rows.size())/digits;
    for (int row = 0; row < rows; ++row) {
        const auto bits = mark.rows.substr(row*digits,digits);
        auto set = [&](int col) {
            const char hex = bits[digits-1-col/4];
            const int v = hex <= '9' ? hex-'0' : hex-'a'+10;
            return (v >> (col%4)) & 1;
        };
        for (int col = 0; col < mark.width;) {
            if (!set(col)) { ++col; continue; }
            const int first = col++;
            while (col < mark.width && set(col)) ++col;
            lettering.strokes.push_back({x+first,y+row,x+col});
        }
    }
    lettering.width = std::max(lettering.width,x+mark.width);
    lettering.height = std::max(lettering.height,y+rows);
}

Text lettering(std::string_view label)
{
    Text text;
    if (const auto* mark = labelMask(label)) readMask(text,*mark,0,0);
    else {
        int x = 0;
        for (const char ch : label) {
            if (ch == ' ') { x += 3; continue; }
            auto* glyph = labelMask(std::string_view(&ch,1));
            if (!glyph) glyph = labelMask("?");
            const int rows = int(glyph->rows.size())/((glyph->width+3)/4);
            readMask(text,*glyph,x,std::max(0,9-rows));
            x += glyph->width+1;
        }
        std::sort(text.strokes.begin(),text.strokes.end(),[](Span a,Span b) {
            return std::pair{a.y0,a.x0} < std::pair{b.y0,b.x0};
        });
    }
    return text;
}

} // namespace

void transfer(Builder& mesh, std::string_view name, const Mapping& surface, int limit,
              int horizontal, int vertical)
{
    std::string upper(name);
    for (char& c : upper) c = char(std::toupper(static_cast<unsigned char>(c)));
    std::istringstream input(upper);
    std::vector<std::string> words;
    std::string word;
    while (input >> word) words.push_back(word);
    if (words.empty()) return;
    std::string label = words.front();
    for (std::size_t i = 1; i < words.size(); ++i) label += ' '+words[i];
    if (int(label.size()) > limit) {
        if (words.size() == 1) label.resize(limit);
        else {
            label.clear();
            for (std::size_t i = 0; i < std::min(words.size(),std::size_t(limit)); ++i) label += words[i][0];
        }
    }

    Sponsor colours{"",0x1a282a,0xfff0ca,0xb88942};
    for (const auto& sponsor : sponsors) if (upper == sponsor.name) colours = sponsor;
    auto panel = [&](Colour colour,double x0,double y0,double x1,double y1,int layer) {
        const int columns = std::max(1,int(std::ceil((x1-x0)*horizontal)));
        const int rows = std::max(1,int(std::ceil((y1-y0)*vertical)));
        const double dx = (x1-x0)/columns, dy = (y1-y0)/rows, lift = .003+.0015*layer;
        for (int col = 0; col < columns; ++col) {
            const double x = x0+col*dx;
            for (int row = 0; row < rows; ++row) {
                const double y = y0+row*dy;
                mesh.surface(colour,{surface(x,y,lift),surface(x+dx,y,lift),
                                     surface(x+dx,y+dy,lift),surface(x,y+dy,lift)},.26);
            }
        }
    };
    panel(colours.paper,-.5,-.5,.5,.5,0);
    panel(colours.rule,-.5,.31,.5,.50,1);
    const Text text = lettering(label);
    if (text.strokes.empty()) return;
    const double width = std::min(.87,.24*text.width/text.height), dx = width/text.width, dy = .59/text.height;
    const int centre = text.width/2;
    for (const auto [a,b,c] : text.strokes)
        panel(colours.lettering,(a-centre)*dx,b*dy-.39,(c-centre)*dx,(b+1)*dy-.39,1);
}

} // namespace df::coachwork::detail
