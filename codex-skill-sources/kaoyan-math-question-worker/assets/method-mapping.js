/* Enhance only the authorized method fragment. No conversation or learning writes. */
(() => {
  "use strict";
  if (window.MathMethodUI) return;
  const rowSelector = ".method-map[data-interactive] .mapping-row";
  const rows = (within = document) => [...within.querySelectorAll(rowSelector)];
  const pick = row => row.querySelector(".mapping-pick");
  const process = row => row.querySelector("details.mapping-process");
  let followupContext = null;

  function address(row) {
    return [row.closest(".method-map").id, row.dataset.stepKey];
  }
  function findRow(ref) {
    if (!Array.isArray(ref)) return null;
    return rows().find(row => row.closest(".method-map").id === ref[0] && row.dataset.stepKey === ref[1]);
  }

  function prepare(body, {version = 1, numbered = false} = {}) {
    for (const tree of body.querySelectorAll(".mapping-tree")) {
      const map = tree.parentElement;
      if (map.hasAttribute("data-interactive")) continue;
      const legacy = !map.dataset.methodVersion;
      map.classList.add("method-map");
      map.setAttribute("data-interactive", "");
      if (legacy) {
        map.dataset.legacy = "";
        // Old saved projections contain their original ID-scoped stylesheet.
        if (map.nextElementSibling?.matches("style")) map.nextElementSibling.remove();
      }
      if (map.nextElementSibling?.matches("style[data-method-fallback]")) map.nextElementSibling.remove();
      [...tree.querySelectorAll(".mapping-row")].forEach((row, i) => {
        row.dataset.stepKey ||= "legacy-" + version + "-" + i;
        const method = row.querySelector(".mapping-method");
        const label = method.querySelector("span");
        label.classList.add("mapping-label");
        const button = document.createElement("button");
        button.type = "button";
        button.className = "mapping-pick";
        button.dataset.methodControl = "pick";
        button.setAttribute("aria-pressed", "false");
        if (numbered) {
          const number = document.createElement("small");
          number.className = "step-number";
          button.append(number);
        }
        method.prepend(button);
        button.append(label);
        const details = process(row);
        details.firstElementChild.dataset.methodControl = "summary";
        bindKey(row, map.id, row.dataset.stepKey);
        if (followupContext) {
          const status = document.createElement("span");
          status.className = "mapping-feedback";
          status.setAttribute("role", "status");
          if (typeof navigator.clipboard?.writeText === "function") {
            const ask = document.createElement("button");
            ask.type = "button";
            ask.className = "mapping-ask";
            ask.dataset.methodControl = "ask";
            ask.textContent = "复制这步的追问";
            method.append(ask);
          } else {
            status.textContent = "此环境无法复制追问。";
          }
          method.append(status);
        }
      });
    }
  }
  function bindKey(row, mapId, key) {
    row.dataset.stepKey = key;
    const details = process(row);
    details.id = "mm--" + mapId + "--" + key;
    pick(row).setAttribute("aria-controls", details.id);
  }

  function verticalBounds(element) {
    let top = 0, bottom = innerHeight;
    for (let p = element.parentElement; p; p = p.parentElement) {
      if (!/^(auto|scroll|hidden|clip)$/.test(getComputedStyle(p).overflowY)) continue;
      const box = p.getBoundingClientRect();
      top = Math.max(top, box.top + p.clientTop);
      bottom = Math.min(bottom, box.top + p.clientTop + p.clientHeight);
    }
    return {top, bottom};
  }
  function locate(el) {
    const rect = el.getBoundingClientRect(), bounds = verticalBounds(el);
    if (rect.top < bounds.top - 1 || rect.bottom > bounds.bottom + 1) {
      el.scrollIntoView({block: "nearest", inline: "nearest", behavior: "instant"});
    }
  }
  function mark(row, current) {
    row.toggleAttribute("data-current", current);
    pick(row).setAttribute("aria-pressed", String(current));
    if (!current) {
      const status = row.querySelector(".mapping-feedback");
      if (status && row.querySelector(".mapping-ask")) status.textContent = "";
    }
  }
  function choose(row, {open = false, reveal = false} = {}) {
    const scope = row.closest("#sheet") || row.closest(".method-map");
    for (const other of scope.querySelectorAll(".mapping-row[data-current]")) {
      if (other !== row) mark(other, false);
    }
    mark(row, true);
    if (open) process(row).open = true;
    if (reveal) locate(process(row).firstElementChild);
  }
  function ensureCurrent(scope) {
    const first = scope.querySelector(rowSelector);
    if (first && !scope.querySelector(".mapping-row[data-current]")) choose(first);
  }

  async function copyQuestion(row) {
    const message = row.querySelector(".mapping-feedback");
    try {
      const context = await followupContext?.(row);
      if (!context || !row.isConnected || document.hidden) {
        message.textContent = "页面已更新，请重新选择步骤。";
        return;
      }
      if (!navigator.clipboard?.writeText) throw Error("clipboard unavailable");
      await navigator.clipboard.writeText(context);
      message.textContent = "已复制";
    } catch {
      message.textContent = "复制未完成，可在聊天中写出这一步的名称。";
    }
  }
  document.addEventListener("click", event => {
    const control = event.target.closest?.("[data-method-control]");
    const row = control?.closest(rowSelector);
    if (!row) return;
    switch (control.dataset.methodControl) {
      case "pick":
        control.focus({preventScroll: true});
        choose(row, {open: true, reveal: true});
        break;
      case "summary":
        choose(row); // Disclosure is still handled natively, including Enter and Space.
        break;
      case "ask":
        copyQuestion(row);
        break;
    }
  });
  document.addEventListener("keydown", event => {
    const row = event.target.closest?.(rowSelector);
    if (!row || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const map = row.closest(".method-map");
    let next;
    if (event.key === "Escape") {
      next = (row.closest("#sheet") || map).querySelector(".mapping-row[data-current]");
    } else if (event.target === pick(row)) {
      const steps = rows(map), i = steps.indexOf(row);
      switch (event.key) {
        case "ArrowDown": next = steps[Math.min(i + 1, steps.length - 1)]; break;
        case "ArrowUp": next = steps[Math.max(i - 1, 0)]; break;
        case "Home": next = steps[0]; break;
        case "End": next = steps.at(-1); break;
      }
    }
    if (!next) return;
    event.preventDefault();
    pick(next).focus({preventScroll: true});
    if (event.key === "Escape") locate(pick(next));
    else choose(next, {open: true, reveal: true});
  });

  function capture() {
    const all = rows(), current = all.find(r => r.hasAttribute("data-current"));
    return {
      selected: current && address(current),
      steps: all.map(row => [...address(row), process(row).open]),
      focus: focusRef(document.activeElement)
    };
  }
  function focusRef(el) {
    const row = el?.closest(rowSelector);
    return row && el.dataset.methodControl ? [...address(row), el.dataset.methodControl] : null;
  }
  function restore(state) {
    if (!state) return;
    const live = new Map(rows().map(row => [process(row).id, row]));
    for (const [map, key, open] of state.steps || []) {
      const row = live.get("mm--" + map + "--" + key);
      if (row) process(row).open = open;
    }
    const selected = findRow(state.selected);
    if (selected) choose(selected);
    restoreFocus(state.focus);
  }
  function restoreFocus(ref) {
    const row = findRow(ref);
    if (!row) return;
    const target = [...row.querySelectorAll("[data-method-control]")].find(el => el.dataset.methodControl === ref[2]);
    if (target && target !== document.activeElement) target.focus({preventScroll: true});
  }

  function syncTextBlock(old, next) {
    if (!old.isEqualNode(next)) old.replaceChildren(...next.childNodes);
  }
  function patchDetail(old, next) {
    if (old.isEqualNode(next)) return;
    // These three published headings identify calculation, formulas and conclusions.
    const groups = new Map([...old.children].map(group => [group.firstElementChild.textContent, group]));
    for (const [i, incoming] of [...next.children].entries()) {
      const heading = incoming.firstElementChild.textContent, group = groups.get(heading);
      if (!group) {
        old.insertBefore(incoming, old.children[i] || null);
        continue;
      }
      groups.delete(heading);
      if (old.children[i] !== group) old.insertBefore(group, old.children[i] || null);
      const lines = [...incoming.children].slice(1);
      lines.forEach((line, j) => {
        const prior = group.children[j + 1];
        if (prior) syncTextBlock(prior, line);
        else group.append(line);
      });
      while (group.children.length > lines.length + 1) group.lastElementChild.remove();
    }
    for (const stale of groups.values()) stale.remove();
  }
  function signature(list) {
    const seen = new Set(), result = [];
    for (const li of list.children) {
      const label = li.firstElementChild.querySelector(".mapping-label").innerHTML;
      if (seen.has(label)) return null;
      seen.add(label);
      const children = li.querySelector(":scope > ul");
      const childShape = children ? signature(children) : [];
      if (childShape === null) return null;
      result.push([label, childShape]);
    }
    return result;
  }
  function patchList(list, nextList) {
    const existing = new Map([...list.children].map(li => [li.firstElementChild.dataset.stepKey, li]));
    for (const [i, incoming] of [...nextList.children].entries()) {
      const next = incoming.firstElementChild, key = next.dataset.stepKey;
      const li = existing.get(key);
      if (!li) {
        list.insertBefore(incoming, list.children[i] || null);
        continue;
      }
      existing.delete(key);
      if (list.children[i] !== li) list.insertBefore(li, list.children[i] || null);
      const row = li.firstElementChild;
      // The disclosure, its summary, the method and their listeners keep their identity.
      for (const selector of [".mapping-label", ".mapping-preview"]) {
        syncTextBlock(row.querySelector(selector), next.querySelector(selector));
      }
      patchDetail(row.querySelector(".mapping-detail"), next.querySelector(".mapping-detail"));
      const children = li.querySelector(":scope > ul"), nextChildren = incoming.querySelector(":scope > ul");
      if (children && nextChildren) patchList(children, nextChildren);
      else if (children) children.remove();
      else if (nextChildren) li.append(nextChildren);
    }
    for (const stale of existing.values()) stale.remove();
  }
  function reconcile(map, incoming) {
    const tree = map.querySelector(".mapping-tree"), nextTree = incoming.querySelector(".mapping-tree");
    if (map.hasAttribute("data-legacy") && !incoming.hasAttribute("data-legacy")) {
      // An identical, unambiguous tree allows an already-saved edition to adopt the new keys.
      const shape = signature(tree);
      if (shape && JSON.stringify(shape) === JSON.stringify(signature(nextTree))) {
        const next = rows(incoming);
        rows(map).forEach((row, i) => bindKey(row, map.id, next[i].dataset.stepKey));
      }
      delete map.dataset.legacy;
    }
    const focused = capture().focus;
    patchList(tree, nextTree);
    map.setAttribute("aria-label", incoming.getAttribute("aria-label"));
    if (incoming.dataset.methodVersion) map.dataset.methodVersion = incoming.dataset.methodVersion;
    if (document.activeElement === document.body) restoreFocus(focused);
  }

  window.MathMethodUI = {
    version: "2.0.0", prepare, capture, restore, findRow, address, focusRef,
    reconcile, ensureCurrent, followups: provider => { followupContext = provider; }
  };
  function exported() {
    if (document.getElementById("sheet")) return;
    prepare(document);
    document.querySelectorAll(".method-map").forEach(ensureCurrent);
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", exported, {once: true});
  else exported();
})();
