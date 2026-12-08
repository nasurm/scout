/*
 * Nextfit hero: "Software Development Digital Twin", a map of where repos sit.
 *
 * Lightweight: plain HTML + CSS 3D transforms. No WebGL, no libraries.
 * Every component of the software system (Frontend, API Gateway, Backend, Database, Cache, CI/CD, ...)
 * shows how many Nextfit repos sit there, and this week's rising repos pulse inside the component they belong to.
 *
 * Data (same origin on nextfit.dev):
 *   api/overview                 → topic counts + `featured` (the "Rising this week" list)
 *   api/feed?q=<term>&per=1      → `total` for keyword components (Storage, Cache, CI/CD, ...), loaded when idle and cached 1h
 *   api/feed?topic=…|q=…&per=3   → the "top repos here" list, loaded on first hover
 *
 * Usage:
 *   import { mountHero3D } from './nextfit-hero3d.js';
 *   const hero = mountHero3D(document.getElementById('hero3d'));                 // on the site
 *   const hero = mountHero3D(el, { api: 'https://nextfit.dev/api/' }); // elsewhere (CORS is open)
 *   hero.destroy();
 */

// ---------------------------------------------------------------- where repos sit
// topics: Nextfit topic ids whose repos live in this component (their counts are summed).
// q:      server search used for the count when a component has no topic of its own.
// kw:     matched against a rising repo's name + description to place it precisely.
export const COMPONENTS = {
  users: {},
  web: { q: 'browser extension', kw: /\b(browser extensions?|chrome extension|firefox|pwa)\b/i },
  mobile: { q: 'android', kw: /\b(android|ios|iphone|ipad|mobile apps?|flutter|react native)\b/i },
  desktop: { q: 'desktop app', kw: /\b(desktop apps?|electron|tauri|macos app|windows app)\b/i },
  frontend: { topics: ['web'], kw: /\b(ui|user interfaces?|front-?end|react|vue|svelte|css|tailwind|components?|screens?|design system)\b/i },
  game: { topics: ['creative'], kw: /\b(games?|game engines?|gamedev|unity|unreal|godot|3d|shaders?|game studio)\b/i },
  api: { q: 'api gateway', kw: /\b(api gateway|graphql|grpc|openapi|rest api|reverse proxy|webhooks?)\b/i },
  backend: { topics: ['biz', 'productivity'], kw: /\b(backend|crm|erp|invoic\w*|accounting|e-?commerce|shop|payments?|billing)\b/i },
  security: { topics: ['security'] },
  integrations: { topics: ['auto'], kw: /\b(workflows?|automation|integrations?|zapier|n8n|connectors?|no-code)\b/i },
  ai: { topics: ['ai', 'language'] },
  database: { topics: ['data'], kw: /\b(databases?|sql|postgres\w*|mysql|sqlite|mongo\w*|vector db|analytics|dashboards?|datasets?)\b/i },
  storage: { q: 'storage', kw: /\b(storage|s3|object store|file sync|blob)\b/i },
  cache: { q: 'cache', kw: /\b(cache|caching|redis|memcached|key-value)\b/i },
  backups: { q: 'backup', kw: /\b(backups?|restore|disaster recovery|snapshots?)\b/i },
  // Development Lifecycle panel (developer tools + learning live here)
  plan: { q: 'planning', kw: /\b(roadmaps?|planning|project management|kanban|issue tracker)\b/i },
  design: { q: 'design', kw: /\b(figma|prototyp\w*|mockups?|wireframes?)\b/i },
  develop: { q: 'editor', kw: /\b(editors?|ide|cli|coding agents?|compilers?|rewrit\w*|refactor\w*|code)\b/i },
  test: { q: 'testing', kw: /\b(test\w*|lint\w*|qa)\b/i },
  deploy: { q: 'deploy', kw: /\b(deploy\w*|releases?|hosting)\b/i },
  monitor: { q: 'observability', kw: /\b(observability|tracing|metrics)\b/i },
  // Infrastructure bar (self-hosting & DevOps live here)
  cloud: { q: 'cloud', kw: /\b(cloud|serverless|aws|gcp|azure)\b/i },
  containers: { q: 'docker', kw: /\b(docker|containers?|podman)\b/i },
  orchestration: { q: 'kubernetes', kw: /\b(kubernetes|k8s|helm|nomad)\b/i },
  cicd: { q: 'ci/cd', kw: /\b(ci\/cd|github actions|pipelines?)\b/i },
  logging: { q: 'monitoring', kw: /\b(monitoring|logging|grafana|prometheus|logs)\b/i },
  scalability: { q: 'scaling', kw: /\b(scal(ing|able|ability)|load balanc\w*|autoscal\w*)\b/i },
};
const PRECISE = ['backups', 'cache', 'storage', 'api', 'game', 'frontend', 'mobile', 'desktop', 'web', 'database'];
const LIFECYCLE = ['plan', 'design', 'develop', 'test', 'deploy', 'monitor'];
const INFRA = ['cloud', 'containers', 'orchestration', 'cicd', 'logging', 'scalability'];
const TOPIC_HOME = { ai: 'ai', skills: 'ai', language: 'ai', web: 'frontend', creative: 'game', biz: 'backend', productivity: 'backend', auto: 'integrations', data: 'database', security: 'security', devtools: 'develop', learn: 'plan', ops: 'cloud' };

/** Which component a repo sits in. */
export function classify(item) {
  const text = [item.name, item.what, item.technical, item.task].filter(Boolean).join(' ');
  if (item.topic === 'security') return 'security';
  if (item.source === 'huggingface' || item.sort === 'model' || item.sort === 'dataset') return 'ai';
  for (const k of PRECISE) if (COMPONENTS[k].kw.test(text)) return k;
  if (item.topic === 'devtools' || item.topic === 'learn') for (const k of LIFECYCLE) if (COMPONENTS[k].kw.test(text)) return k;
  if (item.topic === 'ops') for (const k of [...INFRA, 'backups']) if (COMPONENTS[k].kw.test(text)) return k;
  for (const k of ['integrations', 'backend']) if (COMPONENTS[k].kw.test(text)) return k;
  return TOPIC_HOME[item.topic] || 'develop';
}

// ---------------------------------------------------------------- words
const STRINGS = {
  en: {
    title: ['Software Development', 'Digital Twin'],
    users: 'Users', web: 'Web', mobile: 'Mobile', desktop: 'Desktop', frontend: 'Frontend', api: 'API Gateway', backend: 'Backend',
    userSvc: 'User Service', orderSvc: 'Order Service', paySvc: 'Payment Service', security: 'Security & Access', integrations: 'Integrations', ai: 'AI / LLMs', game: 'Game Engine',
    database: 'Database', storage: 'Storage', cache: 'Cache', backups: 'Backups & Recovery',
    lifecycle: 'Development Lifecycle', plan: 'Plan', design: 'Design', develop: 'Develop', test: 'Test', deploy: 'Deploy', monitor: 'Monitor',
    infra: 'Infrastructure (Run & Scale)', cloud: 'Cloud', containers: 'Containers', orchestration: 'Orchestration', cicd: 'CI / CD', logging: 'Monitoring & Logging', scalability: 'Scalability',
    repos: 'repos', rising: 'Rising this week', top: 'Top repos here', browse: 'Browse all', loading: 'Loading…',
    legend: 'Pulsing = rising this week', region: 'Where Nextfit repos sit in a software system',
  },
  ar: {
    title: ['التوأم الرقمي', 'لتطوير البرمجيات'],
    users: 'المستخدمون', web: 'الويب', mobile: 'الجوال', desktop: 'سطح المكتب', frontend: 'الواجهة الأمامية', api: 'بوابة API', backend: 'الخادم الخلفي',
    userSvc: 'خدمة المستخدمين', orderSvc: 'خدمة الطلبات', paySvc: 'خدمة الدفع', security: 'الأمان والوصول', integrations: 'التكاملات', ai: 'الذكاء الاصطناعي', game: 'محرك الألعاب',
    database: 'قاعدة البيانات', storage: 'التخزين', cache: 'الذاكرة المؤقتة', backups: 'النسخ الاحتياطي',
    lifecycle: 'دورة حياة التطوير', plan: 'التخطيط', design: 'التصميم', develop: 'التطوير', test: 'الاختبار', deploy: 'النشر', monitor: 'المراقبة',
    infra: 'البنية التحتية (التشغيل والتوسع)', cloud: 'السحابة', containers: 'الحاويات', orchestration: 'التنسيق', cicd: 'CI / CD', logging: 'المراقبة والسجلات', scalability: 'قابلية التوسع',
    repos: 'مشروع', rising: 'صاعدة هذا الأسبوع', top: 'أبرز المشاريع هنا', browse: 'تصفّح الكل', loading: 'جارٍ التحميل…',
    legend: 'النبض = صاعد هذا الأسبوع', region: 'أين تقع مشاريع Nextfit في نظام برمجي',
  },
};

// ---------------------------------------------------------------- icons
const I = {
  users: '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75"/>',
  web: '<rect x="2" y="4" width="20" height="16" rx="2"/><path d="M2 9h20M6 6.5h.01M9 6.5h.01M6 13h8M6 16h5"/>',
  mobile: '<rect x="5" y="2" width="14" height="20" rx="2.5"/><path d="M12 18h.01"/>',
  desktop: '<rect x="2" y="3" width="20" height="14" rx="2"/><path d="M8 21h8M12 17v4"/>',
  frontend: '<circle cx="12" cy="12" r="1.2"/><ellipse cx="12" cy="12" rx="10" ry="4"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(60 12 12)"/><ellipse cx="12" cy="12" rx="10" ry="4" transform="rotate(120 12 12)"/>',
  api: '<path d="m18 16 4-4-4-4M6 8l-4 4 4 4M14.5 4l-5 16"/>',
  backend: '<ellipse cx="12" cy="5" rx="8" ry="2.6"/><path d="M4 5v4.5c0 1.4 3.6 2.6 8 2.6s8-1.2 8-2.6V5M4 12v4.5c0 1.4 3.6 2.6 8 2.6s8-1.2 8-2.6V12"/>',
  security: '<path d="M20 13c0 5-3.5 7.5-7.66 8.95a1 1 0 0 1-.67-.01C7.5 20.5 4 18 4 13V6a1 1 0 0 1 1-1c2 0 4.5-1.2 6.24-2.72a1.17 1.17 0 0 1 1.52 0C14.51 3.81 17 5 19 5a1 1 0 0 1 1 1z"/><path d="m9 12 2 2 4-4"/>',
  integrations: '<path d="M12 22v-5M9 8V2M15 8V2M18 8v5a4 4 0 0 1-4 4h-4a4 4 0 0 1-4-4V8Z"/>',
  ai: '<path d="M12 5a3 3 0 1 0-5.997.125 4 4 0 0 0-2.526 5.77 4 4 0 0 0 .556 6.588A4 4 0 1 0 12 18Z"/><path d="M12 5a3 3 0 1 1 5.997.125 4 4 0 0 1 2.526 5.77 4 4 0 0 1-.556 6.588A4 4 0 1 1 12 18Z"/><path d="M12 5v13"/>',
  game: '<rect x="2" y="6" width="20" height="12" rx="6"/><path d="M6 12h4M8 10v4M15 11h.01M18 13h.01"/>',
  database: '<ellipse cx="12" cy="5" rx="9" ry="3"/><path d="M3 5v14a9 3 0 0 0 18 0V5M3 12a9 3 0 0 0 18 0"/>',
  storage: '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>',
  cache: '<path d="M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m2 12 8.58 3.91a2 2 0 0 0 1.66 0L22 12M2 17l8.58 3.91a2 2 0 0 0 1.66 0L22 17"/>',
  backups: '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8M21 3v5h-5M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16M8 16H3v5"/>',
  plan: '<rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 3v2h6V3M9 12h6M9 16h4"/>',
  design: '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="m8 12 3 3 5-6"/>',
  develop: '<path d="m16 18 6-6-6-6M8 6l-6 6 6 6"/>',
  test: '<path d="M9 3h6M10 3v6L4.5 19a1.5 1.5 0 0 0 1.3 2h12.4a1.5 1.5 0 0 0 1.3-2L14 9V3"/>',
  deploy: '<path d="M4.5 16.5c-1.5 1.26-2 5-2 5s3.74-.5 5-2c.71-.84.7-2.13-.09-2.91a2.18 2.18 0 0 0-2.91-.09zM12 15l-3-3a22 22 0 0 1 2-3.95A12.88 12.88 0 0 1 22 2c0 2.72-.78 7.5-6 11a22.35 22.35 0 0 1-4 2z"/>',
  monitor: '<path d="M22 12h-4l-3 9L9 3l-3 9H2"/>',
  cloud: '<path d="M17.5 19H9a7 7 0 1 1 6.71-9h1.79a4.5 4.5 0 1 1 0 9Z"/>',
  containers: '<path d="M21 8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16Z"/><path d="m3.3 7 8.7 5 8.7-5M12 22V12"/>',
  orchestration: '<circle cx="12" cy="12" r="7.5"/><circle cx="12" cy="12" r="2.2"/><path d="M12 2v7.8M12 14.2V22M2 12h7.8M14.2 12H22"/>',
  cicd: '<path d="M12 12c-2-2.67-4-4-6-4a4 4 0 1 0 0 8c2 0 4-1.33 6-4Zm0 0c2 2.67 4 4 6 4a4 4 0 0 0 0-8c-2 0-4 1.33-6 4Z"/>',
  logging: '<path d="M3 3v18h18M7 16v-3M11 16V9M15 16v-5M19 16V6"/>',
  scalability: '<path d="M12.83 2.18a2 2 0 0 0-1.66 0L2.6 6.08a1 1 0 0 0 0 1.83l8.58 3.91a2 2 0 0 0 1.66 0l8.58-3.9a1 1 0 0 0 0-1.83Z"/><path d="m2 12 8.58 3.91a2 2 0 0 0 1.66 0L22 12M2 17l8.58 3.91a2 2 0 0 0 1.66 0L22 17"/>',
  window: '<rect x="2" y="3" width="20" height="18" rx="2.5"/><path d="M2 8h20M5.5 5.5h.01M8 5.5h.01M5 12h6M5 15h9M5 18h7"/><rect x="14" y="11" width="5" height="4" rx="1"/>',
};
const svg = (n) => `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${I[n] || ''}</svg>`;

// ---------------------------------------------------------------- scene layout (design px, scaled to the card)
// x, y, w, h on the front plane; z = offset toward the viewer; d = block depth; c = glow colour
const IND = '#6f7dff', BLU = '#4c7dff', PUR = '#b06bff', CYA = '#46c8ff', TEA = '#2fd6e6';
const BLOCKS = [
  { k: 'users', x: 455, y: 64, w: 78, h: 58, z: -40, d: 34, c: IND, kind: 'client' },
  { k: 'web', x: 555, y: 64, w: 78, h: 58, z: -40, d: 34, c: IND, kind: 'client' },
  { k: 'mobile', x: 655, y: 64, w: 78, h: 58, z: -40, d: 34, c: IND, kind: 'client' },
  { k: 'desktop', x: 755, y: 64, w: 78, h: 58, z: -40, d: 34, c: IND, kind: 'client' },
  { k: 'frontend', x: 440, y: 188, w: 460, h: 80, z: 0, d: 70, c: IND, kind: 'xl', badge: true },
  { k: 'api', x: 430, y: 290, w: 480, h: 54, z: 8, d: 70, c: PUR, kind: 'xl' },
  { k: 'backend', x: 430, y: 366, w: 480, h: 122, z: 16, d: 80, c: BLU, kind: 'xl', services: true },
  { k: 'security', x: 216, y: 392, w: 200, h: 96, z: 70, d: 70, c: CYA, kind: 'lg' },
  { k: 'integrations', x: 945, y: 172, w: 215, h: 96, z: 0, d: 70, c: TEA, kind: 'lg' },
  { k: 'ai', x: 945, y: 284, w: 215, h: 96, z: 0, d: 70, c: TEA, kind: 'lg', pink: true },
  { k: 'game', x: 945, y: 396, w: 215, h: 96, z: 0, d: 70, c: PUR, kind: 'lg' },
  { k: 'database', x: 440, y: 508, w: 145, h: 100, z: 110, d: 80, c: TEA, kind: 'md' },
  { k: 'storage', x: 598, y: 508, w: 145, h: 100, z: 110, d: 80, c: TEA, kind: 'md' },
  { k: 'cache', x: 756, y: 508, w: 145, h: 100, z: 110, d: 80, c: TEA, kind: 'md' },
  { k: 'backups', x: 945, y: 508, w: 200, h: 100, z: 110, d: 80, c: TEA, kind: 'md' },
];
// connectors on the z=0 plane; flow = a light pulse travels it
const WIRES = [
  { p: 'M494 148 V170 H670 M594 148 V170 M694 148 V170 M794 148 V170 H670 M670 170 V186', end: true },
  { p: 'M670 268 V288', end: true, flow: 1 },
  { p: 'M670 344 V364', end: true, flow: 1 },
  { p: 'M418 440 H428', end: true, flow: 1 },
  { p: 'M325 392 V317 H428', end: true, flow: 1 },
  { p: 'M926 220 V444' },
  { p: 'M926 220 H943', end: true, start: true, flow: 1 },
  { p: 'M926 332 H943', end: true, start: true, flow: 1 },
  { p: 'M926 444 H943', end: true, start: true, flow: 1 },
  { p: 'M926 317 H912', end: true, start: true },
  { p: 'M926 420 H912', end: true, start: true },
  { p: 'M670 488 V497 H512 V506', end: true, flow: 1 },
  { p: 'M670 488 V506', end: true },
  { p: 'M670 497 H828 V506', end: true, flow: 1 },
  { p: 'M903 558 H943', end: true, flow: 1 },
];
const FLOW_EXTRA = ['M594 148 V170 H670 V186', 'M794 148 V170 H670 V186'];

// ---------------------------------------------------------------- helpers
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const kfmt = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1).replace(/\.0$/, '') + 'm' : n >= 1e3 ? (n / 1e3).toFixed(1).replace(/\.0$/, '') + 'k' : String(n));
const short = (name) => String(name || '').split('/').pop();
const CACHE_KEY = 'nextfit-hero3d:counts:v1';
const CACHE_TTL = 60 * 60 * 1000;

// ---------------------------------------------------------------- main
export function mountHero3D(container, opts = {}) {
  const o = {
    api: 'api/', // base URL of the Nextfit API (same origin on the site)
    minWidth: 720, // below this the card stays hidden and nothing is fetched
    title: true,
    counts: true, // fetch keyword counts (≈20 tiny requests, when idle, cached for an hour)
    overview: null, // pass the site's own api/overview result to skip one request
    strings: null, // { en: {...}, ar: {...} }
    onOpen: null, // (repo) => void; default opens the repo's Nextfit page (location.hash = id)
    onBrowse: null, // (componentKey, def) => void; default filters the list (sidebar topic or search box)
    ...opts,
  };
  if (!container) return null;
  if (!window.matchMedia(`(min-width: ${o.minWidth}px)`).matches) {
    container.classList.add('nx-off');
    return null;
  }
  const root = document.documentElement;
  const reduced = window.matchMedia('(prefers-reduced-motion: reduce)');
  const touch = window.matchMedia('(hover: none)');

  let overview = null;
  let counts = {};
  let placed = {};
  const tops = {};
  let tipFor = null;
  let tipTimer = 0;
  let destroyed = false;

  const lang = () => ((root.lang || 'en').slice(0, 2) === 'ar' ? 'ar' : 'en');
  const W = () => ({ ...STRINGS[lang()], ...(o.strings && o.strings[lang()]) });

  container.classList.add('nx');
  container.setAttribute('role', 'region');
  // the hover card lives on <body> (position: fixed) so it can sit beside a component instead of over it
  const tip = document.createElement('div');
  tip.className = 'nx-tip';
  tip.setAttribute('role', 'dialog');
  tip.hidden = true;
  document.body.appendChild(tip);

  // ------------------------------------------------ counts
  const topicCount = (id) => (overview && (overview.topics.find((t) => t.id === id) || {}).count) || 0;
  function countOf(k) {
    const def = COMPONENTS[k] || {};
    if (def.topics) return overview ? def.topics.reduce((s, t) => s + topicCount(t), 0) : null;
    return counts[k];
  }
  const fmtCount = (k, n) => (n == null ? '' : COMPONENTS[k] && COMPONENTS[k].q && n >= 400 ? '400+' : kfmt(n));

  // ------------------------------------------------ render
  function render() {
    const w = W();
    container.setAttribute('aria-label', w.region);
    const chip = (r) => `
      <button type="button" class="nx-rise" data-id="${esc(r.id)}" title="${esc(r.name)}: ${esc(r.what || '')}">
        <span class="nx-ring" aria-hidden="true"></span>
        ${r.avatar ? `<img src="${esc(r.avatar)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : `<span class="nx-av">${esc(short(r.name).charAt(0).toUpperCase())}</span>`}
        <b dir="ltr">${esc(short(r.name))}</b>${r.week ? `<em>▲${kfmt(r.week)}</em>` : ''}
      </button>`;
    const block = (b) => {
      const n = countOf(b.k);
      const rise = placed[b.k] || [];
      const chips = rise.slice(0, b.kind === 'client' ? 0 : b.kind === 'md' ? 1 : 2);
      const extra = rise.length - chips.length;
      const dots = n ? Math.max(3, Math.min(40, Math.round(Math.log2(n + 1) * 4))) : 0; // repo density strip
      return `
      <div class="nx-b nx-b--${b.kind}${rise.length ? ' is-rising' : ''}" data-k="${b.k}" style="--x:${b.x}px;--y:${b.y}px;--w:${b.w}px;--h:${b.h}px;--z:${b.z}px;--d:${b.d}px;--c:${b.c}">
        <i class="nx-top"></i><i class="nx-side"></i>
        <div class="nx-front" tabindex="0" role="button" aria-label="${esc(w[b.k])}${n ? `, ${fmtCount(b.k, n)} ${w.repos}` : ''}${rise.length ? `, ${rise.length} ${w.rising}` : ''}">
          <span class="nx-head"><span class="nx-ico${b.pink ? ' nx-pink' : ''}">${svg(b.k)}</span>${b.kind === 'client' ? '' : `<span class="nx-name">${esc(w[b.k])}</span>`}</span>
          ${b.kind !== 'client' ? `<span class="nx-meta">${n ? `<span class="nx-count">${fmtCount(b.k, n)} <small>${esc(w.repos)}</small></span><span class="nx-dots" style="--n:${dots}"></span>` : ''}</span>` : ''}
          ${b.badge ? `<span class="nx-badge">${svg('window')}</span>` : ''}
          ${b.services ? `<span class="nx-svcs"><i>${esc(w.userSvc)}</i><i>${esc(w.orderSvc)}</i><i>${esc(w.paySvc)}</i></span>` : ''}
          ${chips.length || extra > 0 ? `<span class="nx-chips">${chips.map(chip).join('')}${extra > 0 ? `<b class="nx-more">+${extra}</b>` : ''}</span>` : ''}
          ${rise.length && b.kind === 'client' ? `<b class="nx-ping" aria-hidden="true"></b>` : ''}
        </div>
      </div>`;
    };
    const plates = BLOCKS.filter((b) => b.kind === 'client')
      .map((b) => `<div class="nx-b nx-b--plate" data-k="${b.k}" style="--x:${b.x - 6}px;--y:126px;--w:${b.w + 12}px;--h:22px;--z:-38px;--d:26px;--c:${b.c}"><i class="nx-top"></i><i class="nx-side"></i><div class="nx-front"><span class="nx-name">${esc(w[b.k])}</span>${countOf(b.k) ? `<em>${fmtCount(b.k, countOf(b.k))}</em>` : ''}</div></div>`)
      .join('');
    const defs = `<defs><marker id="nxh" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="5" markerHeight="5" orient="auto-start-reverse"><path d="M0 0 10 5 0 10z" fill="#d9e4ff"/></marker></defs>`;
    const wires = WIRES.map((x) => `<path d="${x.p}"${x.end ? ' marker-end="url(#nxh)"' : ''}${x.start ? ' marker-start="url(#nxh)"' : ''}/>`).join('');
    const flows = reduced.matches ? '' : [...WIRES.filter((x) => x.flow).map((x) => x.p), ...FLOW_EXTRA].map((p, i) => `<i class="nx-flow" style="offset-path:path('${p}');animation-delay:${(-i * 0.37).toFixed(2)}s"></i>`).join('');
    const li = (k) => {
      const n = countOf(k);
      const rise = placed[k] || [];
      return `<li data-k="${k}" class="${rise.length ? 'is-rising' : ''}" tabindex="0" role="button" aria-label="${esc(w[k])}${n ? `, ${fmtCount(k, n)} ${w.repos}` : ''}${rise.length ? `, ${rise.length} ${w.rising}` : ''}">
        <span class="nx-li-ico">${svg(k)}</span><span class="nx-li-name">${esc(w[k])}</span>${n ? `<em>${fmtCount(k, n)}</em>` : ''}${rise.length ? `<b class="nx-ping" aria-hidden="true"></b>` : ''}</li>`;
    };
    const wire = (x, y, ww, h, cls = '') => `<i class="nx-w ${cls}" style="--x:${x}px;--y:${y}px;--w:${ww}px;--h:${h}px"></i>`;

    container.innerHTML = `
      <div class="nx-fit">
        <div class="nx-persp"><div class="nx-world">
          <div class="nx-twin" aria-hidden="true">
            <i class="nx-grid"><i class="nx-scan"></i></i>
            ${wire(22, 120, 170, 66)}${wire(132, 136, 40, 30, 'nx-w--sm')}${wire(22, 222, 170, 44)}${wire(22, 298, 170, 100)}${wire(40, 358, 134, 26, 'nx-w--sm')}${wire(-14, 478, 242, 22, 'nx-w--base')}
            <i class="nx-up" style="--x:62px"></i><i class="nx-up" style="--x:107px"></i><i class="nx-up" style="--x:152px"></i>
          </div>
          <div class="nx-b nx-b--panel" style="--x:425px;--y:52px;--w:490px;--h:560px;--z:-150px;--d:22px;--c:${IND}"><i class="nx-top"></i><i class="nx-side"></i><div class="nx-front"></div></div>
          <div class="nx-b nx-b--base2" style="--x:215px;--y:628px;--w:965px;--h:20px;--z:190px;--d:400px;--c:${BLU}"><i class="nx-top"></i><i class="nx-side"></i><div class="nx-front"></div></div>
          <div class="nx-b nx-b--base" style="--x:235px;--y:608px;--w:925px;--h:20px;--z:160px;--d:350px;--c:${PUR}"><i class="nx-top"></i><i class="nx-side"></i><div class="nx-front"></div></div>
          ${plates}
          ${BLOCKS.map(block).join('')}
          <svg class="nx-wires" viewBox="0 0 1200 700" aria-hidden="true">${defs}${wires}</svg>
          <div class="nx-flows" aria-hidden="true">${flows}</div>
        </div></div>
        ${o.title ? `<h2 class="nx-title">${w.title.map((t) => `<span>${esc(t)}</span>`).join('')}</h2>` : ''}
        <div class="nx-life"><p>${esc(w.lifecycle)}</p><ol>${LIFECYCLE.map(li).join('')}</ol></div>
        <div class="nx-infra"><p>${svg('cloud')}<span>${esc(w.infra)}</span>${topicCount('ops') ? `<em>${kfmt(topicCount('ops'))} ${esc(w.repos)}</em>` : ''}<span class="nx-legend"><b class="nx-ping"></b>${esc(w.legend)}</span></p><ul>${INFRA.map(li).join('')}</ul></div>
      </div>
`;
    resize();
  }

  // ------------------------------------------------ tooltip: what lives here
  function topReposFor(k) {
    if (!tops[k]) {
      const def = COMPONENTS[k] || {};
      const qs = def.topics ? 'topic=' + encodeURIComponent(def.topics[0]) : def.q ? 'q=' + encodeURIComponent(def.q) : null;
      tops[k] = qs ? fetch(`${o.api}feed?per=3&${qs}`).then((r) => r.json()).then((j) => j.items || []).catch(() => []) : Promise.resolve([]);
    }
    return tops[k];
  }
  function showTip(el, k) {
    clearTimeout(tipTimer);
    const def = COMPONENTS[k];
    if (!tip || !def) return;
    tipFor = k;
    const w = W();
    const n = countOf(k);
    const rise = placed[k] || [];
    const canBrowse = !!(def.topics || def.q);
    if (!rise.length && !canBrowse) return (tip.hidden = true);
    const row = (r, isRise) => `
      <button type="button" class="nx-tip-row" data-id="${esc(r.id)}">
        ${isRise ? '<span class="nx-ring nx-ring--row" aria-hidden="true"></span>' : ''}
        ${r.avatar ? `<img src="${esc(r.avatar)}" alt="" loading="lazy" referrerpolicy="no-referrer">` : `<span class="nx-av">${esc(short(r.name).charAt(0).toUpperCase())}</span>`}
        <span class="nx-tip-txt"><b dir="ltr">${esc(short(r.name))}</b><small dir="auto">${esc(r.what || '')}</small></span>
        ${isRise && r.week ? `<em>▲ ${kfmt(r.week)}</em>` : ''}
      </button>`;
    tip.innerHTML = `
      <p class="nx-tip-h">${svg(k)}<b>${esc(w[k])}</b>${n ? `<em>${fmtCount(k, n)} ${esc(w.repos)}</em>` : ''}</p>
      ${rise.length ? `<p class="nx-tip-s nx-tip-s--rise">${esc(w.rising)} · ${rise.length}</p>${rise.slice(0, 4).map((r) => row(r, true)).join('')}${rise.length > 4 ? `<p class="nx-tip-more">+${rise.length - 4}</p>` : ''}` : ''}
      ${canBrowse ? `<p class="nx-tip-s">${esc(w.top)}</p><div class="nx-tip-top">${esc(w.loading)}</div><button type="button" class="nx-tip-all" data-browse="${k}">${esc(w.browse)} →</button>` : ''}`;
    tip.hidden = false;
    position(tip, el);
    if (canBrowse)
      topReposFor(k).then((items) => {
        if (tipFor !== k || destroyed) return;
        const box = tip.querySelector('.nx-tip-top');
        const seen = new Set(rise.map((r) => r.id));
        if (box) box.outerHTML = items.filter((r) => !seen.has(r.id)).slice(0, 3).map((r) => row(r, false)).join('');
        position(tip, el);
      });
  }
  // Beside the component, never on top of it: right, then left, then below, then above.
  function position(tip, el) {
    const r = el.getBoundingClientRect();
    const vw = document.documentElement.clientWidth, vh = window.innerHeight;
    const tw = tip.offsetWidth, th = tip.offsetHeight, gap = 14, m = 8;
    const clampX = (x) => Math.max(m, Math.min(vw - tw - m, x));
    const clampY = (y) => Math.max(m, Math.min(vh - th - m, y));
    const midY = clampY(r.top + r.height / 2 - th / 2);
    const midX = clampX(r.left + r.width / 2 - tw / 2);
    const spots = [
      [r.right + gap + tw <= vw - m, r.right + gap, midY],
      [r.left - gap - tw >= m, r.left - gap - tw, midY],
      [r.bottom + gap + th <= vh - m, midX, r.bottom + gap],
      [r.top - gap - th >= m, midX, r.top - gap - th],
    ];
    const s = spots.find((p) => p[0]) || (vw - r.right > r.left ? [1, vw - tw - m, midY] : [1, m, midY]);
    tip.style.transform = `translate(${Math.round(s[1])}px, ${Math.round(s[2])}px)`;
  }
  function hideTip() {
    clearTimeout(tipTimer);
    tip.hidden = true;
    tipFor = null;
  }
  function hideTipSoon() {
    clearTimeout(tipTimer);
    tipTimer = setTimeout(hideTip, 200);
  }

  // ------------------------------------------------ actions
  // both leave the map, so its card goes too: on a phone no mouse leaves it and the page may not scroll
  function openRepo(id) {
    hideTip();
    const repo = (overview && overview.featured.find((r) => r.id === id)) || { id };
    if (typeof o.onOpen === 'function') return o.onOpen(repo);
    location.hash = id; // the site's hashchange handler opens the project page
  }
  function browse(k) {
    const def = COMPONENTS[k] || {};
    if (!def.topics && !def.q) return;
    hideTip();
    if (typeof o.onBrowse === 'function') return o.onBrowse(k, def);
    if (def.topics) {
      const btn = document.querySelector(`#nav .topic[data-t="${def.topics[0]}"]`);
      if (btn) btn.click();
    } else {
      const q = document.getElementById('q');
      if (q) {
        q.value = def.q;
        q.dispatchEvent(new Event('input', { bubbles: true }));
      }
    }
    const list = document.querySelector('.list-wrap');
    if (list) list.scrollIntoView({ behavior: reduced.matches ? 'auto' : 'smooth', block: 'start' });
  }

  const owner = (node) => node && node.closest && node.closest('[data-k]');
  function onOver(e) {
    if (e.target.closest('.nx-tip')) return clearTimeout(tipTimer);
    const t = owner(e.target);
    if (t) {
      if (t.dataset.k !== tipFor) showTip(t.querySelector('.nx-front') || t, t.dataset.k);
      else clearTimeout(tipTimer);
    }
  }
  function onOut(e) {
    const to = e.relatedTarget;
    if (to && (to.closest('.nx-tip') || (owner(to) && owner(to).dataset.k === tipFor))) return;
    hideTipSoon();
  }
  function onClick(e) {
    const rep = e.target.closest('[data-id]');
    if (rep) return openRepo(rep.dataset.id);
    const all = e.target.closest('[data-browse]');
    if (all) return browse(all.dataset.browse);
    const t = owner(e.target);
    if (!t || e.target.closest('.nx-tip')) return;
    // touch screens have no hover: the first tap shows the card, a second tap on the same component filters
    if (touch.matches && tipFor !== t.dataset.k) return showTip(t.querySelector('.nx-front') || t, t.dataset.k);
    browse(t.dataset.k);
  }
  function onKey(e) {
    if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('.nx-front, .nx-life li, .nx-infra li')) {
      e.preventDefault();
      browse(owner(e.target).dataset.k);
    }
    if (e.key === 'Escape') hideTipSoon();
  }
  function onFocus(e) {
    if (e.target.matches('.nx-front, .nx-life li, .nx-infra li')) showTip(e.target, owner(e.target).dataset.k);
    else if (e.target.closest('.nx-tip')) clearTimeout(tipTimer);
  }
  container.addEventListener('mouseover', onOver);
  container.addEventListener('mouseout', onOut);
  container.addEventListener('click', onClick);
  container.addEventListener('keydown', onKey);
  container.addEventListener('focusin', onFocus);
  container.addEventListener('focusout', hideTipSoon);
  tip.addEventListener('mouseenter', () => clearTimeout(tipTimer));
  tip.addEventListener('mouseleave', hideTipSoon);
  tip.addEventListener('click', onClick);
  tip.addEventListener('focusin', () => clearTimeout(tipTimer));
  tip.addEventListener('focusout', hideTipSoon);
  window.addEventListener('scroll', hideTip, { passive: true });
  const onPress = (e) => {
    if (!tip.hidden && !tip.contains(e.target) && !(container.contains(e.target) && owner(e.target))) hideTip(); // a tap anywhere else
  };
  document.addEventListener('pointerdown', onPress);

  // ------------------------------------------------ scale to the card, pause off-screen, follow language
  function resize() {
    container.style.setProperty('--s', (container.clientWidth / 1200).toFixed(4));
  }
  const ro = new ResizeObserver(resize);
  ro.observe(container);
  const io = new IntersectionObserver((en) => container.classList.toggle('nx-paused', !en[0].isIntersecting));
  io.observe(container);
  const mo = new MutationObserver(() => render());
  mo.observe(root, { attributes: true, attributeFilter: ['lang'] });
  reduced.addEventListener('change', render);

  // ------------------------------------------------ data
  function placeRising() {
    placed = {};
    (overview.featured || []).forEach((r) => {
      const k = classify(r);
      (placed[k] = placed[k] || []).push(r);
    });
  }
  function loadCounts() {
    try {
      const c = JSON.parse(sessionStorage.getItem(CACHE_KEY) || 'null');
      if (c && Date.now() - c.t < CACHE_TTL) {
        counts = c.data;
        return render();
      }
    } catch (e) {}
    const keys = Object.keys(COMPONENTS).filter((k) => !COMPONENTS[k].topics && COMPONENTS[k].q);
    let i = 0;
    const next = () => {
      if (destroyed || i >= keys.length) return Promise.resolve();
      const k = keys[i++];
      return fetch(`${o.api}feed?per=1&q=${encodeURIComponent(COMPONENTS[k].q)}`)
        .then((r) => r.json())
        .then((j) => (counts[k] = j.total))
        .catch(() => {})
        .then(next);
    };
    Promise.all([next(), next(), next(), next()]).then(() => {
      if (destroyed) return;
      try {
        sessionStorage.setItem(CACHE_KEY, JSON.stringify({ t: Date.now(), data: counts }));
      } catch (e) {}
      render();
    });
  }

  render(); // the model shows instantly; numbers and rising repos fill in
  (o.overview ? Promise.resolve(o.overview) : fetch(`${o.api}overview`).then((r) => r.json()))
    .then((ov) => {
      if (destroyed) return;
      overview = ov;
      placeRising();
      render();
      if (o.counts) (window.requestIdleCallback || ((f) => setTimeout(f, 300)))(loadCounts);
    })
    .catch(() => {});

  return {
    classify,
    placed: () => placed,
    refresh: render,
    destroy() {
      destroyed = true;
      ro.disconnect();
      io.disconnect();
      mo.disconnect();
      reduced.removeEventListener('change', render);
      container.removeEventListener('mouseover', onOver);
      container.removeEventListener('mouseout', onOut);
      container.removeEventListener('click', onClick);
      container.removeEventListener('keydown', onKey);
      container.removeEventListener('focusin', onFocus);
      container.removeEventListener('focusout', hideTipSoon);
      window.removeEventListener('scroll', hideTip);
      document.removeEventListener('pointerdown', onPress);
      tip.remove();
      container.innerHTML = '';
      container.classList.remove('nx', 'nx-paused');
    },
  };
}
