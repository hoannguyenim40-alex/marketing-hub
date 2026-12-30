// Nhận việc từ Javis, mở trang trong một cửa sổ riêng, đọc bài rồi gửi kết quả. Lần lượt từng việc.
const get = (k) => chrome.storage.local.get(k);
chrome.storage.local.setAccessLevel?.({ accessLevel: "TRUSTED_CONTEXTS" });      // mã ghép chỉ phần nền và popup đọc được, đoạn mã chạy trong trang web thì không

async function api(path, body = {}) {
  const { base, token } = await get(["base", "token"]);
  if (!base) throw new Error("Chưa ghép với Javis");
  const r = await fetch(`${base}/ext/marketing-hub/api/${path}`, {
    method: "POST", credentials: "omit", cache: "no-store",
    headers: { "Content-Type": "application/json", ...(token ? { Authorization: `Bearer ${token}` } : {}) },
    body: JSON.stringify({ ...body, v: chrome.runtime.getManifest().version }),
  }).catch(() => { throw new Error(`Không gọi được Javis ở ${base}. Javis đang tắt, hoặc link đã đổi: mở Marketing Hub bằng link mới rồi bấm lại biểu tượng này để ghép`); });
  const d = await r.json().catch(() => ({}));
  if (r.status === 401) await chrome.storage.local.remove("token");
  if (!r.ok) throw new Error(d.error || `Javis trả mã ${r.status}`);
  if (path === "state" && d.name) await chrome.storage.local.set({ name: d.name });      // chủ đổi tên Chrome ở trang
  return d;
}

const setState = (text, busy) => chrome.storage.session.set({ state: { text, busy, at: Date.now() } });

function loaded(tabId, ms = 45000) {
  return new Promise((done) => {
    const end = () => { clearTimeout(t); chrome.tabs.onUpdated.removeListener(on); done(); };
    const on = (id, info) => { if (id === tabId && info.status === "complete") end(); };
    const t = setTimeout(end, ms);
    chrome.tabs.onUpdated.addListener(on);
    chrome.tabs.get(tabId).then((tab) => { if (tab.status === "complete") end(); }, end);
  });
}

async function collect(tabId, opts) {
  await chrome.scripting.executeScript({ target: { tabId }, files: ["collector.js"] });
  const [r] = await chrome.scripting.executeScript({
    target: { tabId }, args: [opts], func: (o) => globalThis.marketingHubCollect(o),
  });
  return r?.result || { items: [], error: "Trang không trả kết quả" };
}

// Kiểm lại ở phía Chrome: Javis giao link nào thì cũng chỉ mở đúng 7 nền tảng.
const PLACES = ["facebook.com", "fb.com", "fb.watch", "instagram.com", "threads.com", "threads.net", "tiktok.com", "x.com", "twitter.com", "linkedin.com", "youtube.com", "youtu.be"];
const ours = (url) => { try { const u = new URL(url); return u.protocol === "https:" && PLACES.some((d) => u.hostname === d || u.hostname.endsWith("." + d)); } catch { return false; } };

async function open(tabId, url) {
  if (!ours(url)) throw new Error("link này không thuộc 7 nền tảng hỗ trợ nên không mở");
  await chrome.tabs.update(tabId, { url });
  await new Promise((r) => setTimeout(r, 500));
  await loaded(tabId);
  await new Promise((r) => setTimeout(r, 3000));
}

async function who(tabId) {
  await chrome.scripting.executeScript({ target: { tabId }, files: ["collector.js"] });
  const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: () => globalThis.marketingHubWho() });
  return r?.result || { in: null, name: "" };
}

// Trang "Nhóm của bạn": chỉ lấy tên và link từng nhóm đã tham gia, để chọn vào danh mục đăng bài.
async function groupsMine(tabId) {
  const [r] = await chrome.scripting.executeScript({ target: { tabId }, func: async () => {
    const got = new Map(), nap = (ms) => new Promise((r) => setTimeout(r, ms));
    for (let still = 0, end = Date.now() + 60000; still < 4 && Date.now() < end && got.size < 500;) {
      const was = got.size;
      for (const a of document.querySelectorAll('a[href*="/groups/"]')) {
        const id = (new URL(a.href, location.href).pathname.match(/^\/groups\/([\w.-]+)\/?$/) || [])[1], name = (a.innerText || a.getAttribute("aria-label") || "").split("\n")[0].trim();
        if (id && name.length > 1 && !/^(feed|discover|joins|create|search|notifications)$/.test(id) && !/^(xem nhóm|view group|truy cập)/i.test(name) && !got.has(id)) got.set(id, name);
      }
      still = got.size === was ? still + 1 : 0;
      const box = [document.scrollingElement, ...document.querySelectorAll("div")].filter((e) => e.scrollHeight > e.clientHeight + 50 && e.clientHeight > innerHeight * 0.5).sort((a, b) => b.scrollHeight - a.scrollHeight)[0] || document.scrollingElement;
      box.scrollBy(0, innerHeight * 0.9); await nap(1500);
    }
    return [...got].map(([id, name]) => ({ url: `https://www.facebook.com/groups/${id}`, name }));
  } });
  return r?.result || [];
}

// Mục Đã lưu của Instagram và TikTok nằm dưới tên tài khoản: xem đang là nick nào rồi mở đúng mục của nick đó.
async function openSaved(tabId, platform) {
  const me = await who(tabId);
  if (me.in === false) throw new Error(`Chrome này chưa đăng nhập ${platform}`);
  if (!me.name) throw new Error(`chưa xem được đang là nick ${platform} nào. Mở mục Đã lưu trên Chrome rồi dán link trang đó`);
  await open(tabId, platform === "instagram" ? `https://www.instagram.com/${encodeURIComponent(me.name)}/saved/all-posts/` : `https://www.tiktok.com/@${encodeURIComponent(me.name)}`);
  return me;
}

// Facebook: mục đã lưu không hiện số tương tác, bài nhiều ảnh chỉ hiện vài ảnh đầu. Mở lần lượt tối đa 10 bài để lấy đủ.
async function deepen(tabId, job, items) {
  const score = (i) => (i.likes || 0) + 2 * (i.comments || 0) + 3 * (i.shares || 0), bare = (i) => ["likes", "comments", "shares", "views"].every((k) => i[k] == null);
  const poor = items.filter((i) => (job.saved && bare(i)) || i.images_missing).sort((a, b) => score(b) - score(a)).slice(0, Math.min(job.keep_top || 10, 10));
  for (const [n, it] of poor.entries()) {
    await setState(`Đang mở thêm bài ${n + 1}/${poor.length} để lấy đủ số và ảnh`, true);
    try {
      await open(tabId, it.url);
      const out = await collect(tabId, { max: 1, comments: 0, seconds: 25 }), more = out.items[0];
      if (out.blocked || out.covered) break;
      if (!more) continue;
      for (const k of ["likes", "comments", "shares", "views"]) it[k] = more[k] ?? it[k];
      if ((more.text || "").length > (it.text || "").length || job.saved) it.text = more.text || it.text;
      if ((more.images || []).length > (it.images || []).length || job.saved) { it.images = more.images?.length ? more.images : it.images; it.images_missing = more.images_missing || 0; }
      for (const k of ["author", "author_url", "posted", "numbers"]) it[k] = more[k] || it[k];
    } catch (e) { if (/cannot access contents/i.test(e.message)) break; }
  }
}

// Tin nhắn của nick: xem danh sách, chỉ mở cuộc chat riêng có tin mới mà câu cuối là của khách. Không bấm, không gửi gì.
async function inChat(tabId, fn, ...args) {
  await chrome.scripting.executeScript({ target: { tabId }, files: ["messages.js"] });
  return (await chrome.scripting.executeScript({ target: { tabId }, args: [fn, args], func: (f, a) => globalThis.marketingHubChats[f](...a) }))[0]?.result;
}
async function readChats(tabId, o) {
  const out = { items: [], chats: [], closed: [], later: 0 }, todo = new Map(), sha = async (s) => [...new Uint8Array(await crypto.subtle.digest("SHA-256", new TextEncoder().encode(s)))].slice(0, 8).map((b) => b.toString(16).padStart(2, "0")).join("");
  out.me = await who(tabId);
  if (out.me.in === false) return out;
  let any = false;
  for (const part of o.scope === "requests" ? ["requests"] : ["all", "requests"]) {
    if (part === "requests" && o.scope !== "requests") await open(tabId, "https://www.facebook.com/messages/requests/");
    const got = await inChat(tabId, "list", part);
    if (got?.moved) { out.no_requests = true; continue; }
    if (got?.rows.length) any = true;
    for (const r of got?.rows || []) {
      if (o.skip.includes(r.thread) || todo.has(r.thread)) continue;
      if (r.mine) { if (o.open.includes(r.thread)) out.closed.push(r.thread); continue; }
      r.snip = await sha(r.said); r.request = part === "requests";
      const trust = o.trust.includes(r.thread) && !o.seen[r.thread];
      if (o.seen[r.thread] !== r.snip && (r.unread || r.today || r.request || trust)) todo.set(r.thread, r);
    }
  }
  if (!any) { out.diag = { sample: await inChat(tabId, "outline") }; if (o.scope !== "requests" && !out.no_requests) out.error = await inChat(tabId, "pin") ? "Messenger đang đòi mã PIN: mở facebook.com/messages trên Chrome này rồi tự nhập một lần" : "không đọc được danh sách chat, hãy gửi gói báo lỗi ở tab Cài đặt"; return out; }
  let locked = false;
  for (const r of todo.values()) {
    if (out.chats.length >= o.max || (locked && r.path.includes("/e2ee/"))) { out.later++; continue; }
    await setState(`Đang đọc tin nhắn ${out.chats.length + 1}/${Math.min(o.max, todo.size)}`, true);
    await open(tabId, "https://www.facebook.com" + r.path);
    const t = await inChat(tabId, "thread", r.who, o.trust.includes(r.thread)) || { kind: "unclear", lines: [] };
    if (t.kind === "locked") locked = true;
    if (t.kind === "unclear" && !out.diag) out.diag = { sample: await inChat(tabId, "outline") };
    out.chats.push({ thread: r.thread, path: r.path, who: r.who, request: r.request, snip: t.kind === "locked" ? "" : r.snip, kind: t.kind, lines: t.lines });
    await new Promise((x) => setTimeout(x, 1500));
  }
  return out;
}

let running = false;
async function runJobs() {
  if (running) return;
  running = true;
  let win;
  try {
    for (;;) {
      const { job } = await api("next");
      if (!job) break;
      let out;
      try {
        await setState(`Đang mở ${job.platform}`, true);
        // Cửa sổ riêng, không giành tiêu điểm: trang chỉ tải thêm bài khi thật sự được hiển thị.
        if (!win) win = await chrome.windows.create({ url: "about:blank", focused: false, width: 1200, height: 900 });
        const tabId = win.tabs[0].id, watch = job.kind === "cmt";
        await open(tabId, job.url);
        if (job.kind === "who") out = { items: [], me: await who(tabId) };
        else if (job.kind === "msg") out = await readChats(tabId, job.msg);
        else if (job.kind === "groups") out = { items: [], groups: await groupsMine(tabId), me: await who(tabId) };
        else {
          const me = job.saved && ["instagram", "tiktok"].includes(job.platform) ? await openSaved(tabId, job.platform) : null;
          out = await collect(tabId, { max: job.read_max, comments: job.comments, saved: job.saved, me: me?.name, thread: watch && job.read_max === 1, detail: ["viral", "insight"].includes(job.kind) });
          if (job.platform === "facebook" && ["viral", "insight"].includes(job.kind)) await deepen(tabId, job, out.items);
        }
      } catch (e) {
        // Hết quyền đọc nghĩa là trang đã chuyển khỏi nền tảng, thường sang trang xác minh: nghỉ như khi bị hạn chế, không cố đọc tiếp.
        const moved = /cannot access contents/i.test(e.message);
        out = { items: [], blocked: moved, error: /error page/i.test(e.message) ? "trang không mở được, có thể do mất mạng hoặc trang bị chặn trên máy này" : e.message };
      }
      await api("result", { job: job.id, ...out });
      await setState(job.kind === "who" ? `Đã xem tài khoản ${job.platform}` : job.kind === "groups" ? `Đã đọc ${out.groups?.length || 0} nhóm` : job.kind === "msg" ? `Đã xem ${out.chats?.length || 0} cuộc chat` : `Xong ${job.platform}: đọc được ${out.items.length} bài`, true);
      await new Promise((r) => setTimeout(r, 8000));
    }
    await setState("Không còn việc chờ", false);
  } catch (e) {
    await setState(`Lỗi: ${e.message}`, false);
  } finally {
    running = false;
    if (win) chrome.windows.remove(win.id).catch(() => {});
  }
}

async function clip() {
  const [tab] = await chrome.tabs.query({ active: true, lastFocusedWindow: true });
  await setState("Đang đọc trang này", true);
  try {
    const out = await collect(tab.id, { max: 40, comments: 30, seconds: 90 });
    if (!out.items.length) throw new Error(out.error || "không đọc được bài nào trên trang này");
    const r = await api("clip", { items: out.items, page_kind: out.page_kind, event: crypto.randomUUID() });
    await setState(`Đã lưu ${r.saved} bài vào kho`, false);
  } catch (e) {
    await setState(`Lỗi: ${e.message}`, false);
  }
}

// Làm lần lượt: mở từng nơi trong một tab, chuẩn bị sẵn. Người dùng tự bấm nút cuối; extension không bao giờ bấm nút đó.
const REST = { post: 30, comment: 30, friend: 30, react: 10, reply: 10, message: 10 };      // nghỉ giữa hai việc, giây
const FB = /^https:\/\/([\w-]+\.)?facebook\.com\//;
async function openTask() {
  const { assist } = await chrome.storage.session.get("assist");
  if (!assist) return;
  const { groups: all, post_note } = await api("state"), groups = all.filter((g) => (!assist.kinds || assist.kinds.includes(g.kind || "post") || (g.chain && assist.kinds.includes("post"))) && !assist.passed.includes(g.id));
  const task = groups[0], end = post_note || "Đã làm hết việc chờ.";
  if (!task || !FB.test(task.group_url)) {
    await chrome.storage.session.remove("assist");
    await setState(task ? "Link không phải Facebook, đã dừng" : end, false);
    chrome.tabs.sendMessage(assist.tabId, { type: "assist-end", text: end }).catch(() => {});
    return;
  }
  await chrome.storage.session.set({ assist: { ...assist, id: task.id } });
  await setState(`Đang chuẩn bị việc ${assist.passed.length + 1}, còn ${groups.length}`, false);
  const { files } = task.photos ? await api("task-files", { id: task.id }) : { files: [] };
  await chrome.tabs.update(assist.tabId, { url: task.group_url, active: true });
  await new Promise((r) => setTimeout(r, 500));
  await loaded(assist.tabId);
  await new Promise((r) => setTimeout(r, 2500));
  await chrome.scripting.executeScript({ target: { tabId: assist.tabId }, files: ["assist.js"] });
  await chrome.scripting.executeScript({ target: { tabId: assist.tabId }, args: [{ task, files, left: groups.length, rest: REST[task.kind] || 30 }],
    func: (o) => { globalThis.marketingHubAssist(o); } });
}

async function startAssist(kinds) {
  try {
    const tab = await chrome.tabs.create({ url: "about:blank" });
    await chrome.storage.session.set({ assist: { tabId: tab.id, passed: [], id: 0, kinds: kinds?.length ? kinds : null } });
    await openTask();
  } catch (e) { await setState(`Lỗi: ${e.message}`, false); }
}

// Thẻ điều khiển trong trang chỉ được báo kết quả của đúng bài đang mở, trong đúng tab.
async function onAssist(m, tabId) {
  const { assist } = await chrome.storage.session.get("assist");
  if (!assist || assist.tabId !== tabId || assist.id !== m.id) return { ok: false };
  let r = {};
  if (["done", "rejected", "skipped", "restricted"].includes(m.action)) {
    r = await api("group-done", { id: m.id, [m.action]: true, post_url: m.post_url, pending: m.pending });
    await chrome.storage.session.set({ assist: { ...assist, passed: [...assist.passed, m.id] } });
  }
  if (m.action === "stop" || m.action === "restricted") {
    await chrome.storage.session.remove("assist");
    await setState(m.action === "stop" ? "Đã dừng" : "Facebook báo hạn chế: nghỉ đăng 24 giờ", false);
  }
  if (m.action === "next") openTask().catch((e) => setState(`Lỗi: ${e.message}`, false));
  return { ok: true, watched: r.watched, comments: r.comments, need_link: r.need_link };
}

async function openGroup(url) {
  if (/^https:\/\/([\w-]+\.)?facebook\.com\//.test(url)) await chrome.tabs.create({ url });
}

async function tick() {
  const { token, auto } = await get(["token", "auto"]);
  if (!token) return;
  try {
    const s = await api("state");          // cũng để Javis biết Chrome đang mở
    if (s.name) await chrome.storage.local.set({ name: s.name });
    await chrome.action.setBadgeText({ text: s.waiting + s.groups.length ? String(s.waiting + s.groups.length) : "" });
    if (auto && s.waiting) await runJobs();
  } catch { /* Javis đang tắt: lần sau thử lại */ }
}

// Cầu nối với trang Marketing Hub trong Javis: bấm Bắt đầu hoặc Xếp việc ở trang là Chrome này chạy luôn, khỏi mở extension.
async function bridge() {
  const { base, token } = await get(["base", "token"]);
  if (!base || !token) return;
  const u = new URL(base), matches = [`${u.protocol}//${u.hostname}/ext/marketing-hub*`];
  const old = await chrome.scripting.getRegisteredContentScripts({ ids: ["bridge"] });
  if (old[0]?.matches?.[0] !== matches[0]) {
    if (old.length) await chrome.scripting.unregisterContentScripts({ ids: ["bridge"] });
    await chrome.scripting.registerContentScripts([{ id: "bridge", matches, js: ["bridge.js"], allFrames: true, runAt: "document_idle" }]);
  }
  for (const t of await chrome.tabs.query({ url: `${u.protocol}//${u.hostname}/*` })) chrome.scripting.executeScript({ target: { tabId: t.id, allFrames: true }, files: ["bridge.js"] }).catch(() => {});
}
async function onBridge(m, sender) {
  const { base, token, auto } = await get(["base", "token", "auto"]), u = new URL(sender.url);
  if (!base || !token || u.origin !== new URL(base).origin || !u.pathname.startsWith("/ext/marketing-hub")) return { ok: false };
  if (m.do === "run") runJobs();
  if (m.do === "auto") await chrome.storage.local.set({ auto: true });
  if (m.do === "assist") startAssist((Array.isArray(m.kinds) ? m.kinds : []).filter((k) => k in REST));
  if (m.do === "update") chrome.tabs.create({ url: chrome.runtime.getURL("update.html#auto"), openerTabId: sender.tab.id, index: sender.tab.index + 1 });
  const { state } = await chrome.storage.session.get("state"), { name } = await get("name");
  return { ok: true, version: chrome.runtime.getManifest().version, name: name || "", auto: m.do === "auto" || !!auto, state: state?.text || "", busy: !!state?.busy && Date.now() - state.at < 60000 };
}

// Ghép một chạm: người dùng mở trang Marketing Hub rồi bấm nút trong extension. Trang đó đang có phiên đăng nhập của chủ nên tự xin được mã.
async function pairHere() {
  const { pairing } = await chrome.storage.session.get("pairing");
  if (!pairing) return;
  await chrome.storage.session.remove("pairing");
  try {
    const got = await chrome.scripting.executeScript({ target: { tabId: pairing.tabId, allFrames: true }, func: async () => {
      if (!location.pathname.startsWith("/ext/marketing-hub")) return null;
      const r = await fetch("/ext/marketing-hub/action", { method: "POST", headers: { "Content-Type": "application/json" }, body: '{"action":"code"}' });
      return (await r.json()).code || null;
    } });
    const code = got.map((g) => g.result).find(Boolean);
    if (!code) throw new Error("trang Marketing Hub chưa đăng nhập Javis");
    await pair(pairing.origin, code, pairing.name);
  } catch (e) { await setState(`Chưa ghép được: ${e.message}`, false); }
}
async function pair(base, code, name) {
  const { install = crypto.randomUUID() } = await get("install");      // mã ngẫu nhiên của hồ sơ Chrome này: ghép lại thì Javis nhận đúng nick cũ
  await chrome.storage.local.remove("token");
  await chrome.storage.local.set({ base, install });
  const { token } = await api("pair", { code, name, install });
  await chrome.storage.local.set({ token, auto: true, name });
  await setState("Đã ghép. Chrome này sẽ tự chạy khi Javis giao việc.", false);
  await bridge(); tick();
}
chrome.permissions.onAdded.addListener(pairHere);

// Biểu tượng vẽ bằng mã, để bản cập nhật chỉ gồm tệp chữ.
function icon() {
  const draw = (n) => {
    const g = new OffscreenCanvas(n, n).getContext("2d"), u = n / 16;
    const c = g.createLinearGradient(0, 0, n, n); ["#ffa9ba", "#ffd08a", "#b4e8a8", "#9adbea", "#b9b4ff", "#f7b3e6"].forEach((x, i) => c.addColorStop(i / 5, x));
    g.fillStyle = c; g.beginPath(); g.roundRect(0, 0, n, n, 3.5 * u); g.fill();
    g.fillStyle = "#3b2f63"; [[3, 9, 4], [6.75, 6, 7], [10.5, 3, 10]].forEach(([x, y, h]) => g.fillRect(x * u, y * u, 2.5 * u, h * u));
    return g.getImageData(0, 0, n, n);
  };
  chrome.action.setIcon({ imageData: { 16: draw(16), 32: draw(32) } });
}
icon();

const arm = () => { chrome.alarms.create("tick", { periodInMinutes: 1 }); bridge().catch(() => {}); };
chrome.runtime.onInstalled.addListener(arm);
chrome.runtime.onStartup.addListener(arm);
chrome.alarms.onAlarm.addListener(tick);

chrome.runtime.onMessage.addListener((m, sender, reply) => {
  if (m.type === "progress" && m.covered) {      // chỉ nháy nút trên thanh tác vụ, không giành chỗ đang gõ
    setState("Cửa sổ đọc bài đang bị che kín nên Chrome ngừng tải. Để lộ một góc cửa sổ đó, đừng thu nhỏ", true);
    if (sender.tab) chrome.windows.update(sender.tab.windowId, { drawAttention: true }).catch(() => {});
    return;
  }
  if (m.type === "progress") { setState(`Đang đọc: ${m.found}/${m.max} bài`, true); return; }
  if (m.type === "assist" && sender.tab) { onAssist(m, sender.tab.id).then(reply, (e) => reply({ ok: false, error: e.message })); return true; }
  if (m.type === "bridge" && sender.tab) { onBridge(m, sender).then(reply, () => reply({ ok: false })); return true; }
  if (!sender.url?.startsWith(chrome.runtime.getURL(""))) return;   // các lệnh dưới chỉ nhận từ popup
  if (m.type === "pair-here") { pairHere().then(() => reply({ ok: true })); return true; }
  if (m.type === "pair") { pair(m.base, m.code, m.name).then(() => reply({ ok: true }), (e) => reply({ ok: false, error: e.message })); return true; }
  if (m.type === "api") { api(m.path, m.body).then((d) => reply({ ok: true, d }), (e) => reply({ ok: false, error: e.message })); return true; }
  if (m.type === "run") runJobs();
  if (m.type === "clip") clip();
  if (m.type === "group") openGroup(m.url);
  if (m.type === "start-assist") startAssist(m.kinds);
});
