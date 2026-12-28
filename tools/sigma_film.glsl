// Split at the named separators by film_sigma.py.
//// MESH
#version 430
uniform mat4 vp, light, rigid;
uniform int mesh;
layout(std430, binding=0) readonly buffer Pose { mat4 bone[]; };
in vec3 pos, normal, dye;
in float shine;
in vec4 joint, weight;
out vec3 p,n,tint;
out float finish;
void main() {
    mat4 m=rigid;
    if(mesh==1){
        ivec4 j=ivec4(joint);
        m=bone[j.x]*weight.x+bone[j.y]*weight.y+bone[j.z]*weight.z+bone[j.w]*weight.w;
    }
    p=(m*vec4(pos,1)).xyz;
    n=mat3(m)*normal;
    tint=dye;
    finish=shine;
    gl_Position=vp*vec4(p,1);
}
//// SHADE
#version 430
uniform int mesh;
uniform vec3 eye, sun;
uniform mat4 local;
uniform mat4 light;
uniform mat4 shop;
uniform bool afternoon;
uniform sampler2DShadow workLights;
uniform sampler2D atlas,grain;
uniform sampler2DShadow shadow;
in vec3 p,n,tint;
in float finish;
layout(location=0) out vec4 rgb;
layout(location=1) out vec4 norm;
const mat2 spin=mat2(-.73737,.67549,-.67549,-.73737);
float sunlight(vec3 N) {
    vec3 q=(light*vec4(p+.00165*N,1)).xyz*.5+.5;
    float bounds=max(abs(q.x-.5),abs(q.y-.5));
    if (bounds>=.5) return .79;
    q.z-=.000059;
    // Offset the receiver by the depth swept by the sun across the
    // sample disk. At grazing angles this keeps flat concrete self-shadow free.
    if (afternoon) q.z-=min(.00054,.000235*length(cross(N,sun))/max(.16,abs(dot(sun,N))));
    vec2 disk=vec2(.000129,0);
    float s=0.;
    for(int i=0;i<14;i++){
        s+=texture(shadow,q+vec3(disk*sqrt(float(i)+.1),0));
        disk=spin*disk;
    }
    return mix(s/14.,.79,smoothstep(.457,.50,bounds));
}
float grainAt(float f){return texture(grain,p.xy*f).r-.5;}
float overhead(vec3 N){
    vec3 q=(shop*vec4(p+.006*N,1)).xyz*.5+.5;
    if(any(greaterThan(abs(q-.5),vec3(.496)))) return 1.;
    q.z-=.0032;
    vec2 d=vec2(.00161,0.);
    float s=0.;
    for(int i=0;i<24;++i){
        s+=texture(workLights,q+vec3(d*sqrt(float(i)+.1),0));
        d=spin*d;
    }
    return s/24.;
}
// Intersect the reflected ray with the workshop's twin fluorescent fixtures.
float stripLights(vec3 d,float blur){
    if(d.z<.03)return 0.;
    vec2 point=p.xy+d.xy*((2.58-p.z)/d.z);
    vec2 delta=vec2(abs(abs(point.x+2.46)-1.36)-1.08,abs(abs(mod(point.y+8.,2.2)-1.1)-.065)-.023);
    float a=length(max(delta,vec2(0.)));
    return (1.-smoothstep(.0,blur,a))*(1.-smoothstep(3.32,3.48,abs(point.y+10.2)));
}
void main(){
    vec3 N=normalize(n),V=normalize(eye-p);
    if(dot(V,N)<0)N=-N;
    bool actor=mesh==1;
    vec3 base=actor?texture(atlas,tint.xy).rgb:tint;
    bool skin=actor && abs(tint.b-1.)<.01;
    bool hair=actor && abs(tint.b-2.)<.01;
    float gloss=actor ? (hair?.32: .098):finish;
    float emit=actor?(tint.b>2.9?1.:0.):(finish>.99&&min(tint.r,min(tint.g,tint.b))>.93 ? 1.:0.);
    float nl=dot(N,sun);
    float ndv=max(0.,dot(N,V));
    float sh=sunlight(N);
    float distance=length(eye-p);
    float bounce=.5+.5*N.z;
    float Fres=pow(max(0.,1.-ndv),3.);
    float facing=max(0.,nl);
    vec3 H=normalize(V+sun);
    float spec=pow(max(dot(N,H),0.),mix(36.,210.,gloss));
    vec3 reflectDir=reflect(-V,N);
    float sky=smoothstep(-.08,.15,reflectDir.z);
    float bay = afternoon ? (1.-smoothstep(-7.26,-4.61,p.y))*(1.-smoothstep(3.02,3.35,abs(p.x+2.46)))*(1.-smoothstep(2.55,2.80,p.z)) : 0.;
    float work = bay>.001 ? overhead(N) : 1.;
    if(mesh==-1){
        // Thin polycarbonate. The sky rolls across the shield as she turns.
        // Only the grazing edges and direct reflections obscure the eyes.
        vec3 env=mix(vec3(.10,.15,.19),vec3(.65,.81,.98),sky);
        float line=1.-smoothstep(.0,.065,abs(reflectDir.z-.058));
        env+=vec3(.36,.33,.26)*line;
        // Light from the open side of the garage and its upright posts.
        float opening=smoothstep(.03,.48,reflectDir.y);
        float post=1.-smoothstep(.012,.045,abs(abs(reflectDir.x)-.68));
        env=mix(env,vec3(.16,.21,.28)+opening*(1.-post)*vec3(.39,.44,.51),bay);
        env+=vec3(.52,.64,.69)*(1.-smoothstep(.01,.22,ndv));
        float lamp=bay*work*stripLights(reflectDir,.14);
        float glint=sh*pow(max(dot(sun,reflectDir),0.),210.);
        float alpha=finish+.68*Fres+.078*line+.37*lamp+.59*glint;
        alpha+=.075*sky+.11*bay*opening*post;
        vec3 reflection=env*tint+lamp*vec3(.80,.87,.97)+glint*vec3(1.,.93,.78);
        rgb=vec4(reflection,min(.91,alpha));
        norm=vec4(0.);
        return;
    }
    if(afternoon){
        // Shadows from the long continuous fascia outside the tracked shadow frustum.
        sh*=smoothstep(-9.4,-5.65,p.y-1.31*p.z+2.*smoothstep(2.68,2.86,p.z));
        if(mesh>=2 && mesh<=13) {
            // Dry rubber flecks thrown onto the bodywork, fixed in car space.
            vec3 q=(local*vec4(p,1)).xyz;
            vec2 loc=q.xy+vec2(.63,.81)*q.z;
            float pickup=texture(grain,loc*.193).r;
            float grit=texture(grain,loc*.441).r;
            float pepper=smoothstep(.70,.88,pickup)*smoothstep(.30,.60,grit);
            float dirt=.033+smoothstep(.21,.87,abs(q.y))*.087;
            base=mix(base,vec3(.126,.102,.088),(.10+2.3*pepper)*dirt);
        }
    }
    vec3 col;
    if(actor){
        float lit=smoothstep(-.30,.5,nl)*(.48+.52*sh);
        vec3 fill=mix(vec3(.74,.73,.84),vec3(1.17,1.115,1.055),lit);
        fill+=vec3(.06,.07,.1)*bounce;
        if(skin)fill=mix(vec3(1.006,.973,.99),vec3(1.13,1.063,1.035),lit);
        col=base*fill;
        col+=pow(max(dot(N,H),0.),25.)*gloss*(.45+.55*sh)*.37;
        float edge=pow(1.-ndv,2.4)*smoothstep(-.4,.8,N.z-N.y*.53);
        col+=edge*(hair?.42:.26)*vec3(.99,.86,.66);
        col+=Fres*vec3(.05,.082,.12);
        if(hair)col+=vec3(.096,.106,.16)*smoothstep(.28,.82,N.z);
        if(skin)col=mix(col,base*vec3(1.045,1.018,1.),.33);
        col+=emit*vec3(.05,.50,.51);
    } else {
        if(p.z<.009 && mesh==0) {
            float rough=grainAt(.43)*.125+grainAt(.115)*.092+grainAt(.013)*.076+grainAt(.0032)*.061;
            base+=vec3(rough);
            gloss=.09;
        }
        // Occlusion beneath the floor and at the tyre contact patches.
        float cover=1.;
        if(p.z<.03) {
            vec2 rel=(local*vec4(p,1)).xy;
            vec2 under=max(vec2(0),abs(rel-vec2(.05,0))-vec2(1.,.34));
            cover-=.58*exp(-dot(under,under)*7.);
            vec2 front=(abs(rel-vec2(1.42,0))-vec2(0,.72))*vec2(6.2,5.);
            vec2 rear=(abs(rel-vec2(-1.03,0))-vec2(0,.72))*vec2(5.5,4.6);
            cover*=1.-.75*exp(-min(dot(front,front),dot(rear,rear)));
        }
        float garage=smoothstep(-7.8,-4.9,p.y);
        vec3 ambient=mix(vec3(.37,.34,.37),vec3(.62,.69,.82),bounce);
        vec3 illumination=ambient+sh*(.54*facing+.10)*vec3(1.14,1.00,.8);
        illumination*=mix(vec3(.56,.69,.82),vec3(1.),garage);
        if(afternoon){
            vec3 late=mix(vec3(.322,.304,.327),vec3(.607,.633,.757),bounce)
                       +sh*(.68*facing+.116)*vec3(1.25,.924,.605);
            illumination=mix(illumination,late,garage);
            if(bay>.0){
                float door=max(0.,N.y*.83+.24*N.z);
                float ceiling=max(0.,.93*N.z+.14*N.x-.18*N.y);
                float washed=.17*door*smoothstep(-14.,-6.,p.y);
                vec3 lights=mix(vec3(.438,.436,.51),vec3(.80,.88,.98),bounce)
                        +washed*vec3(1.36,.91,.56)
                        +vec3(.19,.194,.174)*(.32+.68*ceiling);
                lights*=.56+work*.44;
                illumination=mix(illumination,lights+sh*facing*vec3(.29,.201,.11),bay);
                if(mesh==0 && p.z<.035){
                    float soles=min(length((p.xy-vec2(-4.46,-11.65))*vec2(.72,1.)),length((p.xy-vec2(-.52,-9.4))*vec2(1.,.72)));
                    cover*=1.-.49*exp(-10.*soles*soles);
                }
            }
        }
        col=base*illumination*cover;
        if(mesh>1){
            float horizon=1.-smoothstep(.03,.14,abs(reflectDir.z-.08));
            col+=gloss*(.08+.46*Fres)*sky*vec3(.72,.83,1.);
            col+=gloss*horizon*vec3(.22,.21,.18);
            col+=gloss*pow(1.-ndv,5.)*vec3(.33,.31,.28);
        }
        col+=spec*gloss*sh*1.95*vec3(1.14,.98,.8);
        if(afternoon){
            vec3 lamp=vec3(.94,.97,1.);
            if(bay>.001 && mesh>0){
                float soft=stripLights(reflectDir,.57);
                float hard=stripLights(reflectDir,.129);
                col+=bay*gloss*work*lamp*(.127*soft+.49*hard);
                col+=bay*lamp*gloss*.42*pow(max(0.,dot(reflectDir,normalize(vec3(.43,-.57,1.)))),15.);
                col+=bay*work*lamp*gloss*.21*smoothstep(.12,.9,reflectDir.z);
            }
            if(mesh>0) {
                float edge=pow(1.-ndv,3.7)*smoothstep(-.3,.94,N.y+.5*N.z);
                col+=vec3(1.,.72,.42)*(.052+.56*gloss)*edge;
                col+=vec3(1.,.63,.337)*gloss*(1.-bay)*pow(max(0.,dot(reflectDir,sun)),15.)*.85*sh;
            }else if(bay>.0 && p.z<.031) {
                col+=bay*cover*work*stripLights(reflectDir,.35)*.068*lamp;
            }
        }
        col+=emit*vec3(1.16,1.34,1.5);
        if (finish>1.4) col=base*2.4;
    }
    if(afternoon){
        float outside=smoothstep(-9.4,-4.4,p.y);
        col=mix(col,vec3(1.,.836,.68),1.-exp(-.0091*max(distance-6.,0.)*outside));
        col=mix(col,col*vec3(1.055,.994,.931),outside);
        if(eye.y< -5.67) col+=outside*.106*vec3(1.,.81,.55);
    }else col=mix(col,vec3(.77,.85,.955),1.-exp(-.013*max(distance-4.,0.)));
    norm=vec4(N*.5+.5,skin?.24:(actor?.68:1.));
    rgb=vec4(col,distance);
}
//// QUAD
#version 430
out vec2 uv;
void main(){
    uv=vec2((gl_VertexID<<1)&2,gl_VertexID&2);
    gl_Position=vec4(2.*uv-1.,0.,1.);
}
//// OCCLUSION
#version 430
uniform sampler2D colour,normals;
uniform sampler2D noiseMap;
uniform float clock;
uniform bool afternoon;
uniform vec3 eye;
uniform vec3 ray,dx,dy;
uniform float focal;
in vec2 uv;
out vec4 frag;
vec3 direction(vec2 q){return normalize(ray+(q.x-.5)*dx+(q.y-.5)*dy);}
const mat2 spin=mat2(-.73737,.67549,-.67549,-.73737);
void main(){
    vec4 px=texture(colour,uv);
    vec3 v=direction(uv);
    if(px.a<.01) {
        vec3 sky=mix(vec3(1.13,1.08,.99),vec3(.42,.697,.952),smoothstep(-.045,.27,v.z));
        if(afternoon) sky=mix(vec3(1.28,.969,.686),vec3(.49,.714,.918),smoothstep(-.045,.345,v.z));
        frag=vec4(sky,128.);
        return;
    }
    vec2 res=vec2(textureSize(colour,0));
    vec4 N=texture(normals,uv);
    vec3 n=normalize(N.xyz*2.-1.);
    vec3 p=px.a*v;
    float radius=clamp(focal*.185/px.a,5.,146.);
    float phi=6.2831853*fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))));
    vec2 r=vec2(cos(phi),sin(phi));
    float ao=0.;
    for(int i=0;i<32;i++){
        float f=(float(i)+.5)/32.;
        vec2 q=uv+(1.35+radius*f*f)*r/res;
        float z=texture(colour,q).a;
        vec3 d=z*direction(q)-p;
        float l=length(d);
        ao+=max(0.,dot(n,d)/max(.002,l)-.086)/(1.+l*l*47.)*(1.-smoothstep(.20,.49,l));
        r=spin*r;
    }
    vec3 outColor=px.rgb*max(vec3(.39),1.-N.a*vec3(1.44,1.39,1.22)*ao/32.);
    if(clock>=18.04 && clock<19.56){
        // Advect two short puffs out of the actual exhaust bores. Only
        // integrate the part of the plume in front of the opaque surface.
        float density=0.;
        for(int i=0;i<36;++i) {
            float travel=.024+.045*float(i);
            float s=(-1.596-travel-eye.x)/v.x;
            if(s<=0. || s>px.a)continue;
            float tau=clock-18.04-travel*.53;
            vec3 q=eye+s*v;
            q.y=abs(q.y)-.255;
            q.z-=.252+travel*(.07+.085*travel);
            vec2 uvw=vec2(q.y+travel*.47,q.z+tau*.29);
            vec2 r=textureLod(noiseMap,uvw*.005,0.).rg;
            float turbulence=.6*textureLod(noiseMap,uvw*.012,0.).r+.4*r.x;
            q.y+=.024*sin(14.*tau+travel*8.)*travel;
            float width=.034+.16*travel;
            float core=exp(-dot(q.yz,q.yz)/(width*width));
            float pulse=exp(-pow(abs((tau-.107)/.119),2.))+.40*exp(-pow(abs((tau-.865)/.088),2.));
            density+=core*max(0.,turbulence-.14)*(.035+1.44*pulse)*.045/width;
        }
        outColor=mix(outColor,vec3(.774,.824,.90),1.-exp(-density*.8));
    }
    frag=vec4(outColor,px.a);
}
//// FINISH
#version 430
uniform sampler2D plate, previous;
uniform bool second;
uniform float focus,aperture;
in vec2 uv;
out vec4 frag;
const mat2 spin=mat2(-.73737,.67549,-.67549,-.73737);
float coc(float z){
    return min(.017,aperture*max(0.,abs(1.-focus/max(z,.01))-.044));
}
void main(){
    vec2 resolution=vec2(textureSize(plate,0));
    float w=resolution.x;
    vec4 c=textureLod(plate,uv,0.);
    float blur=coc(c.a)*w;
    vec2 disk=vec2(1.,0.);
    vec3 acc=c.rgb;
    float sum=1.;
    if(blur>.38) {
        float lod=max(0.,log2(max(1.,blur*.34)));
        for(int i=0;i<26;i++){
            vec2 p=uv+disk*sqrt((float(i)+.5)/26.)*blur/resolution;
            vec4 b=textureLod(plate,p,lod);
            float wt=.04+.96*smoothstep(.15,.77,coc(b.a)*w/blur);
            acc+=wt*b.rgb;
            sum+=wt;
            disk=spin*disk;
        }
    }
    vec3 col=acc/sum;
    vec3 glow=max(textureLod(plate,uv,3.8).rgb-.855,vec3(0.));
    glow+=.85*max(textureLod(plate,uv,5.).rgb-.77,vec3(0.));
    col+=glow*vec3(.19,.167,.13);
    float luma=dot(col,vec3(.23,.69,.08));
    col=mix(vec3(luma),col,1.097);
    col=(col-.35)*1.081+.35;
    col=col*vec3(1.026,1.003,.985)+vec3(.013,.024,.046)*(1.-min(1.,luma));
    vec3 bright=max(col-.813,vec3(0.));
    col=min(col,vec3(.813))+.19*(1.-exp(-bright/.21));
    col*=1.-.155*pow(length((uv-.5)*vec2(1.27,1.)),2.);
    col+=.005*(fract(52.982*fract(dot(gl_FragCoord.xy,vec2(.06711056,.00583715))))-.5);
    if(second)col=.5*(col+texelFetch(previous,ivec2(gl_FragCoord.xy),0).rgb);
    frag=vec4(col,1.);
}
