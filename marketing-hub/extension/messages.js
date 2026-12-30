// Đọc tin nhắn trên facebook.com/messages. Chỉ nhìn trang: không bấm, không gõ, không gửi, không nhập mã PIN.
// Nhóm chat thì chỉ báo là nhóm, nội dung không rời khỏi trình duyệt.
globalThis.marketingHubChats = (() => {
  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const flat = (s) => (s || "").normalize("NFC").replace(/\s+/g, " ").trim();
  const text = (e) => flat(e?.innerText || e?.textContent);
  const box = (e) => e.getBoundingClientRect();
  const shown = (e) => { const r = box(e); return r.width > 0 && r.height > 0 && r.right > 0 && r.left < innerWidth; };
  const until = async (fn, ms) => { for (const end = Date.now() + ms; Date.now() < end; await sleep(300)) { const v = fn(); if (v) return v; } return null; };
  const PATH = /^\/messages\/(?:e2ee\/|requests\/|marketplace\/)?t\/([\w.-]{3,64})/;
  const at = (a) => { try { return new URL(a.href, location.href).pathname.match(PATH); } catch { return null; } };
  // Khách cũng hay mở đầu bằng "Bạn ơi", "Bạn đã gửi hàng chưa": chỉ "Bạn:" hoặc đúng câu của Facebook mới là câu của mình.
  const THING = "(ảnh|video|file|tệp|nhãn dán|file đính kèm|tin nhắn thoại|liên kết|vị trí|photo|sticker|attachment|voice message|link|gif)";
  const MINE = new RegExp(`^(bạn|you):|^(bạn đã gửi|you sent) (một |an? |\\d+ )?${THING}s?\\.?$|^(bạn đã (bày tỏ|thả|thu hồi)|you (reacted|unsent))(\\s|$)`, "i"), YOU = /^(bạn|you)(\s|:|$)/i;
  const UNREAD = /^(tin nhắn chưa đọc|chưa đọc|unread( message)?):?$/i;
  const SKIP = /^(·|•|đang hoạt động|active now|mới|new|hoạt động .{1,20} trước|active .{1,20} ago)$/i;
  const TIME = /^(vừa xong|now|just now|\d+\s*(giây|phút|giờ|ngày|tuần|tháng|năm|s|m|min|h|d|w|y)|(\d{1,2}:\d{2})(\s*[ap]m)?|(cn|th(ứ)?\s*\d|sun|mon|tue|wed|thu|fri|sat)|\d{1,2}[ /]\S{1,8}([ /]\d{2,4})?)$/i;
  const TODAY = /^(vừa xong|now|just now|\d+\s*(giây|phút|giờ|s|m|min|h)|\d{1,2}:\d{2}(\s*[ap]m)?)$/i;
  // Các mẩu chữ của một khung, theo thứ tự trên trang.
  const bits = (e) => { const out = [], w = document.createTreeWalker(e, NodeFilter.SHOW_TEXT); for (let n; (n = w.nextNode());) { const t = flat(n.data); if (t) out.push([t, n.parentElement]); } return out; };
  const pin = () => [...document.querySelectorAll('[role="dialog"]')].some((d) => shown(d) && /\bPIN\b/.test(text(d)) && /(khôi phục|nhập|restore|enter)/i.test(text(d)));

  // Danh sách chat đang hiện trên màn hình: ai, câu cuối của ai, đã đọc chưa.
  async function list(want) {
    const rows = () => [...document.querySelectorAll('a[href*="/t/"]')].filter((a) => !a.closest('[role="main"] [data-scope="messages_table"], [role="banner"]') && at(a) && shown(a));
    await until(() => rows().length, 12000);
    if (want === "requests" && !/^\/messages\/requests/.test(location.pathname)) return { rows: [], moved: true };
    const seen = new Set(), out = [];
    for (const a of rows().slice(0, 40)) {
      const m = at(a); if (seen.has(m[1])) continue; seen.add(m[1]);
      const all = bits(a), unread = all.some(([t]) => UNREAD.test(t)), parts = all.filter(([t]) => !UNREAD.test(t) && !SKIP.test(t));
      if (!parts.length) continue;
      const [who, first] = parts.shift(), when = parts.length && TIME.test(parts.at(-1)[0].replace(/^[·•]\s*/, "")) ? parts.pop()[0].replace(/^[·•]\s*/, "") : "", said = flat(parts.map(([t]) => t).join(" "));
      out.push({ thread: m[1], path: m[0], who, said, mine: MINE.test(said), unread: unread || +getComputedStyle(first).fontWeight >= 600, today: TODAY.test(when) });
    }
    return { rows: out };
  }

  // Một cuộc chat đang mở: riêng hay nhóm, và các câu cuối cùng của ai.
  async function thread(who, trust) {
    const main = () => document.querySelector('[role="main"]'), rows = () => [...(main()?.querySelectorAll('[role="row"], [data-scope="messages_table"]') || [])].filter((r) => shown(r) && !r.querySelector('[role="row"], [data-scope="messages_table"]'));
    await until(() => rows().length || pin(), 12000);
    await sleep(1200);
    if (!rows().length) return { kind: pin() ? "locked" : "unclear", lines: [] };
    const pane = box(rows()[0].closest('[role="grid"]') || main()), mid = pane.left + pane.width / 2, names = new Set(), lines = [];
    for (const r of rows().slice(-30)) {
      const heads = [...r.querySelectorAll("h3, h4, h5, h6")].map(text).filter(Boolean), said = [], from = heads.map((h) => h.replace(/\s*(đã gửi|đã trả lời.*|sent|replied.*)$/i, ""))[0] || "";
      const label = [...r.querySelectorAll("[aria-label]")].map((e) => flat(e.getAttribute("aria-label")));
      const mine = heads.some((h) => YOU.test(h)) || label.some((l) => /^(bạn đã gửi|you sent)\b/i.test(l));
      const leaf = [...r.querySelectorAll('[dir="auto"]')].filter((e) => !e.querySelector('[dir="auto"]') && !e.closest('h3, h4, h5, h6, button, [role="button"], [role="textbox"]') && box(e).width > 2 && text(e));
      let side = 0;
      for (const e of leaf) { const t = text(e), b = box(e), off = b.left + b.width / 2 - mid; if (off > 0 && /^(đã gửi|đã nhận|đã xem|sent|delivered|seen)( .{1,20}(trước|ago))?$/i.test(t)) continue; if (Math.abs(off) < pane.width * 0.03) continue; side = Math.sign(off); said.push(t); }
      if (!said.length) {
        const pic = [...r.querySelectorAll("img, video")].find((e) => box(e).width > 60), voice = r.querySelector('audio, [aria-label*="thoại" i], [aria-label*="voice" i]');
        if (pic || voice) { side = Math.sign((box(pic || voice).left + box(pic || voice).right) / 2 - mid); said.push(pic ? "[ảnh hoặc video]" : "[tin thoại]"); }
      }
      if (!said.length || !side) continue;
      if ((mine && side < 0) || (from && !mine && side > 0)) return { kind: "unclear", lines: [] };      // tên một đằng, vị trí một nẻo: đừng đoán ai nói
      if (!mine && side < 0 && from) names.add(from);
      lines.push(...said.map((t) => ({ me: mine || side > 0, text: t })));
    }
    if (!lines.length && pin()) return { kind: "locked", lines };
    const near = [...document.querySelectorAll('a[href], [role="button"], h2, h3, h4, span')].filter((e) => !e.closest('[role="banner"], [role="navigation"], [data-scope="messages_table"]') && shown(e)).map((e) => text(e) || flat(e.getAttribute("aria-label")));
    const same = (a, b) => { const x = a.toLowerCase().split(/[\s·,]+/), y = b.toLowerCase().split(/[\s·,]+/); return x.some((w) => w.length > 1 && y.includes(w)); };
    const group = names.size > 1 || near.some((t) => /^(thành viên trong đoạn chat|chat members|thành viên|rời khỏi nhóm|leave group|\d+ (thành viên|members)\b.*)$/i.test(t)) || rows().some((r) => /(đã tạo nhóm|đã đặt tên nhóm|created (the|this) group|named the group)/i.test(text(r)));
    const top = [...(main()?.querySelectorAll("a[href]") || [])].some((a) => shown(a) && !a.closest('[data-scope="messages_table"], [role="row"]') && !/\/(messages|groups)\b/.test(a.href) && same(text(a) || flat(a.getAttribute("aria-label")), who));      // tên ở đầu cuộc chat riêng dẫn tới trang cá nhân, nhóm thì không
    const single = top || near.some((t) => /^(trang cá nhân|xem trang cá nhân|profile|view profile)$/i.test(t)) || (names.size === 1 && same([...names][0], who));
    const kind = group ? "group" : single || trust ? "one" : "unclear";
    return { kind, lines: kind === "one" ? lines.slice(-12) : [] };
  }

  // Khung trang đã che hết chữ và số, để sửa bộ đọc khi Facebook đổi giao diện.
  function outline() {
    const UI = /^(bạn|you|đã|gửi|sent|chưa|đọc|unread|tin|nhắn|message|messages|t|e2ee|requests|trang|cá|nhân|profile|thành|viên|members|phút|giờ|ngày|pin)$/i;
    const mask = (s) => flat(s).slice(0, 80).replace(/\d/g, "0").replace(/\p{L}+/gu, (w) => (UI.test(w) ? w : "x".repeat(Math.min(w.length, 6))));
    let left = 1500;
    const walk = (e, d) => {
      if (left-- <= 0 || d > 45 || /^(SCRIPT|STYLE|PATH|DEFS|SVG)$/i.test(e.tagName)) return null;
      const a = {}; for (const k of ["role", "dir", "data-scope", "aria-label", "href"]) if (e.hasAttribute(k)) a[k] = mask(e.getAttribute(k));
      const kids = [...e.children].map((k) => walk(k, d + 1)).filter(Boolean), own = mask([...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data).join(" "));
      return !Object.keys(a).length && !own && kids.length === 1 ? kids[0] : [e.tagName.toLowerCase(), a, own, Math.round(box(e).left), kids];
    };
    return JSON.stringify([...document.querySelectorAll('[role="navigation"], [role="main"], [role="dialog"]')].map((e) => walk(e, 0))).slice(0, 80000);
  }
  return { list, thread, outline, pin };
})();
