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
const Cap=({t,y=1400}:{t:number,y?:number})=>{let i=-1;CH.forEach((c,k)=>{if(w(c[0])>0&&t>=w(c[0])-.08&&(i<0||w(c[0])>w(CH[i][0])))i=k});if(i<0||w(CH[i][0])>w(304)+.1)return null;const c=CH[i];if(t>W[c[c.length-1]][1]+.7)return null;return <div style={{position:"absolute",left:40,right:40,top:y,display:"flex",justifyContent:"center"}}><div style={{background:"rgba(4,18,17,.94)",borderRadius:24,padding:"14px 34px 18px",fontFamily:"Archivo",fontWeight:900,fontSize:c.map(j=>W[j][2]).join(" ").length>23?64:72,letterSpacing:-1.2,color:"#fff",whiteSpace:"nowrap"}}>{c.map(j=><span key={j} style={{color:t>=w(j)-.04&&(j===c[c.length-1]||t<w(j+1)-.04)?H:"#fff"}}>{W[j][2]}{j!==c[c.length-1]?" ":""}</span>)}</div></div>};
const Z=tl.Z as Record<number,number>;
const Hd:React.FC<any>=({t,a,b,l,z=[130,130],c=["#fff",H],y=1185})=>{if(t<a-.05||t>=b-.05)return null;return <g>{l.map((q:string,i:number)=><At key={i} x={540} y={y+(i?Math.max(136,z[1]*.82+16):0)} s={.75+.25*pop(t,a-.05+i*.08,14)}><Tx x={0} y={0} z={z[i]} m={980} f={c[i]} stroke={K} strokeWidth={16} strokeLinejoin="round" paintOrder="stroke">{q}</Tx></At>)}</g>};

const Src=({t}:any)=>{const r=([[w(49),w(311)-.2,"Source: American Rifleman"],[w(120),w(129)-.3,"U.S. box office: The Numbers"],[w(157),w(169)-.1,"American Film Institute, 100 Movie Quotes"],[w(169),w(188)-.2,"Heritage Auctions, July 2026"],[w(230),w(287)-.2,"Sources: Wikipedia, Rock Island Auction"],[w(318),w(108)-.2,"Estimate from serial number ranges. All large-frame S&W models."],[w(340),w(355)-.1,"Sources: BAMF Style, InsideHook"],[w(355),w(206)-.2,"Ray-Ban.com"]] as any[]).find(x=>t>x[0]&&t<x[1]);return r?<Tx g y={1552} z={32} opacity={.85}>{r[2]}</Tx>:null};
const Ov=({t}:{t:number})=>{const h=(a:number,b:number,l:string[],z?:number[],c?:string[],y?:number)=><Hd key={a} t={t} a={a} b={b} l={l} z={z||[130,130]} c={c||["#fff",H]} y={y||1185}/>;const price=Math.round(ip(t,w(178),w(186),0,206250,Easing.out(Easing.cubic))/50)*50;return <>
{h(-.5,w(7),["1971:","NOBODY'S MAKING IT"],[170,130],[Y,"#fff"])}
{h(w(7),w(13)-.2,["1 LINE","3X THE PRICE"],[190,150],["#fff",Y],1170)}
{h(w(13),Z[1],["CLINT EASTWOOD","1930 – 2026"],[130,130])}
{h(w(32),Z[2]+.1,["SMITH & WESSON","MODEL 29"],[130,170],["#fff",Y])}
{h(w(49),w(54)-.05,["SALES","DROPPED"],[150,170],["#fff",R])}
{h(w(54),Z[3]+.1,["THEY STOPPED","BUILDING IT"])}
{h(w(68),w(73),["THEN THE MOVIE","CAME OUT"])}
{h(w(73),w(77)-.1,["EVERYBODY","WANTED ONE"],[140,140],["#fff",Y])}
{h(w(77),w(85)-.1,["$194","LIST PRICE"],[240,100],[Y,"#fff"],1200)}
{h(w(85),Z[4]+.1,["UP TO 3X","THE LIST PRICE"],[220,110],[Y,"#fff"],1195)}
{h(w(311),w(318)-.1,["AND THE","GROWTH?"],[120,180],["#fff",Y],1170)}
{t>w(318)-.1&&t<w(108)-.15&&<g><rect x={0} y={1010} width={1080} height={372} fill={K} opacity={.86}/><Tx y={1082} z={64} m={980}>BIG S&amp;W REVOLVERS MADE</Tx>{([["1970-72",60000,H,323],["1972-74",130000,Y,336]] as any[]).map(([n,v,c,i],k)=>{const q=ip(t,w(i)-.35,w(i)+.55,0,1,Easing.inOut(Easing.cubic));return t>w(i)-.4?<g key={n}><Tx x={50} y={1178+k*108} z={50} a="start">{n}</Tx><rect x={275} y={1130+k*108} width={Math.max(8,v/130000*430*q)} height={66} rx={10} fill={c}/><Tx x={295+v/130000*430*q} y={1183+k*108} z={70} a="start" f={c}>~{(Math.round(v*q/1000)*1000).toLocaleString("en-US")}</Tx></g>:null})}</g>}
<Stamp y={890} t={t<w(108)-.15?t:-1} at={w(337)} z={130} wd={940} c={T} r={-4}>MORE THAN 2X</Stamp>
{h(w(108),w(120)-.1,["THE SEQUEL","1973"],[130,170],["#fff",Y])}
{h(w(120),Z[6]+.1,["MADE MORE THAN","THE FIRST ONE"])}
{h(w(129),w(133),["MOVIE NO. 4","1983"],[130,170],["#fff",Y])}
{h(w(133),Z[7]+.1,["SAYING THE","BRAND'S NAME"])}
{h(w(141),w(148)-.1,["DID THEY PAY","FOR THAT?"],[130,160],["#fff",Y])}
{h(w(148),w(150)-.05,["WE","LOOKED."],[130,170])}
<Stamp y={1225} t={t<Z[8]?t:-1} at={w(150)} z={128} wd={980} c="#007F71" r={-3}>NO RECORD FOUND</Stamp>
{h(w(157),w(169)-.1,["NO. 6","MOVIE LINE OF ALL TIME"],[240,84],[Y,"#fff"],1200)}
{h(w(169),w(178)-.1,["THIS SUMMER,","THAT GUN SOLD"])}
{h(w(178),w(188)-.15,["$"+price.toLocaleString("en-US"),"AT AUCTION"],[220,100],[Y,"#fff"],1195)}
{h(w(188),w(340)-.1,["NOT THE ONLY","BRAND ON SCREEN"])}
{h(w(340),w(343)-.1,["HIS SUNGLASSES:","RAY-BAN"],[120,190],["#fff",Y])}
{h(w(343),w(348)-.1,["THE BALORAMA","DIRTY HARRY, 1971"],[150,100],[Y,"#fff"])}
{h(w(348),w(355)-.1,["SALES NUMBERS:","NONE FOUND"],[120,130])}
{h(w(355),w(206)-.15,["55 YEARS LATER","STILL FOR SALE"],[130,140],[Y,"#fff"])}
{h(w(206),w(213),["LOOK AT","THE THEATER"])}
{h(w(213),Z[11]+.1,["PLAY MISTY","FOR ME"],[150,170],[Y,"#fff"])}
{h(w(226),w(230)-.1,["THE","AUTO MAG"],[110,190],["#fff",Y])}
<Stamp y={1225} t={t<w(238)-.15?t:-1} at={w(235)} z={150} wd={960} r={-4}>BANKRUPT, 1972</Stamp>
{h(w(230),w(235)-.05,["THE COMPANY","BEHIND IT..."])}
{h(w(238),w(241)-.1,["11 YEARS","LATER"],[180,150],[Y,"#fff"])}
{h(w(241),w(287)-.2,["PEOPLE WENT","LOOKING FOR IT"])}
{h(w(287),w(291)-.05,["ONE","LINE"],[150,190],["#fff",Y])}
{h(w(291),w(298)-.1,["BROUGHT IT","BACK TO LIFE"])}
{h(w(298),w(305)-.4,["WHAT THE RIGHT","MOVIE CAN DO"],[120,140],["#fff",Y])}
{h(w(305),w(308)-.2,["THANK YOU,","CLINT."],[150,190],["#fff","#fff"])}
<Src t={t}/></>};
const Scn=({t}:{t:number})=>{const c=(tl.clips as any[]).find(c=>t>=c.a&&t<c.b);if(!c)return null;const [n,y]=c.tag.split("|"),k=pop(t,c.a,13);return <g transform={`translate(${-900*(1-k)} 0)`}><rect x={54} y={1095} width={700} height={84} rx={14} fill={T}/><Tx x={80} y={1156} z={58} m={490} a="start">{n}</Tx><Tx x={730} y={1156} z={58} a="end" f={K}>{y}</Tx></g>};
const End=({t,a}:{t:number,a:number})=><><rect width={1080} height={1920} fill={K}/><g opacity={ip(t,a,a+.5)}><Tx y={640} z={140} m={960}>CLINT EASTWOOD</Tx><Tx y={800} z={120} f={H}>1930 – 2026</Tx><rect x={440} y={880} width={200} height={8} fill={T}/><At x={540} y={1090}><rect x={-440} y={-85} width={880} height={170} rx={85} fill={T}/><Tx x={0} y={38} z={108} m={790}>filmmortal.com</Tx></At></g></>;
const Sub=({t}:{t:number})=>{const c=(tl.clips as any[]).find(c=>t>=c.a&&t<c.b);if(!c)return null;const q=c.sub.filter((x:any)=>x[0]<=t).pop();return q&&q[1]?<div style={{position:"absolute",left:30,right:30,top:1345,textAlign:"center",fontFamily:"Archivo",fontWeight:900,fontSize:q[1].length>20?62:84,color:"#fff",textShadow:"0 3px 10px #000"}}>{q[1]}</div>:null};
const inClip=(t:number)=>(tl.clips as any[]).some(c=>t>=c.a&&t<c.b);
const cu:number[]=tl.cuts;
const V=()=>{const t=useCurrentFrame()/30;const e=w(308)-.31;let k=0;cu.forEach((x,i)=>{if(t>=x-.001)k=i});const z=1.02+Math.min(1,(t-cu[k])/3)*.05;return <AbsoluteFill style={{background:K}}>
{t<e?<><div style={{position:"absolute",top:0,left:0,width:1080,height:1920,overflow:"hidden"}}><OffthreadVideo muted src={staticFile("bg.mp4")} style={{width:1080,height:1920,transform:`scale(${z})`}}/></div><svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{position:"absolute"}}><defs><linearGradient id="f" x1="0" y1="0" x2="0" y2="1"><stop offset="0" stopColor={K} stopOpacity={0}/><stop offset=".6" stopColor={K} stopOpacity={.6}/><stop offset="1" stopColor={K} stopOpacity={.78}/></linearGradient></defs><rect y={1010} width={1080} height={392} fill="url(#f)"/><rect y={1401} width={1080} height={520} fill={K} opacity={.78}/><rect x={0} y={1890} width={1080*t/tl.total} height={12} fill={T}/><g transform="translate(0 115)">{inClip(t)?<Scn t={t}/>:<Ov t={t}/>}</g></svg></>:<svg width={1080} height={1920} viewBox="0 0 1080 1920" style={{position:"absolute"}}><End t={t} a={e}/></svg>}
{inClip(t)?<Sub t={t}/>:<Cap t={t} y={1515}/>}<div style={{position:"absolute",top:60,left:54,background:"#fff",borderRadius:12,padding:"8px 14px"}}><Img src={staticFile("logo.png")} style={{width:190,display:"block"}}/></div><Audio src={staticFile("mix.m4a")}/></AbsoluteFill>};
registerRoot(()=><Composition id="WW" component={V} width={1080} height={1920} fps={30} durationInFrames={Math.floor(tl.total*30)}/>);
