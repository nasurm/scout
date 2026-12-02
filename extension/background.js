// Asks nextfit.dev for one project's review. Only the project's id (such as gh:owner/repo) is sent: no cookies,
// no page address, nothing else from the browser. Answers are kept for an hour so a page visited twice asks once.
const API = "https://nextfit.dev/api/item?id=";
const cache = new Map();

async function review(id) {
  const hit = cache.get(id);
  if (hit && Date.now() - hit.at < 3600e3) return hit.data;
  let data = null;
  try {
    const r = await fetch(API + encodeURIComponent(id), { credentials: "omit", cache: "default" });
    if (r.ok) data = await r.json();
  } catch (e) {
    return null; // offline or the site is down: show nothing, and ask again next time
  }
  cache.set(id, { at: Date.now(), data });
  if (cache.size > 500) cache.delete(cache.keys().next().value);
  return data;
}

chrome.runtime.onMessage.addListener((msg, sender, reply) => {
  if (msg && msg.type === "nextfit-review" && typeof msg.id === "string" && /^(gh|hf|hfd|hfs):[\w.-]+\/[\w.-]+$/.test(msg.id)) {
    review(msg.id).then(reply);
    return true; // the answer comes later
  }
});
