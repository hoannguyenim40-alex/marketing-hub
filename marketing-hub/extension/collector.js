// Đang đăng nhập nick nào: chỉ nhìn tên hiện trên trang và khối dữ liệu của trang, không đụng cookie hay mật khẩu.
// Trả {in: true | false | null (không rõ), name}. YouTube không hiện tên kênh ở trang chủ nên name để trống.
globalThis.marketingHubWho = function () {
  const host = location.hostname, $ = (s) => document.querySelector(s);
  const data = (re) => { for (const s of document.scripts) { const m = !s.src && s.textContent.match(re); if (m) return m; } return null; };
  const plain = (s) => { try { return JSON.parse(`"${s}"`); } catch { return s; } };
  const at = (a) => ((a?.getAttribute("href") || "").match(/^\/@?([\w.-]+)\/?$/) || [])[1] || "";
  const as = (name, out) => ({ in: name ? true : out ? false : null, name: name || "" });
  if (/facebook/.test(host)) {
    const m = data(/"CurrentUserInitialData",\[\],(\{[^{}]*\})/), id = m && (m[1].match(/"USER_ID":"(\d+)"/) || [])[1], name = m && (m[1].match(/"NAME":"((?:[^"\\]|\\.)*)"/) || [])[1];
    return id > 0 ? { in: true, name: plain(name || "") } : { in: id === "0" || $('input[type="password"]') ? false : null, name: "" };
  }
  if (/instagram/.test(host)) {
    // Thanh bên của chính chủ là khung nhỏ nhất vừa có mục Khám phá vừa có ảnh đại diện mang đúng tên trong link.
    let box = $('a[href="/explore/"]'), me = "";
    for (let i = 0; box && i < 10 && !me; i++, box = box.parentElement) me = [...box.querySelectorAll("a[href]")].filter((a) => at(a) && (a.querySelector("img")?.alt || "").includes(at(a))).map(at)[0] || "";
    return as(me || (data(/"PolarisViewer",\[\],\{"data":\{[^{}]*?"username":"([\w.]+)"/) || [])[1], $('input[name="username"], a[href^="/accounts/login"]'));
  }
  if (/threads/.test(host)) return as(at([...document.querySelectorAll('a[href^="/@"]')].find((a) => /^(profile|trang cá nhân|hồ sơ)$/i.test(a.querySelector("svg[aria-label]")?.getAttribute("aria-label") || ""))), $('a[href*="/login"]'));
  if (/tiktok/.test(host)) {
    let page; try { page = JSON.parse($("#__UNIVERSAL_DATA_FOR_REHYDRATION__").textContent).__DEFAULT_SCOPE__["webapp.app-context"]; } catch { /* trang không có khối dữ liệu */ }
    return as(page?.user?.uniqueId || at($('a[data-e2e="nav-profile"][href^="/@"]')), page);
  }
  if (/linkedin/.test(host)) return as($("img.global-nav__me-photo")?.alt, $('a[href*="/login"], input[name="session_key"]'));
  if (/youtube/.test(host)) { const m = data(/"LOGGED_IN":\s*(true|false)/); return { in: m ? m[1] === "true" : null, name: "" }; }
  return as(at($('a[data-testid="AppTabBar_Profile_Link"]')), $('a[href="/login"], [data-testid="loginButton"]'));
};

// Chạy trong trang mạng xã hội: cuộn và đọc bài đang hiện. Chỉ đọc: nó chỉ bấm "Xem thêm", "Xem thêm bình luận" và tab Yêu thích.
// Trả {items, blocked, error, diag}; diag.lost là số bài thấy trên trang nhưng không lấy được link. Mỗi nền tảng một bộ đọc trong READERS; trang đổi giao diện thì sửa ở đó.
globalThis.marketingHubCollect = async function (opts) {
  const max = Math.min(opts.max || 40, 100);
  let deadline = Date.now() + (opts.seconds || 240) * 1000, covered = 0;
  const host = location.hostname.replace(/^www\.|^m\./, "");
  const platform = /facebook/.test(host) ? "facebook" : /instagram/.test(host) ? "instagram"
    : /threads/.test(host) ? "threads" : /tiktok/.test(host) ? "tiktok" : /linkedin/.test(host) ? "linkedin"
    : /youtube/.test(host) ? "youtube" : /^(x|twitter)\.com$/.test(host) ? "x" : "";
  if (!platform) return { items: [], error: "Trang này không thuộc 7 nền tảng hỗ trợ" };

  const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
  const text = (el) => (el ? (el.innerText || el.textContent || "").trim() : "");
  const longest = (els) => [...els].map(text).sort((a, b) => b.length - a.length)[0] || "";
  const abs = (href) => { try { const u = new URL(href, location.href); u.hash = ""; return u.href; } catch { return ""; } };

  // "1,2K" "1.234" "3,4 N" "12 nghìn" "1,5 Tr" "2 triệu" "1.2M" -> số
  const UNIT = "(?:k|n|m|b|tr|tỷ|nghìn|ngàn|triệu)";
  const num = (s) => {
    const m = String(s || "").toLowerCase().replace(/\u00a0/g, " ")
      .match(new RegExp(`(\\d[\\d.,]*)\\s*(${UNIT})?(?![\\p{L}])`, "u"));
    if (!m) return null;
    const mult = !m[2] ? 1 : /^(k|n)/.test(m[2]) ? 1e3 : /^(m|tr)/.test(m[2]) ? 1e6 : 1e9;
    let raw = m[1].replace(/[.,]+$/, "");
    raw = mult === 1 ? raw.replace(/[.,]/g, "") : raw.replace(",", ".");
    const v = Math.round(parseFloat(raw) * mult);
    return Number.isFinite(v) ? v : null;
  };
  // Số đứng ngay trước một từ: near("12 bình luận 3 lượt chia sẻ", "bình luận|comments?")
  const near = (s, words) => {
    const m = String(s || "").match(new RegExp(`(\\d[\\d.,]*\\s*${UNIT}?)\\s*(?:${words})`, "iu"));
    return m ? num(m[1]) : null;
  };
  const label = (root, sel) => { const el = root.querySelector(sel); return el ? el.getAttribute("aria-label") || text(el) : ""; };
  const AGE = /\d+\s*(giây|phút|giờ|ngày|tuần|tháng|năm|seconds?|minutes?|hours?|days?|weeks?|months?|years?)(\s*(trước|ago))?|^\d+\s*(m|h|d|w|mo|y)$/i;
  const AGO = /\d+\s*(giây|phút|giờ|ngày|tuần|tháng|năm|seconds?|minutes?|hours?|days?|weeks?|months?|years?)\s*(trước|ago)/i;   // "giữ lạnh 24 giờ" trong tiêu đề không phải tuổi bài
  const age = (s) => (String(s || "").match(AGE) || [""])[0];
  const pics = (root, ok) => [...root.querySelectorAll("img")]
    .filter((i) => /^https:/.test(i.currentSrc || i.src) && ok(i)).map((i) => i.currentSrc || i.src);
  const big = (i) => (i.naturalWidth || i.width) >= 200;

  const key = (u) => { try { const x = new URL(u); return x.origin + x.pathname + (x.searchParams.get("v") || x.searchParams.get("story_fbid") || x.searchParams.get("fbid") || ""); } catch { return u; } };
  // Facebook chỉ gắn link bài vào giờ đăng khi rê chuột tới, và cắt chữ dài. Làm hai việc đó cho các bài đang hiện.
  const opened = new WeakSet();
  async function prepareFacebook() {
    let did = false;
    for (const c of document.querySelectorAll('[role="article"], [role=feed] > div')) {
      if (opened.has(c) || !text(c) || c.parentElement?.closest('[role="article"]')) continue;
      opened.add(c);
      for (const b of c.querySelectorAll('[role="button"]')) if (!b.closest("a[href]") && /^(xem thêm|see more)$/i.test(text(b))) { b.click(); did = true; }
      if ([...c.querySelectorAll("a[href]")].some((a) => FB_POST.test(a.href))) continue;
      for (const a of [...c.querySelectorAll("a")].filter((x) => /^$|^#|^\?/.test(x.getAttribute("href") || "")).slice(0, 8)) {
        for (const e of ["pointerover", "mouseover", "focusin"]) a.dispatchEvent(new MouseEvent(e, { bubbles: true }));
        did = true;
      }
    }
    if (did) await sleep(Math.min(400, opts.pause || 400));
  }

  // ---- Số gốc và đủ ảnh từ khối dữ liệu nằm sẵn trong trang, ghép theo mã bài. Không ghép được thì giữ số đọc trên màn hình.
  const facts = new Map(), albums = [], parsed = new WeakSet();
  const whole = (v) => (v != null && v !== "" && Number.isFinite(+v) && +v >= 0 ? Math.round(+v) : null);
  const codeOf = (u) => { try { const x = new URL(u), m = x.pathname.match({ instagram: /\/(?:p|reel)\/([\w-]+)/, threads: /\/post\/([\w-]+)/, tiktok: /\/(?:video|photo)\/(\d+)/, facebook: /\/(?:posts|permalink|videos|reel)\/(?:[^/]+\/)?(pfbid\w+|\d{6,})/ }[platform] || /$^/);
    return m ? m[1] : platform === "facebook" ? x.searchParams.get("story_fbid") || x.searchParams.get("v") || "" : ""; } catch { return ""; } };
  const factOf = (id) => { if (!facts.has(id)) facts.set(id, {}); return facts.get(id); };
  const note = (id, f) => { const old = factOf(id); for (const [k, v] of Object.entries(f)) if (v != null && v !== "" && !(k === "images" && v.length <= (old.images || []).length)) old[k] = v; };
  // Facebook gọi một bài bằng nhiều mã: số, pfbid và mã video. Gộp lại để link kiểu nào cũng tra ra.
  const same = (...ids) => { const sets = [...new Set(ids.filter(Boolean).map((i) => factOf(String(i))))]; if (sets.length < 2) return; const one = Object.assign({}, ...sets); for (const [k, v] of facts) if (sets.includes(v)) facts.set(k, one); };
  const fbId = (id) => { try { return atob(id).match(/^feedback:(pfbid\w+|\d+)$/)?.[1] || ""; } catch { return ""; } };
  const picture = (m) => m?.display_uri || [...(m?.image_versions2?.candidates || [])].sort((a, b) => (b.width || 0) - (a.width || 0))[0]?.url || "";
  const TAKE = {
    meta(o) {
      if (typeof o.code !== "string" || !("like_count" in o || o.carousel_media || o.image_versions2)) return;
      const app = o.text_post_app_info || {}, images = (o.carousel_media?.length ? o.carousel_media : [o]).map(picture).filter(Boolean);
      note(o.code, { likes: o.like_and_view_counts_disabled ? null : whole(o.like_count), hidden: o.like_and_view_counts_disabled || null, comments: whole(o.comment_count ?? app.direct_reply_count), shares: whole(app.repost_count),
        views: whole(o.view_count ?? o.play_count), images, video: [o, ...(o.carousel_media || [])].map((m) => m.video_versions?.[0]?.url).find(Boolean), text: o.caption?.text, author: o.user?.username, posted: o.taken_at ? new Date(o.taken_at * 1000).toISOString() : "" });
    },
    tiktok(o) {
      const s = o.statsV2 || o.stats; if (!s || typeof o.desc !== "string" || !/^\d+$/.test(o.id)) return;
      const images = o.imagePost?.images?.map((i) => i.imageURL?.urlList?.[0]).filter(Boolean) || [o.video?.originCover || o.video?.cover].filter(Boolean);
      note(o.id, { likes: whole(s.diggCount), comments: whole(s.commentCount), shares: whole(s.shareCount), views: whole(s.playCount), images, text: o.desc, author: o.author?.uniqueId, posted: o.createTime ? new Date(o.createTime * 1000).toISOString() : "" });
    },
    facebook(o) {
      const set = o.all_subattachments?.nodes;
      if (set?.length > 1) albums.push(set.map((n) => ({ id: String(n.media?.id || ""), url: (n.media?.viewer_image || n.media?.photo_image || n.media?.image)?.uri || "" })).filter((p) => p.url));
      const file = o.videoDeliveryLegacyFields || o, clip = o.short_form_video_context?.playback_video;
      if (/^\d+$/.test(o.id) && (file.browser_native_hd_url || file.browser_native_sd_url)) note(o.id, { video: file.browser_native_hd_url || file.browser_native_sd_url });
      if (clip?.id && o.feedback?.id) same(clip.id, fbId(o.feedback.id));
      const id = typeof o.id === "string" && fbId(o.id); if (!id) return;
      const said = (f) => f?.comment_rendering_instance?.comments?.total_count;
      same(id, o.subscription_target_id, o.associated_video?.id);
      note(id, { likes: whole(o.reaction_count?.count ?? o.unified_reactors?.count), shares: whole(o.share_count?.count), comments: whole(o.total_comment_count ?? said(o) ?? said(o.comments_count_summary_renderer?.feedback)), seen: whole(o.video_view_count) });
    },
  };
  TAKE.instagram = TAKE.threads = TAKE.meta;
  const WANT = { instagram: /"like_count"|"carousel_media"/, threads: /"like_count"/, tiktok: /"stats(V2)?"/, facebook: /"reaction_count"|"all_subattachments"|"unified_reactors"|"total_comment_count"|"browser_native_/ }[platform];
  function learn(doc) {
    if (!WANT) return;
    for (const s of doc.querySelectorAll('script[type="application/json"]')) {
      if (parsed.has(s)) continue;
      parsed.add(s);
      if (!WANT.test(s.textContent)) continue;
      const todo = []; try { todo.push(JSON.parse(s.textContent)); } catch { continue; }
      for (let left = 400000; todo.length && left--;) {
        const o = todo.pop();
        if (!Array.isArray(o)) try { TAKE[platform](o); } catch { /* khối lạ: bỏ qua */ }
        for (const v of Object.values(o)) if (v && typeof v === "object") todo.push(v);
      }
    }
  }
  const COUNTS = ["likes", "comments", "shares", "views"];
  function exact(it) {
    const f = facts.get(codeOf(it.url)) || {}, seen = COUNTS.some((k) => it[k] != null), known = COUNTS.filter((k) => f[k] != null);
    for (const k of known) it[k] = f[k];
    it.views ??= f.seen ?? null; it.video ||= f.video || "";
    if (f.hidden) it.likes = null;                                   // chủ bài ẩn lượt thích
    if ((f.text || "").length > (it.text || "").length) it.text = f.text;
    it.author ||= f.author || ""; it.posted ||= f.posted || "";
    const ids = it.photo_ids || [], set = ids.length ? albums.filter((a) => a.some((p) => ids.includes(p.id))).sort((a, b) => b.length - a.length)[0]?.map((p) => p.url) : f.images;
    if (set?.length && set.length >= (it.images || []).length) { it.images = set; it.images_missing = 0; }
    it.numbers = known.length ? "data" : seen ? "screen" : "";
    return it;
  }
  const FB_POST = /\/(posts|permalink|videos|reel|watch)\/|story_fbid=|\/watch\/?\?v=|multi_permalinks=/;
  // Link trang cá nhân gọn: /groups/9/user/123/ thành /123, bỏ mã theo dõi.
  const profile = (href) => {
    if (!href) return "";
    const u = new URL(href, location.href), m = u.pathname.match(/\/user\/(\d+)/);
    return m ? `${u.origin}/${m[1]}` : u.pathname === "/profile.php" ? `${u.origin}/profile.php?id=${u.searchParams.get("id")}` : u.origin + u.pathname;
  };
  const isAd = (c) => [...c.querySelectorAll("span, a")].some((e) => /^(được tài trợ|sponsored)$/i.test(text(e)));

  // Phần thật sự cuộn được: có trang cuộn một khung bên trong thay vì cả cửa sổ.
  const scroller = () => {
    const d = document.scrollingElement;
    if (d.scrollHeight > innerHeight + 50) return d;
    return [...document.querySelectorAll("main, div, section")].find((e) => e.clientHeight > innerHeight * 0.5
      && e.scrollHeight > e.clientHeight + 100 && /auto|scroll/.test(getComputedStyle(e).overflowY)) || d;
  };

  // Bộ đọc dự phòng khi nền tảng đổi giao diện: không dựa vào tên thẻ, chỉ tìm link bài rồi lấy khung lớn nhất quanh link
  // mà chưa đụng tới link của bài khác.
  const POST = { facebook: FB_POST, instagram: /\/(p|reel)\/[\w-]+/, threads: /\/post\/[\w-]+/, tiktok: /\/(video|photo)\/\d+/,
    x: /\/status\/\d+/, linkedin: /urn:li:(activity|share|ugcPost):\d+|\/posts\/[\w-]+/, youtube: /\/watch\?v=|\/shorts\/[\w-]+/ }[platform];
  const postId = (u) => { const x = key(u), m = x.match(POST); return m && platform !== "youtube" && platform !== "facebook" ? m[0] : x; };
  function backup() {
    const links = [...document.querySelectorAll("a[href]")].filter((a) => POST.test(a.href) && !a.closest("nav, header, footer"));
    const seen = new Set();
    return links.filter((a) => !seen.has(postId(a.href)) && seen.add(postId(a.href))).slice(0, 60).map((a) => {
      const id = postId(a.href);
      let box = a;
      while (box.parentElement && box.parentElement !== document.body
        && ![...box.parentElement.querySelectorAll("a[href]")].some((o) => POST.test(o.href) && postId(o.href) !== id)) box = box.parentElement;
      const all = text(box) + " | " + [...box.querySelectorAll("[aria-label]")].map((e) => e.getAttribute("aria-label")).join(" | ");
      return { url: abs(a.href), text: longest(box.querySelectorAll("div, span, p, h1, h2, h3")).slice(0, 5000) || text(box) || box.querySelector("img")?.alt || "",
        likes: near(all, "lượt thích|thích|likes?|reactions?|cảm xúc"), comments: near(all, "bình luận|trả lời|comments?|replies|reply"),
        shares: near(all, "lượt chia sẻ|chia sẻ|đăng lại|shares?|reposts?"), views: near(all, "lượt xem|views?|plays?"), images: pics(box, big) };
    });
  }

  // Bộ khung của trang để sửa bộ đọc: giữ tên thẻ và các từ của giao diện, mọi chữ khác thành x, mọi số thành 0.
  const UI = /^(bình|luận|thích|chia|sẻ|lượt|xem|thêm|trả|lời|đăng|lại|giờ|phút|ngày|tuần|tháng|năm|trước|cảm|xúc|người|like|likes|comment|comments|share|shares|views?|repl(y|ies)|reposts?|reactions?|see|more|ago|hours?|days?|posts?|videos?|reel|reels|groups?|watch|status|permalink|photo|feed|update|user|p|shorts|activity|urn|li|v)$/i;
  const mask = (s) => String(s || "").slice(0, 160).replace(/\d/g, "0").replace(/\p{L}+/gu, (w) => (UI.test(w) ? w : "x".repeat(Math.min(w.length, 6))));
  function sample() {
    let left = 700;
    const walk = (e, depth) => {
      if (!left-- || left < 0 || depth > 40 || /^(SCRIPT|STYLE|PATH|DEFS)$/i.test(e.tagName)) return null;
      const a = {};
      for (const { name, value } of e.attributes) {
        if (/^(role|dir|id|data-|aria-label$|aria-posinset|href|datetime)/.test(name)) a[name] = /^(role|dir|aria-posinset|data-(testid|e2e|ad-[\w-]+|pressable-container))$/.test(name) ? value.slice(0, 60) : mask(name === "href" ? value.replace(/^https?:\/\/[^/]+/, "").split("&")[0] : value);
      }
      if (["linkedin", "youtube"].includes(platform) && e.getAttribute("class")) a.class = e.getAttribute("class").slice(0, 120);
      const own = mask([...e.childNodes].filter((n) => n.nodeType === 3).map((n) => n.data.trim()).join(" "));
      return [e.tagName.toLowerCase(), a, own, [...e.children].map((k) => walk(k, depth + 1)).filter(Boolean)];
    };
    const root = document.querySelector('[role="feed"], [role="main"], main, #contents, ytd-app') || document.body;
    return JSON.stringify(walk(root, 0)).slice(0, 80000);
  }

  const READERS = {
    facebook() {
      if (/^\/saved/.test(location.pathname)) return this.facebookSaved();
      if (/^\/reel\//.test(location.pathname)) return this.facebookReel();
      const isComment = (a) => a.parentElement && a.parentElement.closest('[role="article"]');
      let cards = [...document.querySelectorAll('[role="article"]')].filter((a) => !isComment(a)
        && !/^(bình luận|comment|phản hồi|reply)/i.test(a.getAttribute("aria-label") || ""));
      if (!cards.length) cards = [...document.querySelectorAll("div[aria-posinset], [role=feed] > div")];
      return cards.filter((c) => !isAd(c)).map((c) => {
        const links = [...c.querySelectorAll("a[href]")].filter((a) => !a.closest('[role="article"] [role="article"]'));
        const link = links.find((a) => FB_POST.test(a.href))
          || links.find((a) => /\/photo/.test(a.href));
        const body = c.querySelector('[data-ad-rendering-role="story_message"], [data-ad-comet-preview="message"], [data-ad-preview="message"]');
        const nested = [...c.querySelectorAll('[role="article"]')];
        const own = [...c.querySelectorAll('div[dir="auto"]')].filter((d) => !nested.some((n) => n.contains(d)));
        const all = text(c);
        const react = [...c.querySelectorAll("[aria-label]")].map((e) => e.getAttribute("aria-label"))
          .find((l) => /\d.*(người|others|people|reactions?|cảm xúc)/i.test(l));
        const plain = [...c.querySelectorAll('span[aria-hidden="true"]')].map(text).find((t) => /^\d[\d.,]*\s*\p{L}{0,2}$/u.test(t));
        return {
          url: link ? abs(link.href) : "", author: text(c.querySelector("h2 a, h3 a, h4 a, strong a, h2, h3, strong")),
          author_url: profile(c.querySelector("h2 a[href], h3 a[href], h4 a[href], strong a[href]")?.href), text: body ? text(body) : longest(own), likes: num(plain) ?? num(react),
          comments: near(all, "bình luận|comments?"), shares: near(all, "lượt chia sẻ|chia sẻ|shares?"),
          views: near(all, "lượt xem|views?|plays?"), posted: link ? age(text(link)) : "",
          // Ảnh của chính bài: bỏ ảnh trong bình luận. Ô cuối ghi "+5" nghĩa là bài còn ảnh chưa hiện.
          images: pics(c, (i) => big(i) && !nested.some((n) => n.contains(i))),
          photo_ids: links.map((a) => (a.href.match(/\/photo[^#]*?(?:[?&]fbid=|\/)(\d{6,})/) || [])[1]).filter(Boolean),
          images_missing: Math.max(0, ...links.filter((a) => /\/photo/.test(a.href)).map((a) => +(text(a).match(/^\+\s?(\d{1,3})$/) || [0, 0])[1])),
          comment_texts: nested.map((n) => longest(n.querySelectorAll('div[dir="auto"]'))).filter(Boolean),
          thread: nested.map((n) => ({ who: [...n.querySelectorAll("a[href]")].map(text).find((t) => t && !AGE.test(t)) || "", url: profile([...n.querySelectorAll("a[href]")].find((a) => text(a) && !AGE.test(text(a)))?.href), text: longest(n.querySelectorAll('div[dir="auto"]')) })).filter((m) => m.text),
        };
      });
    },
    // Trang xem reel nạp sẵn các reel kế bên: chỉ lấy video đang nằm giữa màn hình.
    facebookReel() {
      const meta = (p) => document.querySelector(`meta[property="${p}"]`)?.content || "";
      const gap = (v) => { const r = v.getBoundingClientRect(); return Math.abs(r.top + r.height / 2 - innerHeight / 2); };
      let box = [...document.querySelectorAll("video")].sort((a, b) => gap(a) - gap(b))[0];
      const videos = (e) => e.querySelectorAll("video").length;
      while (box?.parentElement && box.parentElement !== document.body && videos(box.parentElement) <= 1) box = box.parentElement;
      const by = (re) => { const b = box && [...box.querySelectorAll("[aria-label]")].find((e) => re.test(e.getAttribute("aria-label"))); return b ? num(text(b)) ?? num(text(b.parentElement)) : null; };
      return [{ url: location.origin + location.pathname, text: longest(box ? box.querySelectorAll('span[dir="auto"], div[dir="auto"]') : []) || meta("og:description") || meta("og:title"), author: text(box?.querySelector("h2 a, h3 a, strong a")),
        likes: by(/^(thích|like)$/i), comments: by(/^(bình luận|comment)/i), shares: by(/^(chia sẻ|share)/i), images: [box?.querySelector("video[poster]")?.poster, meta("og:image")].filter((u) => /^https:/.test(u || "")).slice(0, 1) }];
    },
    // Mục Đã lưu và bộ sưu tập: mỗi mục là một ô có link, không phải thẻ bài đầy đủ nên thường thiếu số tương tác.
    facebookSaved() {
      return [...document.querySelectorAll('[role="main"] a[href]')]
        .filter((a) => /\/(posts|permalink|videos|reel)\/|story_fbid=|\/watch\/?\?v=/.test(a.href)).map((a) => {
          let box = a;
          for (let i = 0; i < 6 && box.parentElement && text(box).length < 30; i++) box = box.parentElement;
          return { url: abs(a.href), text: text(box), images: pics(box, () => true), thin: true };
        });
    },
    instagram() {
      if (/^\/([^/]+\/)?(p|reel)\//.test(location.pathname)) return [this.instagramMeta(document, location.href)];
      return [...document.querySelectorAll('a[href*="/p/"], a[href*="/reel/"]')].map((a) => {
        const img = a.querySelector("img");
        return { url: abs(a.href), text: img ? img.alt : "", images: img ? pics(a, () => true) : [], thin: true };
      });
    },
    // Trang bài Instagram ghi sẵn trong thẻ mô tả: 1,234 likes, 56 comments - ten on date: "chú thích"
    instagramMeta(doc, url) {
      const meta = (p) => doc.querySelector(`meta[property="${p}"], meta[name="${p}"]`)?.content || "";
      const d = meta("og:description") || meta("description");
      const cap = d.match(/:\s*["“]([\s\S]*)["”]\.?\s*$/);
      return { url, text: cap ? cap[1] : d, likes: near(d, "likes?|lượt thích"), comments: near(d, "comments?|bình luận"),
        author: (d.match(/-\s*([\w.]+)\s/) || [])[1] || "", images: [meta("og:image")].filter(Boolean) };
    },
    threads() {
      return [...document.querySelectorAll('div[data-pressable-container="true"]')].map((c) => {
        const link = c.querySelector('a[href*="/post/"]');
        const by = (re) => { const s = [...c.querySelectorAll("svg[aria-label]")].find((x) => re.test(x.getAttribute("aria-label")));
          return s ? num(text(s.closest('[role="button"]') || s.parentElement)) : null; };
        const spans = [...c.querySelectorAll('span[dir="auto"]')].filter((s) => !s.closest('a, [role="button"]') && s.closest("[data-pressable-container]") === c);
        return { url: link ? abs(link.href) : "", author: ((link?.getAttribute("href") || "").match(/@([^/]+)/) || [])[1] || "",
          text: longest(spans), likes: by(/^(like|unlike|thích|bỏ thích)/i), comments: by(/^(reply|comment|trả lời|bình luận)/i),
          shares: by(/^(repost|đăng lại)/i), images: pics(c, (i) => big(i) && i.closest("[data-pressable-container]") === c), posted: c.querySelector("time")?.dateTime || "" };
      });
    },
    tiktok() {
      if (/\/(video|photo)\//.test(location.pathname)) {
        const q = (n) => document.querySelector(`[data-e2e="${n}"], [data-e2e="browse-${n}"]`);
        return [{ url: location.href, author: (location.pathname.match(/@([^/]+)/) || [])[1] || "",
          text: text(q("video-desc")) || document.querySelector('meta[name="description"]')?.content || "",
          likes: num(text(q("like-count"))), comments: num(text(q("comment-count"))), shares: num(text(q("share-count"))) }];
      }
      const seen = new Set();
      return [...document.querySelectorAll('a[href*="/video/"], a[href*="/photo/"]')].filter((a) => codeOf(a.href) && !seen.has(a.href) && seen.add(a.href)).map((a) => {
        const card = a.closest('[data-e2e$="item"], [data-e2e="search_top-item"], [id^="column-item"]') || a;
        const wrap = card.parentElement || card;
        return { url: abs(a.href), author: (a.href.match(/@([^/]+)/) || [])[1] || "",
          text: text(wrap.querySelector('[data-e2e$="video-desc"], [data-e2e*="card-desc"]')) || card.querySelector("img")?.alt || "",
          views: num(text(card.querySelector('[data-e2e="video-views"], strong'))), images: pics(card, () => true) };
      });
    },
    x() {
      return [...document.querySelectorAll('article[data-testid="tweet"]')].map((c) => {
        const time = c.querySelector("time");
        const link = time?.closest("a") || c.querySelector('a[href*="/status/"]');
        const n = (t) => num(label(c, `[data-testid="${t}"]`));
        return { url: link ? abs(link.href) : "", author: ((link?.getAttribute("href") || "").match(/^\/([^/]+)/) || [])[1] || "",
          text: text(c.querySelector('[data-testid="tweetText"]')), likes: n("like") ?? n("unlike"), comments: n("reply"),
          shares: n("retweet") ?? n("unretweet"), views: num(label(c, 'a[href$="/analytics"]')),
          images: pics(c, (i) => /\/media\//.test(i.src) && !i.closest('div[role="link"]')), posted: time?.dateTime || "" };
      });
    },
    linkedin() {
      return [...document.querySelectorAll('[data-urn^="urn:li:activity"], [data-id^="urn:li:activity"], [data-chameleon-result-urn^="urn:li:activity"]')].map((c) => {
        const urn = c.dataset.urn || c.dataset.id || c.dataset.chameleonResultUrn;
        const all = [...c.querySelectorAll("button[aria-label], [class*=social-counts]")]
          .map((e) => (e.getAttribute("aria-label") || "") + " " + text(e)).join(" | ");
        return { url: `https://www.linkedin.com/feed/update/${urn}/`,
          author: text(c.querySelector('[class*="actor__title"] span[aria-hidden="true"], [class*="actor__name"]')).split("\n")[0],
          text: text(c.querySelector('[class*="update-components-text"], [class*="feed-shared-text"], [class*="entity-result__content-summary"]')),
          posted: age(text(c.querySelector('[class*="actor__sub-description"]'))),
          likes: num(text(c.querySelector('[class*="reactions-count"]'))) ?? near(all, "reactions?|lượt bày tỏ cảm xúc|cảm xúc"),
          comments: near(all, "comments?|bình luận"), shares: near(all, "reposts?|lượt đăng lại|đăng lại"),
          images: pics(c, (i) => big(i) && !i.closest('[class*="comments-"]')) };
      });
    },
    youtube() {
      const channel = (root) => { const a = [...root.querySelectorAll("ytd-channel-name a[href], yt-reel-channel-bar-view-model a[href]")].map((e) => e.getAttribute("href").match(/^\/(@[^/?#]+|channel\/UC[\w-]{22})/)).find(Boolean); return a ? "https://www.youtube.com/" + a[1] : ""; };
      if (location.pathname === "/watch" || location.pathname.startsWith("/shorts/")) {
        const info = text(document.querySelector("#info-container, ytd-watch-info-text"));
        // Trang thật có vài thẻ h1 rỗng đứng trước tiêu đề
        const title = [...document.querySelectorAll("ytd-watch-metadata h1, h1.ytd-watch-metadata, h1, yt-shorts-video-title-view-model")].map(text).find(Boolean) || "";
        return [{ url: location.href, author: text(document.querySelector("ytd-watch-metadata ytd-channel-name a, ytd-channel-name a")), channel: channel(document.querySelector("ytd-watch-metadata, #shorts-container") || document),
          text: [title, text(document.querySelector("#description-inline-expander"))].filter(Boolean).join("\n\n"),
          likes: num(label(document, 'like-button-view-model button')), views: near(info, "lượt xem|views?"), posted: (info.match(AGO) || [""])[0] }];
      }
      return [...document.querySelectorAll("ytd-rich-item-renderer, ytd-video-renderer, ytd-grid-video-renderer, ytd-playlist-video-renderer, yt-lockup-view-model, ytm-shorts-lockup-view-model")]
        .filter((c) => !c.parentElement.closest("ytd-rich-item-renderer, yt-lockup-view-model")).map((c) => {
          const title = c.querySelector("#video-title, h3 a, h3"), all = text(c);
          const link = c.querySelector('a[href*="/watch"], a[href*="/shorts/"]');
          // Trang tìm kiếm chỉ ghi "6,1 N" ngay trên dòng "7 tháng trước", không có chữ "lượt xem"
          const lines = all.split("\n").map((l) => l.trim()).filter(Boolean), at = lines.findIndex((l) => AGO.test(l) && l.length < 24);
          const bare = at > 0 && new RegExp(`^\\d[\\d.,]*\\s*${UNIT}?$`, "iu").test(lines[at - 1]) ? num(lines[at - 1]) : null;
          return { url: link ? abs(link.href) : "", text: title?.getAttribute("title") || text(title), channel: channel(c), form: link ? (/\/shorts\//.test(link.href) ? "short" : "long") : "",
            author: text(c.querySelector("ytd-channel-name a, ytd-channel-name")), views: near(all, "lượt xem|views?") ?? bare, posted: (all.match(AGO) || [""])[0],
            images: pics(c, (i) => /ytimg\.com\/vi/.test(i.src)).slice(0, 1) };
        });
    },
  };

  const blocked = () => /\/(login|checkpoint|challenge|authwall|uas\/login)|\/i\/flow\/login/.test(location.pathname)
    || !!document.querySelector('input[type="password"]');
  const single = { facebook: /\/(posts|permalink|videos|reel)\//, instagram: /\/(p|reel)\//, threads: /\/post\//, tiktok: /\/(video|photo)\//,
    x: /\/status\//, linkedin: /\/feed\/update\//, youtube: /^\/(watch|shorts\/)/ }[platform].test(location.pathname);

  // Mục Yêu thích của TikTok là một tab trong trang cá nhân, không có địa chỉ riêng.
  if (opts.saved && platform === "tiktok") {
    let tab;
    for (let i = 0; i < 10 && !tab; i++) { tab = [...document.querySelectorAll('[role="tab"], [data-e2e$="-tab"]')].find((t) => /^(yêu thích|đã lưu|favou?rites?|saved)$/i.test(text(t))); if (!tab) await sleep(1000); }
    if (!tab) return { items: [], error: "Không thấy tab Yêu thích trên trang cá nhân TikTok" };
    tab.click(); await sleep(Math.max(1500, opts.pause || 3000));
  }

  const found = new Map();
  let spare = false, asked = 0;
  const target = single && !opts.many ? 1 : max;
  const lost = new Set(), head = (t) => t.slice(0, 60);
  let still = 0, stale = 0, rounds = 0, error = "", last = "";
  // Dừng khi trang hết cuộn được (5 nhịp), hoặc vẫn cuộn nhưng 15 nhịp liền không có bài mới.
  while (Date.now() < deadline && still < 5 && stale < 15) {
    // Cửa sổ bị che kín (hay gặp trên Windows, nơi cửa sổ thường phóng to) hoặc thu nhỏ thì Chrome ngừng tải thêm bài: báo rồi chờ, tối đa 2 phút cho cả lượt.
    while (document.hidden && covered < 60) { covered++; deadline += 2000; try { chrome.runtime.sendMessage({ type: "progress", covered: true }); } catch { /* bỏ qua */ } await sleep(opts.pause || 2000); }
    const before = found.size;
    if (platform === "facebook") await prepareFacebook();
    if (opts.thread && platform === "facebook" && asked < 5) {
      const more = [...document.querySelectorAll('[role="button"]')].find((b) => /^(xem thêm (\d+ )?bình luận|xem (các )?bình luận trước|view (\d+ )?more comments|view previous comments)/i.test(text(b)));
      if (more) { asked++; more.click(); await sleep(opts.pause || 2000); }
    }
    learn(document);
    let batch = [];
    try { batch = READERS[platform](); } catch (e) { error = `Bộ đọc ${platform} lỗi: ${e.message}`; }
    if (!spare && !found.size && rounds >= 3 && !blocked() && !batch.some((it) => it.url && it.text)) spare = true;
    if (spare) try { batch = backup(); } catch (e) { error = `Bộ đọc dự phòng lỗi: ${e.message}`; }
    for (const it of batch) {
      if (single && !it.url && !found.size) it.url = location.href;
      if (!it.url && it.text) lost.add(head(it.text));
      if (!it.url || !(it.text || (it.images || []).length || facts.has(codeOf(it.url)))) continue;
      if (opts.saved && opts.me && it.author === opts.me) continue;                 // đang là video của chính chủ, không phải mục đã lưu
      const k = key(it.url), old = found.get(k);
      if (!old && found.size >= target) continue;
      // Bài đọc lại khi đã tải đủ: giữ bản dài chữ hơn, số mới hơn.
      found.set(k, old ? { ...old, ...Object.fromEntries(Object.entries(it).filter(([f, v]) => v != null && v !== "" &&
        !(typeof v === "string" && v.length < (old[f] || "").length) && !(Array.isArray(v) && v.length < (old[f] || []).length))) } : it);
    }
    try { chrome.runtime.sendMessage({ type: "progress", found: found.size, max: target }); } catch { /* popup đóng */ }
    rounds++;
    if (found.size >= target && rounds >= (single ? 3 + asked : 1)) break;
    if (!found.size && rounds >= 3 && blocked()) break;
    const box = scroller(), mark = `${box.scrollHeight}:${Math.round(box.scrollTop)}`;
    stale = found.size === before ? stale + 1 : 0;
    still = stale && mark === last ? still + 1 : 0;
    last = mark;
    if (!/facebook/.test(host) || !/^\/reel\//.test(location.pathname)) box.scrollBy({ top: innerHeight * 0.9, behavior: "smooth" });      // cuộn trang reel là sang reel khác
    await sleep(opts.pause || 2000);
  }
  let items = [...found.values()];
  for (const it of items) lost.delete(head(it.text || ""));
  // Trang của một bài: đọc thêm bình luận đang hiện (Facebook đã đọc ngay trong thẻ bài).
  let commentError = false;
  if (single && opts.comments && items.length) try {
    const SEL = { x: 'article[data-testid="tweet"] [data-testid="tweetText"]', threads: null,
      youtube: "ytd-comment-thread-renderer #content-text", tiktok: '[data-e2e^="comment-level"]',
      linkedin: '[class*="comments-comment-item__main-content"], [class*="comments-comment-entity"] [class*="update-components-text"]' };
    if (platform === "youtube" || platform === "tiktok") for (let i = 0; i < 6 && Date.now() < deadline; i++) { window.scrollBy(0, innerHeight * 0.9); await sleep(opts.pause || 2000); }
    const texts = platform === "threads" ? READERS.threads().map((p) => p.text) : SEL[platform] ? [...document.querySelectorAll(SEL[platform])].map(text) : [];
    const own = new Set([items[0].text, ...(items[0].comment_texts || [])]);
    items[0].comment_texts = [...(items[0].comment_texts || []), ...new Set(texts.filter((t) => t && !own.has(t)))].slice(0, opts.comments);
    if (opts.thread && platform === "threads") items[0].thread = READERS.threads().filter((p) => key(p.url) !== key(items[0].url)).map((p) => ({ who: p.author, text: p.text }));
    if (opts.thread && !items[0].thread?.length) items[0].thread = items[0].comment_texts.map((t) => ({ who: "", text: t }));
  } catch { commentError = true; }
  // Lưới Instagram không hiện số tương tác, lưới TikTok chỉ hiện lượt xem: đọc trang từng bài, chậm và tối đa 24 bài.
  if (!single && (platform === "instagram" || (platform === "tiktok" && opts.detail))) {
    const poor = items.filter((it) => (platform === "tiktok" || it.thin) && facts.get(codeOf(it.url))?.likes == null);
    if (platform === "tiktok") poor.sort((a, b) => (b.views || 0) - (a.views || 0));
    let n = 0, miss = 0;
    for (const it of poor.slice(0, 24)) {
      if (miss >= 3 || Date.now() > deadline) break;                 // ba trang liền không có số: trang đang chặn, thôi
      n++;
      try {
        const r = await fetch(it.url, { credentials: "include" });
        if (r.status === 429 || r.status === 403) break;
        const doc = new DOMParser().parseFromString(await r.text(), "text/html");
        learn(doc);
        const more = platform === "instagram" ? READERS.instagramMeta(doc, it.url) : {};
        if (more.likes != null || more.comments != null) Object.assign(it, { ...more, images: it.images.length ? it.images : more.images });
        miss = facts.has(codeOf(it.url)) || more.likes != null || more.comments != null ? 0 : miss + 1;
      } catch { miss++; }
      try { chrome.runtime.sendMessage({ type: "progress", found: n, max: Math.min(24, poor.length) }); } catch { /* bỏ qua */ }
      await sleep(opts.pause || 2000);
    }
  }
  // Vì sao có hay không có bình luận: không đọc được thì khác với xác nhận là không có.
  const pageText = single && opts.comments ? text(document.body) : "";
  const commentState = (it) => (it.comment_texts || []).length ? "read" : !opts.comments || !single ? "not_opened" : commentError ? "error"
    : it.comments === 0 ? "none" : /(đăng nhập|log ?in).{0,40}(bình luận|comment)|(bình luận|comments?).{0,40}(đã tắt|bị tắt|đã bị tắt|turned off|đăng nhập|log ?in)/i.test(pageText) ? "restricted" : "not_visible";
  items = items.map(exact).map(({ thin, photo_ids, thread, ...it }) => ({ ...it, comments_state: commentState(it), comment_texts: (it.comment_texts || []).slice(0, opts.comments || 0), ...(opts.thread ? { thread: (thread || []).slice(0, 100) } : {}) }));
  // Đọc hỏng, đọc sót nhiều, hoặc phải nhờ bộ dự phòng: gửi kèm bộ khung trang đã che chữ về Javis của chính chủ.
  const broken = !blocked() && (!items.length || spare || lost.size > Math.max(2, items.length / 4));
  let me = null; try { me = globalThis.marketingHubWho(); } catch { /* không rõ nick */ }
  return { items, me, page_kind: single ? "detail" : "list", blocked: !items.length && blocked(), error: items.length ? "" : error, covered: covered >= 60, diag: { lost: lost.size, backup: spare && items.length > 0, ...(broken ? { sample: sample() } : {}) } };
};
