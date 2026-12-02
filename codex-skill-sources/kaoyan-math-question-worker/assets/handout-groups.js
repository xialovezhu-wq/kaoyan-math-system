(() => {
  "use strict";
  const observed = new WeakMap();
  function fit(root) {
    if (!root || !root.isConnected) return;
    for (const run of root.querySelectorAll(".handout-run")) {
      const line = run.closest(".handout-mathline, .handout-text, .handout-mark, td, th, .handout-head, .handout-note, .stem, .solution-step, .handout-use");
      if (!line || !line.clientWidth) continue;
      const style = getComputedStyle(line);
      const available = line.clientWidth - parseFloat(style.paddingLeft || 0) - parseFloat(style.paddingRight || 0) - 2;
      if (available <= 0) continue;
      run.style.removeProperty("font-size");
      const width = run.getBoundingClientRect().width;
      if (width > available) run.style.fontSize = (parseFloat(getComputedStyle(run).fontSize) * available / width * .985) + "px";
    }
  }
  function layout(root) {
    if (!root) return;
    requestAnimationFrame(() => fit(root));
    if (observed.has(root) || !window.ResizeObserver) return;
    let width = -1;
    const observer = new ResizeObserver(entries => {
      const next = entries[0].contentRect.width;
      if (next !== width) { width = next; requestAnimationFrame(() => fit(root)); }
    });
    observer.observe(root);
    observed.set(root, observer);
  }
  function markRows(section, ids) {
    const rows = Array.from(section.querySelectorAll(".handout-lines [data-items]"));
    for (const row of rows) row.classList.remove("handout-hit");
    for (const id of ids) {
      const found = rows.filter(row => row.dataset.items.split(" ").includes(id));
      // One statistics ID can cover many distinct source clauses. Highlight only a unique row.
      if (found.length === 1) found[0].classList.add("handout-hit");
    }
  }
  function groupIds(groups, ids) {
    const chosen = new Set(ids);
    const keys = new Set(Object.values(groups).filter(g => chosen.has(g.id) || g.members.some(k => chosen.has(k))).map(g=>g.id));
    if (["D4-06","D4-07","D4-08"].some(k=>keys.has(k))) for(const k of ["D4-06","D4-07"]) if(groups[k])keys.add(k);
    return Object.keys(groups).filter(k=>keys.has(k)).sort((a,b)=>groups[a].order-groups[b].order);
  }
  function node(tag, cls, text) {
    const n=document.createElement(tag); if(cls)n.className=cls; if(text)n.textContent=text; return n;
  }
  function counts(c) {
    return "数一 "+c[0]+" · 数二 "+c[1]+" · 数三 "+c[2]+" · 合计 "+c.reduce((a,b)=>a+b,0);
  }
  function section(group, uses, refs, onStep) {
    const box=node("section","source-handout");
    box.dataset.group=group.id;
    const head=node("div","handout-head"), title=node("h3");
    title.innerHTML=(group.number?group.number+"．":"")+group.heading_html;
    head.append(title,node("span","handout-page",group.source));box.append(head);
    const body=node("div");body.innerHTML=group.body_html;box.append(body);
    const applied=node("div","handout-uses");
    for(const id of group.members) {
      const selected=uses.filter(u=>u.id===id);
      if(!selected.length) continue;
      const p=node("p","handout-use");p.dataset.item=id;
      p.append(node("b",null,group.item_labels[id]));
      const steps=new Set(selected.map(u=>u.step).filter(Boolean));
      for(const step of steps) {
        const lbl=typeof step==="number"?"第 "+step+" 步":step;
        if(onStep){const a=node("button","handout-jump",lbl);a.type="button";a.onclick=()=>onStep(step);p.append("　",a)}
        else p.append("　"+lbl);
      }
      const c=refs[id]?.counts;
      if(c)p.append(node("span","handout-stat","　"+counts(c)));
      applied.append(p);
    }
    box.insertBefore(applied,body);
    const more=node("details","handout-detail");more.append(node("summary",null,"本组各式的已核真题数"));
    for(const k of group.members){
      const f=refs[k];if(!f)continue;
      const line=node("div","handout-stat",group.item_labels[k]+"　"+counts(f.counts));more.append(line);
      if(f.variants?.length>1)for(const v of f.variants) more.append(node("div","handout-page",v.title+"　"+counts(v.counts)));
      if(f.qids?.length){const evidence=node("details");evidence.append(node("summary",null,"对应题号"),node("p","handout-page",f.qids.join("　")));more.append(evidence)}
    }
    box.append(more);
    markRows(box,uses.map(u=>u.id));return box;
  }
  window.MathHandouts = {layout, markRows, section, groupIds};
})();
