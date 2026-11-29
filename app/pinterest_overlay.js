// Barre "Import / Cutout / 2x / 4x" affichée au survol des images Pinterest.
// Communique avec l'application via console.log("YTR:" + JSON) (lu côté Python).
(function () {
  if (window.__ytrInstalled) return;
  window.__ytrInstalled = true;

  const css = `
  #ytr-bar{position:fixed;z-index:2147483647;display:none;align-items:center;gap:4px;padding:4px;
    background:rgba(18,18,22,.88);border:1px solid rgba(255,255,255,.08);border-radius:10px;
    font:600 12px "Segoe UI",Inter,sans-serif;backdrop-filter:blur(6px);box-shadow:0 6px 20px rgba(0,0,0,.45);
    user-select:none}
  #ytr-bar button{all:unset;cursor:pointer;display:inline-flex;align-items:center;gap:5px;height:26px;
    padding:0 10px;border-radius:7px;white-space:nowrap}
  #ytr-bar .imp{background:#d9ccff;color:#1b1430}
  #ytr-bar .imp:hover{background:#e7deff}
  #ytr-bar .cut{background:#24331a;color:#c3f03a;border-radius:7px 0 0 7px;padding-right:8px}
  #ytr-bar .cut:hover{background:#2e4220}
  #ytr-bar .more{background:#24331a;color:#c3f03a;border-radius:0 7px 7px 0;padding:0 6px;margin-left:-3px;
    border-left:1px solid rgba(0,0,0,.35)}
  #ytr-bar .more:hover{background:#2e4220}
  #ytr-bar .up{background:#241d36;color:#b9a6ff}
  #ytr-bar .up:hover{background:#30264a}
  #ytr-bar .busy{opacity:.6;pointer-events:none}
  #ytr-bar .ok{background:#1f6b3f!important;color:#fff!important}
  #ytr-bar .err{background:#6b1f1f!important;color:#fff!important}
  #ytr-menu{position:fixed;z-index:2147483647;display:none;flex-direction:column;padding:4px;
    background:rgba(24,24,29,.96);border:1px solid rgba(255,255,255,.1);border-radius:8px;
    font:600 12px "Segoe UI",Inter,sans-serif}
  #ytr-menu button{all:unset;cursor:pointer;padding:7px 12px;border-radius:5px;color:#e8e8ea}
  #ytr-menu button:hover{background:#393940}`;
  const style = document.createElement("style");
  style.textContent = css;
  document.documentElement.appendChild(style);

  const svg = {
    imp: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 4v11M7 10l5 5 5-5M5 20h14"/></svg>',
    cut: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><circle cx="6" cy="6" r="3"/><circle cx="6" cy="18" r="3"/><path d="M20 4L8.1 15.9M14.5 14.5L20 20M8.1 8.1L12 12"/></svg>',
    up: '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 20L14 10M14 10v6M14 10H8"/><path d="M17 3l1 2 2 1-2 1-1 2-1-2-2-1 2-1z"/></svg>',
    down: '<svg width="10" height="10" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3" stroke-linecap="round"><path d="M6 9l6 6 6-6"/></svg>',
  };

  const bar = document.createElement("div");
  bar.id = "ytr-bar";
  bar.innerHTML =
    `<button class="imp" data-ops="" title="Télécharger l'image en pleine résolution">${svg.imp}Import</button>` +
    `<button class="cut" data-ops="cutout" title="Supprimer le fond (PNG transparent)">${svg.cut}Cutout</button>` +
    `<button class="more" title="Cutout + agrandissement">${svg.down}</button>` +
    `<button class="up" data-ops="x2" title="Agrandir x2 par IA (mêmes proportions)">${svg.up}2x</button>` +
    `<button class="up" data-ops="x4" title="Agrandir x4 par IA (mêmes proportions)">${svg.up}4x</button>`;
  const menu = document.createElement("div");
  menu.id = "ytr-menu";
  menu.innerHTML = `<button data-ops="cutout,x2">Cutout + 2x</button><button data-ops="cutout,x4">Cutout + 4x</button>`;
  document.documentElement.appendChild(bar);
  document.documentElement.appendChild(menu);

  let current = null, hideTimer = null, nextId = 1;
  const pending = {};

  function pinImage(el) {
    if (!el || el.tagName !== "IMG") return null;
    const s = el.currentSrc || el.src || "";
    if (!/i\.pinimg\.com/.test(s)) return null;
    const r = el.getBoundingClientRect();
    if (r.width < 110 || r.height < 80) return null;     // avatars, icônes…
    return el;
  }

  function bestSrc(img) {
    let best = img.currentSrc || img.src, bw = 0;
    (img.srcset || "").split(",").forEach(part => {
      const [u, w] = part.trim().split(/\s+/);
      const n = parseFloat(w) || 0;
      if (u && n >= bw) { best = u; bw = n; }
    });
    return best;
  }

  function place() {
    if (!current || !current.isConnected) { hide(true); return; }
    const r = current.getBoundingClientRect();
    if (r.bottom < 0 || r.top > innerHeight) { hide(true); return; }
    bar.style.display = "flex";
    const bw = bar.offsetWidth, bh = bar.offsetHeight;
    let x = r.left + (r.width - bw) / 2, y = r.bottom - bh - 10;
    x = Math.max(r.left + 4, Math.min(x, r.right - bw - 4));
    if (bw > r.width - 8) x = r.left + (r.width - bw) / 2;
    bar.style.left = Math.round(Math.max(4, x)) + "px";
    bar.style.top = Math.round(Math.max(r.top + 4, y)) + "px";
  }

  function show(img) {
    clearTimeout(hideTimer);
    if (current !== img) {
      current = img;
      bar.querySelectorAll("button").forEach(b => b.classList.remove("busy", "ok", "err"));
      const id = img.dataset.ytrId;
      if (id && pending[id]) pending[id].classList.add("busy");
      menu.style.display = "none";
    }
    place();
  }

  function hide(now) {
    clearTimeout(hideTimer);
    const go = () => { bar.style.display = "none"; menu.style.display = "none"; current = null; };
    if (now) go(); else hideTimer = setTimeout(go, 250);
  }

  let raf = 0, lastX = 0, lastY = 0;
  document.addEventListener("mousemove", e => {
    lastX = e.clientX; lastY = e.clientY;
    if (raf) return;
    raf = requestAnimationFrame(() => {
      raf = 0;
      const els = document.elementsFromPoint(lastX, lastY);
      if (els.includes(bar) || els.includes(menu)) { clearTimeout(hideTimer); return; }
      for (const el of els) {
        const img = pinImage(el);
        if (img) { show(img); return; }
        // les tuiles Pinterest posent un calque au-dessus de l'image : on cherche dessous
        if (el.querySelector) {
          const inner = el.querySelector('img[src*="i.pinimg.com"]');
          const r = inner && inner.getBoundingClientRect();
          if (r && lastX >= r.left && lastX <= r.right && lastY >= r.top && lastY <= r.bottom && pinImage(inner)) {
            show(inner); return;
          }
        }
        if (el === document.body) break;
      }
      if (current) hide(false);
    });
  }, true);
  addEventListener("scroll", () => current && place(), true);
  addEventListener("resize", () => current && place());

  function send(ops, btn) {
    if (!current) return;
    const img = current;
    const id = img.dataset.ytrId || String(nextId++);
    img.dataset.ytrId = id;
    pending[id] = btn;
    btn.classList.add("busy");
    const title = (img.alt || document.title || "image").replace(/\s+/g, " ").trim().slice(0, 120);
    console.log("YTR:" + JSON.stringify({ id, src: bestSrc(img), title, ops: ops ? ops.split(",") : [] }));
  }

  window.__ytrDone = function (id, ok) {
    const btn = pending[id];
    delete pending[id];
    if (!btn) return;
    btn.classList.remove("busy");
    btn.classList.add(ok ? "ok" : "err");
    setTimeout(() => btn.classList.remove("ok", "err"), 2200);
  };

  for (const el of [bar, menu]) {
    for (const t of ["pointerdown", "mousedown", "mouseup", "click", "dblclick"]) {
      el.addEventListener(t, e => {
        e.stopPropagation();
        if (t !== "click") { e.preventDefault(); return; }
        e.preventDefault();
        const b = e.target.closest("button");
        if (!b) return;
        if (b.classList.contains("more")) {
          const r = b.getBoundingClientRect();
          menu.style.display = menu.style.display === "flex" ? "none" : "flex";
          menu.style.left = Math.round(r.left - 40) + "px";
          menu.style.top = Math.round(r.bottom + 4) + "px";
          return;
        }
        menu.style.display = "none";
        const target = el === menu ? bar.querySelector(".cut") : b;
        send(b.dataset.ops || "", target);
      }, true);
    }
  }
})();
