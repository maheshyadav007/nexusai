// Bolder looks for the same Today page: fine engraved lines, as on a banknote or a watch dial, drawn from the day.
//   APP=http://127.0.0.1:7050 node draw-wow.cjs [name part]
const {chromium,APP,I,T,css,css2,out,S}=require("./draw.cjs"),{D,LINES,EXTRA,fill,clock,more}=require("./draw-day.cjs");
const f=n=>n.toFixed(1),TAU=Math.PI*2;
// one closed engraved line: r(angle)
const ring=(cx,cy,r,n=720)=>{let d="";for(let i=0;i<=n;i++){const a=i/n*TAU-Math.PI/2,q=r(a+Math.PI/2);d+=(i?"L":"M")+f(cx+q*Math.cos(a))+" "+f(cy+q*Math.sin(a))}return d};
// a woven ribbon, pinched where the seal holds it
const ribbon=(w,h,x0,loose=1)=>{const strand=(K,cls,A,ph,fq,tw)=>{let o="";for(let k=0;k<K;k++){let d="";const p=k/K*TAU;for(let x=0;x<=w;x+=3){const u=(x-x0)/w,pin=1-Math.exp(-Math.pow((x-x0)/150,2)),e=pin*h*A*loose*(1+.42*Math.sin(u*fq+ph));
  const y=h/2+pin*h*.1*(.35+.65*loose)*Math.sin(u*6.2+ph)+e*Math.sin(p+u*tw)*Math.cos(p*.5+u*tw*.35+ph);d+=(x?"L":"M")+x+" "+f(y)}o+=`<path d="${d}"/>`}return `<g class="${cls}">${o}</g>`};
 return `<svg class="eng" width="${w}" height="${h}" viewBox="0 0 ${w} ${h}">${strand(64,"pale",.36,2.4,8,-9)}${strand(56,"ink",.33,.6,9,12)}</svg>`};
// the lining of an envelope: a repeat of small engraved roses
const lining=(w,h,g=92)=>{let o="";const one=[0,1,2,3,4,5].map(i=>ring(0,0,a=>g*.3+g*.21*Math.sin(8*a+i/6*TAU),160)).concat([0,1,2].map(i=>ring(0,0,a=>g*.1+g*.05*Math.sin(8*a+i/3*TAU),100)));
 for(let y=0,r=0;y<h+g;y+=g*.5,r++)for(let x=(r%2)*g*.5;x<w+g;x+=g)o+=`<use href="#rs" x="${f(x)}" y="${f(y)}"/>`;return `<defs><g id="rs" fill="none" stroke-width=".7" stroke="rgb(255 214 190)" stroke-opacity=".5">${one.map(d=>`<path d="${d}"/>`).join("")}</g></defs>${o}`};
const look=`
[data-mock]{overflow:hidden}.eng{position:absolute;overflow:visible;pointer-events:none}.eng path{fill:none;stroke-width:.7}
.eng .pale,.eng .pale path{stroke:var(--epale)}.eng .ink,.eng .ink path{stroke:var(--eink)}
.W{position:relative;width:760px;margin:0 auto}.W h1{font:400 60px/64px var(--font-newsreader);letter-spacing:-.028em}.W .ld{font-size:20px;line-height:32px;margin-top:16px;color:rgb(var(--color-ink-secondary))}
.W h2{font:400 21px/28px var(--font-newsreader);letter-spacing:-.005em}
.row{display:grid;grid-template-columns:22px 1fr auto;gap:16px;align-items:center;min-height:50px;border-bottom:1px solid rgb(var(--color-ink-primary)/.075)}.row:last-of-type{border:0}.row i{width:19px;height:19px;border-radius:9px;border:1.4px solid rgb(var(--color-ink-primary)/.34)}.row p{font-family:var(--type-family-letter);font-weight:300;font-size:18px;line-height:28px}.row em{font:400 13px/18px var(--font-inter);color:var(--eink2)}
.mo2{margin:8px 0 0 38px;font-size:13px;color:rgb(var(--color-ink-muted))}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:56px}.tl{display:grid;grid-template-columns:64px 1fr;font-size:14px;line-height:34px;margin-top:8px}.tl time{color:rgb(var(--color-ink-muted));font-variant-numeric:tabular-nums}.tl .hot{color:var(--eink2);font-weight:500}.tl .m{grid-column:2;font-size:13px;color:rgb(var(--color-ink-muted))}
.ft{display:flex;justify-content:space-between;align-items:center}.ft .tks{margin:0!important}.sgn{font:italic 400 30px/36px var(--font-newsreader)}.psl{font-family:var(--type-family-letter);font-weight:300;font-size:17px}.psl u{text-underline-offset:5px;text-decoration-thickness:1px;text-decoration-color:rgb(var(--color-ink-primary)/.35)}
.slot{position:absolute}.slot svg{width:100%!important;height:100%!important;display:block}`;
const INK={light:"--epale:rgb(150 38 28/.17);--eink:rgb(150 38 28/.62);--eink2:rgb(160 44 30);--liner:rgb(122 28 22);",dark:"--epale:rgb(236 158 116/.13);--eink:rgb(240 164 122/.62);--eink2:rgb(240 160 120);--liner:rgb(74 20 18);"};
const rows=k=>LINES[k].map(([t,a])=>`<div class="row"><i></i><p>${t}</p><em>${a}</em></div>`).join("");
const tl=(l,now,hot,N)=>{const n=l.filter(e=>e[0]>now),s=n.slice(0,N);return `<div class="tl">${s.map((e,i)=>`<time class="${hot&&!i?"hot":""}">${clock(e[0])}</time><span>${e[1]}</span>`).join("")}${n.length>N?`<div class="m">${n.length-N} more ›</div>`:""}</div>`};
const cols=(d,o={})=>`<div class="cols"><div><h2>Your day</h2>${tl(d.you,d.now,1,o.cp?2:3)}</div><div><h2>Posty’s day</h2>${tl(d.posty,d.now,0,o.cp?2:3)}</div></div>`;
const marks=d=>`<div class="tks">${d.rep.map(([k,n,a,b])=>`<div class="tkn">${fill(k,a,b)}<div class="t">${n}<em>${a} of ${b}</em></div></div>`).join("")}</div>`;
const day=k=>({...D[k],rep:D.busy.rep}),needs=k=>`${rows(k)}${S[k].more?`<div class="mo2">${S[k].more} more ›</div>`:""}`;
const foot=(k,g)=>`<div style="height:${g}px"></div><h2 class="thr">Through the day</h2><div class="ft">${marks(day(k))}</div><div class="ft pf"><span class="psl">P.S. ${S[k].ps} <u>See them</u></span><span class="sgn">Posty</span></div>`;
const need=k=>S[k].rows.length?`<h2 style="margin-bottom:6px">Needs you</h2>${needs(k)}`:"";
const P={
 ribbon:(k,o)=>{const c=o.cp?{t:24,ry:98,rh:118,gap:126,seal:88,g:14}:{t:62,ry:176,rh:236,gap:262,seal:132,g:32},w=(o.w??1280)-262,x=w/2+281,y=c.ry+c.rh/2-c.seal/2;
  return `<div style="position:absolute;left:0;top:${c.ry}px;width:${w}px;height:${c.rh}px">${ribbon(w,c.rh,x,o.loose)}</div><div class="slot" style="left:${x-c.seal/2}px;top:${y}px;width:${c.seal}px;height:${c.seal}px"></div>
  <div class="W" style="padding-top:${c.t}px"><h1>Good morning, Mahesh</h1><p class="ld lt">${S[k].lead}</p><div style="height:${c.gap}px"></div>${need(k)}<div style="height:${S[k].rows.length?c.g:0}px"></div>${cols(day(k),o)}${foot(k,c.g)}</div>`},
 envelope:(k,o)=>`<svg style="position:absolute;left:0;top:0" width="1018" height="640" viewBox="0 0 1018 640"><defs><clipPath id="fl"><path d="M0 0H1018V250L540 612Q509 634 478 612L0 250Z"/></clipPath></defs><g clip-path="url(#fl)"><rect width="1018" height="640" style="fill:var(--liner)"/>${lining(1018,640)}</g></svg>
  <div class="sheet"><div class="W" style="width:640px;padding-top:92px"><h1 style="font-size:52px;line-height:56px">Good morning, Mahesh</h1><p class="ld lt">${S[k].lead}</p><div style="height:36px"></div>${need(k)}<div style="height:32px"></div>${cols(day(k),o)}${foot(k,32)}</div></div><div class="slot" style="left:445px;top:46px;width:128px;height:128px"></div>`};
const extra=`.lng path{fill:none;stroke:rgb(255 214 190/.5);stroke-width:.7}.ft .tks{margin-top:14px!important}.pf{margin:26px 0 40px}.sheet{position:absolute;left:109px;width:800px;top:110px;border-radius:6px;background:rgb(var(--color-surface-page));box-shadow:0 0 0 1px rgb(40 10 6/.08),0 2px 4px rgb(40 10 6/.14),0 30px 60px -20px rgb(40 10 6/.45);min-height:960px}`;
const CP=".W h1{font-size:40px;line-height:42px}.W .ld{margin-top:4px;font-size:18px;line-height:26px}.W h2{font-size:18px;line-height:24px}.row{min-height:38px}.row p{font-size:16.500px;line-height:24px}.mo2{margin-top:2px}.tl{margin-top:2px;line-height:26px}.thr{display:none}.ft .tks{margin:0!important;gap:28px}.tkn svg{width:36px;height:36px}.tkn .t{display:flex;gap:8px;align-items:baseline}.pf{margin:6px 0 0}.sgn{font-size:26px}.psl{font-size:16px}";
S.done={...S.normal,lead:"Nothing needs you today.",rows:[],more:0};D.done=D.normal;S.full={...S.busy,lead:"Twenty-three things need you today, two of them before noon.",more:19};LINES.full=LINES.busy.slice(0,4);D.full=D.busy;
const sets=[["ribbon","normal","50-ribbon.png",{h:1170}],["ribbon","normal","51-ribbon-dark.png",{dark:1,h:1170}],["ribbon","done","52-ribbon-all-done.png",{loose:.07}],["ribbon","full","53-ribbon-full-day-laptop.png",{cp:1,w:1366,h:768,css:CP}],["envelope","normal","54-lined-envelope.png",{h:1150}]];
// kept to the drawing, so nothing of the app around it moves
const scope=c=>c.replace(/(^|})([^{}]+){/g,(m,a,q)=>a+q.trim().split(",").map(x=>x.includes("[data-mock]")?x:"[data-mock] "+x).join(",")+"{");
(async()=>{const b=await chromium.launch();
 await Promise.all(sets.filter(a=>a[2].includes(process.argv[2]??"")).map(async([l,k,name,o={}])=>{const mode=o.dark?"dark":"light",H=o.h??1066,w=o.w??1280,p=await b.newPage({viewport:{width:w,height:H},deviceScaleFactor:2,colorScheme:mode});p.on("pageerror",e=>console.log("page:",e.message));
  const json=(u,fn)=>p.route("**/api/queries/"+u,async r=>{try{const j=await(await r.fetch()).json();fn(j);await r.fulfill({json:j})}catch{/* the page closed first */}});
  await json("settings.get",j=>{j.theme="nexus-"+mode});await json("profile.get",j=>{j.name="Mahesh"});await json("today.view",j=>Object.assign(j,{prep_session:"s1",prep_text:"x",prep_at:"2026-12-24T02:35:00Z",prep_freshness:"fresh"}));
  await p.goto(APP+"/today");await p.waitForSelector(".wax-seal",{timeout:25000});await p.waitForTimeout(500);
  await p.addStyleTag({content:`:root,[data-theme],[data-mode],body{${(T[mode]+INK[mode]).replace(/;/g,"!important;")}!important}nextjs-portal{display:none}`+css+css2+more+scope(look+extra+(o.css??""))});
  await p.evaluate(html=>{const m=document.querySelector("#main");const seal=m.querySelector(".wax-seal");[...m.children].forEach(c=>c.style.display="none");const d=document.createElement("div");d.dataset.mock="";d.className="pg";d.style.minHeight=innerHeight-64+"px";d.innerHTML=html;m.append(d);d.querySelector(".slot").append(seal)},P[l](k,o));
  await p.waitForTimeout(250);await p.screenshot({path:out(name),clip:{x:262,y:56,width:w-262,height:H-56}});await p.close()}));
 await b.close()})();
