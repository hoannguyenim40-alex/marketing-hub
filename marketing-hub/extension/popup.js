const $ = (id) => document.getElementById(id);
const say = (t) => { $("msg").textContent = t || ""; };
const call = async (path, body) => {
  const r = await chrome.runtime.sendMessage({ type: "api", path, body });
  if (!r?.ok) throw new Error(r?.error || "Không gọi được Javis");
  return r.d;
};

const KIND = { post: "Đăng bài", reply: "Trả lời bình luận", comment: "Bình luận vào bài", react: "Thả cảm xúc", friend: "Kết bạn", message: "Trả lời tin nhắn" };
const el = (tag, props) => Object.assign(document.createElement(tag), props);
const begin = (kinds) => { chrome.runtime.sendMessage({ type: "start-assist", kinds }); window.close(); };

function group(t) {
  const box = document.createElement("div"); box.className = "task";
  const where = document.createElement("div"); where.textContent = (t.kind === "post" ? "" : `${KIND[t.kind]}${t.who ? ` ${t.who}` : ""}: `) + (/\/me$/.test(t.group_url) ? "Trang cá nhân" : t.group_url);
  const what = document.createElement("div"); what.className = "muted"; what.textContent = t.message.slice(0, 110) + (t.photos ? ` (đính kèm ảnh: ${t.photos})` : "");
  const row = document.createElement("div"); row.className = "row";
  const open = document.createElement("button"); open.textContent = t.message ? "Chép chữ và mở" : "Mở";
  open.onclick = async () => {
    if (t.message) await navigator.clipboard.writeText([t.message, t.link].filter(Boolean).join("\n\n"));
    chrome.runtime.sendMessage({ type: "group", url: t.group_url });
  };
  const done = document.createElement("button"); done.textContent = t.kind === "post" ? "Đã đăng" : "Đã làm";
  done.onclick = async () => { try { await call("group-done", { id: t.id }); box.remove(); } catch (e) { say(e.message); } };
  const no = document.createElement("button"); no.textContent = t.kind === "post" ? "Bị từ chối" : "Bỏ qua";
  no.onclick = async () => { try { await call("group-done", { id: t.id, [t.kind === "post" ? "rejected" : "skipped"]: true }); box.remove(); } catch (e) { say(e.message); } };
  row.append(open, done, no); box.append(where, what, row);
  return box;
}

async function render() {
  const { token, base, auto } = await chrome.storage.local.get(["token", "base", "auto"]);
  $("pair").hidden = !!token; $("main").hidden = !token; $("here").hidden = $("howto").hidden = true;
  findHere(token && base);
  if (base) $("base").value = base;
  if (!token) return;
  $("auto").checked = !!auto;
  const { state } = await chrome.storage.session.get("state");
  if (state) { say(state.text); $("run").disabled = $("clip").disabled = state.busy && Date.now() - state.at < 60000; }
  try {
    const s = await call("state");
    $("waiting").textContent = s.waiting ? `${s.waiting} việc đang chờ` : "Không có việc nào đang chờ";
    const mine = chrome.runtime.getManifest().version;
    $("update").textContent = s.extension && s.extension !== mine ? `Cập nhật extension lên ${s.extension}` : `Kiểm tra cập nhật (đang dùng ${mine})`;
    const count = {}; for (const g of s.groups) count[g.kind] = (count[g.kind] || 0) + 1;
    const kinds = Object.keys(KIND).filter((k) => count[k]);
    $("groups").replaceChildren(
      ...(s.groups.length ? [el("h2", { textContent: `Việc làm lần lượt: ${s.groups.length}` }),
        el("button", { className: "main", textContent: "Bắt đầu làm lần lượt", onclick: () => begin() }),
        ...(kinds.length > 1 ? kinds.map((k) => el("button", { textContent: `Chỉ ${KIND[k].toLowerCase()} (${count[k]})`, onclick: () => begin([k]) })) : []),
        el("p", { className: "muted", textContent: "Mở từng nơi và chuẩn bị sẵn. Bạn xem lại rồi tự bấm nút cuối." })] : []),
      ...(s.post_note ? [el("p", { textContent: s.post_note })] : []));
    $("each").hidden = !s.groups.length; $("list").replaceChildren(...s.groups.map(group));
  } catch (e) { say(e.message); if (!(await chrome.storage.local.get("token")).token) render(); }
}

// Tab đang mở có phải trang Marketing Hub không (trang này có thể nằm trong khung của Javis).
let here = null;
async function findHere(paired) {
  try {
    const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
    const got = await chrome.scripting.executeScript({ target: { tabId: tab.id, allFrames: true }, func: () => (location.pathname.startsWith("/ext/marketing-hub") ? location.origin : "") });
    const origin = got.map((g) => g.result).find(Boolean); if (origin) here = { tabId: tab.id, origin };
  } catch { /* trang trống hoặc trang của Chrome */ }
  if (paired) {                                  // đã ghép mà đang mở Marketing Hub ở địa chỉ khác: link tạm đổi, hoặc trước ghép ngay trên máy chạy Javis
    $("here").hidden = !here || here.origin === new URL(paired).origin;
    $("hereWhy").textContent = `Chrome này đang ghép ở ${paired}, còn trang đang mở ở địa chỉ khác. Link Javis đã đổi thì bấm để chuyển sang, nick và hạn mức giữ nguyên.`;
    $("pairHere").textContent = "Chuyển sang địa chỉ này";
  } else { $("here").hidden = !here; $("howto").hidden = !!here; }
  if (here) { $("base").value = here.origin; $("hereAt").textContent = here.origin; }
}
// Mã ghép và nội dung bài đi qua địa chỉ này: ngoài máy mình và mạng nhà thì phải là https.
const HOME = /^(localhost|[\w-]+\.local|127(\.\d{1,3}){3}|10(\.\d{1,3}){3}|192\.168(\.\d{1,3}){2}|172\.(1[6-9]|2\d|3[01])(\.\d{1,3}){2}|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])(\.\d{1,3}){2}|\[::1\])$/;
function address(text) {
  const u = new URL(text);
  if (u.protocol !== "https:" && !(u.protocol === "http:" && HOME.test(u.hostname))) throw new Error("Javis ở ngoài mạng nhà phải dùng địa chỉ https");
  return u;
}
const NAME = "Chrome " + (navigator.userAgentData?.platform || "");
$("pairHere").onclick = async () => {
  try {
    const u = address(here.origin);
    chrome.storage.session.set({ pairing: { ...here, name: NAME } });      // hộp xin quyền có thể đóng popup: phần nền làm nốt
    if (!(await chrome.permissions.request({ origins: [`${u.protocol}//${u.hostname}/*`] }))) { await chrome.storage.session.remove("pairing"); throw new Error("Cần cho phép kết nối tới địa chỉ Javis"); }
    await chrome.runtime.sendMessage({ type: "pair-here" }); render();
  } catch (e) { say(e.message); }
};

$("pair").onsubmit = async (e) => {
  e.preventDefault();
  try {
    const u = address($("base").value.trim());
    if (!(await chrome.permissions.request({ origins: [`${u.protocol}//${u.hostname}/*`] }))) throw new Error("Cần cho phép kết nối tới địa chỉ Javis");
    const r = await chrome.runtime.sendMessage({ type: "pair", base: u.origin, code: $("code").value, name: NAME });
    if (!r?.ok) throw new Error(r?.error || "Không ghép được");
    say("Đã ghép"); render();
  } catch (err) { say(err.message); }
};
$("run").onclick = () => { chrome.runtime.sendMessage({ type: "run" }); say("Bắt đầu chạy"); };
$("clip").onclick = () => { chrome.runtime.sendMessage({ type: "clip" }); say("Đang đọc trang này"); };
$("auto").onchange = (e) => chrome.storage.local.set({ auto: e.target.checked });
$("update").onclick = () => chrome.tabs.create({ url: chrome.runtime.getURL("update.html") });
$("unpair").onclick = async () => { await chrome.storage.local.remove(["token", "auto"]); say("Đã bỏ ghép. Gỡ Chrome này trong trang Marketing Hub để huỷ hẳn mã."); render(); };
chrome.storage.local.onChanged.addListener((c) => { if (c.token) render(); });
chrome.storage.session.onChanged.addListener((c) => { const s = c.state?.newValue; if (s) { say(s.text); $("run").disabled = $("clip").disabled = s.busy; } });
render();
