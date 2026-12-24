// Posty sends a picture with the letter: a Hiroshige print whose paper runs into the page. Drawn in the real app.
//   APP=http://127.0.0.1:7050 node draw-print.cjs [name part]
// The prints are shown straight from The Met (Open Access, public domain); nothing of them is kept here but the pictures.
const {chromium,APP,I,css2,out,S}=require("./draw.cjs"),{D,LINES,fill,clock,more}=require("./draw-day.cjs");
const V=(n,a)=>`rgb(var(--color-${n})${a?"/"+a:""})`,MET="https://images.metmuseum.org/CRDImages/as/original/";
// crops in units of a print 619 wide: [left, top, width] on a slim page and on a wide one
const ART={clear:{u:MET+"DP121543.jpg",slim:[70,14,410],wide:[24,14,570]},moon:{u:MET+"DP121541.jpg",slim:[66,34,376],wide:[36,34,540]},
 snow:{u:MET+"DP122120.jpg",slim:[146,20,440],wide:[20,20,570]},dusk:{u:MET+"DP121542.jpg",slim:[134,18,452],wide:[20,18,570]}};
const row=([t,a])=>`<div class="row"><i></i><p>${t}</p><em>${a}</em></div>`,m=(n)=>`<div class="mo2">${n} more ${I("right",11,2)}</div>`;
const tl=(l,now,hot,N)=>{const n=l.filter(e=>e[0]>now);return `<div class="tl">${n.slice(0,N).map((e,i)=>`<time class="${hot&&!i?"hot":""}">${clock(e[0])}</time><span>${e[1]}</span>`).join("")}</div>${n.length>N?m(n.length-N):""}`};
const page=(k,o,w,h)=>{const s=S[k],d=D[k],full=k==="full",slim=w<960,a=ART[o.art],[x,y,cw]=a[slim?"slim":"wide"],z=w/cw,ph=Math.round(o.ph??Math.min(z*250,h*(full?.36:.47))),N=full?2:3,L=full?LINES[k].slice(0,4):LINES[k];
 return `<div class="art" style="height:${ph}px"><img src="${a.u}" style="width:${(619*z).toFixed(1)}px;left:${(-x*z).toFixed(1)}px;top:${(-y*z).toFixed(1)}px"></div><div class="slot" style="top:${ph-(full?74:88)}px"></div>
 <div class="B${slim?"":" wide"}${full?" full":""}"><header><h1>${o.hi??s.h}</h1><p class="lt">${s.lead}</p></header>
 <div class="body" style="padding-top:${ph+(full?6:14)}px"><section>${L.map(row).join("")}${full?m(23-L.length):""}</section>
 <aside><div><h2>Your day</h2>${tl(d.you,d.now,1,N)}</div><div><h2>Posty’s day</h2>${tl(d.posty,d.now,0,N)}</div><div class="tks">${D.busy.rep.map(([q,n,a,b])=>`<div class="tkn">${fill(q,a,b)}<div class="t">${n}<em>${a} of ${b}</em></div></div>`).join("")}</div></aside></div>
 <div class="pf"><span class="lt">P.S. ${s.ps} <u>See them</u></span><span class="sgn">— Posty</span></div></div>`};
const look=`
.art{position:absolute;inset:0 0 auto;overflow:hidden;-webkit-mask-image:linear-gradient(transparent,#000 24%,#000 76%,transparent)}.art img{position:absolute;max-width:none;display:block}[data-dk] .art img{filter:brightness(.74) saturate(.95)}
.slot{position:absolute;right:36px;width:84px;height:84px;z-index:2}.slot svg{width:100%!important;height:100%!important;display:block}
.B{position:relative;min-height:var(--ph);box-sizing:border-box;display:flex;flex-direction:column;padding:0 40px 22px}header{position:absolute;inset:30px 0 auto;text-align:center}
.B h1{font:400 42px/48px var(--font-newsreader);letter-spacing:-.025em}header p{font-size:17px;line-height:26px;color:${V("ink-primary",".78")}}.full header{top:18px}
.body{flex:1}.row{display:grid;grid-template-columns:18px 1fr auto;gap:14px;align-items:center;min-height:42px}.row i{width:17px;height:17px;border-radius:9px;border:1.300px solid ${V("line-strong")}}.row p{font-family:var(--type-family-letter);font-weight:300;font-size:17px;line-height:23px;text-wrap:balance}.row em{font:400 13px/18px var(--font-inter);color:${V("ink-muted")}}
aside{display:grid;grid-template-columns:1fr 1fr;gap:14px 28px;margin-top:20px}aside h2{font:400 18px/26px var(--font-newsreader)}.tl{display:grid;grid-template-columns:52px 1fr;font-size:14px;line-height:27px}.tl time{color:${V("ink-muted")};font-variant-numeric:tabular-nums}.tl .hot{color:rgb(var(--color-time-now));font-weight:500}
.mo2{margin:2px 0 0 32px;font-size:13px;line-height:22px;color:${V("ink-muted")};display:flex;gap:6px;align-items:center}aside .mo2{margin-left:52px}
.B .tks{grid-column:1/-1;margin:0;gap:26px}.tkn svg{width:32px;height:32px}.tkn .t{display:flex;gap:8px;align-items:baseline}
.pf{display:flex;justify-content:space-between;align-items:baseline;white-space:nowrap;font-size:16px;margin-top:14px}.pf u{text-underline-offset:5px;text-decoration-thickness:1px}.sgn{font:italic 400 25px/30px var(--font-newsreader)}
.full .row{min-height:36px}.full .row p{font-size:16.500px;}.full .tl{line-height:24px}.full aside{margin-top:10px;gap:10px 28px}.full .pf{margin-top:8px}
.wide{padding:0 56px 76px}.wide .body{display:grid;grid-template-columns:1fr 330px;gap:52px}.wide h1{font-size:54px;line-height:60px}.wide header p{font-size:19px}.wide .row{min-height:50px}.wide .row p{font-size:18px}.wide aside{margin:6px 0 0;align-content:start}.slot.wd{right:56px;width:104px;height:104px}`;
const NARROW=`.B{padding:0 32px 22px}.B h1{font-size:36px}.pf{font-size:15px}.row p{font-size:16px}`;
S.full={...S.busy,lead:"Twenty-three things need you, two before noon."};LINES.full=LINES.busy;D.full=D.busy;
const sets=[["normal","90-morning.png",{art:"clear",w:1440,h:900}],["normal","91-dark.png",{art:"moon",dark:1,hi:"Good evening, Mahesh",w:1440,h:900}],["full","92-full-day-small-laptop.png",{art:"clear",w:1366,h:768}],["normal","93-chat-closed.png",{art:"clear",w:1440,h:900,shut:1}],["normal","94-another-day.png",{art:"snow",w:1440,h:900}],["normal","95-another-day.png",{art:"dusk",w:1440,h:900}],["normal","96-narrowest.png",{art:"clear",w:1280,h:800}]];
const scope=c=>c.replace(/(^|})([^{}]+){/g,(m,a,q)=>a+q.trim().split(",").map(x=>/\[data-mock\]|:root/.test(x)?x:/^\[data-dk\]/.test(x)?"[data-mock]"+x:"[data-mock] "+x).join(",")+"{");
if(require.main===module)(async()=>{const b=await chromium.launch();
 await Promise.all(sets.filter(a=>a[1].includes(process.argv[2]??"")).map(async([k,name,o])=>{const mode=o.dark?"dark":"light",p=await b.newPage({viewport:{width:o.w,height:o.h},deviceScaleFactor:2,colorScheme:mode,bypassCSP:true});p.on("pageerror",e=>console.log("page:",e.message));
  const json=(u,fn)=>p.route("**/api/queries/"+u,async r=>{try{const j=await(await r.fetch()).json();fn(j);await r.fulfill({json:j})}catch{/* the page closed first */}});
  await json("settings.get",j=>{j.theme="nexus-"+mode});await json("profile.get",j=>{j.name="Mahesh"});await json("today.view",j=>Object.assign(j,{prep_session:"s1",prep_text:"x",prep_at:"2026-12-24T02:35:00Z",prep_freshness:"fresh"}));
  await p.goto(APP+"/today");await p.waitForSelector(".wax-seal",{timeout:25000});await p.waitForTimeout(500);if(!o.shut){await p.getByText("Ask Posty").last().click();await p.waitForTimeout(1200)}
  const w=Math.round(await p.evaluate(()=>document.querySelector("#main").getBoundingClientRect().width));
  await p.addStyleTag({content:`nextjs-portal{display:none}`+scope(css2+more+look+(w<600?NARROW:""))});
  await p.evaluate(async([html,dk,wide])=>{const m=document.querySelector("#main"),seal=m.querySelector(".wax-seal");[...m.children].forEach(c=>c.style.display="none");const d=document.createElement("div");d.dataset.mock="";if(dk)d.dataset.dk="";d.innerHTML=html;d.style.cssText="position:relative;overflow:hidden;min-height:"+(innerHeight-56)+"px";d.style.setProperty("--ph",innerHeight-56+"px");m.style.padding=0;m.append(d);const s=d.querySelector(".slot");s.append(seal);if(wide)s.classList.add("wd");await d.querySelector(".art img").decode()},[page(k,o,w,o.h-56),o.dark,w>=960]);
  await p.waitForTimeout(300);await p.screenshot({path:out(name)});await p.close()}));
 await b.close()})();
