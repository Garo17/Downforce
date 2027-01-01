#include "json.hpp"
#include <algorithm>
#include <array>
#include <fstream>
#include <iostream>
#include <map>
namespace fs=std::filesystem;
namespace {
// This viewer is a single offline document. No game code or installed browser
// extensions are required, and each source frame is stored only once.
std::string png(const fs::path& path) {
    std::ifstream file(path,std::ios::binary|std::ios::ate);
    auto size=file.tellg();
    if (!file || size<30 || size>80*1024*1024) throw std::runtime_error("Missing or invalid image "+path.string());
    std::string bytes(size_t(size),'\0');
    file.seekg(0);
    if (!file.read(bytes.data(),size) || !bytes.starts_with("\x89PNG\r\n\x1a\n")) throw std::runtime_error("Expected a PNG image.");
    constexpr char alphabet[]="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789+/";
    std::string out="data:image/png;base64,";
    out.reserve(24+((bytes.size()+2)/3)*4);
    auto at=[&](size_t i)->unsigned {return i<bytes.size()?static_cast<unsigned char>(bytes[i]):0;};
    for (size_t i=0;i<bytes.size();i+=3) {
        unsigned t=(at(i)<<16)|(at(i+1)<<8)|at(i+2);
        out+=alphabet[t>>18];out+=alphabet[(t>>12)&63];
        out+=(i+1<bytes.size()?alphabet[(t>>6)&63]:'=');
        out+=(i+2<bytes.size()?alphabet[t&63]:'=');
    }
    return out;
}
constexpr char top[]=R"HTML(<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>DOWNFORCE • Visual comparison</title>
<style>
*{box-sizing:border-box}body{margin:0;background:#0d2225;color:#fffae3;font:16px "Segoe UI",system-ui,sans-serif}
main{width:min(1360px,96vw,153vh);margin:1.5rem auto}header,nav,footer,.legend{display:flex;gap:.75rem;align-items:center;flex-wrap:wrap}
header{justify-content:space-between;border-bottom:1px solid #55716b;padding-bottom:1rem}
h1{font:normal clamp(26px,3vw,43px)/1 Impact,"Arial Narrow",sans-serif;letter-spacing:.02em;margin:0}
h1 span{color:#f4b33f}nav{gap:5px}select,button{font:600 14px "Segoe UI",sans-serif;border:1px solid #639088;background:#113e3c;color:#fffae3;border-radius:3px;min-height:38px;padding:5px 13px;cursor:pointer}select{max-width:80vw}button:hover,button:focus-visible{color:#09282b;background:#f4b33f}
.legend{justify-content:space-between;font:bold 12px Consolas,monospace;letter-spacing:.1em;text-transform:uppercase;padding:13px 0 9px}.after{color:#f4b33f}
figure{--at:50%;margin:0;position:relative;width:100%;overflow:hidden;background:#173136;cursor:ew-resize;touch-action:none;isolation:isolate}
img{width:100%;display:block;user-select:none;-webkit-user-drag:none;pointer-events:none}
#before{position:absolute;inset:0;clip-path:inset(0 calc(100% - var(--at)) 0 0)}
#divider{position:absolute;left:var(--at);height:100%;width:3px;top:0;transform:translateX(-50%);background:#ffbd43;box-shadow:0 0 5px #0d2225ba;pointer-events:none}
#divider:after{content:"↔";position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);background:#ffbd43;color:#0d2225;font:700 23px/39px system-ui;width:39px;text-align:center;border-radius:50%;box-shadow:0 2px 10px #0d22257a}
input{width:100%;display:block;accent-color:#f4b33f;margin:14px 0;cursor:ew-resize}
footer{justify-content:space-between;color:#c2d4c6}#note{font-size:15px;max-width:76ch;margin:.1rem 0 .6rem}
#count{color:#99bdb5;font:14px Consolas,monospace}small{display:block;color:#97b9b0;margin-top:12px;font-size:13px}
@media(max-width:650px){main{margin-top:1rem}header{gap:1rem}#note{font-size:14px}.legend{font-size:10px}select{max-width:64vw}}
</style></head><body><main>
<header><h1>DOWNFORCE <span>/</span> GRAND PRIX ONE</h1><nav aria-label="Screen"><span id="count"></span><button id="prev" aria-label="Previous screen">‹</button><select id="screens" aria-label="Compare a screen"></select><button id="next" aria-label="Next screen">›</button></nav></header>
<div class="legend"><span id="source"></span><span class="after">C++ / OpenGL</span></div>
<figure id="shot" aria-label="Drag to compare the two game captures"><img id="after" alt="Current build"><img id="before" alt="Earlier build"><div id="divider"></div></figure>
<input id="split" aria-label="Comparison position" type="range" min="0" max="100" step=".1" value="50">
<footer><p id="note"></p><nav><button id="old">Before</button><button id="both">Split</button><button id="new">After</button></nav></footer>
<small>Drag across the frame or use the slider. Press the left and right arrow keys to change screens.</small>
</main><script>
const byId=id=>document.getElementById(id);
const frames=[)HTML";
constexpr char bottom[]=R"HTML(;
const menu=byId("screens"),scene=byId("shot"),slider=byId("split");
screensData.forEach((item,i)=>menu.add(new Option(item[0],String(i))));
function show(n) {
  const index=(n+screensData.length)%screensData.length;
  menu.selectedIndex=index;
  const [name,first,last,label,note]=screensData[index];
  byId("source").textContent=label;
  byId("note").textContent=note;
  byId("count").textContent=(index+1)+" / "+screensData.length;
  byId("before").src=frames[first];byId("after").src=frames[last];
  document.title="DOWNFORCE • "+name;
  history.replaceState(null,"","#"+(index+1));
}
function set(n){slider.value=n;scene.style.setProperty("--at",slider.value+"%");byId("divider").style.opacity=+slider.value===0||+slider.value===100?"0":"1"}
function move(e){const rect=scene.getBoundingClientRect();set((e.clientX-rect.left)*100/rect.width)}
scene.onpointerdown=e=>{scene.setPointerCapture(e.pointerId);move(e)};
scene.onpointermove=e=>{if(scene.hasPointerCapture(e.pointerId))move(e)};
byId("old").onclick=()=>set(100);byId("both").onclick=()=>set(50);byId("new").onclick=()=>set(0);
slider.oninput=()=>set(slider.value);menu.onchange=()=>show(menu.selectedIndex);
byId("next").onclick=()=>show(menu.selectedIndex+1);byId("prev").onclick=()=>show(menu.selectedIndex-1);
document.onkeydown=e=>{if(e.target!==slider&&e.target!==menu&&["ArrowLeft","ArrowRight"].includes(e.key))show(menu.selectedIndex+(e.key==="ArrowLeft"?-1:1))};
show(Math.max(0,(parseInt(location.hash.slice(1),10)||1)-1));
</script></body></html>)HTML";
}
int wmain(int argc,wchar_t** argv) try {
    if (argc!=3) throw std::runtime_error("DOWNFORCE-Compare manifest.json output.html");
    const fs::path manifest=argv[1],dest=argv[2];
    if (dest.extension()!=".html") throw std::runtime_error("Choose an HTML output file.");
    auto rows=df::read_json(manifest);
    if (rows.empty()) throw std::runtime_error("Empty comparison set.");
    std::map<fs::path,size_t> offsets;
    std::string html=top;
    for (auto& row:rows.as_array()) {
        if (!row.is_array() || row.size()!=5) throw std::runtime_error("Supply name, before, after, source caption and note.");
        for (auto& item:row.as_array()) if (!item.is_string()) throw std::runtime_error("Invalid comparison entry.");
        for (int i:{1,2}) {
            const auto& file=row[i].as_string();
            auto path=fs::weakly_canonical(manifest.parent_path()/fs::path(std::u8string(file.begin(),file.end())));
            auto [it,fresh]=offsets.try_emplace(path,offsets.size());
            if (fresh) {
                if (offsets.size()>1) html+=',';
                html+='"';html+=png(path);html+='"';
            }
            row[i]=it->second;
        }
    }
    html+="];\nconst screensData=";
    for (auto c:rows.dump()) if (c=='<') html+="\\u003c";else html+=c;
    html+=bottom;
    df::write_file_atomic(dest,html);
    std::cout<<rows.size()<<" comparisons, "<<offsets.size()<<" frames, "<<html.size()<<" bytes.\n";
    return 0;
} catch(const std::exception& e) {std::cerr<<e.what()<<"\n";return 1;}
