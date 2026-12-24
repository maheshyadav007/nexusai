// "Pages": the newest files stand as their own pages, older ones are lines. One drawing, moved by R(t),
// so the pictures and the video are the same thing.   node draw-pages.cjs [stills|video]
const path=require("path"),fs=require("fs"),{execFileSync}=require("child_process");
const {chromium,APP,I,T,css,CUR}=require("./draw.cjs");
const out=n=>path.join(__dirname,n);
const css2=`
[data-mock]{position:relative;height:100%;overflow:hidden}
.L{position:absolute;inset:0}.x{position:absolute;left:var(--x);width:760px}
.fld{top:62px;height:42px;display:flex;align-items:center;gap:10px;padding:0 14px;border-radius:12px;background:rgb(var(--color-ink-primary)/.045);color:rgb(var(--color-ink-muted))}.fld i{font-style:normal;flex:1}.fld i.q{color:rgb(var(--color-ink-primary))}.fld i.q::after{content:'';display:inline-block;width:1.5px;height:17px;margin-left:1px;vertical-align:-3px;background:var(--ac)}
.h3{font:400 21px/28px var(--font-newsreader);letter-spacing:-.005em}
.r{display:grid;grid-template-columns:minmax(0,1fr) 196px 44px 72px;align-items:center;height:38px;margin-left:14px;padding:0 14px;border-radius:11px}.r.on{background:rgb(var(--color-ink-primary)/.055)}
.r .w{font-size:14px}.sec{margin-top:26px}.sec .h3{margin-bottom:5px}.mo{height:32px;display:flex;align-items:center;gap:6px;padding-left:28px;font-size:13px;color:rgb(var(--color-ink-muted))}
.st{display:grid;grid-template-columns:repeat(4,1fr);gap:20px;padding:12px 14px 0 28px;align-items:end}.cd>p{margin-top:12px;font-size:13px;line-height:18px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis}.cd>p+p{margin-top:1px;display:flex;align-items:center;gap:6px;font-size:12px;line-height:17px;color:rgb(var(--color-ink-muted))}
.pp{position:relative;overflow:hidden;background:#fff;border-radius:4px;box-shadow:0 0 0 1px rgb(20 16 12/.09),0 1px 2px rgb(20 16 12/.08),0 10px 20px -10px rgb(20 16 12/.22)}[data-dk] .pp{box-shadow:0 0 0 1px rgb(255 255 255/.1),0 12px 24px -10px rgb(0 0 0/.8);filter:brightness(.94)}
.pp>div,.gr>div{position:absolute;left:0;top:0;transform-origin:0 0;color:#1b1b1b}
.A4{width:640px;height:905px;box-sizing:border-box;padding:58px 62px;font:400 14.5px/22.5px Georgia,serif;background:#fff}.A4 h4{font:400 26px/32px Georgia,serif;margin-bottom:12px}.A4 h5{font:700 15px/22px Georgia,serif;margin:15px 0 2px}.A4 mark,.sl mark{background:transparent;color:inherit;border-radius:3px;padding:2px 1px;-webkit-box-decoration-break:clone}.mk mark{background:rgb(236 160 134/.55)!important}
.A4 table,.xl table{border-collapse:collapse;width:100%}.A4 td{padding:9px 0;border-bottom:1px solid #ddd}.A4 td:last-child{text-align:right}
.sig{display:flex;gap:60px;margin-top:44px;font-size:12px;color:#666}.sig b{display:block;font:italic 400 25px/34px "Snell Roundhand",cursive;color:#223a78;border-bottom:1px solid #999;width:190px;margin-bottom:4px}
.sans{font-family:Helvetica,Arial,sans-serif!important}.sans h4,.sans h5{font-family:Helvetica,Arial,sans-serif!important;font-weight:600!important}
.xl{width:640px;height:470px;background:#fff;font:400 17px/24px Helvetica,Arial,sans-serif}.xl td{border:1px solid #e2e2e2;padding:7px 12px;text-align:right;height:38px;box-sizing:border-box}.xl td:first-child{text-align:left}.xl tr:first-child td{font-weight:600;background:#f3f3f1}
.sl{width:640px;height:360px;background:#fff;box-sizing:border-box;padding:52px 56px;font:400 21px/34px Helvetica,Arial,sans-serif}.sl h4{font:600 42px/48px Helvetica,Arial,sans-serif;margin-bottom:18px}
.s3{display:grid;grid-template-columns:repeat(3,1fr);gap:20px;padding:22px 14px 14px 28px}
.gr{position:absolute;overflow:hidden;background:#fff;z-index:20}
.pk2{position:absolute;z-index:30}
.op2 h2{font:400 28px/34px var(--font-newsreader);letter-spacing:-.012em}.op2 .fa{margin-top:8px}
.cur{z-index:90!important}`;
const S={sig:'<div class="sig"><div><b>Meera Iyer</b>For the Supplier</div><div><b>A. Rao</b>For the Customer</div></div>'};
const P={
 sup:[640,905,`<div class="A4"><h4>Supplier Agreement</h4><p>Between Corvex Components (the Supplier) and the Customer, dated 21 December 2026.</p><h5>1. Term</h5><p>This agreement starts on 1 January 2027 and runs for 24 months. It renews for 12 months unless either side ends it in writing.</p><h5>2. Orders</h5><p>The Customer orders in writing. The Supplier confirms each order within two working days.</p><h5>3. Delivery</h5><p>Parts are delivered within 15 working days of a confirmed order. Late delivery is credited at 2% of the order for each full week.</p><h5>4. Price</h5><p>The Supplier <mark>may raise prices by up to 4% a year</mark> after the first 12 months, and must give the Customer 60 days’ notice in writing.</p><h5>5. Payment</h5><p>Invoices are paid within 45 days of the invoice date. Interest on late payment is 1% a month.</p>${S.sig}</div>`],
 bud:[640,470,`<div class="xl"><table>${[["Item","Dec","Jan","Feb"],["Test lab","42,000","45,000","45,000"],["Travel","18,000","12,000","9,000"],["Tools","9,500","9,500","9,500"],["Fixtures","18,400","6,000","6,000"],["Calibration","6,250","6,250","6,250"],["Training","0","14,000","4,000"],["Spares","7,300","7,300","7,300"],["Total","101,450","100,050","87,050"],["","","",""],["","","",""],["","","",""]].map(r=>`<tr>${r.map(c=>`<td>${c}</td>`).join("")}</tr>`).join("")}</table></div>`],
 lab:[640,455,`<svg width="640" height="455" viewBox="0 0 900 640" fill="none" stroke="#333" stroke-width="6" style="display:block;background:#fff"><path d="M80 80H820V560H520M420 560H80V80M420 80V300M420 400V560M420 340H820M600 340V420M600 480V560M80 330H200M280 330H420"/><path stroke-width="2.500" d="M110 110h120v60H110zM250 110h120v60H250zM110 480h120v50H110zM470 110h70v190h-70zM720 110h70v190h-70zM640 400h140v40H640zM640 480h140v40H640z"/><g font-family="Helvetica" font-size="30" fill="#333" stroke="none"><text x="190" y="260">Test lab</text><text x="180" y="420">Office</text><text x="575" y="225">Storage</text><text x="455" y="460">Entry</text></g></svg>`],
 deck:[640,360,`<div class="sl"><h4>Vendor review</h4><p>Delivery: 15 days against 8</p><p>Quality: 2 returns in 400</p><p><mark>Price: Corvex is 6% lower</mark></p></div>`],
 rate:[640,905,`<div class="A4 sans"><h4>Rate card 2027</h4><p>Corvex Components. All prices in rupees, before tax.</p><h5>Connectors</h5><table><tr><td><mark>Connector A12, price per piece</mark></td><td>38</td></tr><tr><td>Connector A14</td><td>44</td></tr><tr><td>Connector B02</td><td>61</td></tr></table></div>`],
 ven:[640,905,`<div class="A4 sans"><h4>Vendor comparison</h4><p>Two suppliers for connector A12.</p><h5>Cost</h5><p>Corvex has <mark>the lower price, 38 a piece</mark> against 41.</p><h5>Delivery</h5><p>Acme delivers a week sooner.</p></div>`],
 inv:[640,905,`<div class="A4 sans"><h4>Invoice 2291</h4><p>Acme Test Systems<br>Due 6 February 2027</p><br><table><tr><td>Fixture hire</td><td>18,400</td></tr><tr><td>Calibration</td><td>6,250</td></tr><tr><td>Delivery</td><td>900</td></tr><tr><td><b>Total</b></td><td><b>25,550</b></td></tr></table></div>`],
 off:[640,905,`<div class="A4"><h4>Offsite plan</h4><p>Two days in Coorg, 14 people. The bus leaves at 7 AM from the main gate.</p><h5>Day one</h5><p>Lunch at one. Team review at three. Walk to the river before dinner.</p><h5>Day two</h5><p>Planning for the quarter until noon, then the drive back.</p><h5>Bring</h5><p>Rain jacket, laptop, one idea.</p></div>`],
 tr:[640,905,`<div class="A4 sans"><h4>Test report TR-118</h4><p>17 December 2026</p><br><table><tr><td>Passed</td><td>212</td></tr><tr><td>Failed</td><td>3</td></tr><tr><td>Skipped</td><td>4</td></tr></table><h5>Failures</h5><p>Thermal cycle at 85 °C, runs 41, 42 and 57.</p></div>`]};
// A page at width w; for a cut-out, h and the point of the page to put in its middle.
const pg=(k,w,h,at,z)=>{const [W,H,b]=P[k],s=z??w/W;h=h??H*s;return `<div class="pp" data-k="${k}" style="width:${w}px;height:${h}px"><div style="transform:translate(${at?-at[0]*s:0}px,${at?-at[1]*s:0}px) scale(${s})">${b}</div></div>`};
const nm=n=>`<span>${n.slice(0,-9)}</span><span>${n.slice(-9)}</span>`;
const so=(i,w)=>`<span class="fr">${I(i,15)}<em>${w}</em></span>`;
const row=(id,n,i,w,ty,d,x)=>`<div class="r" data-r="${id}"><span class="w">${x?`<span>${n}</span><s>${x}</s>`:nm(n)}</span>${so(i,w)}<span class="ty">${ty}</span><span class="wh">${d}</span></div>`;
const cd=(k,w,n,i,s,t,...z)=>`<div class="cd">${pg(k,w,...z)}<p>${n}</p><p>${I(i,13)}<span>${s}</span><span>${t}</span></p></div>`;
const sec=(h,b,more)=>`<div class="sec"><div class="h3">${h}</div>${b}${more?`<div class="mo">${more} more ${I("right",11,2)}</div>`:""}</div>`;
const week=row("inv","Invoice 2291","mail","Acme Billing","PDF","Yesterday")+row("off","Offsite plan","up","Uploaded","DOC","Tue")+row("rel","Release 4.2 schedule","room","Priya in release-4.2","XLS","Tue")+row("sal","Salary letter","mail","People Team","PDF","Mon");
const dec=row("wk","Weekly status 18 Dec","ask","Posty","MD","18 Dec")+row("int","Interview notes R Menon","mail","Priya Nair","DOC","18 Dec")+row("tr","Test report TR-118","mail","Arjun Mehta","PDF","17 Dec")+row("i74","Invoice 2274","mail","Acme Billing","PDF","9 Dec");
const html=`<div class="L" id="top"><div class="hd"><h1>Documents</h1><div class="hr"><div class="sg"><b class="s">Recent</b><b>Folders</b></div><span class="g">${I("plus",18)}</span></div></div><div class="x fld">${I("search",16)}<i>Name, person or words inside</i></div></div>
<div class="L" id="home"><div class="x" style="top:104px">${sec("Today",`<div class="st" id="st">${cd("sup",140,"Supplier agreement signed","mail","Meera Iyer","11:12 AM")}${cd("deck",165,"Vendor review","mail","Priya Nair","9:40 AM")}${cd("bud",165,"Q1 budget v3","mail","Ravi Shankar","9:12 AM")}${cd("lab",165,"Lab floor plan","up","Uploaded","9:05 AM")}</div><div style="height:10px"></div>${row("ven","Vendor comparison","ask","Posty","MD","8:40 AM")}${row("pin","Connector A12 pinout","room","Arjun in plm-core","PDF","8:15 AM")}`)}${sec("This week",week)}${sec("December",dec,23)}</div></div>
<div class="L" id="find"><div class="x" style="top:104px"><div class="s3">${cd("rate",226,"Corvex rate card","mail","Meera Iyer","27 Nov",132,[46,138],.66)}${cd("sup",226,"Supplier agreement signed","mail","Meera Iyer","11:12 AM",132,[46,400],.66)}${cd("ven",226,"Vendor comparison","ask","Posty","8:40 AM",132,[46,120],.66)}</div>${row("f1","Vendor review","mail","Priya Nair","PPT","9:40 AM","<b>Price</b>: Corvex is 6% lower")}${row("f2","Q1 roadmap","mail","Arjun Mehta","PPT","7 Dec","agree the <b>price</b> by March")}${row("f3","Handover checklist","up","Uploaded","DOC","4 Dec","ask Meera for the <b>price</b> list")}</div></div>
<div class="L" id="open"><div class="hd"><span class="back">${I("left",16)}Documents</span><span class="g">${I("dl",18)}</span></div><div class="x op2" style="top:62px"><h2>Supplier agreement signed</h2><div class="fa"><span>From</span><div>${I("mail",15)}Meera Iyer<u>Signed supplier agreement, today 11:12 AM</u></div><span>Folder</span><div>Suppliers</div></div><div id="well" style="position:absolute;left:0;right:0;top:122px;height:900px;border-radius:14px;background:var(--well);box-shadow:inset 0 0 0 1px rgb(var(--color-line-subtle)/.7)"></div></div></div>
<div class="gr" id="gr"><div>${P.sup[2]}</div></div><div class="pk2" id="pk"></div>${CUR}`;
// In the page: every moment as a function of time, in seconds.
const inPage=([html,dk,thumbs])=>{const m=document.querySelector("#main");[...m.children].forEach(c=>c.style.display="none");const d=document.createElement("div");d.dataset.mock="";if(dk)d.dataset.dk="";d.className="pg";d.style.padding=0;d.innerHTML=html;m.append(d);
 const $=q=>d.querySelector(q),W=m.clientWidth,X=Math.max(24,Math.round((W-760)/2));d.style.setProperty("--x",X+"px");
 const cl=v=>Math.min(1,Math.max(0,v)),E=v=>1-Math.pow(1-cl(v),4),IO=v=>{v=cl(v);return v<.5?4*v*v*v:1-Math.pow(-2*v+2,3)/2},mix=(a,b,k)=>a+(b-a)*k,seg=(t,a,l)=>cl((t-a)/l);
 const box=e=>{const a=e.getBoundingClientRect(),b=d.getBoundingClientRect();return{x:a.left-b.left,y:a.top-b.top,w:a.width,h:a.height}};
 const cards=[...d.querySelectorAll("#st .cd")],secs=[...d.querySelectorAll("#home .sec")],fc=[...d.querySelectorAll("#find .cd")],fr=[...d.querySelectorAll("#find .r")];
 const card=fc[1].querySelector(".pp"),C=box(card),wb=box($("#well")),F={x:wb.x+(wb.w-640)/2,y:wb.y+24,w:640,h:905};
 const rb=id=>box($(`[data-r="${id}"]`)),hov=[["inv",1.7],["off",2.4],["tr",3.1]],end=3.9;
 const pts=[[0,[W-90,520]],[1.3,[W-90,520]],[1.65,[X+250,rb("inv").y+17]],[2.2,[X+250,rb("inv").y+17]],[2.4,[X+236,rb("off").y+17]],[2.9,[X+236,rb("off").y+17]],[3.15,[X+262,rb("tr").y+17]],[3.8,[X+262,rb("tr").y+17]],[4.2,[X+190,82]],[6.7,[X+190,82]],[7.1,[C.x+150,C.y+80]],[12,[C.x+150,C.y+80]]];
 const q=$(".fld i"),word="price",G=7.35,CL=9.9;
 window.R=(t,o={})=>{const go=IO(seg(t,G,.55)),back=IO(seg(t,CL,.45)),k=go*(1-back);
  const typed=o.query??word.slice(0,Math.floor(cl((t-4.4)/.55)*5+.001)),f=E(seg(t,4.75,.35));
  q.textContent=typed||"Name, person or words inside";q.className=typed||t>4.25&&!o.rest?"q":"";if(t>4.25&&!typed)q.textContent="";
  $("#home").style.opacity=1-E(seg(t,4.6,.18));$("#find").style.opacity=f*(1-cl(k*2.500));$("#top").style.opacity=1-cl(k*2.500);$("#open").style.opacity=cl(k*2-1);
  cards.forEach((c,i)=>{const e=E(seg(t,.12+i*.07,.55));c.style.opacity=e;c.style.transform=`translateY(${(1-e)*22}px)`});
  secs.forEach((c,i)=>{if(i){const e=E(seg(t,.3+i*.08,.45));c.style.opacity=e;c.style.transform=`translateY(${(1-e)*8}px)`}});
  fc.forEach((c,i)=>{const e=E(seg(t,4.75+i*.05,.45));c.style.transform=`translateY(${(1-e)*14}px)`;c.classList.toggle("mk",t>4.95)});fr.forEach((c,i)=>c.style.opacity=E(seg(t,4.9+i*.05,.3)));
  // The page beside the line under the pointer.
  let h=null;for(const x of hov)if(t>=x[1]&&t<end)h=x;if(o.hover)h=[o.hover,t-1];d.querySelectorAll(".r").forEach(r=>r.classList.toggle("on",!!h&&r.dataset.r==h[0]));
  const pk=$("#pk");if(h&&X>110){if(pk.dataset.k!=h[0]){pk.dataset.k=h[0];pk.innerHTML=thumbs[h[0]]}const e=E(seg(t,h[1]+.1,.28)),y=rb(h[0]).y+19-68,b=pk.firstChild;pk.style.opacity=e;pk.style.left=X-12-96+(1-e)*14+"px";pk.style.top=Math.min(y,d.clientHeight-160)+"px"}else pk.style.opacity=0;
  const gr=$("#gr"),c=.66;gr.style.opacity=k>0?1:0;card.style.visibility=k>0?"hidden":"";
  Object.assign(gr.style,{left:mix(C.x,F.x,k)+"px",top:mix(C.y,F.y,k)+"px",width:mix(C.w,F.w,k)+"px",height:mix(C.h,F.h,k)+"px",borderRadius:"4px",boxShadow:"0 0 0 1px rgb(20 16 12/.08),0 14px 28px -14px rgb(20 16 12/.28)"});gr.classList.add("mk");
  gr.firstChild.style.transform=`translate(${mix(-46*c,0,k)}px,${mix(-400*c,0,k)}px) scale(${mix(c,1,k)})`;
  const cur=$(".cur");let a=pts[0],b=pts[0];for(let i=1;i<pts.length;i++)if(pts[i][0]>=t){a=pts[i-1];b=pts[i];break}const u=IO(b[0]==a[0]?1:(t-a[0])/(b[0]-a[0]));cur.style.left=mix(a[1][0],b[1][0],u)+"px";cur.style.top=mix(a[1][1],b[1][1],u)+"px";const press=t>7.2&&t<7.35?.86:1;cur.style.transform=`scale(${press})`;cur.style.opacity=o.rest||t>9?0:1};
};
const thumbs=Object.fromEntries(["inv","off","tr"].map(k=>[k,pg(k,96)]));
(async()=>{const what=process.argv[2]??"all",b=await chromium.launch();
 const open=async(mode,w,h,dpr)=>{const p=await b.newPage({viewport:{width:w,height:h},deviceScaleFactor:dpr,colorScheme:mode});await p.route("**/api/queries/settings.get",async r=>{const x=await r.fetch();const j=await x.json();j.theme="nexus-"+mode;await r.fulfill({json:j})});
  await p.goto(APP+"/documents/all");await p.waitForSelector("#main");await p.waitForTimeout(2500);await p.addStyleTag({content:`:root,[data-theme],[data-mode],body{${T[mode].replace(/;/g,"!important;")}!important}`+css+css2});await p.evaluate(inPage,[html,mode=="dark",thumbs]);await p.waitForTimeout(200);return p};
 const snap=async(p,n,t,o,clip)=>{await p.evaluate(([t,o])=>R(t,o),[t,o]);await p.screenshot({path:out(n),...(clip?{clip}:{})})};
 const main={x:262,y:56,width:1018,height:1000};
 if(what!="video")await Promise.all([(async()=>{const p=await open("light",1280,1066,2);await snap(p,"20-pages.png",1.2,{rest:1});await snap(p,"21-page-beside-line.png",2.1,{});await snap(p,"22-search.png",6,{},{...main,height:520});await snap(p,"23-opened.png",8.8,{});})(),
  (async()=>{const p=await open("light",1280,1066,3);await snap(p,"24-close-up.png",1.2,{rest:1},{x:372,y:150,width:560,height:600});})(),
  (async()=>{const p=await open("dark",1280,1066,2);await snap(p,"25-dark.png",1.2,{rest:1});})()]);
 if(what!="stills"){const FPS=30,N=Math.round(11*FPS),D=fs.mkdtempSync(path.join(require("os").tmpdir(),"pages-"));const K=5;
  await Promise.all(Array.from({length:K},async(_,w)=>{const p=await open("light",1280,1066,1.25);for(let i=w;i<N;i+=K){await p.evaluate(t=>R(t),i/FPS);await p.screenshot({path:path.join(D,String(i).padStart(4,"0")+".jpg"),type:"jpeg",quality:94,clip:{...main,height:960}})}}));
  execFileSync("ffmpeg",["-y","-loglevel","error","-framerate",String(FPS),"-i",path.join(D,"%04d.jpg"),"-vf","scale=1272:1200","-c:v","libx264","-crf","18","-pix_fmt","yuv420p","-movflags","+faststart",out("26-pages.mp4")]);fs.rmSync(D,{recursive:true})}
 await b.close()})();
