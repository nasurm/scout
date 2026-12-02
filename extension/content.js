// On a GitHub repo or a Hugging Face model, dataset or Space: a small floating pill with Nextfit's verdict, which
// opens into the reason, the setup and a link to the full review. It sits in a shadow root, so the site's styles
// never touch it, and it follows the site's in-page navigation.
(() => {
  const SITE = "https://nextfit.dev";
  const GH_SKIP = new Set(["settings", "orgs", "organizations", "marketplace", "topics", "explore", "notifications", "login", "logout",
    "join", "signup", "features", "sponsors", "pricing", "about", "search", "trending", "collections", "new", "codespaces",
    "issues", "pulls", "discussions", "dashboard", "enterprise", "security", "site", "apps", "users", "readme", "copilot", "events"]);
  const HF_SKIP = new Set(["models", "docs", "blog", "pricing", "settings", "login", "join", "papers", "collections", "organizations",
    "tasks", "learn", "enterprise", "posts", "chat", "spaces", "datasets", "new", "notifications", "search", "api", "huggingface"]);
  const VERDICT = { worth: ["Worth it", "#3FCF8E"], maybe: ["Maybe", "#F2B544"], not: ["Not worth it", "#F26D6D"] };

  function idHere() {
    const p = location.pathname.split("/").filter(Boolean);
    const ok = (s) => s && /^[\w.-]+$/.test(s);
    if (location.hostname === "github.com") {
      if (p.length < 2 || GH_SKIP.has(p[0].toLowerCase()) || !ok(p[0]) || !ok(p[1])) return null;
      return `gh:${p[0]}/${p[1].replace(/\.git$/, "")}`;
    }
    if (location.hostname === "huggingface.co") {
      if (p[0] === "datasets" && ok(p[1]) && ok(p[2])) return `hfd:${p[1]}/${p[2]}`;
      if (p[0] === "spaces" && ok(p[1]) && ok(p[2])) return `hfs:${p[1]}/${p[2]}`;
      if (p.length >= 2 && !HF_SKIP.has(p[0]) && ok(p[0]) && ok(p[1])) return `hf:${p[0]}/${p[1]}`;
    }
    return null;
  }

  let host = null, shown = null;

  function el(tag, attrs, ...kids) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) k === "style" ? (e.style.cssText = v) : e.setAttribute(k, v);
    for (const k of kids) e.append(k);
    return e;
  }

  function clear() {
    if (host) host.remove();
    host = null;
  }

  function draw(id, it) {
    clear();
    if (sessionStorage.getItem("nextfit-hide:" + id)) return;
    host = el("div", { id: "nextfit-pill-host" });
    const root = host.attachShadow({ mode: "closed" });
    root.append(el("style", {}, `
      :host{all:initial}
      .w{position:fixed;right:18px;bottom:18px;z-index:2147483000;font:13px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif;color:#C3CAD6}
      .pill{display:flex;align-items:center;gap:8px;background:#0F141D;border:1px solid #2A3344;border-radius:999px;padding:8px 14px 8px 10px;
            cursor:pointer;box-shadow:0 6px 24px rgba(0,0,0,.35);color:#F5F7FA;font-weight:700}
      .pill.dim{opacity:.72;font-weight:600}
      .dot{width:10px;height:10px;border-radius:50%}
      .brand{color:#4F8CFF;font-weight:800}
      .card{display:none;width:300px;margin-bottom:10px;background:#0F141D;border:1px solid #2A3344;border-radius:16px;padding:14px 16px;
            box-shadow:0 10px 32px rgba(0,0,0,.45)}
      .open .card{display:block}
      .v{font-size:18px;font-weight:800;margin:2px 0 4px}
      .r{color:#F5F7FA;font-weight:600;margin:0 0 8px}
      .m{color:#8C96A8;font-size:12px;margin:0 0 10px}
      a.go{display:inline-block;background:#4F8CFF;color:#fff;text-decoration:none;font-weight:700;border-radius:10px;padding:8px 12px}
      .x{float:right;background:none;border:0;color:#8C96A8;font-size:18px;line-height:1;cursor:pointer;padding:0 0 0 8px}
      .note{color:#8C96A8;font-size:11px;margin-top:8px}`));
    const w = el("div", { class: "w" });
    const close = el("button", { class: "x", title: "Hide on this project", "aria-label": "Hide" }, "×");
    close.onclick = (e) => { e.stopPropagation(); sessionStorage.setItem("nextfit-hide:" + id, "1"); clear(); };
    let card, pill;
    if (it && VERDICT[it.verdict]) {
      const [word, colour] = VERDICT[it.verdict];
      const page = `${SITE}/p/${encodeURI(it.id)}`;
      const facts = [it.effort && `Setup ${it.effort}`, it.licence, it.worded ? "AI review" : "Quick card"].filter(Boolean).join(" · ");
      card = el("div", { class: "card" }, close, el("div", { class: "brand" }, "Nextfit"),
        el("div", { class: "v", style: `color:${colour}` }, word), el("p", { class: "r" }, it.reason || ""),
        el("p", { class: "m" }, `${it.what || ""} ${facts}`), el("a", { class: "go", href: page, target: "_blank", rel: "noopener" }, "Read the full review →"));
      pill = el("div", { class: "pill", role: "button", tabindex: "0", title: "Nextfit's verdict" },
        el("span", { class: "dot", style: `background:${colour}` }), el("span", { class: "brand" }, "Nextfit"), word);
    } else {
      const ask = `${SITE}/?q=${encodeURIComponent(location.origin + location.pathname.split("/").slice(0, /^hf[ds]:/.test(id) ? 4 : 3).join("/"))}`;
      card = el("div", { class: "card" }, close, el("div", { class: "brand" }, "Nextfit"),
        el("p", { class: "r" }, "Not reviewed yet."), el("p", { class: "m" }, "Open it on Nextfit to have it read and reviewed, usually within a few minutes."),
        el("a", { class: "go", href: ask, target: "_blank", rel: "noopener" }, "Get it reviewed →"));
      pill = el("div", { class: "pill dim", role: "button", tabindex: "0", title: "Not on Nextfit yet" },
        el("span", { class: "dot", style: "background:#8C96A8" }), el("span", { class: "brand" }, "Nextfit"), "Not reviewed");
    }
    const toggle = () => w.classList.toggle("open");
    pill.onclick = toggle;
    pill.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); toggle(); } };
    w.append(card, pill);
    root.append(w);
    document.documentElement.append(host);
  }

  function check() {
    const id = idHere();
    if (id === shown) return;
    shown = id;
    if (!id) return clear();
    chrome.runtime.sendMessage({ type: "nextfit-review", id }, (it) => {
      if (chrome.runtime.lastError || idHere() !== id) return;
      draw(id, it);
    });
  }

  check();
  setInterval(check, 1000); // GitHub and Hugging Face change pages without reloading
})();
