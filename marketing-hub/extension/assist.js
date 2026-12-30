// Trợ thủ làm lần lượt: điền sẵn bài, bình luận, câu trả lời vào đúng ô trên Facebook, hoặc chỉ vào nút cảm xúc và nút kết bạn, rồi hiện thẻ điều khiển.
// Không bao giờ bấm nút Đăng, gửi, thả cảm xúc hay kết bạn: chỉ cú bấm thật của người dùng mới được tính là đã làm.
globalThis.marketingHubAssist = async function ({ task, files, left, rest = 30 }) {
  document.getElementById("mkt-hub-assist")?.remove();
  globalThis.marketingHubStop?.abort();
  const life = globalThis.marketingHubStop = new AbortController();
  const kind = task.kind || "post", post = kind === "post", types = ["post", "comment", "reply", "message"].includes(kind), chat = kind === "message";      // types: việc có chữ để điền
  const comment = ["comment", "reply", "message"].includes(kind), full = [task.message, task.link].filter(Boolean).join("\n\n");
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const text = (e) => (e?.innerText || e?.textContent || "").trim();
  const seen = (e) => e.getClientRects().length > 0;
  const until = async (fn, ms, still = () => !life.signal.aborted) => { for (const end = Date.now() + ms; Date.now() < end && still(); await sleep(250)) { const v = fn(); if (v) return v; } return null; };
  const send = (action, more) => chrome.runtime.sendMessage({ type: "assist", action, id: task.id, ...more });

  // ---- thẻ điều khiển
  const host = document.createElement("div"); host.id = "mkt-hub-assist"; host.style.cssText = `position:fixed;right:20px;${chat ? "top:76px" : "bottom:20px"};z-index:2147483647`;
  const root = host.attachShadow({ mode: "open" });
  root.innerHTML = `<style>
    section { width: 300px; padding: 14px; font: 14px/1.45 system-ui, sans-serif; color: #1c1a24; background: linear-gradient(90deg in oklab, #f7a3b3, #f7bb8d, #ecd170, #96d8a2, #86cfdb, #a0bdf5, #bfa6f0, #f0a9d8) top / 100% 5px no-repeat #fff; border: 1px solid #ddd5cc; border-radius: 12px; box-shadow: 0 6px 24px #0003; }
    b { display: block; } p { margin: 6px 0 10px; } div { display: flex; flex-wrap: wrap; gap: 6px; }
    button { font: inherit; padding: 6px 10px; border: 1px solid #ddd5cc; border-radius: 8px; background: #fff; color: inherit; cursor: pointer; } button:hover { border-color: transparent; background: linear-gradient(100deg in oklab, #ffd0d9, #ffdfc6, #fff1c0, #d2f3d6, #caeff4, #d5e2ff, #e4d8ff, #ffdbf2) padding-box, linear-gradient(100deg in oklab, #f7a3b3, #f7bb8d, #ecd170, #96d8a2, #86cfdb, #a0bdf5, #bfa6f0, #f0a9d8) border-box; } button:focus-visible { outline: 2px solid #8a5fe0; }
  </style><section aria-label="Trợ thủ đăng bài"><b></b><p role="status"></p><div></div></section>`;
  document.documentElement.append(host);
  root.querySelector("b").textContent = `${{ post: "Đăng bài", comment: task.chain ? `Bình luận ${task.chain} dưới bài vừa đăng` : "Bình luận", message: `Nhắn cho ${task.who || "khách"}`, reply: `Trả lời ${task.who || "bình luận"}`, friend: `Kết bạn với ${task.who || "người này"}`, react: "Thả cảm xúc" }[kind]}. Còn ${left} việc`;
  const say = (t) => { root.querySelector("p").textContent = t; };
  const buttons = (...list) => root.querySelector("div").replaceChildren(...list.map(([label, fn]) => Object.assign(document.createElement("button"), { textContent: label, onclick: fn })));
  let marked = null;                                                   // khoanh ô hoặc nút người dùng cần bấm
  const mark = (e) => { if (marked) marked.style.outline = ""; marked = e; if (e) { e.style.outline = "3px solid #a07cf0"; e.style.outlineOffset = "2px"; e.scrollIntoView({ block: "center" }); } };
  const finish = async (action) => {
    if (life.signal.aborted) return;
    life.abort(); buttons(); mark(null);
    try {
      let more = {};
      if (action === "done" && post) { say("Đang tìm link bài vừa đăng để theo dõi bình luận"); more = await posted(); }
      const r = await send(action, more);
      if (!r?.ok) throw new Error(r?.error || "bài này không còn trong hàng chờ");
      if (action === "stop") { host.remove(); return; }
      if (action === "restricted") { say("Đã nghỉ đăng 24 giờ. Các bài còn lại vẫn nằm trong hàng chờ."); return; }
      if (action === "done") {
        let stop = false; buttons(["Dừng ở đây", () => { stop = true; send("stop"); host.remove(); }]);
        const got = r.need_link ? `Đã ghi nhận. Chưa lấy được link bài nên ${r.need_link} bình luận tiếp chờ bạn dán link ở tab Đăng bài.` : r.comments ? `Đã ghi nhận. Tiếp theo là ${r.comments} bình luận dưới bài này.` : more.post_url ? (r.watched ? "Đã ghi nhận và bắt đầu theo dõi bình luận bài này." : "Đã ghi nhận.") : more.pending ? "Đã ghi nhận, bài đang chờ quản trị nhóm duyệt." : "Đã ghi nhận.";
        for (let i = rest; i > 0 && !stop; i--) { say(`${got} Sang việc tiếp sau ${i} giây.`); await sleep(1000); }
        if (stop) return;
        buttons();
      }
      say("Đang mở việc tiếp theo"); await send("next");
    } catch (e) { say(`Chưa báo được về Javis: ${e.message}`); }
  };
  chrome.runtime.onMessage.addListener((m) => { if (m.type === "assist-end") { say(m.text); buttons(["Đóng", () => host.remove()]); } });
  const controls = () => buttons(...(types ? [["Chép nội dung", async () => { await navigator.clipboard.writeText(full); say("Đã chép. Bấm vào ô soạn rồi dán."); }]] : []),
    [post ? "Đã đăng" : comment ? "Đã gửi" : "Đã bấm", () => finish("done")], ...(post ? [["Nhóm từ chối", () => finish("rejected")]] : []),
    ["Bỏ qua", () => finish("skipped")], ["Facebook báo hạn chế", () => finish("restricted")], ["Dừng", () => finish("stop")]);
  controls(); say(types ? "Đang điền sẵn nội dung" : "Đang tìm nút");

  // ---- tìm ô soạn
  const POST = /^(đăng|post)$/i, name = (b) => (b.getAttribute("aria-label") || text(b)).trim();
  const boxes = (r) => [...r.querySelectorAll('[contenteditable="true"][role="textbox"], [contenteditable="true"][data-lexical-editor]')].filter(seen);
  const dialog = () => [...document.querySelectorAll('[role="dialog"]')].filter(seen).find((d) => boxes(d).length && [...d.querySelectorAll('[role="button"], button')].some((b) => POST.test(name(b))));
  const commentBox = () => boxes(document).find((b) => /bình luận|comment|trả lời|phản hồi|reply/i.test(b.getAttribute("aria-label") || b.getAttribute("aria-placeholder") || ""));
  const press = (re, within = document) => [...within.querySelectorAll('[role="button"]')].filter(seen).find((b) => re.test(name(b)) || re.test(text(b)));
  const plain = (s) => (s || "").normalize("NFC").replace(/\s+/g, " ").trim().toLowerCase();
  // Bài vừa đăng: tìm thẻ bài có đúng phần đầu nội dung rồi lấy link của nó. Không thấy thì thôi, không đoán.
  async function posted() {
    const head = plain(task.message).slice(0, 60), LINK = /\/(posts|permalink)\/|story_fbid=/;
    const wait = () => [...document.querySelectorAll('[role="dialog"], [role="alert"], [role="status"]')].some((d) => seen(d) && /chờ (được )?(quản trị viên |phê )*duyệt|đang chờ (phê )?duyệt|pending (approval|admin)/i.test(text(d)));
    const url = await until(() => {
      const card = [...document.querySelectorAll('[role="article"]')].find((a) => seen(a) && plain(text(a)).includes(head));
      if (!card) return wait() ? "pending" : "";
      for (const a of card.querySelectorAll("a[href]")) { if (LINK.test(a.href)) return a.href; a.dispatchEvent(new MouseEvent("mouseover", { bubbles: true })); a.dispatchEvent(new FocusEvent("focusin", { bubbles: true })); }
      return "";
    }, 10000, () => true);
    return url === "pending" ? { pending: true } : url ? { post_url: url } : {};
  }
  // Đúng bình luận cần trả lời: thẻ nhỏ nhất vừa có câu đó, vừa có tên người viết.
  const target = () => {
    const said = plain(task.quote).slice(0, 80), who = plain(task.who);
    return [...document.querySelectorAll('[role="article"]')].filter((a) => seen(a) && plain(text(a)).includes(said) && (!who || plain(text(a)).includes(who))).sort((a, b) => text(a).length - text(b).length)[0];
  };
  async function openReply() {
    let hit = await until(target, 8000);
    for (let i = 0; !hit && i < 4 && !life.signal.aborted; i++) {      // bình luận nằm sâu: mở thêm rồi tìm lại
      const more = press(/^(xem thêm (\d+ )?bình luận|xem (các )?bình luận trước|xem tất cả|view (\d+ )?more comments|view previous comments|\d+ phản hồi|xem (tất cả )?\d+ phản hồi)/i);
      if (!more) break;
      more.click(); hit = await until(target, 4000);
    }
    if (!hit) return null;
    mark(hit);
    const before = new Set(boxes(document));
    press(/^(trả lời|phản hồi|reply)$/i, hit)?.click();                  // nút này chỉ mở ô trả lời, chưa gửi gì
    return await until(() => boxes(document).find((b) => !before.has(b)) || boxes(hit.parentElement || hit).find((b) => /trả lời|phản hồi|reply/i.test(b.getAttribute("aria-label") || b.getAttribute("aria-placeholder") || "")), 6000);
  }

  async function insert(box, value) {
    box.focus();
    const dt = new DataTransfer(); dt.setData("text/plain", value);
    box.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
    const flat = (s) => s.replace(/\s+/g, ""), ok = () => flat(text(box)).includes(flat(value).slice(0, 40));
    if (await until(ok, 1500)) return true;
    if (text(box)) return false;                                   // đã có chữ khác: đừng chèn chồng lên
    document.execCommand("insertText", false, value);
    return !!(await until(ok, 1500));
  }
  async function attach(area, box) {
    const dt = new DataTransfer();
    for (const f of files) dt.items.add(new File([Uint8Array.from(atob(f.data), (c) => c.charCodeAt(0))], f.name, { type: f.type }));
    const has = () => area.querySelector('img[src^="blob:"], video, img[src^="data:"]');
    const input = area.querySelector('input[type="file"]');
    if (input) { input.files = dt.files; input.dispatchEvent(new Event("change", { bubbles: true })); if (await until(has, 6000)) return true; }
    box.focus(); box.dispatchEvent(new ClipboardEvent("paste", { clipboardData: dt, bubbles: true, cancelable: true }));
    return !!(await until(has, 8000));
  }

  // Messenger: ô nhắn của đúng cuộc chat đang mở. Tin của người lạ thì Facebook hỏi Chấp nhận trước, nút đó cũng để người dùng bấm.
  const chatHere = () => { const id = (p) => (p.match(/\/t\/([\w.-]+)/) || [])[1]; return id(location.pathname) === id(new URL(task.group_url).pathname); };
  const chatBox = () => chatHere() && boxes(document.querySelector('[role="main"]') || document).filter((b) => !b.closest('[role="dialog"]')).at(-1);
  async function openChat() {
    const ACCEPT = /^(chấp nhận|trả lời|accept|reply)$/i, end = Date.now() + 120000;
    let b = await until(chatBox, 9000);
    while (!b && !life.signal.aborted && Date.now() < end) {
      const ok = [...document.querySelectorAll('[role="main"] [role="button"]')].find((x) => seen(x) && ACCEPT.test(name(x)));
      if (ok && marked !== ok) { mark(ok); say("Người này chưa nằm trong danh sách bạn. Bấm nút đang khoanh, câu trả lời sẽ được điền sẵn sau đó."); }
      if (!ok && !marked) break;
      b = await until(chatBox, 2000);
    }
    return b || null;
  }

  let area, box, aim;
  const LIKE = /^(thích|like)$/i, ADD = /^(thêm bạn bè|kết bạn|add friend|thêm .{1,60} làm bạn bè)$/i, own = () => (chat ? chatBox() : kind === "reply" ? (box?.isConnected ? box : null) : commentBox());
  if (kind === "reply") box = await openReply();
  else if (chat) box = await openChat();
  else if (!types) {
    const main = () => [...document.querySelectorAll('[role="dialog"]')].find((d) => seen(d) && d.querySelector('[role="article"]')) || document.querySelector('[role="main"]') || document.body;
    // Phần đầu trang cá nhân: khối nhỏ nhất quanh tên có nút hành động. Ngoài khối đó là gợi ý kết bạn với người khác.
    const top = () => { let e = main().querySelector("h1"); while (e && e !== document.body && !press(/^(thêm |kết bạn|add friend|bạn bè|friends|nhắn tin|message|theo dõi|follow|h[uủ][yỷ] lời mời|cancel request|phản hồi|respond)/i, e)) e = e.parentElement; return e; };
    aim = await until(() => (kind === "friend" ? top() && press(ADD, top()) : press(LIKE, main())), 9000);
  } else if (comment) {
    box = await until(commentBox, 4000);
    if (!box) { press(/^(bình luận|comment|viết bình luận|leave a comment)$/i)?.click(); box = await until(commentBox, 8000); }
  } else {
    if (!dialog()) { (await until(() => press(/^(bạn viết gì đi|viết gì đó|write something|create a public post|tạo bài viết công khai)|đang nghĩ gì|on your mind/i), 12000))?.click(); }
    area = await until(dialog, 12000); box = area && boxes(area)[0];
  }
  if (life.signal.aborted) return;
  let ready = false;
  if (!types) {
    mark(aim);
    say(aim ? (kind === "friend" ? "Xem qua trang này. Muốn kết bạn thì bấm nút đang khoanh." : "Bấm nút Thích đang khoanh, hoặc giữ để chọn cảm xúc khác.")
      : kind === "friend" ? "Không thấy nút Thêm bạn bè: có thể đã là bạn, đã gửi lời mời, hoặc người này không nhận. Bấm Bỏ qua." : "Không thấy nút Thích: có thể đã thả rồi. Bấm Bỏ qua.");
  } else if (!box) say(chat ? "Không thấy ô nhắn tin. Mở đúng cuộc chat này, bấm Chép nội dung rồi dán." : kind === "reply" ? `Không thấy bình luận "${task.quote.slice(0, 60)}". Tự tìm, bấm Trả lời, bấm Chép nội dung rồi dán.` : `Không thấy ô ${comment ? "bình luận" : "soạn bài"}. Tự mở ô đó, bấm Chép nội dung rồi dán.`);
  else {
    if (chat) mark(null);
    const newer = chat && task.quote && !/\[/.test(task.quote) && !plain(text(document.querySelector('[role="main"]'))).slice(-1500).includes(plain(task.quote).slice(0, 60));
    if (kind !== "reply" && !chat) box.scrollIntoView({ block: "center" });
    ready = await insert(box, full);
    const pics = !files.length || (ready && await attach(area, box));
    if (life.signal.aborted) return;
    say(!ready ? "Chưa điền được. Bấm Chép nội dung rồi dán vào ô soạn." : !pics ? `Đã điền chữ. Tự thêm ảnh: ${files.map((f) => f.name).join(", ")}, rồi bấm Đăng.`
      : newer ? "Đã điền sẵn, nhưng khách có thể đã nhắn thêm. Đọc lại đoạn chat trước khi gửi."
      : comment ? `Đã điền sẵn. ${task.quote === "like" && kind === "comment" ? "Bấm Thích, đọc" : "Đọc"} lại rồi tự bấm gửi.` : "Đã điền sẵn. Đọc lại rồi tự bấm Đăng.");
  }

  // ---- nhận ra cú bấm thật của người dùng
  const LIMIT = /tạm thời bị chặn|bị hạn chế|đang tạm khoá|temporarily blocked|you.?re restricted|can.?t use this feature/i;
  let watching = false;
  const watch = async (gone) => {
    if (watching) return;
    watching = true; say("Đang chờ Facebook nhận");
    const r = await until(() => ([...document.querySelectorAll('[role="dialog"], [role="alert"]')].some((d) => seen(d) && LIMIT.test(text(d))) ? "limit" : gone() ? "ok" : ""), 60000);
    watching = false;
    if (life.signal.aborted) return;
    if (r === "ok") finish("done"); else if (r === "limit") finish("restricted"); else say(chat ? "Chưa rõ tin đã gửi chưa. Nhìn đoạn chat rồi bấm nút phù hợp bên dưới." : "Chưa rõ bài đã lên chưa. Kiểm tra rồi bấm nút phù hợp bên dưới.");
  };
  addEventListener("click", (e) => {
    const b = e.isTrusted && e.target.closest?.('[role="button"], button');
    if (!b || b.getAttribute("aria-disabled") === "true" || b.disabled) return;
    if (!types) {
      const was = aim && name(aim), hit = aim?.contains(b) || (kind === "react" && /^(yêu thích|thương thương|haha|wow|buồn|phẫn nộ|love|care|sad|angry)$/i.test(name(b)));      // giữ nút Thích để chọn cảm xúc khác
      if (hit) watch(() => !aim.isConnected || !seen(aim) || name(aim) !== was);
    } else if (!comment) { const d = b.closest('[role="dialog"]'); if (d && POST.test(name(b)) && boxes(d).length) watch(() => !d.isConnected || !seen(d)); }
    else { const c = own(); if (c && text(c) && /^(bình luận|comment|gửi|đăng|post|send|trả lời|reply|(nhấn )?enter để gửi|press enter to send)$/i.test(name(b)) && ((chat && c.closest('[role="main"]')) || c.closest("form") || c.parentElement.parentElement).contains(b)) watch(() => !c.isConnected || !text(c)); }
  }, { capture: true, signal: life.signal });
  addEventListener("keydown", (e) => {
    const c = comment && e.isTrusted && e.key === "Enter" && !e.shiftKey && !e.isComposing && own();
    if (c && text(c) && c.contains(e.target)) watch(() => !c.isConnected || !text(c));
  }, { capture: true, signal: life.signal });
};
