// Today as a letter you can finish. Drawn on the real app with made-up data, moved by R(t), so the pictures and
// the clip are the same thing.   APP=http://127.0.0.1:7050 node draw.cjs [stills|video]
const path=require("path"),fs=require("fs"),{execFileSync}=require("child_process");
const {chromium}=require(path.join(__dirname,"../../frontend/node_modules/@playwright/test"));
const {ic,I,T,css,CUR}=require("./look.cjs");
Object.assign(ic,{check:'<path d="M5.500 12.500l4.300 4.300L18.500 8"/>',cal:'<rect x="4" y="5.500" width="16" height="14" rx="3"/><path d="M4 10h16M8.500 3.500v3.500M15.500 3.500v3.500"/>',clip:'<path d="M18.500 11.500l-6.300 6.300a4 4 0 0 1-5.700-5.700l6.800-6.800a2.700 2.700 0 0 1 3.800 3.800l-6.700 6.700a1.300 1.300 0 0 1-1.900-1.900l6-6"/>'});
const APP=process.env.APP??"http://127.0.0.1:7050",out=n=>path.join(__dirname,n);
const css2=`
[data-mock]{position:relative;min-height:100%;padding:0!important}
.L{width:760px;margin:0 auto;padding:52px 0 72px;position:relative}
.top{display:flex;justify-content:space-between;gap:48px;min-height:212px}
.top h1{font:400 42px/50px var(--font-newsreader);letter-spacing:-.015em;margin-top:26px}
.lt{font-family:var(--type-family-letter);font-weight:300}.lt b{font-weight:500}
.lead{margin-top:16px;font-size:19px;line-height:32px;max-width:500px;position:relative}.lead .z{position:absolute;inset:0;opacity:0}
.env{position:relative;width:190px;height:200px;flex:none;transform:rotate(-3deg);margin-top:4px}.env>svg{position:absolute;inset:0;overflow:visible}
.env .sl{position:absolute;left:42px;top:84px;width:106px;height:106px}.env .sl svg{width:106px!important;height:106px!important;display:block}
.ep{fill:rgb(var(--color-stamp-paper,251 248 245))}.el{stroke:rgb(var(--color-ink-primary)/.17);fill:none;stroke-width:1.1;stroke-linejoin:round}.ei{fill:var(--lin)}
h2.h{font:400 21px/28px var(--font-newsreader);letter-spacing:-.005em;margin:36px 0 10px;display:flex;justify-content:space-between;align-items:baseline}h2.h em{font:400 13px/18px var(--font-inter);color:rgb(var(--color-ink-muted))}
.r{margin:0 -14px;border-radius:14px;overflow:hidden;position:relative}.r.on{background:rgb(var(--color-ink-primary)/.05)}
.r.op{background:rgb(var(--color-surface-raised));box-shadow:0 0 0 1px rgb(var(--color-ink-primary)/.08),0 2px 4px rgb(20 16 12/.04),0 18px 36px -18px rgb(20 16 12/.28)}
.ln{display:grid;grid-template-columns:34px minmax(0,1fr) 128px;padding:9px 14px}
.ck{width:19px;height:19px;margin-top:4.500px;border-radius:99px;box-shadow:inset 0 0 0 1.500px rgb(var(--color-ink-primary)/.38);display:grid;place-items:center;color:rgb(var(--color-surface-page))}.ck svg{opacity:0}.r.on .ck{box-shadow:inset 0 0 0 1.500px rgb(var(--color-ink-primary)/.75)}.dn .ck{background:rgb(var(--color-ink-primary))!important;box-shadow:none!important}.dn .ck svg{opacity:1}
.tx{font-size:16.500px;line-height:28px}.tx span{background:linear-gradient(currentColor,currentColor) 0 58%/var(--st,0%) 1.200px no-repeat}.dn .tx{color:rgb(var(--color-ink-muted))}
.nx{text-align:right;font-size:13px;line-height:28px;color:rgb(var(--color-ink-muted));white-space:nowrap}.nx.hot{color:var(--ac);font-weight:500}.nx.bad{color:var(--late);font-weight:500}.r.on .nx,.r.op .nx{color:rgb(var(--color-ink-primary))}
.bd{padding:4px 14px 18px 48px}.dr{font-size:14px;line-height:23px;max-width:560px;white-space:pre-line}.to{font-size:13px;color:rgb(var(--color-ink-muted));margin-bottom:8px}.at{display:inline-flex;gap:7px;align-items:center;margin-top:12px;font-size:13px;color:rgb(var(--color-ink-secondary))}
.ac{display:flex;gap:6px;margin-top:16px;align-items:center}.ac b{font:500 13px/18px var(--font-inter);padding:7px 16px;border-radius:10px}.ac b.p{background:rgb(var(--color-ink-primary));color:rgb(var(--color-surface-page))}
.mo{margin:6px 0 0 34px;font-size:13px;color:rgb(var(--color-ink-muted));display:flex;gap:6px;align-items:center}
.day{position:relative;height:118px;margin-top:18px}.day .wl{position:absolute;left:0;font-size:13px;line-height:20px;color:rgb(var(--color-ink-muted))}
.it{position:absolute;height:20px;display:flex;align-items:center;gap:8px;font-size:13px;white-space:nowrap}.it i{width:9px;height:9px;border-radius:2.500px;background:rgb(var(--color-ink-primary));flex:none}.it.d i{background:rgb(var(--color-ink-primary)/.24)}.it.d span{color:rgb(var(--color-ink-muted))}.it.f i{background:none!important;box-shadow:inset 0 0 0 2px var(--late)}.it.n i{background:var(--ac)}.it.n span{color:var(--ac);font-weight:500}
.tk{position:absolute;top:80px;width:1px;background:rgb(var(--color-ink-primary)/.45)}.tk.p{background:rgb(var(--color-ink-primary)/.18)}.hl{position:absolute;top:96px;font-size:12px;line-height:16px;color:rgb(var(--color-ink-muted));transform:translateX(-50%);white-space:nowrap}
.now{position:absolute;top:-2px;height:88px;width:1.500px;background:var(--ac)}.now em{position:absolute;bottom:100%;left:50%;transform:translateX(-50%);font:500 12px/18px var(--font-inter);color:var(--ac)}
.ps{margin-top:34px;font-size:16.500px;line-height:28px;display:flex;justify-content:space-between;align-items:baseline;gap:24px}.ps u{text-underline-offset:5px;text-decoration-thickness:1px;text-decoration-color:rgb(var(--color-ink-primary)/.35)}.ps em{font:italic 400 27px/32px var(--font-cormorant);white-space:nowrap}
.mn{position:absolute;z-index:50;width:220px;padding:4px;border-radius:12px;background:rgb(var(--color-surface-raised));box-shadow:0 0 0 1px rgb(var(--color-ink-primary)/.09),0 2px 4px rgb(20 16 12/.05),0 16px 32px -12px rgb(20 16 12/.24)}.mi{display:flex;align-items:center;gap:12px;height:36px;padding:0 12px;border-radius:8px}.mi svg{color:rgb(var(--color-ink-secondary))}.mi b{flex:1;font-weight:400}.mi.hi{background:rgb(var(--color-ink-primary)/.07)}.sep{height:1px;margin:4px 0;background:rgb(var(--color-line-subtle))}
.cur{position:absolute;z-index:99;opacity:0;filter:drop-shadow(0 1px 1.500px rgb(0 0 0/.35))}
.pr{margin-top:34px;font-size:18px;line-height:34px}.pr p{position:relative;margin-bottom:18px}.pr .ck{display:inline-grid;margin:0 9px 0 1px;vertical-align:-3px}.pr .go{text-decoration:underline;text-decoration-thickness:1px;text-underline-offset:6px;text-decoration-color:rgb(var(--color-ink-primary)/.35)}.pr .mg{position:absolute;right:calc(100% + 22px);top:0;white-space:nowrap;font:italic 400 21px/34px var(--font-cormorant);color:var(--ac)}`;
const S={
 normal:{h:"Good morning, Mahesh",lead:"Four things need you today. Start with the budget: Ravi’s review is at 4.",now:9.2,open:1,
  rows:[["<b>Send Ravi the revised budget</b> before the review. The travel line still looked too low to him.","Reply ready"],["<b>Share the A12 test plan</b> with Ana, so Jin can book the chamber.","Notes ready"],["<b>Send Omar the November receipts.</b> He has waited nine days.","Reply ready"],["<b>The vendor portal check stopped</b> at 7:30, because its sign-in ran out.","Sign in","bad"]],
  you:[[14,"Call Meera"],[16,"Budget review"],[18.5,"Water plants"]],posty:[[7.5,"Vendor portal check","f"],[8,"Morning letter"],[13,"Open reviews"],[18,"Day summary"]],ps:"I sorted 46 mails since yesterday, and three things got done."},
 busy:{h:"Good morning, Mahesh",lead:"Nine things need you today. The budget and Priya’s travel request can’t wait past noon.",now:9.2,open:1,more:4,
  rows:[["<b>Send Ravi the revised budget</b> before the 11:30 review.","Reply ready"],["<b>Approve Priya’s travel request.</b> The fare is held until noon.","Approve"],["<b>Share the A12 test plan</b> with Ana, so Jin can book the chamber.","Notes ready"],["<b>Send Omar the November receipts.</b> He has waited nine days.","Reply ready"],["<b>The vendor portal check stopped</b> at 7:30, because its sign-in ran out.","Sign in","bad"]],
  you:[[8.5,"Stand-up"],[11.5,"Budget review"],[14,"Lab visit"],[14.5,"Call Meera"],[16,"Release notes"],[17,"Interview"],[18.5,"Water plants"]],posty:[[7.5,"Vendor portal check","f"],[8,"Morning letter"],[8.5,"Build report"],[10,"Open reviews"],[12,"Mail digest"],[13,"Price watch"],[13.5,"Release checklist"],[16,"Stand-up notes"],[18,"Day summary"]],ps:"I sorted 112 mails since yesterday, and six things got done."},
 quiet:{h:"Good morning, Mahesh",lead:"Nothing needs you today. Ravi has the budget, and Omar wrote back to say thanks.",now:9.2,rows:[],you:[[18.5,"Water plants"]],posty:[[8,"Morning letter"],[13,"Open reviews"],[18,"Day summary"]],ps:"I sorted 12 mails since yesterday."},
 first:{h:"Welcome, Mahesh",lead:"I’m Posty. Connect your mail, and I’ll write you a letter like this every morning.",open:1,blank:1,head:"To begin",
  rows:[["<b>Connect your mail.</b> Your password stays on this computer.","Connect"],["<b>Bring in old mail,</b> if you have an archive.","Add"],["<b>Tell me about your work,</b> so I know what matters to you.","Start"]],sign:1}};
const B=`<div class="pr lt"><p><span class="mg">by 4:00</span>Start with the budget. ${"@"}<b class="go">Send Ravi the revised numbers</b> before the review; the travel line still looked too low to him, so I raised it and wrote the reply.</p>
<p>Ana is waiting too. ${"@"}<b class="go">Share the A12 test plan</b> with her and Jin can book the chamber. My notes for it are ready. And Omar has asked for nine days now: ${"@"}<b class="go">send him the November receipts.</b></p>
<p><span class="mg">2:00</span>${"@"}<b class="go">Call Meera</b> about the delivery date, and ${"@"}<b class="go">water the plants</b> on your way out at 6:30.</p>
<p>One thing went wrong on my side. The vendor portal check stopped at 7:30 because its sign-in ran out. <b class="go">Sign in again</b> and I’ll carry on. Open reviews runs at 1, and I’ll write up the day at 6.</p></div>`.replace(/@/g,`<span class="ck">${I("check",13,2.4)}</span>`);
const draft=`<div class="bd"><div class="to">To Ravi Shankar</div><div class="dr">Hi Ravi,

Here is the revised budget. I raised the travel line to match the November figures; everything else is as we agreed on Monday.

Mahesh</div><div class="at">${I("clip",15)}Budget v3.xlsx</div><div class="ac"><b class="p">Send</b><b>Edit</b></div></div>`;
const mi=(i,l,c="",e="")=>`<div class="mi ${c}">${I(i)}<b>${l}</b>${e}</div>`;
const menu=`<div class="mn">${mi("check","Done","hi")}${mi("cal","Move to","",I("right",12,2))}${mi("ask","Ask Posty")}${mi("room","Show the message")}<div class="sep"></div>${mi("x","Not for me")}</div>`;
const env=`<div class="env"><svg viewBox="0 0 190 200"><g id="fo"><path class="ei" d="M4 74 L95 4 L186 74 Z"/><path class="el" d="M4 74 L95 4 L186 74"/></g><rect class="ep" x="1" y="72" width="188" height="127" rx="9"/><rect class="el" x="1" y="72" width="188" height="127" rx="9"/><path class="el" d="M3 196 L78 134 M187 196 L112 134"/><path class="el" id="vv" d="M3 75 L95 146 L187 75"/><g id="fc"><path class="ep" d="M3 73 L95 146 L187 73 Z"/><path class="el" d="M3 74 L95 146 L187 74"/></g></svg><div class="sl"></div></div>`;
const rowH=(r,i)=>`<div class="r" data-r="${i}"><div class="ln"><span class="ck">${I("check",13,2.4)}</span><p class="tx lt"><span>${r[0]}</span></p><span class="nx ${r[2]??""}">${r[1]}</span></div>${/Ravi the/.test(r[0])?draft:""}</div>`;
const page=(s,prose)=>`<div class="L"><div class="top"><div><h1>${s.h}</h1><p class="lead lt"><span class="a">${prose?"Four things need you today, and one of them can’t wait.":s.lead}</span><span class="z">That’s everything for today. Ravi has the budget, and I’ll watch for Omar’s answer.</span></p></div>${env}</div>
${prose?B:s.rows.length?`<div id="need"><h2 class="h">${s.head??"Needs you"}</h2>${s.rows.map(rowH).join("")}${s.more?`<div class="mo">${s.more} more ${I("right",11,2)}</div>`:""}</div>`:""}
${s.you&&!prose?`<div id="dayw"><h2 class="h">Your day</h2><div class="day"></div></div>`:""}
${s.sign?`<div class="ps lt"><span></span><em>— Posty</em></div>`:`<div class="ps lt"><span>P.S. ${s.ps} <u>See them</u></span><em>— Posty</em></div>`}</div><div id="pop"></div>${CUR}`;
const inPage=([html,dk,s,menu])=>{
 const seal=document.querySelector(".wax-seal");seal.remove();
 const m=document.querySelector("#main");[...m.children].forEach(c=>c.style.display="none");const d=document.createElement("div");d.dataset.mock="";if(dk)d.dataset.dk="";d.className="pg";d.innerHTML=html;m.append(d);
 d.style.setProperty("--lin",dk?"rgb(120 52 42)":"rgb(238 205 193)");
 const $=q=>d.querySelector(q),$$=q=>[...d.querySelectorAll(q)];if(!s.blank)$(".sl").append(seal);
 const cl=v=>Math.min(1,Math.max(0,v)),E=v=>1-Math.pow(1-cl(v),4),IO=v=>{v=cl(v);return v<.5?4*v*v*v:1-Math.pow(-2*v+2,3)/2},seg=(t,a,l)=>cl((t-a)/l),mix=(a,b,k)=>a+(b-a)*k;
 const X0=64,A=7,Z=20,px=h=>X0+(h-A)/(Z-A)*(760-X0-16);const cx=document.createElement("canvas").getContext("2d");cx.font="500 13px "+getComputedStyle(d).fontFamily;
 const day=now=>{const e=$(".day");if(!e)return;let h=`<span class="wl" style="top:4px">You</span><span class="wl" style="top:42px">Posty</span>`;
  const lane=(l,y,you)=>{let nx=l.findIndex(i=>i[0]>now);l.forEach((i,k)=>{const x=px(i[0])-4.5,next=l[k+1]?px(l[k+1][0])-4.5:770,w=(cx.font=cx.font.replace(/^\d+ |^/,you&&k===nx?"500 ":"400 ")).length&&cx.measureText(i[1]).width+17,past=i[0]<=now;const fits=x+w+8<next&&x+w<=766&&!(x<px(now)&&x+w>px(now)-4&&past);h+=`<div class="it ${i[2]??(past?"d":you&&k===nx?"n":"")}" style="left:${x}px;top:${y}px"><i></i>${fits&&!past?`<span>${i[1]}</span>`:""}</div>`})};
  lane(s.you,4,1);lane(s.posty,42,0);
  for(let q=A;q<=Z;q+=.5)h+=`<i class="tk ${q<now?"p":""}" style="left:${px(q)}px;height:${q%3===0?11:q%1?4:7}px"></i>`;
  for(const q of[9,12,15,18])h+=`<span class="hl" style="left:${px(q)}px">${q===12?"Noon":q>12?q-12+" PM":q+" AM"}</span>`;
  const mm=Math.round((now%1)*60),hh=Math.floor(now);h+=`<div class="now" style="left:${px(now)}px"><em>${(hh-1)%12+1}:${String(mm).padStart(2,"0")}</em></div>`;e.innerHTML=h};
 const env=(open,lift)=>{const c=Math.cos((1-open)*Math.PI);/* open: 1 up, 0 down */const up=$("#fo"),dn=$("#fc");up.style.display=c>0?"":"none";dn.style.display=c>0?"none":"";$("#vv").style.display=c>0?"":"none";up.setAttribute("transform",`translate(0 74) scale(1 ${Math.max(.001,c)}) translate(0 -74)`);dn.setAttribute("transform",`translate(0 74) scale(1 ${Math.max(.001,-c)}) translate(0 -74)`);const q=$(".sl");q.style.transform=`translateY(${-lift*16}px) scale(${1+lift*.35}) rotate(${lift*8}deg)`;q.style.opacity=1-cl(lift*1.15-.15)};
 const rows=$$(".r"),H=rows.map(r=>r.querySelector(".ln").offsetHeight),BH=rows.map(r=>r.querySelector(".bd")?.offsetHeight??0);
 const need=$("#need"),NH=need?need.offsetHeight-BH.reduce((a,b)=>a+b,0):0;
 const wipe=(e,k)=>{e.style.clipPath=k>=1?"none":`inset(-6px ${(1-k)*100}% -6px 0)`};
 window.still=(o={})=>{env(s.open??0,0);day(s.now);rows.forEach((r,i)=>{const op=o.open===i;r.classList.toggle("op",op);r.classList.toggle("on",o.hover===i);r.style.height=H[i]+(op?BH[i]:0)+"px"});if($("#pop"))$("#pop").innerHTML="";
  if(o.menu!=null){const q=rows[o.menu].getBoundingClientRect(),z=d.getBoundingClientRect();$("#pop").innerHTML=menu;const n=$(".mn");n.style.left=q.left-z.left+250+"px";n.style.top=q.top-z.top+26+"px";const c=$(".cur");c.style.opacity=1;c.style.left=q.left-z.left+243+"px";c.style.top=q.top-z.top+20+"px"}else if(o.hover!=null){const q=rows[o.hover].getBoundingClientRect(),z=d.getBoundingClientRect(),c=$(".cur");c.style.opacity=1;c.style.left=q.left-z.left+480+"px";c.style.top=q.top-z.top+22+"px"}else $(".cur").style.opacity=0};
 window.R=t=>{
  const OPEN=.7,DAY=7.1,DL=3.0,END=10.3;const now=mix(9.2,18.8,IO(seg(t,DAY,DL)));day(now);
  const fin=seg(t,END,.55);env(t<END?IO(seg(t,OPEN,.7)):1-IO(fin),t<END?0:t<END+.5?E(seg(t,END-.0,.3)):1-IO(seg(t,END+.62,.26)));
  wipe($(".lead .a"),IO(seg(t,1.15,.8)));$(".lead .a").style.opacity=1-seg(t,END+.2,.25);$(".lead .z").style.opacity=seg(t,END+.55,.4);
  $("h1").textContent=t<END+.35?"Good morning, Mahesh":"Good evening, Mahesh";const doneAt=[5.75,8.1,8.8,7.6];let y=0;
  rows.forEach((r,i)=>{const dn=doneAt[i],tick=seg(t,dn,.15),str=E(seg(t,dn+.05,.4)),lv=IO(seg(t,dn+.75,.4));r.classList.toggle("dn",tick>.5);r.querySelector(".tx span").style.setProperty("--st",str*100+"%");r.querySelector(".ck").style.transform=`scale(${1+Math.sin(tick*Math.PI)*.2})`;
   const o=i?0:IO(seg(t,3.75,.42))*(1-IO(seg(t,5.35,.36)));r.classList.toggle("op",o>.02);const b=r.querySelector(".bd");if(b)b.style.opacity=cl(o*2-1);r.classList.toggle("on",!i&&t>3.3&&t<3.8);
   r.style.height=(H[i]+BH[i]*o)*(1-lv)+"px";r.style.opacity=1-cl(lv*1.6);const a=seg(t,1.75+i*.22,.55);wipe(r.querySelector(".tx"),IO(a));r.querySelector(".ck").style.opacity=r.querySelector(".nx").style.opacity=E(a)});
  const hd=$("#need .h"),g=IO(seg(t,9.55,.45));hd.style.opacity=E(seg(t,1.6,.4))*(1-cl(g*1.6));hd.style.height=28*(1-g)+"px";hd.style.marginTop=36*(1-g)+"px";hd.style.marginBottom=10*(1-g)+"px";hd.style.overflow=g?"hidden":"";
  $("#dayw").style.opacity=E(seg(t,2.6,.5));$(".ps").style.opacity=E(seg(t,2.9,.5));
  const q=rows[0],z=d.getBoundingClientRect(),rr=q.getBoundingClientRect(),row=[rr.left-z.left+420,rr.top-z.top+24],sb=q.querySelector(".ac .p").getBoundingClientRect(),snd=[sb.left-z.left+34,sb.top-z.top+16],off=[900,820];window.__snd??=null;if(t>4.2&&t<5.3)window.__snd=snd;
  const P=[[0,off],[2.8,off],[3.4,row],[4.45,row],[5.05,window.__snd??snd],[5.7,window.__snd??snd],[6.6,off]];let a=P[0],b=P[0];for(let i=1;i<P.length;i++)if(P[i][0]>=t){a=P[i-1];b=P[i];break}else a=b=P[i];const f=IO(b[0]===a[0]?1:(t-a[0])/(b[0]-a[0]));const c=$(".cur");c.style.left=mix(a[1][0],b[1][0],f)+"px";c.style.top=mix(a[1][1],b[1][1],f)+"px";c.style.opacity=t>2.7&&t<6.6?Math.min(seg(t,2.7,.2),1-seg(t,6.2,.3)):0;c.style.transform=`scale(${[3.72,5.32].some(x=>t>x-.05&&t<x+.1)?.86:1})`};
 still()};
module.exports={chromium,APP,I,T,css,css2,CUR,S,rowH,env,menu,inPage,out};
if(require.main===module)(async()=>{const what=process.argv[2]??"stills",b=await chromium.launch(),at="2026-12-24T02:35:00Z";
 const open=async(key,mode="light",dpr=2,prose=0)=>{const p=await b.newPage({viewport:{width:1280,height:1066},deviceScaleFactor:dpr,colorScheme:mode});p.on("pageerror",e=>console.log("page:",e.message));
  const json=(u,f)=>p.route("**/api/queries/"+u,async r=>{try{const j=await(await r.fetch()).json();f(j);await r.fulfill({json:j})}catch{/* the page closed first */}});
  await json("settings.get",j=>{j.theme="nexus-"+mode});await json("profile.get",j=>{j.name="Mahesh"});await json("today.view",j=>Object.assign(j,{prep_session:"s1",prep_text:"x",prep_at:at,prep_freshness:"fresh"}));
  await p.goto(APP+"/today");await p.waitForSelector("[data-testid=today-prep]",{timeout:25000});await p.waitForSelector(".wax-seal");await p.waitForTimeout(500);
  await p.addStyleTag({content:`:root,[data-theme],[data-mode],body{${T[mode].replace(/;/g,"!important;")}!important}nextjs-portal{display:none}`+css+css2});await p.evaluate(()=>document.fonts.ready);await p.evaluate(inPage,[page(S[key],prose),mode==="dark",S[key],menu]);await p.waitForTimeout(150);return p};
 const snap=async(p,n,o)=>{await p.evaluate(o=>still(o),o??{});await p.screenshot({path:out(n)})};
 if(what!=="video")await Promise.all([
  (async()=>{const p=await open("normal");await snap(p,"1-normal.png");await snap(p,"2-opened.png",{open:0});await snap(p,"3-right-click.png",{hover:1,menu:1})})(),
  (async()=>{const p=await open("busy");await snap(p,"4-busy.png");await p.close();const q=await open("quiet");await snap(q,"5-quiet.png")})(),
  (async()=>{const p=await open("first");await snap(p,"6-first-day.png");await p.close();const q=await open("normal","dark");await snap(q,"7-dark.png",{open:0})})(),
  (async()=>{const p=await open("normal","light",2,1);await snap(p,"8-other-way.png")})()]);
 if(what!=="stills"){const FPS=30,N=Math.round(12.8*FPS),D=fs.mkdtempSync(path.join(require("os").tmpdir(),"today-")),W=4;
  await Promise.all(Array.from({length:W},async(_,w)=>{const p=await open("normal","light",1.25);await p.evaluate(()=>{R(4.9)});for(let i=w;i<N;i+=W){await p.evaluate(t=>R(t),i/FPS);await p.screenshot({path:path.join(D,String(i).padStart(4,"0")+".jpg"),type:"jpeg",quality:93,clip:{x:262,y:56,width:1018,height:1010}})}}));
  execFileSync("ffmpeg",["-y","-loglevel","error","-framerate",String(FPS),"-i",path.join(D,"%04d.jpg"),"-vf","scale=1080:-2","-c:v","libx264","-crf","20","-pix_fmt","yuv420p","-movflags","+faststart",out("9-moving.mp4")]);fs.rmSync(D,{recursive:true})}
 await b.close()})();
