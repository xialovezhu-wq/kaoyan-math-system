"use strict";
(() => {
  const $ = id => document.getElementById(id);
  const root = document.documentElement, key = location.pathname.split("/").pop();
  const viewer = crypto.randomUUID(), positionKey = "math-detail-position/" + key;
  const sameScope = (a, b) => !!a && !!b && ["source_version","attempt_id","access_epoch"].every(k => a[k] === b[k]);
  const sameVersion = (a, b) => a.entity_key === b.entity_key && a.revision === b.revision &&
    a.content_hash === b.content_hash && sameScope(a, b);
  const frame = () => new Promise(done => requestAnimationFrame(done));
  let index, intent, sequence = 0, generation = 0, pending = 0, timer, witness, lastDetail, lastIntentId, external;
  let requireProblem = false;
  const buttons = new Map();

  async function get(path, params) {
    const url = "/math/" + path + "/" + key + (params ? "?" + new URLSearchParams(params) : "");
    const r = await fetch(url, {cache:"no-store", credentials:"omit"});
    if (!r.ok) throw Error((await r.json().catch(() => ({}))).error || "service_unavailable");
    return r.json();
  }
  function clearCard() {
    witness = null;
    $("detail-body").replaceChildren();
    $("detail-title").textContent = "";
    for (const k of ["revision","sourceVersion","attemptId","accessEpoch","contentHash","entityKey",
                      "readerTemplate","rendererVersion","detailId","detailHash","selectionSequence"])
      delete root.dataset[k];
  }
  function empty(message) {
    clearCard();
    $("status").textContent = message;
    for (const b of buttons.values()) b.removeAttribute("aria-current");
  }
  function remember() {
    if (!witness || !intent) return;
    try { sessionStorage.setItem(positionKey, JSON.stringify({
      scope:index.scope, id:intent.id, hash:intent.hash, y:$("active-detail").scrollTop, last:lastDetail
    })); } catch {}
  }
  function forget() {
    try { sessionStorage.removeItem(positionKey); } catch {}
  }
  function saved(scope) {
    try {
      const s = JSON.parse(sessionStorage.getItem(positionKey));
      return sameScope(s?.scope,scope) ? s : null;
    } catch { return null; }
  }
  function navigation(next) {
    const changed = !index || index.revision !== next.revision || !sameScope(index.scope,next.scope);
    index = next;
    if (!changed) return;
    $("heading").textContent = next.title;
    const keep = new Set(next.targets.map(t => t.detail_id));
    for (const [id, b] of buttons) if (!keep.has(id)) { b.remove(); buttons.delete(id); }
    next.targets.forEach((item, i) => {
      let b = buttons.get(item.detail_id);
      if (!b) {
        b = document.createElement("button"); b.type = "button";
        b.addEventListener("click", () => select(item.detail_id));
        buttons.set(item.detail_id,b);
      }
      if (b.textContent !== item.title) b.textContent = item.title;
      const slot = $("detail-nav").children[i];
      if (slot !== b) $("detail-nav").insertBefore(b,slot || null);
    });
    $("detail-sheet").hidden = false;
  }
  function renderContent(data) {
    const fragment = document.createDocumentFragment();
    if (data.detail_id === "overview") {
      for (const s of data.sections) {
        const section = document.createElement("section"), title = document.createElement("h3");
        section.dataset.sectionId = s.id;
        title.textContent = s.title; section.append(title);
        section.insertAdjacentHTML("beforeend",s.html);
        window.MathMethodUI?.prepare(section);
        fragment.append(section);
      }
    } else {
      const section = document.createElement("section");
      section.innerHTML = data.html + (data.scene_html || "");
      fragment.append(section);
    }
    const assets = [...fragment.querySelectorAll("iframe")].map(el =>
      new Promise(done => el.addEventListener("load",done,{once:true})));
    const images = [...fragment.querySelectorAll("img")];
    $("detail-body").replaceChildren(fragment);
    const root=$("detail-body"), groups=new Map();
    for (const section of root.querySelectorAll(".handout-references > .source-handout")) {
      const key=section.dataset.group, uses=section.querySelector(".handout-uses");
      const first=groups.get(key);
      if (data.detail_id==="overview" && first) {
        const collected=first.querySelector(".handout-uses");
        for(const line of [...uses.children])if(![...collected.children].some(item=>item.isEqualNode(line))) collected.append(line);
        section.remove();
      } else groups.set(key,section);
    }
    for(const section of groups.values()){
      const uses=section.querySelector(".handout-uses");section.insertBefore(uses,section.querySelector(".handout-lines"));
      window.MathHandouts?.markRows(section,[...uses.children].map(p=>p.dataset.item));
    }
    window.MathHandouts?.layout(root);
    assets.push(...images.map(el => el.decode()));
    return Promise.all(assets);
  }
  function confirm(data, pick, start) {
    const hash = data.detail_hash || data.content_hash;
    // The ordinary v1 anchor observation can witness this one already-painted card.
    // Navigation buttons never get this id.
    if (data.paint_anchor) $("detail-body").firstElementChild.id = data.paint_anchor;
    Object.assign(root.dataset,{entityKey:key, sourceVersion:data.source_version, attemptId:data.attempt_id,
      accessEpoch:data.access_epoch, revision:data.revision, contentHash:data.content_hash,
      rendererVersion:"math-detail/1", readerTemplate:root.dataset.template, detailId:pick.id,
      detailHash:hash, selectionSequence:sequence});
    witness = {entity_key:key, scope:data.scope, revision:data.revision, content_hash:data.content_hash,
      node_id:data.node_id || null, detail_id:pick.id, detail_hash:hash, viewer_id:viewer,
      sequence, intent_id:lastIntentId, painted:true, receive_to_paint_ms:performance.now()-start};
    intent = {id:pick.id,y:pick.y || 0,hash:pick.id === "overview" ? null : hash};
    if (pick.id !== "overview") lastDetail = {id:pick.id,hash,y:$("active-detail").scrollTop};
    for (const [id,b] of buttons) {
      if (id === pick.id) b.setAttribute("aria-current","step"); else b.removeAttribute("aria-current");
    }
    $("overview").textContent = pick.id === "overview" ? "返回当前详情" : "方法总览";
    $("status").textContent = (data.updated ? "已更新 · " : "") + "v" + data.revision;
    document.title = index.title + " · " + $("detail-title").textContent;
    if (location.hash.startsWith("#sd?")) {
      document.title += " · v" + data.revision + " · " + data.content_hash.slice(0,16);
      if (panelParams.has("sd_hash")) document.title += " · " + hash.slice(0,12);
    }
    remember();
    return {...witness};
  }
  async function draw(pick, scope, ticket, start) {
    const alive = () => ticket === generation && !document.hidden;
    pending = ticket;
    try {
      for (let attempt = 0; attempt < 2; attempt++) {
        const fresh = await get("details");
        if (!alive()) return {status:"superseded"};
        if (fresh.entity_key !== key || !sameScope(fresh.scope,scope)) throw Error("scope_expired");
        if (pick.expectedRevision != null && fresh.revision !== pick.expectedRevision) throw Error("revision_conflict");
        navigation(fresh);
        const params = {...scope,id:pick.id,revision:fresh.revision};
        if (pick.hash) params.base = pick.hash;
        try {
          const data = await get("details",params);
          if (!alive()) return {status:"superseded"};
          if (!sameVersion(data,fresh) || data.detail_id !== pick.id) throw Error("revision_conflict");
          const before = await get("revision");
          if (!alive()) return {status:"superseded"};
          if (!sameScope(before,scope)) throw Error("scope_expired");
          if (!sameVersion(before,data)) throw Error("revision_conflict");
          const sameCard = witness?.detail_id === pick.id && witness.detail_hash === (data.detail_hash || data.content_hash);
          if (!sameCard) {
            clearCard();
            $("detail-title").textContent = pick.id === "overview" ? "方法总览" : data.title;
            let deadline;
            try {
              await Promise.race([renderContent(data), new Promise((_,reject) => {
                deadline = setTimeout(() => reject(Error("asset_unavailable")),4000);
              })]);
            } finally { clearTimeout(deadline); }
            if (!alive()) return {status:"superseded"};
            $("active-detail").scrollTop = pick.y || 0;
          }
          await frame(); await frame();
          if (!alive()) return {status:"superseded"};
          const head = await get("revision");
          if (!alive()) return {status:"superseded"};
          if (!sameScope(head,scope)) throw Error("scope_expired");
          if (!sameVersion(head,data)) throw Error("revision_conflict");
          return confirm(data,pick,start);
        } catch (error) {
          if (error.message !== "revision_conflict" || pick.expectedRevision != null || attempt || !alive()) throw error;
          clearCard();
        }
      }
    } catch (error) {
      if (alive()) {
        empty("此处详情已失效，请重新选择已公开步骤");
        forget(); lastDetail = null; intent = null;
        if (error.message === "scope_expired") {requireProblem = true; clearIndex();}
      }
      return {status:error.message};
    } finally { if (pending === ticket) pending = 0; }
  }
  function select(id, supplied) {
    if (!index || document.hidden) return Promise.resolve({status:"reader_unavailable"});
    const start = performance.now();
    const hash = supplied ? supplied.hash : index.targets.find(t => t.detail_id === id)?.detail_hash;
    if (witness && intent?.id !== "overview") lastDetail = {id:intent.id,hash:intent.hash,y:$("active-detail").scrollTop};
    sequence++; lastIntentId = crypto.randomUUID();
    const pick = {id,hash,y:supplied?.y || 0};
    intent = pick;
    if (witness?.detail_id !== id || pending) empty("正在核对详情");
    return draw(pick,index.scope,++generation,start);
  }
  $("overview").addEventListener("click",() => {
    if (intent?.id === "overview") {
      const back = lastDetail || {id:"section:problem"};
      select(back.id,back);
    } else select("overview");
  });
  // The public owner can read a drawing witness; the math reader never mints a chat URL.
  window.mathDetailBinding = () => index ? {entity_key:key,scope:{...index.scope},viewer_id:viewer,sequence} : null;
  window.mathDetailWitness = () => witness ? structuredClone(witness) : null;
  window.mathFocusSection = async (id,bound) => {
    if (!index || document.hidden || bound.entity_key !== key || !sameScope(index.scope,bound) ||
        index.revision !== bound.revision) return false;
    const target = index.targets.find(t => t.detail_id === id || t.detail_id === "section:"+id);
    if (target) {
      const w = await select(target.detail_id);
      return !!w.painted && w.revision === bound.revision && sameScope(w.scope,bound);
    }
    const overview = await get("details",{...index.scope,id:"overview",revision:bound.revision});
    if (!overview.sections.some(s => s.id === id)) return false;
    const w = await select("overview");
    if (!w.painted || w.revision !== bound.revision || !sameScope(w.scope,bound)) return false;
    const section = [...$("detail-body").children].find(s => s.dataset.sectionId === id);
    section?.scrollIntoView({block:"nearest"});
    return !!section?.getClientRects().length;
  };
  window.mathOpenDetail = async request => {
    const received = performance.now(), startIndex = index;
    if (!index || document.hidden || request.entity_key !== key || request.viewer_id !== viewer)
      return {status:"viewer_mismatch"};
    const head = await get("revision");
    if (index && startIndex === index && !sameScope(head,index.scope)) {requireProblem = true; forget(); clearIndex();}
    if (!sameScope(head,request.scope) || !sameScope(index?.scope,request.scope)) return {status:"scope_expired"};
    if (request.expected_revision != null && request.expected_revision !== head.revision) return {status:"revision_conflict"};
    const pick = {id:request.detail_id,hash:request.detail_hash,y:0,expectedRevision:request.expected_revision};
    if (external && request.sequence === sequence && request.intent_id === lastIntentId) {
      if (request.detail_id !== external.id || request.detail_hash !== external.hash) return {status:"operation_conflict"};
      const receipt = await external.drawing;
      if (request.sequence !== sequence || request.intent_id !== lastIntentId) return {status:"superseded"};
      if (receipt.painted && sameVersion({...receipt,...receipt.scope},head)) return receipt;
      if (!receipt.painted && receipt.status !== "revision_conflict") return receipt;
      external.drawing = draw(pick,request.scope,++generation,received);
      return external.drawing;
    }
    if (!Number.isSafeInteger(request.sequence) || request.sequence <= sequence) return {status:"superseded"};
    if (!request.intent_id || !/^[a-f0-9]{64}$/.test(request.detail_hash)) return {status:"invalid_target"};
    sequence = request.sequence; lastIntentId = request.intent_id;
    if (witness && intent?.id !== "overview") lastDetail = {...intent,y:$("active-detail").scrollTop};
    intent = pick;
    empty("正在核对详情");
    const drawing = draw(pick,request.scope,++generation,received);
    external = {id:pick.id,hash:pick.hash,drawing};
    return drawing;
  };
  function clearIndex() {
    index = null; intent = null; lastDetail = null; external = null; generation++; pending = 0;
    buttons.clear(); $("detail-nav").replaceChildren(); $("heading").textContent = "";
    $("detail-sheet").hidden = true;
    empty("正在核对题目"); document.title = "数学学习";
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
  let lifecycle = 0;
  async function refresh(life) {
    if (life !== lifecycle || document.hidden) return;
    const ticket = generation;
    try {
      const head = await get("revision");
      if (life !== lifecycle || document.hidden || ticket !== generation) return;
      if (head.reader_mode !== "detail" || head.reader_template !== root.dataset.template) {
        clearIndex(); location.reload(); return;
      }
      if (index && !sameScope(index.scope,head)) { requireProblem = true; forget(); clearIndex(); }
      if (!index) {
        const fresh = await get("details");
        if (life !== lifecycle || document.hidden || !sameVersion(fresh,head)) return;
        navigation(fresh);
        const previous = saved(fresh.scope);
        lastDetail = previous?.last || null;
        const first = fresh.targets.find(row => row.detail_id !== "section:problem");
        const id = requestedPanelFocus(fresh, fresh.scope);
        const fromPanel = id && fresh.targets.find(t => (t.detail_id === id || t.detail_id === "section:" + id)
          && (!panelParams.has("sd_hash") || t.detail_hash === panelParams.get("sd_hash")));
        const pick = fromPanel ? {id:fromPanel.detail_id, hash:fromPanel.detail_hash, y:0} :
          previous || {id:!requireProblem && first ? first.detail_id : "section:problem"};
        requireProblem = false;
        await select(pick.id,pick);
      } else if (!pending && ticket === generation && !sameVersion(index,head)) {
        const fresh = await get("details");
        if (ticket !== generation || life !== lifecycle || !sameVersion(fresh,head)) return;
        navigation(fresh);
        if (intent) await draw({...intent,y:$("active-detail").scrollTop},fresh.scope,++generation,performance.now());
      }
    } catch {
      if (life === lifecycle && ticket === generation) {clearIndex(); empty("连接中断，正在重新核对授权");}
    } finally {
      if (life === lifecycle && !document.hidden) timer = setTimeout(() => refresh(life),450);
    }
  }
  function suspend() {remember(); lifecycle++; clearTimeout(timer); clearIndex();}
  function resume() {suspend(); if (!document.hidden) refresh(lifecycle);}
  window.addEventListener("pagehide",suspend);
  window.addEventListener("pageshow",resume);
  document.addEventListener("visibilitychange",resume);
  window.addEventListener("offline",suspend);
  window.addEventListener("online",resume);
})();
