// "To do": Tasks and Reminders as one page. One drawing moved by R(t), so the pictures and the video are the
// same thing. Drawn on the real app with made-up data.   APP=http://127.0.0.1:5050 node draw.cjs [stills|video]
const path=require("path"),fs=require("fs"),{execFileSync}=require("child_process");
const {chromium}=require(path.join(__dirname,"../../frontend/node_modules/@playwright/test"));
const {ic,I,T,css,CUR}=require("./look.cjs");
Object.assign(ic,{check:'<path d="M5.500 12.500l4.300 4.300L18.500 8"/>',cal:'<rect x="4" y="5.500" width="16" height="14" rx="3"/><path d="M4 10h16M8.500 3.500v3.500M15.500 3.500v3.500"/>',rep:'<path d="M5 11V9.500a2.500 2.500 0 0 1 2.500-2.500H19M16.500 4.500 19 7l-2.500 2.500M19 13v1.500a2.500 2.500 0 0 1-2.500 2.500H5M7.500 19.500 5 17l2.500-2.500"/>',clock:'<circle cx="12" cy="12" r="8"/><path d="M12 7.500V12l3 2"/>'});
const APP=process.env.APP??"http://127.0.0.1:5050",out=n=>path.join(__dirname,n);
const css2=`
[data-mock]{position:relative;min-height:100%}
.x{position:absolute;left:var(--x);width:760px}
.fld{top:62px;height:42px;display:flex;align-items:center;gap:10px;padding:0 14px;border-radius:12px;background:rgb(var(--color-ink-primary)/.045);color:rgb(var(--color-ink-muted))}.fld i{font-style:normal;white-space:pre}.fld i.q{color:rgb(var(--color-ink-primary))}.fld i.q::after{content:'';display:inline-block;width:1.500px;height:17px;margin-left:1px;vertical-align:-3px;background:var(--ac)}.fld i b{font-weight:500;color:var(--ac)}.fld em{margin-left:auto;font:400 13px/18px var(--font-inter)}
.rul{top:146px;height:92px}.rul .tk{position:absolute;top:58px;width:1px;background:rgb(var(--color-ink-primary)/.5)}.rul .tk.p{background:rgb(var(--color-ink-primary)/.18)}.rul .dl{position:absolute;top:72px;text-align:center;font:400 12px/16px var(--font-inter);color:rgb(var(--color-ink-muted));font-variant-numeric:tabular-nums}.rul .dl.we{opacity:.62}.rul .dl.t{color:var(--ac);font-weight:500}.rul .now{position:absolute;top:57px;height:2px;background:var(--ac)}
.rul .hit{position:absolute;top:-6px;height:100px;border-radius:12px;background:rgb(var(--color-ink-primary)/.07)}
.m{position:absolute;width:9px;height:9px;border-radius:2.500px}
.h3{position:absolute;left:0;right:0;font:400 21px/28px var(--font-newsreader);letter-spacing:-.005em;display:flex;justify-content:space-between;align-items:baseline}.h3 em{font:400 13px/18px var(--font-inter);color:rgb(var(--color-ink-muted));display:flex;gap:6px;align-items:center;font-variant-numeric:tabular-nums}
.r{position:absolute;left:14px;right:0;border-radius:12px;overflow:hidden}.r.on{background:rgb(var(--color-ink-primary)/.055)}.r.op{background:rgb(var(--color-surface-raised));box-shadow:0 0 0 1px rgb(var(--color-ink-primary)/.08),0 2px 4px rgb(20 16 12/.04),0 18px 36px -18px rgb(20 16 12/.28);z-index:5}.r.fly{z-index:20;background:rgb(var(--color-surface-raised));box-shadow:0 0 0 1px rgb(var(--color-ink-primary)/.09),0 18px 32px -14px rgb(20 16 12/.35)}
.ln{display:grid;grid-template-columns:32px minmax(0,1fr) 196px 88px;align-items:center;height:40px;padding:0 14px 0 12px}
.ck{width:18px;height:18px;border-radius:99px;box-shadow:inset 0 0 0 1.500px rgb(var(--color-ink-primary)/.38);display:grid;place-items:center;color:rgb(var(--color-surface-page))}.ck svg{opacity:0}.sug .ck{box-shadow:none;border:1.500px dashed rgb(var(--color-ink-primary)/.45)}.dn .ck{background:rgb(var(--color-ink-primary));box-shadow:none}.dn .ck svg{opacity:1}.r.on:not(.dn) .ck{box-shadow:inset 0 0 0 1.500px rgb(var(--color-ink-primary)/.75)}.sug.on .ck{box-shadow:none!important;border-color:rgb(var(--color-ink-primary)/.8)}
.nm{white-space:nowrap;overflow:hidden;text-overflow:ellipsis;padding-right:16px}.nm b{font-weight:400;background:linear-gradient(currentColor,currentColor) 0 56%/var(--st,0%) 1.200px no-repeat}.dn .nm b{color:rgb(var(--color-ink-muted))}.nm s{text-decoration:none;margin-left:12px;color:rgb(var(--color-ink-muted))}
.fr{position:relative;height:20px;font-size:13px;color:rgb(var(--color-ink-muted));white-space:nowrap}.fr span{position:absolute;inset:0;display:flex;align-items:center;gap:8px}.wh{text-align:right;font-size:13px;color:rgb(var(--color-ink-muted));font-variant-numeric:tabular-nums;white-space:nowrap;display:flex;justify-content:flex-end;align-items:center;gap:7px}.wh.late{color:var(--late);font-weight:500}.wh.nx{color:var(--ac);font-weight:500}
.bd{padding:2px 24px 20px 44px}.qt{font:400 16px/25px var(--font-newsreader);color:rgb(var(--color-ink-primary));max-width:560px}.by{margin-top:4px;font-size:13px;display:flex;gap:8px;align-items:center;color:rgb(var(--color-ink-muted))}
.fa{display:grid;grid-template-columns:76px 1fr;margin-top:16px;line-height:30px}.fa span{color:rgb(var(--color-ink-muted))}.fa i{font-style:normal}.fa i.ed{margin:0 -8px;padding:4px 8px;border-radius:8px;background:rgb(var(--color-ink-primary)/.06)}
.ps{margin-top:14px;display:flex;gap:22px;font-weight:500}.ps span{display:flex;gap:8px;align-items:center}.ps svg{color:rgb(var(--color-ink-muted))}
.mn{position:absolute;z-index:50;width:236px;padding:4px;border-radius:12px;background:rgb(var(--color-surface-raised));box-shadow:0 0 0 1px rgb(var(--color-ink-primary)/.09),0 2px 4px rgb(20 16 12/.05),0 16px 32px -12px rgb(20 16 12/.24)}.mi{display:flex;align-items:center;gap:12px;height:36px;padding:0 12px;border-radius:8px;white-space:nowrap}.mi svg{color:rgb(var(--color-ink-secondary))}.mi b{flex:1;font-weight:400}.mi em{font:400 13px/18px var(--font-inter);color:rgb(var(--color-ink-muted))}.mi.hi{background:rgb(var(--color-ink-primary)/.07)}.sep{height:1px;margin:4px 0;background:rgb(var(--color-line-subtle))}.dg,.dg svg{color:var(--dg)!important}
.no{position:absolute;left:26px;color:rgb(var(--color-ink-muted))}
.ts{position:fixed;z-index:60;left:calc(50% + 120px);bottom:28px;transform:translateX(-50%);display:flex;gap:18px;padding:10px 16px;border-radius:12px;background:rgb(var(--color-ink-primary));color:rgb(var(--color-surface-page));font-size:13px}.ts b{font-weight:600}
.sg{position:relative}.cur{position:absolute;z-index:99;filter:drop-shadow(0 1px 1.500px rgb(0 0 0/.35))}.r.fly .fr,.r.fly .wh,.r.fly s{display:none}.r.fly .ln{grid-template-columns:32px 1fr}.mo{position:absolute;left:26px;display:flex;gap:6px;align-items:center;font-size:13px;color:rgb(var(--color-ink-muted))}.pn{position:absolute;font:400 11px/12px var(--font-inter);color:rgb(var(--color-ink-muted));text-align:center}`;
// id: name, quiet words, from, place in the by-person view, day (0 = Mon 21), when, kind
const K={rec:["Send the November receipts","waiting 9 days","mail:Omar Haddad","mail:Mail",1,"Tue","late"],bud:["Send Ravi the revised budget","waiting 3 days","mail:Ravi Shankar","mail:Mail",3,"",""],plan:["Share the A12 test plan","Posty’s notes ready","room:Ana in plm-core","room:plm-core",3,"",""],
 cal:["Call Meera about the delivery date","","","",3,"2:30 PM","nx"],wat:["Water the plants","","","",3,"6:00 PM","rep"],
 pil:["Confirm the pilot date","","room:Ana in pilot-planning","room:pilot-planning",null,"Mon","sug"],vis:["Sign the visitor form","","mail:Omar Haddad","mail:Mail",null,"6 Jan","sug"],
 ven:["Review the vendor comparison","","mail:Ravi Shankar","mail:Mail",7,"Mon",""],neu:["Book the lift inspection","","","",8,"Tue 3:00 PM",""],the:["Book the thermal chamber","","room:Jin in pilot-planning","room:pilot-planning",9,"Wed",""],lab:["Renew the lab booking","","mail:Lena Vogt","mail:Mail",13,"3 Jan",""],
 b1:["Reply to Acme about invoice 2291","waiting 5 days","mail:Acme Billing","",2,"Wed","late"],b2:["Send the minutes of the joint supplier quality and delivery review for connector A12","","mail:Venkatasubramanian Krishnamurthy","",3,"",""],b3:["Approve the travel request","","mail:Priya Nair","",3,"",""],b4:["Update the release notes","Posty’s notes ready","room:Priya in release-4.2","",3,"",""],b5:["Stand-up","","","",3,"4:00 PM",""],b6:["a","","","",3,"",""],b7:["b","","","",3,"",""],b8:["c","","","",3,"",""],b9:["d","","","",3,"",""],
 tid:["Tidy the shared folder","","","",null,"",""],saf:["Read the new safety guide","","mail:Lena Vogt","mail:Mail",null,"",""]};
const fr=v=>{if(!v)return"";const[i,w]=v.split(/:(.*)/);return I(i,15)+w};
const row=id=>{const[n,q,f,p,,w,k]=K[id];return `<div class="r ${k==="sug"?"sug":""}" data-r="${id}"><div class="ln"><span class="ck">${I("check",13,2.4)}</span><span class="nm"><b>${n}</b>${q?`<s>${q}</s>`:""}</span><span class="fr"><span class="a">${fr(f)}</span><span class="b">${fr(p)}</span></span><span class="wh ${k}">${k==="rep"?I("rep",14):""}<u style="text-decoration:none">${w}</u></span></div>${id==="bud"?`<div class="bd"><p class="qt">Could you send me the revised budget before the review? The travel line still looks too low.</p><p class="by">${I("mail",15)}Ravi Shankar, Mon 4:12 PM</p><div class="fa"><span>When</span><div><i class="wn">Today</i></div><span>Asked by</span><div>Ravi Shankar</div><span>Notes</span><div>Use the November figures</div></div><div class="ps"><span>${I("ask",16)}Do it for me</span></div></div>`:""}</div>`};
const DAYS=["Mon 21","Tue 22","Wed 23","Today","Fri 25","Sat 26","Sun 27","Mon 28","Tue 29","Wed 30","Thu 31","Fri 1","Sat 2","Sun 3"];
const CW=760/14;
const ruler=DAYS.map((d,i)=>`<i class="tk ${i<3?"p":""}" style="left:${i*CW}px;height:${i%7?7:12}px"></i><span class="dl ${i===3?"t":/Sa|Su/.test(d)?"we":""}" style="left:${i*CW}px;width:${CW}px">${d}</span>`).join("")+`<i class="tk" style="left:759px;height:12px"></i><i class="now" style="left:${3*CW}px;width:${CW}px"></i>`;
const past=[[0,"d"],[0,"d"],[1,"d"],[2,"d"],[2,"d"],[2,"d"],[3,"d"],[3,"d"]].map(([d],i)=>["p"+i,d]);
const HEADS=["Today","Suggested","Later","No date","Omar Haddad","Ravi Shankar","Ana Kim","Jin Park","Lena Vogt","You"];
const html=`<div class="hd"><h1>To do</h1><div class="hr"><div class="sg"><b class="s" id="vd">Day</b><b id="vp">People</b></div></div></div>
<div class="x fld">${I("plus",16)}<i>Add</i><em></em></div>
<div class="x rul"><div class="hit"></div>${ruler}${[...past.map(p=>p[0]),...Object.keys(K)].map(k=>`<i class="m" data-m="${k}"></i>`).join("")}</div>
<div class="x" id="ls" style="top:262px">${HEADS.map(h=>`<div class="h3" data-h="${h}"><span>${h}</span><em></em></div>`).join("")}${Object.keys(K).map(row).join("")}<p class="no"></p></div>
<div id="pop"></div><div class="ts"><span></span><b>Undo</b></div>${CUR}`;
const L=["bud","plan","cal","wat"];
// Each state is a whole page; time glides from one to the next.
const S={
 day:{s:[["Today",["rec",...L],"2 done"],["Suggested",["pil","vis"]],["Later",["ven","the","lab"]],["No date",["tid","saf"]]]},
 add:{s:[["Today",["rec",...L],"2 done"],["Suggested",["pil","vis"]],["Later",["ven","neu","the","lab"]],["No date",["tid","saf"]]]},
 fin:{s:[["Today",["rec","bud","cal","wat"],"3 done"],["Suggested",["pil","vis"]],["Later",["ven","neu","the","lab"]],["No date",["tid","saf"]]],done:["plan"]},
 mov:{s:[["Today",["bud","cal","wat"],"3 done"],["Suggested",["pil","vis"]],["Later",["ven","rec","neu","the","lab"]],["No date",["tid","saf"]]],done:["plan"],day:{rec:7},when:{rec:"Mon"}},
 opn:{s:[["Today",["bud","cal","wat"],"3 done"],["Suggested",["pil","vis"]],["Later",["ven","rec","neu","the","lab"]],["No date",["tid","saf"]]],done:["plan"],day:{rec:7},when:{rec:"Mon"},open:"bud"},
 open:{s:[["Today",["rec",...L],"2 done"],["Suggested",["pil","vis"]],["Later",["ven","the","lab"]],["No date",["tid","saf"]]],open:"bud"},
 ppl:{p:1,s:[["Omar Haddad",["rec","vis"],"waiting 9 days"],["Ravi Shankar",["bud","ven"],"waiting 3 days"],["Ana Kim",["plan","pil"],"waiting 2 days"],["Jin Park",["the"],"waiting 1 day"],["Lena Vogt",["lab","saf"],"waiting 1 day"],["You",["cal","wat","tid"]]]},
 ppv:{p:1,s:[["Omar Haddad",["rec","vis"],"waiting 9 days"],["Ravi Shankar",["bud","ven"],"waiting 3 days"],["Ana Kim",["pil"],"waiting 2 days"],["Jin Park",["the"],"waiting 1 day"],["Lena Vogt",["lab","saf"],"waiting 1 day"],["You",["cal","wat","neu","tid"]]],done:["plan"],day:{rec:7},when:{rec:"Mon"}},
 busy:{s:[["Today",["rec","b1","bud","b2","b4","plan","b3","cal"],"2 done",6],["Suggested",["pil","vis"],"",4],["Later",["ven","the","lab"],"",11]],more:["b5","wat","b6","b7","b8","b9"]},
 quiet:{s:[["Today",[],"5 done"],["Later",["ven","lab"]]],no:"All done for today",done:["bud","plan","cal"],hide:["rec","wat","the","pil"]},
 empty:{s:[["Today",[]]],no:"Nothing to do",hide:"all"}};
const TL=[[0,"day"],[3.05,"add",.6],[5.15,"fin",.5],[7.75,"mov",.55],[9.3,"opn",.42],[11.9,"mov",.35],[12.75,"ppv",.8]];
const inPage=([html,dk,K,S,TL,past,CW,menus])=>{
 const m=document.querySelector("#main");[...m.children].forEach(c=>c.style.display="none");const d=document.createElement("div");d.dataset.mock="";if(dk)d.dataset.dk="";d.className="pg";d.style.padding=0;d.innerHTML=html;m.append(d);
 // The sidebar as it would be: one line for both.
 document.querySelectorAll("nav a").forEach(a=>{if(/reminders/.test(a.getAttribute("href")))a.style.display="none";if(/planner\/tasks/.test(a.getAttribute("href"))){const w=document.createTreeWalker(a,4);let n;while(n=w.nextNode())if(n.nodeValue.trim()==="Tasks")n.nodeValue="To do"}});
 const $=q=>d.querySelector(q),W=m.clientWidth,X=Math.max(24,Math.round((W-760)/2));d.style.setProperty("--x",X+"px");
 const cl=v=>Math.min(1,Math.max(0,v)),E=v=>1-Math.pow(1-cl(v),4),IO=v=>{v=cl(v);return v<.5?4*v*v*v:1-Math.pow(-2*v+2,3)/2},mix=(a,b,k)=>a+(b-a)*k,seg=(t,a,l)=>cl((t-a)/l);
 const OH=$('[data-r="bud"] .ln').offsetHeight+$('[data-r="bud"] .bd').offsetHeight;
 const lay=n=>{const s=S[n],r={},h={},mk={};let y=0;for(const[t,ids,e,mo]of s.s){h[t]={y,e:e??""};y+=34;if(!ids.length&&s.no){r._no=y+6;y+=40}for(const id of ids){const H=s.open===id?OH:40;r[id]={y,H,o:1};y+=H+(s.open===id?6:0)}if(mo){(r._mo??=[]).push([y,mo]);y+=34}y+=26}
  const col={};const put=(id,day,c)=>{col[day]=(col[day]??0);mk[id]={x:(day+.5)*CW-4.5,y:44-col[day]*13,c,o:1};col[day]++};
  if(s.hide!=="all")past.forEach(([id,day])=>put(id,day,"d"));
  for(const id of s.done??[])if(K[id][4]!=null)put(id,3,"d");
  for(const id in K){const day=s.day?.[id]??K[id][4];if(day==null||!r[id]&&!s.more?.includes(id))continue;put(id,day,s.day?.[id]?"o":K[id][6]==="late"?"l":K[id][6]==="nx"?"n":"o")}
  const pl=[];for(const day in col)if(col[day]>6){pl.push([+day,col[day]-5]);for(const id in mk)if(Math.abs(mk[id].x-((+day+.5)*CW-4.5))<1&&mk[id].y<44-4*13)delete mk[id]}return{r,h,mk,s,H:y,pl}};
 const C={};for(const n in S)C[n]=lay(n);
 const css=getComputedStyle(d),col={d:[.24,"ink"],o:[1,"ink"],l:[1,"late"],n:[1,"ac"]};
 const tint=(e,c)=>{const ink="rgb(var(--color-ink-primary)";e.style.background=c==="l"?"transparent":c==="n"?"var(--ac)":ink+(c==="d"?"/.24)":")");e.style.boxShadow=c==="l"?"inset 0 0 0 2px var(--late)":"none"};
 const at=(id,n="day")=>C[n].r[id].y+262+20,rx=X+14;
 const pts=[[0,[W-120,560]],[.6,[W-120,560]],[1,[X+150,84]],[3.5,[X+150,84]],[4,[rx+21,at("plan","add")]],[4.75,[rx+21,at("plan","add")]],[6,[rx+150,at("rec","fin")]],[6.5,[rx+150,at("rec","fin")]],[7.4,[X+7.5*CW+4,146+52]],[7.9,[X+7.5*CW+4,146+52]],[8.9,[rx+150,at("bud","mov")]],[11.6,[rx+150,at("bud","mov")]],[12.5,[W-54,30]],[15,[W-54,30]]];
 const word="Book the lift inspection Tue 3pm",cut=word.indexOf(" Tue");
 window.R=(t,o={})=>{
  let a=C.day,b=C.day,k=1,bn="day";if(o.state){a=b=C[o.state];bn=o.state}else for(const[s,n,l]of TL)if(t>=s){a=b;b=C[n];bn=n;k=l?IO((t-s)/l):1}
  const ppl=mix(a.s.p??0,b.s.p??0,k);
  d.style.height=Math.max(m.clientHeight,262+b.H+20)+"px";
  // The line for adding.
  const q=$(".fld i"),n=o.query!=null?word.length:Math.floor(seg(t,1.1,1.35)*word.length+.001),ty=(o.query!=null||(!o.state&&t>1.02&&t<3.05));q.className=ty?"q":"";q.innerHTML=ty?(n>cut+3?word.slice(0,cut)+" <b>"+word.slice(cut+1,n)+"</b>":word.slice(0,n)):"Add";
  $(".fld em").textContent=ty&&n>cut+3?(n>=word.length-1?"Tue 29 Dec, 3:00 PM":"Tue 29 Dec"):"";
  const ghost=ty&&n>cut+3;
  d.querySelectorAll(".h3").forEach(h=>{const x=h.dataset.h,p=a.h[x],z=b.h[x];const op=p&&z?1:z?cl(k*2-1):p?1-cl(k*2):0;h.style.opacity=op;h.style.display=op?"":"none";const y=p&&z?mix(p.y,z.y,k):(z??p)?.y??0;h.style.top=y+"px";h.querySelector("em").innerHTML=(z??p)?.e?((z??p).e+(x==="Today"?' <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.500 6l6 6-6 6"/></svg>':"")):""});
  d.querySelectorAll(".mo,.pn").forEach(e=>e.remove());if(k===1){for(const[y,n]of b.r._mo??[])$("#ls").insertAdjacentHTML("beforeend",`<div class="mo" style="top:${y+6}px">${n} more <svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M9.500 6l6 6-6 6"/></svg></div>`)
  for(const[g,n]of b.pl)$(".rul").insertAdjacentHTML("beforeend",`<span class="pn" style="left:${g*CW}px;width:${CW}px;top:${44-5*13-2}px">+${n}</span>`)}
  const no=$(".no");no.textContent=b.s.no??"";no.style.top=(b.r._no??0)+"px";
  const tick=o.state?0:seg(t,4.45,.16),strike=o.state?0:E(seg(t,4.52,.38));
  for(const id in K){const e=$(`[data-r="${id}"]`),p=a.r[id],z=b.r[id];let y,H,op;
   if(p&&z){y=mix(p.y,z.y,k);H=mix(p.H,z.H,k);op=1}else if(z){y=z.y-(1-k)*10;H=40;op=cl(k*1.6-.6)}else if(p){y=p.y;H=mix(40,0,k);op=1-cl(k*1.6)}else{e.style.display="none";continue}
   e.style.display="";e.style.top=y+"px";e.style.height=H+"px";e.style.opacity=op;e.style.transform="";e.classList.remove("fly");
   e.classList.toggle("on",!!o.hover&&o.hover===id);e.classList.toggle("op",H>44);
   e.querySelector(".a").style.opacity=1-ppl;e.querySelector(".b").style.opacity=ppl;const sq=e.querySelector("s");if(sq&&/^waiting/.test(sq.textContent))sq.style.opacity=1-ppl;
   const w=e.querySelector(".wh"),mv=(b.s.when??{})[id];if(id==="rec"){w.className="wh "+(mv?"":"late");w.querySelector("u").textContent=mv??K[id][5]}
   if(id==="bud"&&bn==="ppl")w.querySelector("u").textContent="Today";else if(ppl>.5&&K[id][4]===3&&!K[id][5])w.querySelector("u").textContent="Today";else if(id!=="rec")w.querySelector("u").textContent=K[id][5];
   if(id==="plan"){e.classList.toggle("dn",tick>.5);e.querySelector("b").style.setProperty("--st",strike*100+"%");e.querySelector(".ck").style.transform=`scale(${1+Math.sin(tick*Math.PI)*.18})`}
   if(id==="bud"){e.querySelector(".bd").style.opacity=cl((H-90)/(OH-90))}}
  for(const e of d.querySelectorAll(".m")){const id=e.dataset.m;let p=a.mk[id],z=b.mk[id],op=z?1:0;if(id==="neu"&&ghost){p=z=C.add.mk.neu;op=E(seg(o.query!=null?9:t,2.1,.3))*.45;if(o.query!=null)op=.45}
   if(!p&&!z){e.style.opacity=0;continue}p??=z;if(!z){z=p;op=1-k}else if(!a.mk[id]&&id!=="neu")op=k;e.style.opacity=op;e.style.left=mix(p.x,z.x,k)+"px";e.style.top=mix(p.y,z.y,k)-(p.x!==z.x?Math.sin(k*Math.PI)*8:0)+"px";tint(e,k>.5?z.c:p.c)}
  // Pointer.
  const cur=$(".cur");let u=pts[0],v=pts[0];for(let i=1;i<pts.length;i++)if(pts[i][0]>=t){u=pts[i-1];v=pts[i];break}else u=v=pts[i];const f=IO(v[0]===u[0]?1:(t-u[0])/(v[0]-u[0]));let cx=mix(u[1][0],v[1][0],f),cy=mix(u[1][1],v[1][1],f);
  // A row carried to a day.
  const hit=$(".hit"),drag=!o.state&&t>6.45&&t<7.75;hit.style.opacity=0;
  if(o.drag){cx=X+7.5*CW+4;cy=198}
  if(drag||o.drag){const e=$('[data-r="rec"]'),g=o.drag?1:E(seg(t,6.45,.25));e.classList.add("fly");e.classList.remove("on");const y0=a.r.rec.y;e.style.transform=`translate(${cx-rx-150}px,${cy-262-y0-20+g*30}px)`;e.style.height="40px";e.style.right="auto";e.style.width=mix(746,284,g)+"px";
   const day=Math.floor((cx-X)/CW);if(cy<250&&cy>130){hit.style.opacity=1;hit.style.left=day*CW+"px";hit.style.width=CW+"px"}}else{const e=$('[data-r="rec"]');e.style.right="";e.style.width="";if(!o.state&&t>=7.75&&t<8.3){const g=1-k;e.style.transform=`translate(${(X+7.5*CW+4-rx-150)*g}px,${(198-262-a.r.rec.y-20+30)*g}px)`;e.style.right="auto";e.style.width=mix(746,284,g)+"px";e.style.zIndex=20;if(g>.35)e.classList.add("fly")}else e.style.zIndex=""}
  if(!o.state&&!drag){const over=t>4&&t<4.9?"plan":t>6&&t<6.45?"rec":t>8.8&&t<9.3?"bud":null;if(over)$(`[data-r="${over}"]`).classList.add("on")}
  const ts=$(".ts"),to=o.state||o.drag?0:Math.max(E(seg(t,5.15,.25))*(1-seg(t,6.2,.2)),E(seg(t,7.85,.25))*(1-seg(t,9,.2)));ts.style.opacity=to;ts.style.display=to?"":"none";ts.firstElementChild.textContent=t<7?"Done":"Moved to Monday";
  $("#vd").className=(o.state?b.s.p:t>12.7)?"":"s";$("#vp").className=(o.state?b.s.p:t>12.7)?"s":"";
  const pop=$("#pop");pop.innerHTML="";const wn=$(".wn");wn.className="wn";
  if(o.menu){const y=at(o.menu,o.state)+6;pop.innerHTML=/sug/.test(K[o.menu][6])?menus.sug:menus.row;pop.firstChild.style.left=rx+208+"px";pop.firstChild.style.top=y+"px";cx=rx+200;cy=y-6}
  if(o.when){wn.classList.add("ed");const r=wn.getBoundingClientRect(),q=d.getBoundingClientRect();pop.innerHTML=menus.when;pop.firstChild.style.left=r.left-q.left+"px";pop.firstChild.style.top=r.bottom-q.top+6+"px";cx=r.left-q.left+30;cy=r.top-q.top+14}
  cur.style.left=cx+"px";cur.style.top=cy+"px";const pr=[1.03,4.45,9.28,11.88,12.7].some(x=>t>x-.05&&t<x+.1)?.86:1;cur.style.transform=`scale(${pr})`;cur.style.opacity=o.state&&!o.menu&&!o.when&&!o.cur&&!o.drag?0:1;
 };R(0)};
const mi=(i,l,c="",e="")=>`<div class="mi ${c}">${I(i)}<b>${l}</b>${e}</div>`;
const menus={row:`<div class="mn">${mi("check","Done","hi")}${mi("cal","Move to",``,I("right",12,2))}${mi("ask","Do it for me")}${mi("mail","Show the mail")}<div class="sep"></div>${mi("trash","Remove","dg")}</div>`,
 sug:`<div class="mn">${mi("check","Keep","hi")}${mi("cal","Keep for","",I("right",12,2))}${mi("room","Show the message")}<div class="sep"></div>${mi("x","Dismiss")}</div>`,
 when:`<div class="mn">${[["Today","Thu"],["Tomorrow","Fri"],["Next week","Thu 31"],["No date",""]].map(([l,e],i)=>`<div class="mi ${i===1?"hi":""}"><b>${l}</b><em>${e}</em>${i===0?I("check",14,2):""}</div>`).join("")}<div class="sep"></div>${mi("cal","Pick a day")}${mi("clock","Add a time")}${mi("rep","Repeat")}</div>`};
module.exports={chromium,APP,I,T,css,css2,CUR,DAYS,CW,ruler,out};
if(require.main===module)(async()=>{const what=process.argv[2]??"all",b=await chromium.launch();
 const open=async(mode,w,h,dpr)=>{const p=await b.newPage({viewport:{width:w,height:h},deviceScaleFactor:dpr,colorScheme:mode});await p.route("**/api/queries/settings.get",async r=>{const x=await r.fetch();const j=await x.json();j.theme="nexus-"+mode;await r.fulfill({json:j})});
  p.on("pageerror",e=>console.log("page:",e.message));
  await p.goto(APP+"/planner/tasks");await p.waitForSelector("#main");await p.waitForTimeout(2500);await p.addStyleTag({content:`:root,[data-theme],[data-mode],body{${T[mode].replace(/;/g,"!important;")}!important}`+css+css2});await p.evaluate(inPage,[html,mode==="dark",K,S,TL,past,CW,menus]);await p.waitForTimeout(200);return p};
 const snap=async(p,n,t,o,clip)=>{await p.evaluate(([t,o])=>R(t,o),[t,o]);await p.screenshot({path:out(n),...(clip?{clip}:{})})};
 const pane={x:262,y:56,width:1018,height:1010};
 if(what!=="video")await Promise.all([(async()=>{const p=await open("light",1280,1066,2);
   await snap(p,"1-day.png",0,{state:"day",hover:"bud",cur:0});await snap(p,"2-opened.png",0,{state:"open"},{...pane,height:760});await snap(p,"3-change-when.png",0,{state:"open",when:1},{...pane,height:860});await snap(p,"5-right-click.png",0,{state:"day",hover:"bud",menu:"bud"},{...pane,height:700});await snap(p,"5b-suggestion.png",0,{state:"day",hover:"pil",menu:"pil"},{...pane,height:800});await snap(p,"6-drag-to-a-day.png",0,{state:"day",drag:1},{...pane,height:640})})(),
  (async()=>{const p=await open("light",1280,1066,2);await snap(p,"4-adding.png",0,{state:"day",query:1},{...pane,height:560});await snap(p,"7-people.png",0,{state:"ppl"});await snap(p,"8-quiet-day.png",0,{state:"quiet"},{...pane,height:560});await snap(p,"8b-busy-day.png",0,{state:"busy"});await snap(p,"9-empty.png",0,{state:"empty"},{...pane,height:400})})(),
  (async()=>{const p=await open("dark",1280,1066,2);await snap(p,"10-dark.png",0,{state:"open"})})()]);
 if(what!=="stills"){const FPS=30,N=Math.round(14.8*FPS),D=fs.mkdtempSync(path.join(require("os").tmpdir(),"todo-")),W=5;
  await Promise.all(Array.from({length:W},async(_,w)=>{const p=await open("light",1280,1066,1.25);for(let i=w;i<N;i+=W){await p.evaluate(t=>R(t),i/FPS);await p.screenshot({path:path.join(D,String(i).padStart(4,"0")+".jpg"),type:"jpeg",quality:94,clip:{...pane,height:1000}})}}));
  execFileSync("ffmpeg",["-y","-loglevel","error","-framerate",String(FPS),"-i",path.join(D,"%04d.jpg"),"-vf","scale=1272:1250","-c:v","libx264","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",out("11-moving.mp4")]);fs.rmSync(D,{recursive:true})}
 await b.close()})();
