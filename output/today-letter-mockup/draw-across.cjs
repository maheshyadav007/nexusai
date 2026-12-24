// One print along the foot of the whole window (110 to 115), behind the sidebar, the page and the chat. Drawn in the real app.
//   APP=http://127.0.0.1:7050 node draw-across.cjs [name part]
// The prints are shown straight from The Met (Open Access, public domain); nothing of them is kept here but the pictures.
const {chromium,APP,I,css2,out,S}=require("./draw.cjs"),{D,LINES,fill,clock,more}=require("./draw-day.cjs");
const V=(n,a)=>`rgb(var(--color-${n})${a?"/"+a:""})`,MET="https://images.metmuseum.org/CRDImages/as/original/";
// crops in units of a print 619 wide: [left, top, width]
const ART={bay:{u:MET+"DP146844.jpg",c:[8,58,576]},clear:{u:MET+"DP121543.jpg",c:[24,58,570]},dusk:{u:MET+"DP121542.jpg",c:[18,72,574]},bayG:{u:MET+"DP146844.jpg",c:[8,94,576]},clearG:{u:MET+"DP121543.jpg",c:[24,140,570]},duskG:{u:MET+"DP121542.jpg",c:[18,150,574]},snowG:{u:MET+"DP122120.jpg",c:[18,296,574]}};
const row=([t,a])=>`<div class="row"><i></i><p>${t}</p><em>${a}</em></div>`,m=(n)=>`<div class="mo2">${n} more ${I("right",11,2)}</div>`;
const tl=(l,now,hot,N)=>{const n=l.filter(e=>e[0]>now);return `<div class="tl">${n.slice(0,N).map((e,i)=>`<time class="${hot&&!i?"hot":""}">${clock(e[0])}</time><span>${e[1]}</span>`).join("")}</div>${n.length>N?m(n.length-N):""}`};
const page=(k,o,w,h)=>{const s=S[k],d=D[k],full=k==="full",slim=w<960,ph=o.ground?(full?84:104):full?160:178,N=full?2:3,L=full?LINES[k].slice(0,4):LINES[k];
 return `<div class="B${slim?"":" wide"}${full?" full":""}">
 <div class="body" style="padding-top:${ph+(full?6:14)}px"><section>${L.map(row).join("")}${full?m(23-L.length):""}</section>
 <aside><div><h2>Your day</h2>${tl(d.you,d.now,1,N)}</div><div><h2>Posty’s day</h2>${tl(d.posty,d.now,0,N)}</div><div class="tks">${D.busy.rep.map(([q,n,a,b])=>`<div class="tkn">${fill(q,a,b)}<div class="t">${n}<em>${a} of ${b}</em></div></div>`).join("")}</div></aside></div>
 <div class="pf"><span class="lt">P.S. ${s.ps} <u>See them</u></span><span class="sgn">— Posty</span></div></div>`};
const look=`
.slot{position:absolute;width:76px;height:76px}.slot svg{width:100%!important;height:100%!important;display:block}
.B{position:relative;min-height:var(--ph);box-sizing:border-box;display:flex;flex-direction:column;padding:0 40px 22px}header{position:absolute;inset:14px 0 auto;text-align:center}
h1{font:400 38px/44px var(--font-newsreader);letter-spacing:-.025em}header p{font-size:16.500px;line-height:24px;color:${V("ink-primary",".78")}}
.body{flex:1}.row{display:grid;grid-template-columns:18px 1fr auto;gap:14px;align-items:center;min-height:42px}.row i{width:17px;height:17px;border-radius:9px;border:1.300px solid ${V("line-strong")}}.row p{font-family:var(--type-family-letter);font-weight:300;font-size:17px;line-height:23px;text-wrap:balance}.row em{font:400 13px/18px var(--font-inter);color:${V("ink-muted")}}
aside{display:grid;grid-template-columns:1fr 1fr;gap:14px 28px;margin-top:20px}aside h2{font:400 18px/26px var(--font-newsreader)}.tl{display:grid;grid-template-columns:52px 1fr;font-size:14px;line-height:27px}.tl time{color:${V("ink-muted")};font-variant-numeric:tabular-nums}.tl .hot{color:rgb(var(--color-time-now));font-weight:500}
.mo2{margin:2px 0 0 32px;font-size:13px;line-height:22px;color:${V("ink-muted")};display:flex;gap:6px;align-items:center}aside .mo2{margin-left:52px}
.B .tks{grid-column:1/-1;margin:0;gap:26px}.tkn svg{width:32px;height:32px}.tkn .t{display:flex;gap:8px;align-items:baseline}
.pf{display:flex;justify-content:space-between;align-items:baseline;white-space:nowrap;font-size:16px;margin-top:14px}.pf u{text-underline-offset:5px;text-decoration-thickness:1px}.sgn{font:italic 400 25px/30px var(--font-newsreader)}
.full .row{min-height:36px}.full .row p{font-size:16.500px;}.full .tl{line-height:24px}.full aside{margin-top:10px;gap:10px 28px}.full .pf{margin-top:8px}
.wide{padding:0 56px 76px}.wide .body{display:grid;grid-template-columns:1fr 330px;gap:52px}.wide .row{min-height:50px}.wide .row p{font-size:18px}.wide aside{margin:6px 0 0;align-content:start}.slot.wd{width:84px;height:84px}`;
const NARROW=`.B{padding:0 32px 22px}h1{font-size:34px}.pf{font-size:15px}.row p{font-size:16px}`;
S.full={...S.busy,lead:"Twenty-three things need you, two before noon."};LINES.full=LINES.busy;D.full=D.busy;
const sets=[["normal","100-across.png",{art:"bay",w:1440,h:900}],["normal","101-across-dark.png",{art:"bay",dark:1,hi:"Good evening, Mahesh",w:1440,h:900}],["full","102-across-full-day-small-laptop.png",{art:"bay",w:1366,h:768}],["normal","103-across-chat-closed.png",{art:"bay",w:1440,h:900,shut:1}],["normal","104-across-another-day.png",{art:"clear",w:1440,h:900}],["normal","105-across-another-day.png",{art:"dusk",w:1440,h:900}],
 ["normal","110-ground.png",{art:"clearG",w:1440,h:900}],["normal","111-ground-dark.png",{art:"bayG",dark:1,hi:"Good evening, Mahesh",w:1440,h:900}],["full","112-ground-full-day-small-laptop.png",{art:"clearG",w:1366,h:768}],["normal","113-ground-chat-closed.png",{art:"clearG",w:1440,h:900,shut:1}],["normal","114-ground-another-day.png",{art:"duskG",w:1440,h:900}],["normal","115-ground-another-day.png",{art:"bayG",w:1440,h:900}]].map(a=>(a[1].includes("ground")&&(a[2].ground=1),a));
const scope=c=>c.replace(/(^|})([^{}]+){/g,(m,a,q)=>a+q.trim().split(",").map(x=>/\[data-mock\]|:root/.test(x)?x:/^\[data-dk\]/.test(x)?"[data-mock]"+x:"[data-mock] "+x).join(",")+"{");
if(require.main===module)(async()=>{const b=await chromium.launch();
 await Promise.all(sets.filter(a=>a[1].includes(process.argv[2]??"")).map(async([k,name,o])=>{const mode=o.dark?"dark":"light",p=await b.newPage({viewport:{width:o.w,height:o.h},deviceScaleFactor:2,colorScheme:mode,bypassCSP:true});p.on("pageerror",e=>console.log("page:",e.message));
  const json=(u,fn)=>p.route("**/api/queries/"+u,async r=>{try{const j=await(await r.fetch()).json();fn(j);await r.fulfill({json:j})}catch{/* the page closed first */}});
  await json("settings.get",j=>{j.theme="nexus-"+mode});await json("profile.get",j=>{j.name="Mahesh"});await json("today.view",j=>Object.assign(j,{prep_session:"s1",prep_text:"x",prep_at:"2026-12-24T02:35:00Z",prep_freshness:"fresh"}));
  await p.goto(APP+"/today");await p.waitForSelector(".wax-seal",{timeout:25000});await p.waitForTimeout(500);if(!o.shut){await p.getByText("Ask Posty").last().click();await p.waitForTimeout(1200)}
  const w=Math.round(await p.evaluate(()=>document.querySelector("#main").getBoundingClientRect().width));
  await p.addStyleTag({content:`nextjs-portal{display:none}`+scope(css2+more+look+(w<600?NARROW:""))});
  const a=ART[o.art],z=o.w/a.c[2],H=o.ground?(k==="full"?150:o.shut?290:240):o.dark?262:250;
  await p.evaluate(async({ground,html,dk,wide,u,z,c,H,h1,lead})=>{if(ground)document.head.insertAdjacentHTML("beforeend","<style>[data-mock] .B{min-height:0}[data-mock] .pf{margin-top:26px}</style>");const m=document.querySelector("#main"),seal=m.querySelector(".wax-seal"),R=m.getBoundingClientRect();[...m.children].forEach(e=>e.style.display="none");const d=document.createElement("div");d.dataset.mock="";if(dk)d.dataset.dk="";d.innerHTML=html;d.style.cssText="position:relative;overflow:hidden;min-height:"+(innerHeight-56)+"px";d.style.setProperty("--ph",innerHeight-56+"px");m.style.padding=0;m.append(d);
   // the print lies over the window as ink on paper, strongest behind the page, so words and panels stay as they are
   const g=document.createElement("div"),sd=ground?.8:dk?.5:.6,sl=ground?.16:sd;g.style.cssText=`position:fixed;inset:${ground?"auto 0 0":"0 0 auto"};height:${H}px;overflow:hidden;pointer-events:none;z-index:40;mix-blend-mode:${dk?"screen":"multiply"};-webkit-mask-image:${ground?"linear-gradient(transparent,rgb(0 0 0/.25) 22%,#000 62%)":"linear-gradient(rgb(0 0 0/.55),#000 34%,#000 62%,transparent)"},linear-gradient(90deg,rgb(0 0 0/${sl}),rgb(0 0 0/${sl}) ${R.left-90}px,#000 ${R.left+(ground?30:60)}px,#000 ${R.right-60}px,rgb(0 0 0/${R.right>innerWidth-4?1:sd}) ${R.right+60}px);-webkit-mask-composite:source-in`;
   const i=document.createElement("img");i.src=u;i.style.cssText=`position:absolute;max-width:none;width:${619*z}px;left:${-c[0]*z}px;top:${-c[1]*z}px;filter:${dk?"brightness(.5) contrast(1.25)":ground?"saturate(.85) brightness(1.14)":"saturate(.8) brightness(1.1)"}`;g.append(i);document.body.append(g);
   if(ground){const T=innerHeight-H,hole=e=>{const b=e.getBoundingClientRect(),q=Math.min(parseFloat(getComputedStyle(e).borderTopLeftRadius)||0,b.height/2),x=b.left,y=b.top-T,X=b.right,Y=b.bottom-T;return `M${x+q} ${y}H${X-q}A${q} ${q} 0 0 1 ${X} ${y+q}V${Y-q}A${q} ${q} 0 0 1 ${X-q} ${Y}H${x+q}A${q} ${q} 0 0 1 ${x} ${Y-q}V${y+q}A${q} ${q} 0 0 1 ${x+q} ${y}Z`};
    const box=[...document.querySelectorAll("textarea,button")].filter(e=>e.tagName==="TEXTAREA"||/Ask Posty/.test(e.textContent)).map(e=>{while(e&&!(parseFloat(getComputedStyle(e).borderTopLeftRadius)>8&&getComputedStyle(e).backgroundColor!=="rgba(0, 0, 0, 0)"))e=e.parentElement;return e}).filter(e=>e&&e.getBoundingClientRect().bottom>T);
    g.style.clipPath=`path(evenodd,"M0 0H${innerWidth}V${H}H0Z${box.map(hole).join("")}")`}
   const t=document.createElement("div");t.dataset.mock="";t.style.cssText=`position:fixed;z-index:41;pointer-events:none;top:${R.top}px;left:${R.left}px;width:${R.width}px`;t.innerHTML=`<header><h1>${h1}</h1><p class="lt">${lead}</p></header><div class="slot${wide?" wd":""}" style="right:${wide?56:36}px;top:${ground?12:wide?88:92}px"></div>`;t.querySelector(".slot").append(seal);document.body.append(t);await i.decode()},{ground:o.ground,html:page(k,o,w,o.h-56),dk:o.dark,wide:w>=960,u:a.u,z,c:a.c,H,h1:o.hi??S[k].h,lead:S[k].lead});
  await p.waitForTimeout(300);await p.screenshot({path:out(name)});await p.close()}));
 await b.close()})();
module.exports={page,look,scope};
