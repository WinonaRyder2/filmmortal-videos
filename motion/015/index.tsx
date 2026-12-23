import React from "react";
import {AbsoluteFill,Audio,OffthreadVideo,Composition,Easing,Img,continueRender,delayRender,interpolate,registerRoot,spring,staticFile,useCurrentFrame} from "remotion";
import {A,G} from "./fonts";
import tl from "./tl";
([["Archivo",A,"900"],["Geist",G,"700"]] as any[]).forEach(([n,f,w])=>{const q=atob(f.split(",")[1]),u=new Uint8Array(q.length);for(let i=0;i<q.length;i++)u[i]=q.charCodeAt(i);(document as any).fonts.add(new FontFace(n,u.buffer,{weight:w}))});
const T="#00B4A0",H="#2BE3CB",K="#07201E",D="#0B3A36",P="#F6F3E6",Y="#FFC93C",R="#FF5A45";
const W:any[]=tl.words, w=(i:number)=>W[i][0] as number;
const cl={extrapolateLeft:"clamp",extrapolateRight:"clamp"} as const;
const useT=()=>useCurrentFrame()/30;
const ip=(t:number,a:number,b:number,x=0,y=1,e:any=Easing.out(Easing.cubic))=>interpolate(t,[a,b],[x,y],{...cl,easing:e});
const pop=(t:number,at:number,d=11)=>t<at?0:spring({frame:(t-at)*30,fps:30,config:{damping:d,stiffness:170,mass:.7}});
const At:React.FC<any>=({x,y,s=1,r=0,o=1,children})=><g transform={`translate(${x} ${y}) rotate(${r}) scale(${s})`} opacity={o}>{children}</g>;
let _c:any;const mw=(q:string,z:number,g:boolean)=>{_c=_c||document.createElement("canvas").getContext("2d");_c.font=g?`700 ${z}px Geist`:`900 ${z}px Archivo`;return _c.measureText(q).width-(g?0:q.length*z*.025)};
const Tx:React.FC<any>=({x=540,y,z:z0=100,m=950,f="#fff",a="middle",g,children,...p})=>{const q=Array.isArray(children)?children.join(""):String(children);const wd=/object/.test(q)?0:mw(q,z0,!!g);const z=wd>m?z0*m/wd:z0;return <text x={x} y={y} fontSize={z} fill={f} textAnchor={a} fontFamily={g?"Geist":"Archivo"} fontWeight={g?700:900} letterSpacing={g?0:-z*.025} {...p}>{children}</text>};
const Stamp:React.FC<any>=({x=540,y,t,at,z=120,c=R,r=-8,wd,children})=>{const k=ip(t,at,at+.14,2.4,1,Easing.in(Easing.quad));if(t<at)return null;return <At x={x} y={y} r={r} s={k} o={ip(t,at,at+.08)}><rect x={-wd/2} y={-z*.78} width={wd} height={z*1.35} rx={18} fill={c}/><rect x={-wd/2+12} y={-z*.78+12} width={wd-24} height={z*1.35-24} rx={10} fill="none" stroke="#fff" strokeWidth={6}/><Tx x={0} y={z*.25} z={z} m={wd-80}>{children}</Tx></At>};
const CH:number[][]=[];{let c:number[]=[];W.forEach((x,i)=>{c.push(i);const n=W[i+1];if(!n||n[3]!==x[3]||/[.?!]$/.test(x[2])||/,$/.test(x[2])&&c.length>1||c.length>=4||c.map(j=>W[j][2]).join(" ").length>17){CH.push(c);c=[]}});for(let k=CH.length-1;k>0;k--){const p=CH[k-1],q=CH[k];if(q.length===1&&W[p[0]][3]===W[q[0]][3]&&!/[.?!]$/.test(W[p[p.length-1]][2])&&[...p,...q].map(j=>W[j][2]).join(" ").length<=23){p.push(...q);CH.splice(k,1)}}}
const Cap=({t,y=1400}:{t:number,y?:number})=>{let i=-1;CH.forEach((c,k)=>{if(w(c[0])>0&&t>=w(c[0])-.08&&(i<0||w(c[0])>w(CH[i][0])))i=k});if(i<0||w(CH[i][0])>w(230)+.1)return null;const c=CH[i];if(t>W[c[c.length-1]][1]+.7)return null;return <div style={{position:"absolute",left:40,right:40,top:y,display:"flex",justifyContent:"center"}}><div style={{background:"rgba(4,18,17,.94)",borderRadius:24,padding:"14px 34px 18px",fontFamily:"Archivo",fontWeight:900,fontSize:c.map(j=>W[j][2]).join(" ").length>23?64:72,letterSpacing:-1.2,color:"#fff",whiteSpace:"nowrap"}}>{c.map(j=><span key={j} style={{color:t>=w(j)-.04&&(j===c[c.length-1]||t<w(j+1)-.04)?H:"#fff"}}>{W[j][2]}{j!==c[c.length-1]?" ":""}</span>)}</div></div>};
const Z=tl.Z as Record<number,number>;
const Hd:React.FC<any>=({t,a,b,l,z=[130,130],c=["#fff",H],y=1185})=>{if(t<a-.05||t>=b-.05)return null;return <g>{l.map((q:string,i:number)=><At key={i} x={540} y={y+(i?Math.max(136,z[1]*.82+16):0)} s={.75+.25*pop(t,a-.05+i*.08,14)}><Tx x={0} y={0} z={z[i]} m={980} f={c[i]} stroke={K} strokeWidth={16} strokeLinejoin="round" paintOrder="stroke">{q}</Tx></At>)}</g>};

const Src=({t}:any)=>{const r=([[w(5),w(10)-.2,"Heritage Auctions, July 2026"],[w(17),w(23)-.4,"Source: American Rifleman"],[w(46),w(61)-.3,"Source: American Rifleman"],[w(65),w(232)-.3,"Estimate from serial number ranges. All large-frame S&W models."],[w(235),w(247)-.15,"NRA National Firearms Museum"],[w(247),w(87)-.3,"CNN Crossfire, May 18, 2000"],[w(103),Z[5],"No payment from Smith & Wesson on record"],[w(115),w(127)-.4,"American Film Institute, 100 Movie Quotes"],[w(127),w(133)-.1,"The Balorama, Dirty Harry, 1971"],[w(133),w(147)-.1,"Bausch & Lomb company history"],[w(147),w(160)-.4,"Ray-Ban Wayfarer, after Risky Business. Bausch & Lomb history"],[w(192),w(198)-.1,"Sources: Wikipedia, Rock Island Auction"],[w(198),w(204)-.1,"Sources: Guns.com, Wikipedia"],[w(204),w(212)-.4,"LSB Auctions, 2023"]] as any[]).find(x=>t>x[0]&&t<x[1]);return r?<Tx g y={1552} z={32} m={1000} opacity={.85}>{r[2]}</Tx>:null};
const Bars=({t,a,b,title,rows,mx}:any)=>t>a&&t<b?<g><rect x={0} y={1010} width={1080} height={372} fill={K} opacity={.86}/><Tx y={1082} z={64} m={980}>{title}</Tx>{rows.map(([n,v,c,i,pre]:any,k:number)=>{const q=ip(t,w(i)-.3,w(i)+.6,0,1,Easing.inOut(Easing.cubic));return t>w(i)-.35?<g key={n}><Tx x={50} y={1178+k*108} z={50} a="start">{n}</Tx><rect x={275} y={1130+k*108} width={Math.max(10,v/mx*420*q)} height={66} rx={10} fill={c}/><Tx x={297+v/mx*420*q} y={1183+k*108} z={68} m={k?330:640} a="start" f={c}>{pre+(Math.round(v*q/1000)*1000).toLocaleString("en-US")}</Tx></g>:null})}</g>:null;
const Ov=({t}:{t:number})=>{const h=(a:number,b:number,l:string[],z?:number[],c?:string[],y?:number)=><Hd key={a+l[0]} t={t} a={a} b={b} l={l} z={z||[130,130]} c={c||["#fff",H]} y={y||1185}/>;const cnt=(i:number,j:number,v:number,r:number)=>"$"+(Math.round(ip(t,w(i),w(j),0,v,Easing.out(Easing.cubic))/r)*r).toLocaleString("en-US");return <>
{h(-.5,w(10)-.1,["$206,250","FOR THIS GUN"],[235,140],[Y,"#fff"],1195)}
{h(w(10),w(17)-.1,["BEFORE CLINT","PICKED ONE UP..."])}
<Stamp y={1225} t={t<w(23)-.2?t:-1} at={w(20)-.1} z={118} wd={1000} r={-4}>OUT OF PRODUCTION</Stamp>
{h(w(23),w(31)-.1,["CLINT EASTWOOD","1930 – 2026"])}
{h(w(31),Z[1],["WHAT HE DID","FOR ONE BRAND"],[130,130],["#fff",Y])}
{h(w(39),w(46)-.1,["SMITH & WESSON","MODEL 29"],[130,170],["#fff",Y])}
{h(w(46),w(49)-.1,["$194","LIST PRICE"],[240,100],[Y,"#fff"],1200)}
{h(w(49),w(54)-.1,["AFTER THE MOVIE","CAME OUT"])}
{h(w(54),w(61)-.2,["UP TO 3X","THE LIST PRICE"],[220,110],[Y,"#fff"],1195)}
{h(w(61),w(65)-.1,["PRODUCTION","TOOK OFF"],[130,170],["#fff",Y])}
<Bars t={t} a={w(65)-.1} b={w(232)-.15} title="BIG S&amp;W REVOLVERS MADE" mx={130000} rows={[["1970-72",60000,H,66,"~"],["1972-74",130000,Y,78,"~"]]}/>
<Stamp y={890} t={t<w(232)-.15?t:-1} at={w(84)} z={130} wd={940} c={T} r={-4}>MORE THAN 2X</Stamp>
{h(w(232),w(235)-.1,["AND THE","NRA?"],[120,200],["#fff",Y],1165)}
{h(w(235),w(247)-.1,["HIS MOVIE GUN:","NRA MUSEUM"],[120,150],["#fff",Y])}
{h(w(247),w(87)-.2,["CLINT BACKED","SOME GUN CONTROL"])}
{h(w(87),Z[4]+.1,["THE SEQUEL","1973"],[130,170],["#fff",Y])}
{h(w(97),w(103)-.1,["MOVIE NO. 4","1983"],[130,170],["#fff",Y])}
{h(w(103),Z[5]+.1,["SAYING THE","BRAND'S NAME"])}
{h(w(109),Z[6]+.1,["THEN CAME","THE BIG ONE"],[130,150],["#fff",Y])}
{h(w(115),w(127)-.3,["NO. 6","MOVIE LINE OF ALL TIME"],[240,84],[Y,"#fff"],1200)}
{h(w(127),w(132)-.1,["LOOK AT THE","SUNGLASSES"])}
{h(w(132),w(133)-.1,["RAY-BAN"],[230],[Y],1260)}
{h(w(133),w(144)-.1,["1982: A DEAL TO","GET INTO MOVIES"])}
{h(w(144),w(147)-.1,["$50,000","A YEAR"],[230,120],[Y,"#fff"],1195)}
<Bars t={t} a={w(147)-.1} b={w(160)-.3} title="RAY-BAN WAYFARER: PAIRS SOLD" mx={360000} rows={[["1982",19900,H,156,"UNDER "],["1983",360000,Y,159,""]]}/>
{h(w(160),w(167)-.1,["LOOK AT","THE THEATER"])}
{h(w(167),w(171)-.1,["PLAY MISTY","FOR ME"],[150,170],[Y,"#fff"])}
{h(w(171),w(179)-.1,["ALSO A CLINT","EASTWOOD MOVIE"])}
{h(w(179),Z[9],["HIS MOVIE HAD AN AD","FOR HIS OTHER MOVIE"],[110,110],["#fff",Y])}
{h(w(189),w(192)-.1,["THE","AUTO MAG"],[110,190],["#fff",Y])}
<Stamp y={1225} t={t<w(198)-.15?t:-1} at={w(195)} z={150} wd={960} r={-4}>BANKRUPT, 1972</Stamp>
{h(w(192),w(195)-.05,["THE COMPANY","BEHIND IT..."])}
{h(w(198),w(204)-.1,["UNDER $250","BRAND NEW"],[190,120],["#fff",H],1190)}
{h(w(204),w(212)-.3,["UP TO $5,000","TODAY"],[190,130],[Y,"#fff"],1190)}
{h(w(212),w(214)-.05,["ONE","LINE"],[150,190],["#fff",Y])}
{h(w(214),w(221)-.1,["BROUGHT IT","BACK TO LIFE"])}
{h(w(221),w(228)-.4,["WHAT THE RIGHT","MOVIE CAN DO"],[120,140],["#fff",Y])}
{h(w(228),w(231)-.2,["THANK YOU,","CLINT."],[150,190],["#fff","#fff"])}
<Src t={t}/></>};
const Scn=({t}:{t:number})=>{const c=(tl.clips as any[]).find(c=>t>=c.a-.06&&t<c.b);if(!c)return null;if(c.n==="COLD")return <Hd t={9} a={0} b={99} l={["$206,250","FOR THIS GUN"]} z={[235,140]} c={[Y,"#fff"]} y={1195}/>;const [n,y]=c.tag.split("|"),k=pop(t,c.a,13);return <g transform={`translate(${-900*(1-k)} 0)`}><rect x={54} y={1095} width={700} height={84} rx={14} fill={T}/><Tx x={80} y={1156} z={58} m={490} a="start">{n}</Tx><Tx x={730} y={1156} z={58} a="end" f={K}>{y}</Tx></g>};
const End=({t,a}:{t:number,a:number})=><><rect width={1080} height={1920} fill={K}/><g opacity={ip(t,a,a+.5)}><Tx y={640} z={140} m={960}>CLINT EASTWOOD</Tx><Tx y={800} z={120} f={H}>1930 – 2026</Tx><rect x={440} y={880} width={200} height={8} fill={T}/><At x={540} y={1090}><rect x={-440} y={-85} width={880} height={170} rx={85} fill={T}/><Tx x={0} y={38} z={108} m={790}>filmmortal.com</Tx></At></g></>;
const Sub=({t}:{t:number})=>{const c=(tl.clips as any[]).find(c=>t>=c.a&&t<c.b);if(!c||c.n==="COLD")return null;const q=c.sub.filter((x:any)=>x[0]<=t).pop();return q&&q[1]?<div style={{position:"absolute",left:30,right:30,top:1345,textAlign:"center",fontFamily:"Archivo",fontWeight:900,fontSize:q[1].length>20?62:84,color:"#fff",textShadow:"0 3px 10px #000"}}>{q[1]}</div>:null};
const inClip=(t:number)=>t<.06||(tl.clips as any[]).some(c=>t>=c.a&&t<c.b);
const cu:number[]=tl.cuts;
const V=()=>{const t=useCurrentFrame()/30;const e=w(231)-.31;let k=0;cu.forEach((x,i)=>{if(t>=x-.001)k=i});const z=1.02+Math.min(1,(t-cu[k])/3)*.05;return <AbsoluteFill style={{background:K}}>
{t<e?<><div style={{position:"absolute",top:0,left:0,width:1080,height:1920,overflow:"hidden"}}><OffthreadVideo muted src={staticFile("bg.mp4")} style={{width:1080,height:1920,transform:`scale(${z})`}}/></div><svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{position:"absolute"}}><defs><linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={K} stopOpacity={0}/><stop offset=".6" stopColor={K} stopOpacity={.6}/><stop offset="1" stopColor={K} stopOpacity={.78}/></linearGradient></defs><rect y={1010} width={1080} height={392} fill="url(#f)"/><rect y={1401} width={1080} height={520} fill={K} opacity={.78}/><rect x={0} y={1890} width={1080*t/tl.total} height={12} fill={T}/><g transform="translate(0 115)">{inClip(t)?<Scn t={t}/>:<Ov t={t}/>}</g></svg></>:<svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{position:"absolute"}}><End t={t} a={e}/></svg>}
{inClip(t)?<Sub t={t}/>:<Cap t={t} y={1515}/>}<div style={{position:"absolute",top:60,left:54,background:"#fff",borderRadius:12,padding:"8px 14px"}}><Img src={staticFile("logo.png")} style={{width:190,display:"block"}}/></div><Audio src={staticFile("mix.m4a")}/></AbsoluteFill>};
registerRoot(()=><Composition id="WW" component={V} width={1080} height={1920} fps={30} durationInFrames={Math.floor(tl.total*30)}/>);
