/* Nextfit's first-visit tour: a floating pill invites new visitors ("New here? 30-second tour"); tapping it grows into a
   glass card that walks through the real page with a gliding spotlight. The visitor does the steps themselves (taps a
   suggestion that types into the search, opens a real review), and it ends on the weekly briefing.
   Shown once: finishing it or closing it is remembered on this device. ?tour=1 shows it again. No libraries. */
(function () {
  "use strict";
  var KEY = "nextfit-tour", root = document.documentElement, forced = /[?&]tour=1\b/.test(location.search);
  function seen() { try { return !!localStorage.getItem(KEY); } catch (e) { return false; } }
  function remember(v) { try { localStorage.setItem(KEY, v); } catch (e) {} }
  if (!forced && (seen() || location.hash.length > 1)) return;
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  var T = {
    en: {
      invite: "New here?", invite2: "30-second tour", close: "Close",
      s1t: "Nextfit in 30 seconds", s1: "Every hour Nextfit reads the newest open-source tools and AI models on GitHub and Hugging Face, and tells you in plain words which are worth it.", s1b: "Show me",
      s2t: "A map of software", s2: "Each part of an app has its own tools: frontend, database, AI, hosting. Tap a part any time to see the ones for it.",
      s3t: "Or just say what you need", s3: "Tap one and watch:", chips: ["a free CRM", "password manager", "website analytics"],
      s4t: "Every tool gets a verdict", s4: "A plain-English review and one of three answers: Worth it, Maybe or Not worth it. Tap it to see why.", s4b: "Open it for me",
      s5t: "The full review", s5: "What it does, who it is for, what it takes to run, and the reason behind the verdict. No README needed.",
      s7t: "Use Claude a lot?", s7: "The 10 best skills to give Claude, rated out of 10, each shown at work. Copy one and drop it into Claude.", s7b: "Open the Top 10", s7n: "Claude + ",
      s6t: "That's Nextfit.", s6: "Want the best new tools that fit you, in one short email a week?", s6b: "Let's set up your briefing", s6c: "Maybe later",
      next: "Next", step: "{n} of {t}"
    },
    ar: {
      invite: "جديد هنا؟", invite2: "جولة في 30 ثانية", close: "إغلاق",
      s1t: "Nextfit في 30 ثانية", s1: "كل ساعة يقرأ Nextfit أحدث الأدوات المفتوحة المصدر ونماذج الذكاء الاصطناعي على GitHub و Hugging Face، ويقول لك بكلام بسيط أيها يستحق.", s1b: "ورّني",
      s2t: "خريطة للبرمجيات", s2: "كل جزء من التطبيق له أدواته: الواجهة، قاعدة البيانات، الذكاء الاصطناعي، الاستضافة. اضغط أي جزء متى ما بغيت تشوف أدواته.",
      s3t: "أو قل وش تحتاج", s3: "اضغط واحد وشوف:", chips: ["a free CRM", "password manager", "website analytics"],
      s4t: "كل أداة لها حكم", s4: "مراجعة بكلام بسيط وواحد من ثلاثة أحكام: تستحق، ربما، أو لا تستحق. اضغطها وشوف ليش.", s4b: "افتحها لي",
      s5t: "المراجعة الكاملة", s5: "وش تسوي، لمين، وش تحتاج عشان تشتغل، وسبب الحكم. بدون ما تقرأ README.",
      s7t: "تستخدم Claude كثير؟", s7: "أفضل 10 مهارات تضيفها إلى Claude، مقيّمة من 10، وكل وحدة تشوفها وهي تشتغل. انسخ وحدة وحطها في Claude.", s7b: "افتح أفضل 10", s7n: "Claude + ",
      s6t: "هذا هو Nextfit.", s6: "تبي أفضل الأدوات الجديدة اللي تناسبك، في إيميل قصير كل أسبوع؟", s6b: "نجهز نشرتك سوا؟", s6c: "بعدين",
      next: "التالي", step: "{n} من {t}"
    }
  };
  function t(k) { var d = T[root.lang === "ar" ? "ar" : "en"]; return d[k] != null ? d[k] : T.en[k]; }
  function $(s) { return document.querySelector(s); }
  function visible(el) { if (!el) return false; var r = el.getBoundingClientRect(); return r.width > 40 && r.height > 20 && getComputedStyle(el).visibility !== "hidden"; }

  var css = [
    ".nt-pill{position:fixed;z-index:60;bottom:calc(16px + env(safe-area-inset-bottom));inset-inline-end:16px;display:flex;align-items:center;gap:10px;padding:6px 8px 6px 6px;border-radius:999px;border:0;cursor:pointer;color:var(--ink,#F5F7FA);font:600 13px/1.2 var(--font,system-ui);background:color-mix(in srgb,var(--surface,#141A25) 78%,transparent);backdrop-filter:blur(14px) saturate(1.4);-webkit-backdrop-filter:blur(14px) saturate(1.4);box-shadow:0 12px 40px rgb(0 0 0/.35);isolation:isolate}",
    ".nt-pill::before{content:'';position:absolute;inset:-1.5px;border-radius:inherit;padding:1.5px;background:conic-gradient(from var(--nt-a,0deg),#4F8CFF,#B79CFF,#3FCF8E,#4F8CFF);-webkit-mask:linear-gradient(#000 0 0) content-box,linear-gradient(#000 0 0);-webkit-mask-composite:xor;mask-composite:exclude;animation:nt-spin 4s linear infinite;z-index:-1}",
    "@property --nt-a{syntax:'<angle>';inherits:false;initial-value:0deg}@keyframes nt-spin{to{--nt-a:360deg}}",
    ".nt-pill .nt-orb{width:34px;height:34px;border-radius:50%;display:grid;place-items:center;background:radial-gradient(circle at 30% 30%,#8DB4FF,#4F8CFF 55%,#2F5FD0);color:#fff;box-shadow:0 0 0 0 rgb(79 140 255/.6);animation:nt-ping 2.4s ease-out infinite}",
    ".nt-pill .nt-orb svg{width:17px;height:17px}.nt-pill b{display:block;font-weight:800}.nt-pill small{display:block;color:var(--muted,#8C96A8);font-weight:600;font-size:11.5px;margin-top:1px}",
    ".nt-pill .nt-x{width:24px;height:24px;border-radius:50%;display:grid;place-items:center;color:var(--muted,#8C96A8);margin-inline-start:2px}.nt-pill .nt-x:hover{background:var(--soft,#1A212E);color:var(--ink,#fff)}",
    ".nt-pill.in{animation:nt-in .6s cubic-bezier(.2,1.4,.4,1) both,nt-bob 4s ease-in-out .6s infinite}",
    "@keyframes nt-in{from{opacity:0;transform:translateY(24px) scale(.6)}}@keyframes nt-bob{50%{transform:translateY(-4px)}}",
    "@keyframes nt-ping{70%{box-shadow:0 0 0 12px rgb(79 140 255/0)}100%{box-shadow:0 0 0 0 rgb(79 140 255/0)}}",
    "body.nt-on .hero3d-wrap,body.nt-on .hero3d-wrap *{pointer-events:none!important}",
    ".nt-spot{position:fixed;z-index:61;pointer-events:none;border-radius:14px;box-shadow:0 0 0 200vmax rgb(5 8 12/.62);transition:top .5s cubic-bezier(.2,.85,.25,1),left .5s cubic-bezier(.2,.85,.25,1),width .5s cubic-bezier(.2,.85,.25,1),height .5s cubic-bezier(.2,.85,.25,1),opacity .35s}",
    ".nt-spot::after{content:'';position:absolute;inset:-3px;border-radius:inherit;border:2px solid #4F8CFF;box-shadow:0 0 24px rgb(79 140 255/.55);animation:nt-glow 1.8s ease-in-out infinite}",
    "@keyframes nt-glow{50%{opacity:.45}}",
    ".nt-card{position:fixed;z-index:62;width:min(350px,calc(100vw - 24px));padding:16px 16px 14px;border-radius:20px;color:var(--ink,#F5F7FA);font:14px/1.55 var(--font,system-ui);background:color-mix(in srgb,var(--surface,#141A25) 86%,transparent);backdrop-filter:blur(18px) saturate(1.5);-webkit-backdrop-filter:blur(18px) saturate(1.5);border:1px solid var(--line2,#313B4E);box-shadow:0 30px 80px rgb(0 0 0/.5);transition:top .5s cubic-bezier(.2,.85,.25,1),left .5s cubic-bezier(.2,.85,.25,1)}",
    ".nt-card .nt-top{display:flex;align-items:center;gap:8px;margin-bottom:8px}.nt-card .nt-bar{flex:1;height:4px;border-radius:2px;background:var(--line,#232B3A);overflow:hidden}",
    ".nt-card .nt-bar i{display:block;height:100%;border-radius:2px;background:linear-gradient(90deg,#4F8CFF,#B79CFF);transition:width .5s cubic-bezier(.2,.85,.25,1)}",
    ".nt-card .nt-n{font-size:11.5px;color:var(--muted,#8C96A8);font-variant-numeric:tabular-nums;white-space:nowrap}",
    ".nt-card .nt-close{width:28px;height:28px;border:0;border-radius:9px;background:transparent;color:var(--muted,#8C96A8);display:grid;place-items:center;cursor:pointer}.nt-card .nt-close:hover{background:var(--soft,#1A212E);color:var(--ink,#fff)}",
    ".nt-card h3{margin:0 0 4px;font-size:17px;font-weight:800;letter-spacing:-.02em}.nt-card p{margin:0;color:var(--ink2,#C3CAD6)}",
    ".nt-body>*{animation:nt-rise .45s cubic-bezier(.2,.8,.2,1) both}.nt-body>*:nth-child(2){animation-delay:.05s}.nt-body>*:nth-child(3){animation-delay:.1s}.nt-body>*:nth-child(4){animation-delay:.15s}",
    "@keyframes nt-rise{from{opacity:0;transform:translateY(8px)}}",
    ".nt-chips{display:flex;flex-wrap:wrap;gap:6px;margin-top:10px}.nt-chips button{border:1px solid var(--accent-line,rgb(79 140 255/.38));background:var(--accent-soft,rgb(79 140 255/.13));color:var(--accent-ink,#9DBEFF);border-radius:999px;padding:6px 12px;font:600 13px var(--font,system-ui);cursor:pointer;direction:ltr;transition:transform .15s}",
    ".nt-chips button:hover{transform:translateY(-2px)}.nt-chips button:active{transform:scale(.96)}",
    ".nt-acts{display:flex;gap:8px;margin-top:14px}.nt-btn{flex:1;height:42px;border-radius:12px;border:0;font:700 14px var(--font,system-ui);cursor:pointer;display:inline-flex;align-items:center;justify-content:center;gap:6px;text-decoration:none}",
    ".nt-btn.p{background:var(--accent,#4F8CFF);color:var(--on-accent,#fff)}.nt-btn.p:hover{background:var(--accent-hi,#6FA1FF)}.nt-btn.g{flex:none;padding:0 14px;background:transparent;color:var(--ink2,#C3CAD6);box-shadow:inset 0 0 0 1px var(--line2,#313B4E)}",
    ":root[dir=rtl] .nt-btn .nt-arr{transform:scaleX(-1)}",
    ".nt-wait{display:inline-flex;align-items:center;gap:8px;margin-top:12px;font-size:12.5px;color:var(--muted,#8C96A8)}.nt-wait i{width:8px;height:8px;border-radius:50%;background:#3FCF8E;animation:nt-ping2 1.4s ease-out infinite}",
    "@keyframes nt-ping2{0%{box-shadow:0 0 0 0 rgb(63 207 142/.6)}100%{box-shadow:0 0 0 10px rgb(63 207 142/0)}}",
    ".nt-demo{margin-top:10px;display:flex;flex-direction:column;gap:6px;direction:ltr}.nt-demo .m{max-width:92%;padding:7px 10px;border-radius:12px;font-size:12.5px;line-height:1.45;text-align:start;unicode-bidi:plaintext;animation:nt-rise .35s cubic-bezier(.2,.9,.3,1.2) both}",
    ".nt-demo .me{align-self:flex-end;background:var(--accent,#4F8CFF);color:#fff;border-bottom-right-radius:4px}.nt-demo .ai{align-self:flex-start;background:var(--soft,#1A212E);color:var(--ink,#F5F7FA);border-bottom-left-radius:4px;box-shadow:inset 0 0 0 1px rgb(193 95 60/.45)}",
    ".nt-demo .cmd{font:600 12px var(--mono,monospace);background:rgb(255 255 255/.2);border-radius:5px;padding:0 4px;unicode-bidi:isolate}.nt-demo .who{display:block;font-size:10.5px;font-weight:700;color:#E08A68;margin-bottom:1px;unicode-bidi:isolate}",
    ".nt-spark{position:fixed;z-index:63;width:8px;height:8px;border-radius:2px;pointer-events:none}",
    "@media (max-width:600px){.nt-card{left:12px!important;right:12px!important;width:auto;top:auto!important;bottom:calc(12px + env(safe-area-inset-bottom))}}",
    "@media (prefers-reduced-motion:reduce){.nt-pill,.nt-pill::before,.nt-orb,.nt-spot,.nt-spot::after,.nt-card,.nt-body>*{animation:none!important;transition:none!important}}"
  ].join("\n");

  var ICON = {
    spark: '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2c.5 4.6 2.9 7.5 10 10-7.1 2.5-9.5 5.4-10 10-.5-4.6-2.9-7.5-10-10 7.1-2.5 9.5-5.4 10-10Z"/></svg>',
    x: '<svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" aria-hidden="true"><path d="M18 6 6 18M6 6l12 12"/></svg>',
    arr: '<svg class="nt-arr" viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M5 12h14M13 6l6 6-6 6"/></svg>'
  };

  var pill, spot, card, steps, at = -1, target = null, raf = 0, poll = 0, typing = 0, follow = 0, slow = 0;

  function el(tag, cls, html) { var e = document.createElement(tag); if (cls) e.className = cls; if (html != null) e.innerHTML = html; return e; }
  function esc(s) { return String(s).replace(/[&<>"]/g, function (c) { return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]; }); }

  // ---- the floating invitation ----
  function invite() {
    if (document.body.classList.contains("signed") && !forced) return;  // a signed-in reader already knows Nextfit
    var st = el("style"); st.textContent = css; document.head.appendChild(st);
    pill = el("button", "nt-pill", '<span class="nt-orb">' + ICON.spark + '</span><span><b>' + esc(t("invite")) + "</b><small>" + esc(t("invite2")) + '</small></span><span class="nt-x" role="button" aria-label="' + esc(t("close")) + '">' + ICON.x + "</span>");
    pill.type = "button";
    document.body.appendChild(pill);
    requestAnimationFrame(function () { pill.classList.add("in"); });
    // never beside the site's own briefing invite: the pill steps aside while it is up, and comes back once it is answered
    var inv = document.getElementById("invite");
    if (inv) {
      var sync = function () { if (!pill) return mo.disconnect(); pill.style.display = inv.hidden ? "" : "none"; if (inv.hidden) { pill.classList.remove("in"); void pill.offsetWidth; pill.classList.add("in"); } };
      var mo = new MutationObserver(sync); mo.observe(inv, { attributes: true, attributeFilter: ["hidden"] });
      if (!inv.hidden) pill.style.display = "none";
    }
    pill.addEventListener("click", function (e) {
      if (e.target.closest(".nt-x")) { remember("dismissed"); vanish(pill); return; }
      start();
    });
  }
  function vanish(node, done) {
    if (!node) return done && done();
    if (reduce || !node.animate) { node.remove(); return done && done(); }
    node.animate([{ opacity: 1, transform: "scale(1)" }, { opacity: 0, transform: "scale(.85)" }], { duration: 220, easing: "ease-in" }).onfinish = function () { node.remove(); if (done) done(); };
  }

  // ---- the steps: a target on the page, what to say, and what the visitor does ----
  function build() {
    var s = [];
    s.push({ title: "s1t", text: "s1", btn: "s1b" });
    if (visible($("#hero3d")) && !document.querySelector(".hero3d.nx-off")) s.push({ target: function () { return $("#hero3d-wrap"); }, title: "s2t", text: "s2", btn: "next" });
    s.push({ target: function () { return $(".search"); }, title: "s3t", text: "s3", chips: true,
      wait: function () { var q = $("#q"); return !!(q && q.value.trim() && document.querySelector("#list .row")); } });
    s.push({ target: function () { return document.querySelector("#list .row"); }, title: "s4t", text: "s4", btn: "s4b",
      act: function () { var r = document.querySelector("#list .row"); if (r) r.click(); },
      wait: function () { return document.body.classList.contains("viewing") && !!$(".p-top"); } });
    s.push({ target: function () { return $(".p-top"); }, title: "s5t", text: "s5", btn: "next" });
    s.push({ target: function () { return visible($(".t9row")) ? $(".t9row") : visible($(".cat summary .t9")) ? $(".cat summary .t9") : null; }, soft: true,
      title: "s7t", text: "s7", skills: true });
    s.push({ title: "s6t", text: "s6", cta: true });
    return s;
  }

  function start() {
    steps = build();
    document.body.classList.add("nt-on");  // while the tour runs, the 3D map ignores the mouse: no hover effects under the pointer
    spot = el("div", "nt-spot"); spot.style.opacity = "0"; document.body.appendChild(spot);
    card = el("div", "nt-card"); card.setAttribute("role", "dialog"); card.setAttribute("aria-live", "polite");
    document.body.appendChild(card);
    // the pill grows into the card
    var from = pill.getBoundingClientRect();
    go(0, true);
    if (!reduce && card.animate) {
      var to = card.getBoundingClientRect();
      card.animate([{ transform: "translate(" + (from.left - to.left) + "px," + (from.top - to.top) + "px) scale(" + (from.width / to.width) + "," + (from.height / to.height) + ")", opacity: .4, transformOrigin: "top left" },
                    { transform: "none", opacity: 1, transformOrigin: "top left" }], { duration: 480, easing: "cubic-bezier(.2,.9,.25,1)" });
    }
    pill.remove(); pill = null;
    addEventListener("resize", place); addEventListener("scroll", place, true);
    document.addEventListener("keydown", onKey);
    follow = setInterval(layout, 120);
  }

  function go(i, first) {
    clearInterval(poll); clearInterval(typing);
    clearTimeout(slow);
    var s = steps[i];
    if (s.target && !s.soft && !s.target()) { if (i + 1 < steps.length) return go(i + 1); return end("done"); }
    at = i; target = s.target ? s.target() : null;
    var n = steps.length;
    var h = '<div class="nt-top"><span class="nt-bar"><i style="width:' + Math.round((i + 1) / n * 100) + '%"></i></span><span class="nt-n">' + esc(t("step").replace("{n}", i + 1).replace("{t}", n)) + '</span><button type="button" class="nt-close" aria-label="' + esc(t("close")) + '">' + ICON.x + "</button></div>";
    h += '<div class="nt-body"><h3>' + esc(t(s.title)) + "</h3><p>" + esc(t(s.text)) + "</p>";
    if (s.chips) h += '<div class="nt-chips">' + t("chips").map(function (c) { return '<button type="button" data-q="' + esc(c) + '">' + esc(c) + "</button>"; }).join("") + "</div>";
    if (s.skills) h += '<div class="nt-demo" id="nt-demo"></div><div class="nt-acts"><a class="nt-btn p" href="skills">' + esc(t("s7b")) + ICON.arr + '</a><button type="button" class="nt-btn g" data-next>' + esc(t("next")) + "</button></div>";
    if (s.cta) h += '<div class="nt-acts"><a class="nt-btn p" href="account?from=tour">' + esc(t("s6b")) + ICON.arr + '</a><button type="button" class="nt-btn g" data-end>' + esc(t("s6c")) + "</button></div>";
    else if (s.btn) h += '<div class="nt-acts"><button type="button" class="nt-btn p" data-next>' + esc(t(s.btn)) + ICON.arr + "</button></div>";
    if (s.wait && !s.chips) h += '<div class="nt-wait"><i></i>' + esc(root.lang === "ar" ? "بانتظارك…" : "Your turn…") + "</div>";
    h += "</div>";
    card.innerHTML = h;
    card.querySelector(".nt-close").onclick = function () { end("dismissed"); };
    var nx = card.querySelector("[data-next]"); if (nx) nx.onclick = function () { if (s.act) s.act(); else next(); };
    var en = card.querySelector("[data-end]"); if (en) en.onclick = function () { end("done"); };
    card.querySelectorAll(".nt-btn.p[href]").forEach(function (ca) { ca.addEventListener("click", function () { remember("done"); }); });
    card.querySelectorAll("[data-q]").forEach(function (b) { b.onclick = function () { typeIn(b.dataset.q); }; });
    if (target) { target.scrollIntoView({ block: "center", behavior: reduce ? "auto" : "smooth" }); setTimeout(place, reduce ? 0 : 380); }
    layout();
    if (s.wait) {
      poll = setInterval(function () { if (s.wait()) { clearInterval(poll); clearTimeout(slow); setTimeout(next, 450); } }, 200);
      slow = setTimeout(function () {
        if (!card || card.querySelector("[data-next]")) return;
        var b = el("div", "nt-acts", '<button type="button" class="nt-btn g" data-next style="flex:1">' + esc(t("next")) + ICON.arr + "</button>");
        card.querySelector(".nt-body").appendChild(b); b.querySelector("button").onclick = next;
      }, s.chips ? 7000 : 6000);
    }
    if (s.skills) skillDemo();
    if (s.cta) burst();
  }

  // the Top 10's best skill with an example in this language, played in the card: the request, then Claude's answer
  var skillsData = null;
  function skillDemo() {
    var box = $("#nt-demo"); if (!box) return;
    var show = function (d) {
      var ar = root.lang === "ar", list = (d.work || []).concat(d.build || []);
      var x = list.filter(function (s) { return s.demo && s.demo.ask && s.demo.with && (!ar || s.demo.ask_ar); })[0];
      if (!x || !$("#nt-demo")) return;
      var ask = ar ? x.demo.ask_ar : x.demo.ask, ans = (ar ? x.demo.with_ar : x.demo.with) || "";
      if (ans.length > 170) ans = ans.slice(0, ans.lastIndexOf(" ", 168)) + "…";
      box.innerHTML = '<div class="m me" dir="' + root.dir + '"><span class="cmd" dir="ltr">' + esc(x.slash) + "</span> " + esc(ask) + "</div>";
      setTimeout(function () {
        if (!$("#nt-demo")) return;
        var ai = el("div", "m ai"); ai.dir = root.dir; ai.innerHTML = '<span class="who">' + esc(t("s7n") + x.slash) + '</span><span class="txt"></span>'; box.appendChild(ai);
        var txt = ai.querySelector(".txt"), n = 0, step = Math.max(1, Math.round(ans.length / 50));
        var tick = setInterval(function () { n = Math.min(ans.length, n + step); txt.textContent = ans.slice(0, n); layout(); if (n >= ans.length) clearInterval(tick); }, reduce ? 0 : 22);
      }, reduce ? 0 : 500);
    };
    if (skillsData) return show(skillsData);
    fetch("api/skills").then(function (r) { return r.ok ? r.json() : null; }).then(function (d) { if (d) { skillsData = d; show(d); } }).catch(function () {});
  }
  function next() { if (at + 1 < steps.length) go(at + 1); else end("done"); }

  // a suggestion types itself into the real search box, letter by letter
  function typeIn(q) {
    var box = $("#q"); if (!box) return next();
    clearInterval(typing); box.focus({ preventScroll: true }); box.value = ""; var n = 0;
    typing = setInterval(function () {
      n++; box.value = q.slice(0, n); box.dispatchEvent(new Event("input", { bubbles: true }));
      if (n >= q.length) clearInterval(typing);
    }, reduce ? 0 : 55);
    card.querySelectorAll("[data-q]").forEach(function (b) { b.disabled = true; b.style.opacity = b.dataset.q === q ? "1" : ".4"; });
  }

  // the spotlight glides to the target; on a wide screen the card sits beside it, on a phone it floats at the bottom
  function place() { cancelAnimationFrame(raf); raf = requestAnimationFrame(layout); }
  function layout() {
    (function () {
      if (!card) return;
      var s = steps[at]; if (s && s.target) target = s.target() || target;
      var r = target && target.isConnected ? target.getBoundingClientRect() : null;
      if (r && r.width) {
        var pad = 8; spot.style.opacity = "1";
        spot.style.top = (r.top - pad) + "px"; spot.style.left = (r.left - pad) + "px";
        spot.style.width = (r.width + pad * 2) + "px"; spot.style.height = (r.height + pad * 2) + "px";
      } else {
        spot.style.opacity = "1";
        spot.style.top = innerHeight / 2 + "px"; spot.style.left = innerWidth / 2 + "px"; spot.style.width = "0px"; spot.style.height = "0px";
      }
      if (innerWidth <= 600) return;  // the stylesheet floats it at the bottom
      var cw = card.offsetWidth, ch = card.offsetHeight, top, left;
      if (r && r.width && (r.bottom + 16 + ch < innerHeight || r.top - 16 - ch > 12)) {
        top = r.bottom + 16 + ch < innerHeight ? r.bottom + 16 : r.top - 16 - ch;
        left = Math.min(innerWidth - cw - 12, Math.max(12, (root.dir === "rtl" ? r.right - cw : r.left)));
      } else if (r && r.width) {
        top = innerHeight - ch - 24; left = root.dir === "rtl" ? 24 : innerWidth - cw - 24;
      } else { top = (innerHeight - ch) / 2; left = (innerWidth - cw) / 2; }
      card.style.top = top + "px"; card.style.left = left + "px";
    })();
  }

  // a small burst of colour for the last step
  function burst() {
    if (reduce) return;
    var b = card.getBoundingClientRect(), cols = ["#4F8CFF", "#B79CFF", "#3FCF8E", "#F2B544", "#FF8A5B"];
    for (var i = 0; i < 26; i++) {
      var p = el("i", "nt-spark"); p.style.background = cols[i % cols.length];
      p.style.left = (b.left + b.width / 2) + "px"; p.style.top = (b.top + 30) + "px"; document.body.appendChild(p);
      var a = Math.random() * Math.PI * 2, d = 80 + Math.random() * 120;
      p.animate([{ transform: "translate(0,0) rotate(0)", opacity: 1 }, { transform: "translate(" + Math.cos(a) * d + "px," + (Math.sin(a) * d - 40) + "px) rotate(" + (Math.random() * 540) + "deg)", opacity: 0 }],
                { duration: 900 + Math.random() * 500, easing: "cubic-bezier(.2,.7,.3,1)" }).onfinish = (function (x) { return function () { x.remove(); }; })(p);
    }
  }

  function onKey(e) { if (e.key === "Escape") end("dismissed"); }
  function end(how) {
    document.body.classList.remove("nt-on");
    remember(how); clearInterval(poll); clearInterval(typing); clearInterval(follow); clearTimeout(slow);
    removeEventListener("resize", place); removeEventListener("scroll", place, true); document.removeEventListener("keydown", onKey);
    if (spot) { spot.style.opacity = "0"; setTimeout(function () { if (spot) spot.remove(); spot = null; }, 400); }
    vanish(card, function () { card = null; });
  }

  // after the page settles, and only on the main page
  function ready() { setTimeout(invite, forced ? 300 : 2500); }
  if (document.readyState === "complete") ready(); else addEventListener("load", ready);
})();
