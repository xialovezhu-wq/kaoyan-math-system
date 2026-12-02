"use strict";
// Only structural offsets survive a pause. Reuse them only for the same verified content hash.
const selectionKey="reader-selection/"+location.pathname;
function rememberSelection(){
  const hash=document.documentElement.dataset.contentHash, sel=window.getSelection();
  if(!hash)return;
  try{
    if(!sel || sel.isCollapsed || !sel.rangeCount){sessionStorage.removeItem(selectionKey);return;}
    function point(node,offset){
      const path=[];
      while(node && !(node.nodeType===1 && node.id)){
        const parent=node.parentNode;if(!parent)return null;
        path.unshift(Array.prototype.indexOf.call(parent.childNodes,node));node=parent;
      }
      return node && {id:node.id,path,offset};
    }
    const r=sel.getRangeAt(0),a=point(r.startContainer,r.startOffset),b=point(r.endContainer,r.endOffset);
    if(a && b)sessionStorage.setItem(selectionKey,JSON.stringify({hash,a,b}));
  }catch{}
}
function recoverSelection(hash){
  try{
    const raw=sessionStorage.getItem(selectionKey);if(!raw)return;
    sessionStorage.removeItem(selectionKey);
    const saved=JSON.parse(raw),sel=window.getSelection();if(saved.hash!==hash || !sel?.isCollapsed)return;
    function resolve(p){
      let node=document.getElementById(p.id);for(const i of p.path)node=node?.childNodes[i];return node;
    }
    const a=resolve(saved.a),b=resolve(saved.b);if(!a || !b)return;
    const range=document.createRange();range.setStart(a,saved.a.offset);range.setEnd(b,saved.b.offset);
    sel.removeAllRanges();sel.addRange(range);
  }catch{}
}

const key = location.pathname.split("/").pop();
const $ = id => document.getElementById(id);
const root = document.documentElement;
if ("scrollRestoration" in history) history.scrollRestoration="manual";
const questionPage = location.pathname.startsWith("/math/q/") && Boolean($("question_layout"));
if (questionPage) {
  $("lesson_nav").append($("navigation"));
  $("lesson_nav").hidden=false;
  $("columns").replaceChildren($("question_layout").content.cloneNode(true));
  $("sheet").classList.add("question-sheet");
}
const figureBlock=questionPage ? $("figure_heading").parentElement : null;
function applyQuestionLayout(saved) {
  const sheet=$("sheet");
  if (!questionPage || sheet.classList.contains("saved-review")===saved) return;
  sheet.classList.toggle("saved-review",saved);
  const figures=$("figures");
  const formulas=$("formula_heading").parentElement;
  if (saved) {
    $("problem_heading").parentElement.append(figures);
    figureBlock.remove();
    $("reference-pane").append(formulas);
  } else {
    figureBlock.append(figures);
    $("reference-pane").append(figureBlock);
    $("steps").prepend(formulas);
  }
  $("reference-pane").setAttribute("aria-label",saved?"题面、二级结论与基础公式":"题面与专题图像");
  $("steps").setAttribute("aria-label",saved?"解题思路":"公式与解题思路");
}
const roles = {original:"原文",user_first_answer:"本人首答",user_revision:"本人订正",assistant_explanation:"讲解",status:"状态"};
const phases = {protected:"独立作答",after_attempt:"答后讲解",direct:"已授权讲解",directory:"学习目录"};
let current = null, generation = 0, timer, controller;
const units = new Map();
const nav = new Map();
const methodUI = window.MathMethodUI;
let lastMethodFocus=null;
document.addEventListener("focusin",event=>{
  if(!document.hidden)lastMethodFocus=methodUI?.focusRef(event.target);
});
// Keep reader controls only. Authorization and text always come from the live projection.
const layoutKey="math-reader-layout/"+key;
async function layoutScope(s) {
  const binding=[methodUI?.version || "native",key,s.source_version,s.attempt_id,s.reader_epoch || s.access_epoch,s.phase,s.current_part];
  const digest=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(JSON.stringify(binding)));
  return Array.from(new Uint8Array(digest),b=>b.toString(16).padStart(2,"0")).join("");
}
function scrollRegions() {
  const panes=[$("reference-pane"),$("steps")].filter(p=>p && /auto|scroll/.test(getComputedStyle(p).overflowY));
  return panes.length ? panes : [document.scrollingElement];
}
function regionEdge(pane) {return pane===document.scrollingElement ? 0 : pane.getBoundingClientRect().top+pane.clientTop;}
function readingPositions(keepElement=false) {
  return scrollRegions().map(pane=>{
    const edge=regionEdge(pane), height=pane===document.scrollingElement?innerHeight:pane.clientHeight;
    const state={pane:pane.id || "window",x:pane.scrollLeft,y:pane.scrollTop};
    if(!state.y)return state;
    const candidates=pane.querySelectorAll(".unit, .unit-content .mapping-row");
    const visible=Array.from(candidates).filter(el=>{
      const box=el.getBoundingClientRect();
      return box.height && box.bottom>edge && box.top<edge+height && !el.closest(".history");
    });
    const anchor=visible.find(el=>el.matches(".mapping-row") && el.contains(document.activeElement))
      || visible.filter(el=>el.matches(".mapping-row")).at(0) || visible[0];
    if(anchor){
      state.unit=anchor.closest(".unit").id;
      if(keepElement)state.element=anchor;
      if(methodUI && anchor.matches(".mapping-row"))state.step=methodUI.address(anchor);
      state.offset=anchor.getBoundingClientRect().top-edge;
    }
    return state;
  });
}
function restorePositions(positions) {
  for(const item of positions || []){
    const pane=item.pane==="window"?document.scrollingElement:$(item.pane);
    if(!pane)continue;
    const anchor=item.element?.isConnected?item.element:(item.step?methodUI?.findRow(item.step):units.get(item.unit));
    const y=anchor && pane.contains(anchor)
      ? pane.scrollTop+anchor.getBoundingClientRect().top-regionEdge(pane)-item.offset : item.y;
    if(Math.abs(pane.scrollTop-y)>1 || pane.scrollLeft!==item.x)pane.scrollTo({top:y,left:item.x,behavior:"instant"});
  }
}
function ordinaryDetails(el){return [...el.querySelectorAll("details")].filter(d=>!d.closest(".mapping-tree"));}
function saveLayout(){
  if(!current || $("sheet").hidden)return;
  const details=[];
  for(const [id,el] of units)for(const [index,d] of ordinaryDetails(el).entries())
    details.push([id,el.dataset.version,index,d.open]);
  const layout={scope:current.layoutToken,revision:current.revision,details,methods:methodUI?.capture(),positions:readingPositions()};
  // Browser tab switches can move activeElement to body before visibilitychange arrives.
  if(layout.methods && !layout.methods.focus)layout.methods.focus=lastMethodFocus;
  try{sessionStorage.setItem(layoutKey,JSON.stringify(layout));}catch{}
}
function readLayout(s){
  try{
    const raw=sessionStorage.getItem(layoutKey);
    if(!raw)return null;
    sessionStorage.removeItem(layoutKey);
    const x=JSON.parse(raw);return x.scope===s.layoutToken && x.revision<=s.revision?x:null;
  }catch{return null;}
}
function claimReaderRoute(){
  try{
    const old=sessionStorage.getItem("math-reader-route"), path=location.pathname;
    if(old && old!==path){
      for(const route of [old,path]){
        sessionStorage.removeItem("math-reader-layout/"+route.split("/").pop());
        sessionStorage.removeItem("reader-selection/"+route);
      }
    }
    sessionStorage.setItem("math-reader-route",path);
  }catch{}
}
function restoreLayout(x){
  if(!x)return;
  for(const [id,version,i,open] of x.details||[]){
    const el=units.get(id);
    if(el?.dataset.version===version){const d=ordinaryDetails(el)[i];if(d)d.open=open;}
  }
  methodUI?.restore(x.methods);
  restorePositions(x.positions);
}
function clearUnits() {
  lastMethodFocus=null;
  document.getElementById("question-handouts")?.remove();
  for(const el of units.values())el.remove();
  units.clear();nav.clear();$("navlist").replaceChildren();
}
function wipe(message) {
  rememberSelection();
  saveLayout();
  generation++; clearTimeout(timer); if (controller) controller.abort();
  current=null;
  clearUnits();
  for(const id of ["navlist","heading","part","phase","revision","identity"]) $(id).replaceChildren();
  for(const k of Object.keys(root.dataset)) delete root.dataset[k];
  $("sheet").hidden=true; $("status").textContent=message; document.title="数学学习";
}
function setText(el,value){if(el.textContent!==value)el.textContent=value;}
function collectHandouts() {
  const target = $("lesson_formulas");
  const groups = new Map();
  let years = "";
  for (const [id,unit] of units) {
    const body = unit.querySelector(":scope > .unit-content");
    if (!body) continue;
    for (const origin of body.querySelectorAll(".handout-references")) {
      years = origin.dataset.years;
      origin.hidden = true;
      const footer = origin.parentElement.querySelector(":scope > .formula-frequency");
      if (footer && !origin.parentElement.querySelector(":scope > .specified-formula")) footer.hidden = true;
      for (const g of origin.querySelectorAll(":scope > .source-handout")) {
        const key = g.dataset.group;
        if (!groups.has(key)) groups.set(key,{node:g, uses:new Map()});
        const info = groups.get(key);
        for (const p of g.querySelectorAll(".handout-use")) {
          const signature = p.dataset.item+" "+p.innerHTML;
          if (!info.uses.has(signature)) info.uses.set(signature,{line:p,links:[]});
          const part = unit.querySelector(".step-number")?.textContent || unit.querySelector("h3")?.textContent || "公式依据";
          info.uses.get(signature).links.push([id,part]);
        }
      }
    }
  }
  const previous = $("question-handouts");
  if (!groups.size) { previous?.remove(); return; }
  const opened = new Set(previous ? [...previous.querySelectorAll(".source-handout:has(details.handout-detail[open])")].map(s=>s.dataset.group) : []);
  const box=node("div","");box.id="question-handouts";
  for (const info of [...groups.values()].sort((a,b)=>Number(a.node.dataset.order)-Number(b.node.dataset.order))) {
    const section=info.node.cloneNode(true), uses=section.querySelector(".handout-uses");
    uses.replaceChildren();
    for (const {line,links} of info.uses.values()) {
      const p=line.cloneNode(true);
      for (const [id,label] of links) {
        const link=node("a",label);link.href="#"+id;p.append("　",link);
      }
      uses.append(p);
    }
    window.MathHandouts?.markRows(section,[...info.uses.values()].map(v=>v.line.dataset.item));
    section.insertBefore(uses,section.querySelector(".handout-lines"));
    if(opened.has(section.dataset.group)) section.querySelector(".handout-detail").open=true;
    box.append(section);
  }
  const foot=node("p",years+"。题数为已核下限，同卷同题去重。");foot.className="handout-year";box.append(foot);
  if (previous) previous.replaceWith(box); else target.prepend(box);
  window.MathHandouts?.layout(target);
}
function node(tag,text) { const n=document.createElement(tag); n.textContent=text; return n; }
function unitContainer(s) {
  // Early projections embedded figures before the section kind was persisted.
  const figure = s.kind==="visual" || (!s.kind && s.html.trimStart().startsWith("<iframe"));
  if (figure && (questionPage || s.area==="steps")) return $("figures");
  if (questionPage && (s.kind==="formula" || ($("sheet").classList.contains("saved-review")
      && s.area==="notes" && s.content_role==="assistant_explanation"))) return $("lesson_formulas");
  if (questionPage && s.area==="steps") return $("lesson_solution");
  return $(s.area);
}
function addStepNumber(label) {
  const number=node("small","");
  number.className="step-number";
  label.prepend(number);
}
methodUI?.followups(async row=>{
  const s=current, section=row.closest(".unit");
  if(!s || !section || document.hidden || !row.hasAttribute("data-current"))return null;
  const response=await fetch("/math/revision/"+key,{cache:"no-store",credentials:"omit"});
  if(!response.ok)return null;
  const latest=await response.json();
  if(s!==current || document.hidden || !row.isConnected || !row.hasAttribute("data-current")
    || !matchesRevision(s,latest) || !latest.focus_anchors.includes(section.id))return null;
  const label=row.querySelector(".mapping-label").textContent;
  return "请解释《"+s.title+"》"+s.current_part+"中“"+label+"”这一步的依据。\n"
    +"定位 "+s.entity_key+" / "+section.dataset.focus+" / "+section.id+" / "+row.dataset.stepKey
    +"（"+phases[s.phase]+"，v"+s.revision+"，授权 "+s.access_epoch+"）";
});

function historyFor(s,details=null) {
  if(!s.replaced?.length)return null;
  if(!details){details=node("details","");details.className="history";details.append(node("summary",""));}
  setText(details.firstElementChild,"更正记录 · "+s.replaced.length);
  const count=Number(details.dataset.count || 0);
  for(const h of s.replaced.slice(count)){
    details.append(node("p","替代 v"+h.version+" · "+h.reason));
    const prior=node("div","");prior.innerHTML=h.html;
    // Prior editions remain readable. Their IDs and styles must not target the live controls.
    for(const tree of prior.querySelectorAll(".mapping-tree")){
      const map=tree.parentElement;
      if(map.nextElementSibling?.matches("style"))map.nextElementSibling.remove();
      map.removeAttribute("id");map.classList.add("method-map");
      for(const label of map.querySelectorAll(".mapping-method > span"))label.classList.add("mapping-label");
    }
    details.append(prior);
  }
  details.dataset.count=s.replaced.length;
  return details;
}
function updateUnit(s) {
  const old=units.get(s.id);
  if(old && old.dataset.version===String(s.version)) return false;
  const container=unitContainer(s);
  const section=node("section",""); section.id=s.id==="problem"?"problem":s.id;
  section.className="unit"; section.dataset.version=s.version;
  section.dataset.priority=s.priority||"support";section.dataset.focus=s.focus;
  const body=node("div","");body.className="unit-content";body.innerHTML=s.html;
  const solution=container.id==="lesson_solution" && s.content_role==="assistant_explanation";
  const methods=solution ? [...body.querySelectorAll(".mapping-tree .mapping-method")] : [];
  const textStep=solution && !methods.length && (!s.kind || s.kind==="text");
  const title=node(questionPage?"h3":"h2",s.title);
  if (textStep) {
    section.classList.add("lesson-row");
    title.className="step-label";
    addStepNumber(title);
    section.append(title);
  } else {
    if (!questionPage || s.support_label || ["user_first_answer","user_revision","status"].includes(s.content_role)) {
      const role=node("p",s.priority==="primary" && !questionPage?"本步重点":(s.support_label||roles[s.content_role]));
      role.className="role";
      if (s.content_role!=="original") section.append(role);
    }
    const heading=container.closest(".lesson-block")?.querySelector("h2");
    if (heading?.textContent!==s.title) section.append(title);
    if (methods.length) {
      if(!methodUI)for(const method of methods)addStepNumber(method);
      for (const process of body.querySelectorAll("details.mapping-process")) process.open=true;
    }
  }
  methodUI?.prepare(body,{version:s.version,numbered:solution});
  const textRows=[...body.children].filter(el=>el.tagName==="P");
  if(!questionPage && s.content_role==="assistant_explanation" && textRows.length){
    const details=node("details","");details.className="explanation";details.append(node("summary","文字说明"));
    // Keep concise labels and decisive conditions visible. Full prose stays available on request.
    for(const el of textRows){
      const decisive=el.querySelector("strong");
      if(decisive){const short=node("p",decisive.textContent);short.className="key-point";el.before(short);}
      if(el.textContent.length>32 || decisive)details.append(el);
    }
    if(details.children.length>1)body.append(details);
  }
  section.append(body);
  const oldMap=old?.querySelector(":scope > .unit-content > .method-map[data-interactive]");
  const nextMap=body.querySelector(":scope > .method-map[data-interactive]");
  if(oldMap && nextMap && oldMap.id===nextMap.id && old.parentElement===container){
    methodUI.reconcile(oldMap,nextMap);
    for(const selector of [".role","h2,h3"]){
      const direct=(el)=>[...el.children].find(c=>c.matches(selector));
      const was=direct(old),now=direct(section);
      if(was && now){
        if(!was.isEqualNode(now))was.replaceWith(now);
      }else if(was)was.remove();
      else if(now)old.insertBefore(now,old.querySelector(".unit-content"));
    }
    const prior=old.querySelector(":scope > .history");
    const history=historyFor(s,prior);
    if(history && !prior)old.append(history);
    Object.assign(old.dataset,section.dataset);
    setText(nav.get(s.id),s.title);
    return true;
  }
  const history=historyFor(s);if(history)section.append(history);
  if(old){
    for(const item of ordinaryDetails(section)){
      if(!item.className)continue;
      const prior=ordinaryDetails(old).find(d=>d.className===item.className);
      if(prior)item.open=prior.open;
    }
  }
  const focus=old?.contains(document.activeElement);
  if(old?.parentElement===container)old.replaceWith(section);
  else { old?.remove(); container.append(section); }
  units.set(s.id,section);
  if(focus){section.tabIndex=-1;section.focus({preventScroll:true});}
  let link=nav.get(s.id);
  if(!link){link=node("a","");link.setAttribute("href","#"+s.id);const li=node("li","");li.append(link);$("navlist").append(li);nav.set(s.id,link);}
  setText(link,s.title);return true;
}
function matchesRevision(s,latest) {
  return ["entity_key","source_version","attempt_id","access_epoch","revision","content_hash"].every(k=>s[k]===latest[k]);
}
function applyReviewOrder(sections) {
  // Reuse existing nodes so a save can reorder the lesson without losing an open calculation.
  const last=new Map();
  for(const [index,s] of sections.entries()) {
    const container=unitContainer(s), el=units.get(s.id);
    const preceding=last.get(container);
    const next=preceding ? preceding.nextElementSibling : container.firstElementChild;
    if(el!==next)container.insertBefore(el,next);
    last.set(container,el);
    const item=nav.get(s.id)?.parentElement;
    const nextItem=$("navlist").children[index];
    if(item && nextItem!==item)$("navlist").insertBefore(item,nextItem || null);
  }
}
async function refresh(g) {
  if(g!==generation || document.hidden)return;
  controller=new AbortController();
  try{
    const query=current?("?since="+current.revision+"&epoch="+encodeURIComponent(current.access_epoch)):"";
    const response=await fetch("/math/state/"+key+query,{cache:"no-store",signal:controller.signal,credentials:"omit"});
    if(g!==generation || document.hidden)return;
    if(response.status!==204){
      if(!response.ok)throw Error("projection unavailable");
      const s=await response.json();
      if(g!==generation || document.hidden)return;
      if(s.entity_key!==key)throw Error("entity changed");
      if(current && s.revision<=current.revision)throw Error("stale projection");
      const head=await fetch("/math/revision/"+key,{cache:"no-store",signal:controller.signal,credentials:"omit"});
      if(!head.ok)throw Error("revision unavailable");
      const latest=await head.json();
      s.layoutToken=await layoutScope(s);
      if(g!==generation || document.hidden)return;
      if(!matchesRevision(s,latest))throw Error("scope changed");
      const changedScope=current && current.layoutToken!==s.layoutToken;
      if(changedScope) {
        clearUnits();
        for(const region of scrollRegions())region.scrollTo({top:0,left:0,behavior:"instant"});
        try{sessionStorage.removeItem(layoutKey);sessionStorage.removeItem(selectionKey);}catch{}
        current=null;
        // A part switch can arrive as a delta. Re-read all currently authorized sections.
        if(!s.full){wipe("正在核对当前小问");refresh(generation);return;}
      }else if(s.full){
        const valid=new Set(s.sections.map(x=>x.id));
        for(const [id,el] of units)if(!valid.has(id)){el.remove();units.delete(id);nav.get(id)?.parentElement.remove();nav.delete(id);}
      }
      const layout=!current && readLayout(s);
      const panelFocus = !current && requestedPanelFocus(s);
      const startHash = panelFocus ? "#" + encodeURIComponent(panelFocus) :
        !current && !layout && !location.hash.startsWith("#sd?") && location.hash;
      const reading=current && readingPositions(true);
      const focused=document.activeElement;
      const focusedUnit=focused?.closest(".unit")?.id;
      const frames=[];
      const savedReview=s.layout==="saved-review";
      applyQuestionLayout(savedReview);
      for(const u of s.sections)if(updateUnit(u)){
        for(const f of units.get(u.id).querySelectorAll("iframe"))frames.push(new Promise(done=>f.addEventListener("load",done,{once:true})));
      }
      if(savedReview && s.full)applyReviewOrder(s.sections);
      if(questionPage){
        $("lesson_solution").querySelectorAll(".step-number").forEach((el,i)=>setText(el,"第 "+(i+1)+" 步"));
        collectHandouts();
      }
      setText($("heading"),s.title);setText($("identity"),s.entity_key);
      setText($("part"),savedReview?"快存回顾":s.current_part);
      setText($("phase"),phases[s.phase]);$("revision").textContent="v"+s.revision;
      $("sheet").hidden=false;window.name="math-"+s.entity_key;
      if(!current && !layout){
        for(const region of scrollRegions())region.scrollTo({top:0,left:0,behavior:"instant"});
      }
      if(focusedUnit && !focused.isConnected && document.activeElement===document.body){
        const unit=units.get(focusedUnit);
        const fallback=unit?.querySelector(".mapping-row[data-current] .mapping-pick") || unit?.querySelector(".mapping-pick");
        fallback?.focus({preventScroll:true});
      }
      restoreLayout(layout);
      methodUI?.ensureCurrent($("sheet"));
      if(reading)restorePositions(reading);
      if(startHash)document.getElementById(decodeURIComponent(startHash.slice(1)))?.scrollIntoView();
      current=s;
      if(frames.length)await Promise.race([Promise.all(frames),new Promise((_,bad)=>setTimeout(()=>bad(Error("figure timeout")),4000))]);
      await new Promise(ok=>requestAnimationFrame(()=>requestAnimationFrame(ok)));
      if(g!==generation || document.hidden)return;
      Object.assign(root.dataset,{revision:s.revision,sourceVersion:s.source_version,entityKey:s.entity_key,
        attemptId:s.attempt_id,accessEpoch:s.access_epoch,contentHash:s.content_hash,rendererVersion:s.renderer_version});
      if(questionPage) root.dataset.readerTemplate=$("question_layout").dataset.readerTemplate;
      document.title=s.title+" · v"+s.revision+" · "+s.content_hash.slice(0,16);
      recoverSelection(s.content_hash);
      $("status").textContent="已更新 · v"+s.revision;
    }
  }catch(e){if(g!==generation || e.name==="AbortError")return;wipe("连接中断，重新核对授权");g=generation;}
  if(g===generation && !document.hidden)timer=setTimeout(()=>refresh(g),360);
}
const panelParams = new URLSearchParams(location.hash.startsWith("#sd?") ? location.hash.slice(4) : "");
addEventListener("hashchange", () => { if (location.hash.startsWith("#sd?")) location.reload(); });
function requestedPanelFocus(meta, bound = meta) {
  if (panelParams.get("sd_revision") !== String(meta.revision) ||
      panelParams.get("sd_source") !== bound.source_version ||
      panelParams.get("sd_attempt") !== bound.attempt_id ||
      panelParams.get("sd_epoch") !== bound.access_epoch) return null;
  return panelParams.get("sd_focus");
}

function resume(){
  wipe("正在核对当前版本");
  if(!document.hidden){claimReaderRoute();refresh(generation);}
}
window.addEventListener("pagehide",()=>wipe("正在核对当前版本"));
window.addEventListener("pageshow",resume);
document.addEventListener("visibilitychange",resume);
window.addEventListener("offline",resume);
window.addEventListener("online",resume);
