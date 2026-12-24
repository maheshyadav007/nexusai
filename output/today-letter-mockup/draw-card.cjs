// The letter card inside the whole app, in the app's own theme: nothing of the window is redrawn or recoloured.
//   APP=http://127.0.0.1:7050 node draw-card.cjs [name part]
const {chromium,APP,I,css2,out,S}=require("./draw.cjs"),{D,LINES,fill,clock,more}=require("./draw-day.cjs");
const f=n=>n.toFixed(1),TAU=Math.PI*2,V=(n,a)=>`rgb(var(--color-${n})${a?"/"+a:""})`;
const ring=(r,n=160)=>{let d="";for(let i=0;i<=n;i++){const a=i/n*TAU,q=r(a);d+=(i?"L":"M")+f(q*Math.cos(a))+" "+f(q*Math.sin(a))}return d};
const lining=(w,h,g=92)=>{let o="";const one=[0,1,2,3,4,5].map(i=>ring(a=>g*.3+g*.21*Math.sin(8*a+i/6*TAU))).concat([0,1,2].map(i=>ring(a=>g*.1+g*.05*Math.sin(8*a+i/3*TAU),100)));
 for(let y=0,r=0;y<h+g;y+=g*.5,r++)for(let x=(r%2)*g*.5;x<w+g;x+=g)o+=`<use href="#rs" x="${f(x)}" y="${f(y)}"/>`;return `<defs><g id="rs" fill="none" stroke-width=".7" stroke="var(--lnl)">${one.map(d=>`<path d="${d}"/>`).join("")}</g></defs>${o}`};
const row=([t,a])=>`<div class="row"><i></i><p>${t}</p><em>${a}</em></div>`;
const tl=(l,now,hot,N)=>{const n=l.filter(e=>e[0]>now),s=n.slice(0,N);return `<div class="tl">${s.map((e,i)=>`<time class="${hot&&!i?"hot":""}">${clock(e[0])}</time><span>${e[1]}</span>`).join("")}${n.length>N?`<div class="m">${n.length-N} more ${I("right",11,2)}</div>`:""}</div>`};
const page=(k,o)=>{const s=S[k],d=D[k],N=o.cp?2:3,w=o.w-261,cw=Math.min(760,w-96),l=(w-cw)/2,top=o.cp?46:84,fy=o.cp?120:214,ap=o.cp?230:420,seal=o.cp?78:104;
 return `<svg class="env2" width="${w}" height="${ap+40}" viewBox="0 0 ${w} ${ap+40}"><defs><clipPath id="fl"><path d="M0 0H${w}V${fy}L${w/2+28} ${ap}Q${w/2} ${ap+18} ${w/2-28} ${ap}L0 ${fy}Z"/></clipPath></defs><g clip-path="url(#fl)"><rect width="${w}" height="${ap+40}" fill="var(--lnb)"/>${lining(w,ap+40)}</g></svg>
 <div class="card" style="left:${l}px;width:${cw}px;top:${top}px"><h1>${s.h}</h1><p class="ld lt">${s.lead}</p>
 ${s.rows.length?`<h2>Needs you</h2>${LINES[k].map(row).join("")}${s.more?`<div class="mo2">${s.more} more ${I("right",11,2)}</div>`:""}`:""}
 <div class="cols"><div><h2>Your day</h2>${tl(d.you,d.now,1,N)}</div><div><h2>Posty’s day</h2>${tl(d.posty,d.now,0,N)}</div></div>
 <h2 class="thr">Through the day</h2><div class="tks">${D.busy.rep.map(([q,n,a,b])=>`<div class="tkn">${fill(q,a,b)}<div class="t">${n}<em>${a} of ${b}</em></div></div>`).join("")}</div>
 <div class="pf"><span class="lt">P.S. ${s.ps} <u>See them</u></span><span class="sgn">— Posty</span></div></div>
 <div class="slot" style="left:${l+cw-seal-(o.cp?40:56)}px;top:${top-seal*.42}px;width:${seal}px;height:${seal}px"></div>`};
const look=`
.env2{position:absolute;left:0;top:0}.card{position:absolute;border-radius:16px;background:${V("surface-raised")};padding:56px 56px 48px;min-height:calc(100% - 60px);box-shadow:0 0 0 1px ${V("ink-primary",".06")},0 1px 2px rgb(60 30 20/.06),0 18px 40px -18px rgb(60 30 20/.22)}
.card h1{font:400 40px/48px var(--font-newsreader);letter-spacing:-.015em}.ld{font-size:19px;line-height:30px;margin-top:8px;color:${V("ink-secondary")}}
.card h2{font:400 19px/28px var(--font-newsreader);margin:32px 0 6px}
.row{display:grid;grid-template-columns:18px 1fr auto;gap:14px;align-items:center;min-height:42px}.row i{width:17px;height:17px;border-radius:9px;border:1.300px solid ${V("line-strong")}}.row p{font-family:var(--type-family-letter);font-weight:300;font-size:17.500px;line-height:26px}.row em{font:400 13px/18px var(--font-inter);color:${V("ink-muted")}}
.mo2{margin:4px 0 0 32px;font-size:13px;color:${V("ink-muted")};display:flex;gap:6px;align-items:center}
.cols{display:grid;grid-template-columns:1fr 1fr;gap:48px}.tl{display:grid;grid-template-columns:60px 1fr;font-size:14px;line-height:32px}.tl time{color:${V("ink-muted")};font-variant-numeric:tabular-nums}.tl .hot{color:rgb(var(--color-time-now));font-weight:500}.tl .m{grid-column:2;font-size:13px;color:${V("ink-muted")};display:flex;gap:6px;align-items:center}
.card .tks{margin-top:10px}.pf{display:flex;justify-content:space-between;align-items:baseline;margin-top:30px;font-size:17px}.pf u{text-underline-offset:5px;text-decoration-thickness:1px;text-decoration-color:${V("ink-primary",".35")}}.sgn{font:italic 400 26px/32px var(--font-newsreader)}
.slot{position:absolute}.slot svg{width:100%!important;height:100%!important;display:block}`;
const CP=`.card{padding:30px 48px 24px;min-height:0}.card h1{font-size:32px;line-height:38px}.ld{font-size:17px;line-height:24px;margin-top:2px}.card h2{font-size:17px;line-height:24px;margin:20px 0 4px}.row{min-height:38px}.row p{font-size:16px;line-height:22px}.mo2{margin-top:0}.tl{line-height:25px}.thr{display:none}.card .tks{margin-top:18px;gap:28px}.tkn svg{width:32px;height:32px}.tkn .t{display:flex;gap:8px;align-items:baseline}.pf{margin-top:14px;font-size:16px}.sgn{font-size:22px;line-height:26px}`;
const LIN={blush:{light:["rgb(228 201 190)","rgb(163 88 68/.30)"],dark:["rgb(58 30 25)","rgb(236 170 140/.20)"]},red:{light:["rgb(132 34 26)","rgb(255 214 190/.42)"],dark:["rgb(84 24 20)","rgb(255 200 172/.26)"]}};
S.done={...S.normal,lead:"Nothing needs you today.",rows:[],more:0};D.done=D.normal;S.full={...S.busy,lead:"Twenty-three things need you today, two of them before noon.",more:19};LINES.full=LINES.busy.slice(0,4);D.full=D.busy;
const sets=[["normal","60-card-in-the-app.png",{}],["normal","61-card-red-lining.png",{lin:"red"}],["normal","62-card-dark.png",{dark:1}],["full","63-card-full-day-laptop.png",{cp:1,w:1366,h:768}]];
const scope=c=>c.replace(/(^|})([^{}]+){/g,(m,a,q)=>a+q.trim().split(",").map(x=>/\[data-mock\]|:root|\[data-/.test(x)?x:"[data-mock] "+x).join(",")+"{");
if(require.main===module)(async()=>{const b=await chromium.launch();
 await Promise.all(sets.filter(a=>a[1].includes(process.argv[2]??"")).map(async([k,name,o])=>{o={w:1280,h:1000,lin:"blush",...o};const mode=o.dark?"dark":"light",p=await b.newPage({viewport:{width:o.w,height:o.h},deviceScaleFactor:2,colorScheme:mode});p.on("pageerror",e=>console.log("page:",e.message));
  const json=(u,fn)=>p.route("**/api/queries/"+u,async r=>{try{const j=await(await r.fetch()).json();fn(j);await r.fulfill({json:j})}catch{/* the page closed first */}});
  await json("settings.get",j=>{j.theme="nexus-"+mode});await json("profile.get",j=>{j.name="Mahesh"});await json("today.view",j=>Object.assign(j,{prep_session:"s1",prep_text:"x",prep_at:"2026-12-24T02:35:00Z",prep_freshness:"fresh"}));
  await p.goto(APP+"/today");await p.waitForSelector(".wax-seal",{timeout:25000});await p.waitForTimeout(500);const[lb,ll]=LIN[o.lin][mode];
  await p.addStyleTag({content:`nextjs-portal{display:none}`+scope(css2+more+look+(o.cp?CP:""))+`[data-mock]{--lnb:${lb};--lnl:${ll}}`});
  await p.evaluate(html=>{const m=document.querySelector("#main"),seal=m.querySelector(".wax-seal");[...m.children].forEach(c=>c.style.display="none");const d=document.createElement("div");d.dataset.mock="";d.innerHTML=html;d.style.cssText="position:relative;overflow:hidden;min-height:"+(innerHeight-56)+"px";m.style.padding=0;m.append(d);d.querySelector(".slot").append(seal)},page(k,o));
  await p.waitForTimeout(250);await p.screenshot({path:out(name)});await p.close()}));
 // beside a page the app has today, untouched
 if(!process.argv[2]){const p=await b.newPage({viewport:{width:1280,height:1000},deviceScaleFactor:1.5,colorScheme:"light"});await p.goto(APP+"/agent/schedules");await p.waitForTimeout(2500);await p.addStyleTag({content:"nextjs-portal{display:none}"});await p.screenshot({path:process.env.NEXT_TO??"/dev/null"})}
 await b.close()})();
module.exports={lining};
