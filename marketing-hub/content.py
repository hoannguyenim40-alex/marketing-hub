"""Hướng nội dung cho video giấu mặt: từ tên sản phẩm tới các hướng có xếp hạng, rồi tới kịch bản đọc và hình.

Chrome tìm -> AI chọn video đáng học (đã đọc lời thoại mở đầu) -> Chrome đọc kỹ và đọc cả kênh -> AI rút hướng -> chủ chọn hướng
-> AI viết kịch bản -> AI khác kiểm -> chủ duyệt. Số liệu, thứ hạng, trích dẫn, thời lượng và trạng thái duyệt là việc của mã này."""
from __future__ import annotations

import hashlib
from difflib import SequenceMatcher
import json
import re
import secrets
import statistics
import threading
import time
import unicodedata

from . import sources, store as store_mod

SCHEMA = """
CREATE TABLE IF NOT EXISTS published_posts(
  brain TEXT,post_key TEXT,url TEXT,run TEXT,version INTEGER,direction TEXT,hook TEXT,published REAL,PRIMARY KEY(brain,post_key));
CREATE INDEX IF NOT EXISTS published_run ON published_posts(run);
CREATE TABLE IF NOT EXISTS result_windows(result INTEGER PRIMARY KEY,period INTEGER,cost REAL,confirmed INTEGER);
CREATE TABLE IF NOT EXISTS content_runs(
  id TEXT PRIMARY KEY, product TEXT, sku TEXT, variant TEXT, ref_jp INTEGER, stage TEXT, note TEXT DEFAULT '', created REAL, finished REAL,
  brain TEXT, claimed REAL DEFAULT 0, wake TEXT DEFAULT '', wake_at REAL DEFAULT 0, wakes INTEGER DEFAULT 0, ai_runs INTEGER DEFAULT 0,
  picks TEXT DEFAULT '[]', plan TEXT DEFAULT '{}', chosen TEXT DEFAULT '', rating TEXT DEFAULT '', rating_note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS content_scripts(
  run TEXT, version INTEGER, direction TEXT, created REAL, author TEXT, body TEXT, checks TEXT DEFAULT '{}', passed INTEGER DEFAULT 0,
  approved_sha TEXT DEFAULT '', PRIMARY KEY(run, version));
CREATE TABLE IF NOT EXISTS content_evidence(
  id INTEGER PRIMARY KEY, run TEXT, origin TEXT, kind TEXT, video_key TEXT, url TEXT, matched TEXT, text TEXT, sha TEXT, created REAL,
  UNIQUE(run, kind, video_key, sha));
CREATE TABLE IF NOT EXISTS content_results(
  id INTEGER PRIMARY KEY, run TEXT, version INTEGER, direction TEXT, hook TEXT, url TEXT, noted REAL, views INTEGER, clicks INTEGER,
  orders INTEGER, commission REAL, hours REAL);
CREATE TABLE IF NOT EXISTS content_asks(run TEXT PRIMARY KEY, question TEXT);
"""
MAX_DEEP = 8
LEASE_S = 1800
REUSE_S = 7 * 86400
WAKE_MIN, WAKE_MAX = 8, 6
DRIVE_MAX = 4
CHROME = ("search", "deep", "base")
AI_STEPS = {"pick": "chọn video đáng học", "rank": "rút hướng nội dung", "script": "viết kịch bản", "check": "kiểm kịch bản"}
MATCH = {"exact": "đúng mẫu", "same_type": "cùng nhóm hàng", "unknown": "chưa rõ đúng hàng"}
KIND = {"caption": "tiêu đề và mô tả", "comments": "bình luận người xem", "transcript": "lời thoại", "spec": "thông số chủ cung cấp",
        "visual": "hình", "finding": "nhận định"}
HOW = {"ai_image": "ảnh AI", "ai_video": "video AI", "graphic": "đồ hoạ", "text": "chữ trên màn hình", "stock": "kho hình có phép",
       "seller": "ảnh nhà bán, có phép"}
LEVEL = {3: "có số đo rõ", 2: "có dấu hiệu", 1: "mới là ý tưởng, chưa có số"}
SYLLABLES_S = 4.2            # đo trên lời thoại thật của các video cùng loại
SECONDS = (25, 100)
RISKY = re.compile(r"100\s*%|tuyệt đối|cam kết|bảo đảm|đảm bảo|vĩnh viễn|không bao giờ|tốt nhất|số một|chữa|điều trị|trị (?:dứt|bệnh)|an toàn cho", re.I)
# Câu mà người nghe sẽ tin là sự thật cụ thể: phải có nguồn mở ra được.
_COUNT = re.compile(r"\b\d{1,2}\s+(?:cách|điều|món|thứ|loại|bước|mẹo|sai lầm|lý do|lí do|dấu hiệu|câu hỏi|tiêu chí|lỗi|việc)\b", re.I)
_FACT = re.compile(r"\d|(?:mười|mươi|trăm|nghìn|ngàn|triệu|tỷ)\b|phần trăm|nghiên cứu|chuyên gia|bác sĩ|thống kê|thu hồi|ung thư|độc hại|nhiễm độc|ngộ độc|"
                   r"kim loại nặng|amiăng|phát nổ|nổ tung|bỏng|cháy nổ|chết người|tử vong|\bmù\b|gây hại|vi khuẩn", re.I)
_FILMING = re.compile(r"tự quay|cầm máy|quay cận|quay cảnh|quay tay|quay phim|quay clip|quay sản phẩm|đặt máy|máy quay|trước ống kính|nhìn vào ống kính|"
                      r"người dẫn|lộ mặt|lấy (?:clip|video|cảnh) (?:của|từ) (?:kênh|video|người)|cắt từ video", re.I)
# Kênh giấu mặt không dùng thử hàng: không được kể như đã thử.
_FAKE_TRIAL = re.compile(r"\b(?:mình|em|tôi|tớ|bên mình|team mình)\s+(?:(?:đã|vừa|từng|mới)\s+(?:dùng|xài|mua|test|đo|trải nghiệm|thử)|(?:test|đo|dùng thử|xài thử|mua về)\b)", re.I)


def prompt(run: str, step: str) -> str:
    return (f"Làm bước '{AI_STEPS[step]}' của hướng nội dung {run}. Gọi công cụ mkt_content với op=next, run={run}, step={step} rồi làm đúng "
            "hướng dẫn công cụ trả về. Ngoài mkt_content chỉ được dùng công cụ tìm và đọc trang web khi hướng dẫn cho phép. "
            "Không đăng bài, không nhắn cho ai, không tạo tệp. Công cụ báo chưa tới lượt hoặc hết việc thì dừng ngay và trả lời đúng một câu.")


def _line(v, size: int) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", str(v or ""))).strip()[:size]


def _plain(text) -> str:
    """Chữ để so sánh: bỏ link và dấu trình bày của trang, gộp khoảng trắng, không phân biệt hoa thường."""
    text = re.sub(r"!?\[([^\]]*)\]\([^)]*\)", r"\1", unicodedata.normalize("NFC", str(text or "")))
    text = re.sub(r"[*_`#|\\>]+", " ", text).translate(str.maketrans("“”‘’\u00a0", "\"\"'' "))
    return re.sub(r"\s+", " ", text).strip().casefold()


def find_quote(quote, text):
    """(có nguyên văn không, mốc thời gian hoặc ''). Mốc [phút:giây] nằm giữa câu được bỏ qua."""
    out, marks = "", []
    for part in re.split(r"(\[\d{1,2}(?::\d\d){1,2}\])", str(text or "")):
        if re.fullmatch(r"\[[\d:]+\]", part):
            marks.append((len(out), part[1:-1]))
        elif part.strip():
            out += _plain(part) + " "
    q = _plain(re.sub(r"\[\d[\d:]+\]", " ", str(quote or ""))).strip(' "\'.…')
    at = out.find(q) if len(q) >= 12 or (len(q) >= 6 and " " in q) else -1
    return at >= 0, next((m for pos, m in reversed(marks) if pos <= at), "") if at >= 0 else ""


def speech(text: str) -> str:
    """Phần lời thoại có mốc trong câu trả lời của Javis, '' khi video không có phụ đề. Bỏ lời giới thiệu, link và số liên hệ của người đăng."""
    head, sep, said = str(text or "").partition("LỜI THOẠI")
    if not sep:
        head, said = "", text if str(text or "").startswith("Lời thoại") else ""
    at = re.search(r"\[\d{1,2}(?::\d\d){1,2}\]", said)
    if not at:
        return ""
    long = re.search(r"Thời lượng: [\d:]+", head)
    return ((long[0] + ". ") if long else "") + store_mod.redact(said[at.start():].split("Hướng dẫn dùng:")[0], 7000)


def seconds(voice: str) -> float:
    """Đọc mất bao lâu: mỗi tiếng là một âm tiết, số thì mỗi chữ số một âm tiết."""
    n = sum(len(re.sub(r"\D", "", w)) or 1 for w in re.findall(r"\w[\w.,%/-]*", voice))
    return round(n / SYLLABLES_S, 1)


def needs_source(voice: str) -> bool:
    return bool(_FACT.search(_COUNT.sub(" ", voice)))


OLD_DAYS = 5 * 365      # video cũ hơn thế thì kênh hôm nay đã khác, không lấy độ vượt trội làm căn cứ


def level_of(videos) -> int:
    """Mức căn cứ của một hướng, tính từ số đo chứ không theo lời AI."""
    known = [v for v in videos if v.get("age_days") is not None and 0 <= v["age_days"] <= OLD_DAYS
             and v.get("views") is not None and v.get("compared_with", 0) >= 5]
    strong = {v["channel_id"].casefold() for v in known if v.get("channel_id") and (v.get("lift") or 0) >= 3}
    if len(strong) >= 2:
        return 3
    return 2 if any((v.get("lift") or 0) >= 1.5 for v in known) or sum(v.get("want_buy",0) for v in videos) >= 2 or sum(v.get("views") is not None for v in videos) >= 2 else 1


def _quotes(raw, evidence, err, where):
    out = []
    for s in [x for x in (raw or []) if isinstance(x, dict)][:4]:
        e = evidence.get(str(s.get("id")).lstrip("Ee"))
        ok, at = find_quote(s.get("quote"), e["text"]) if e else (False, "")
        if not ok:
            err.append(f"{where}: " + (f"câu trích không có nguyên văn trong nguồn E{e['id']}" if e else f"không có nguồn {str(s.get('id'))[:20]}"))
        else:
            out.append({"id": e["id"], "quote": _line(s["quote"], 240), "at": at, "url": e["url"], "kind": e["kind"], "matched": e["matched"], "origin": e["origin"]})
    return out


def check_plan(raw, evidence: dict, videos: dict):
    """(các hướng đã chuẩn hoá và xếp hạng, lỗi). Hướng có số đo rõ hơn đứng trước, bằng nhau thì theo thứ tự của AI."""
    if not isinstance(raw, dict):
        return None, ["plan phải là một đối tượng"]
    err, out = [], []
    drop = [{"what": _line(x.get("what"), 160), "why": _line(x.get("why"), 240)} for x in (raw.get("rejected") or []) if isinstance(x, dict) and x.get("what")][:6]
    if raw.get("decision") == "stop":
        plan = {"decision": "stop", "why": _line(raw.get("why"), 600), "missing": _line(raw.get("missing"), 400), "directions": [], "rejected": drop}
        return plan, [] if plan["why"] and plan["missing"] else ["dừng thì cần why và missing"]
    dirs = [d for d in (raw.get("directions") or []) if isinstance(d, dict)]
    if not 1 <= len(dirs) <= 5:
        err.append("cần từ 1 tới 5 hướng trong directions")
    for n, d in enumerate(dirs[:5], 1):
        x = {k: _line(d.get(k), size) for k, size in (("name", 90), ("angle", 300), ("why_watch", 300), ("visuals", 300), ("sell", 300), ("risk", 240))}
        err += [f"hướng {n}: thiếu {k}" for k in ("name", "angle", "why_watch", "visuals", "sell") if not x[k]]
        if _FILMING.search(x["visuals"]):
            err.append(f"hướng {n}: visuals phải làm được mà không quay và không lấy cảnh của người khác")
        keys = list(dict.fromkeys(str(k) for k in (d.get("videos") or [])))
        err += [f"hướng {n}: không có video {k[:60]}" for k in keys if k not in videos]
        x["videos"] = [k for k in keys if k in videos]
        x["quotes"] = _quotes(d.get("quotes"), evidence, err, f"hướng {n}")
        x["effort"] = d.get("effort") if d.get("effort") in ("low", "medium", "high") else "medium"
        x["level"] = level_of([videos[k] for k in x["videos"]])
        if not x["quotes"]:
            x["level"] = min(x["level"],2)
        if re.search(r"(?:người|khách|khán giả).{0,16}hỏi (?:mua|giá|link|chỗ)", x["why_watch"]+" "+x["sell"], re.I) and not any(q["kind"]=="comments" and store_mod.WANT_BUY.search(q["quote"]) for q in x["quotes"]):
            err.append(f"hướng {n}: cần trích bình luận hỏi mua hoặc bỏ nhận định")
        for old in out:
            a, b = _plain(x["angle"]), _plain(old["angle"])
            if a == b or (set(x["videos"]) == set(old["videos"]) and SequenceMatcher(None,a,b).ratio() >= .88):
                err.append(f"hướng {n}: trùng góc với {old['name']}, gộp lại hoặc thay câu hỏi chính")
        out.append(x)
    if len({_plain(x["name"]) for x in out}) < len(out):
        err.append("các hướng phải khác nhau")
    out.sort(key=lambda x: -x["level"])
    for n, x in enumerate(out, 1):
        x["id"] = f"d{n}"
    return {"decision": "go", "directions": out, "rejected": drop}, err


def check_script(raw, evidence: dict, pages: dict, has_sku: bool):
    """(kịch bản đã chuẩn hoá, lỗi). pages: {link: chữ của trang hoặc 'ERROR: ...'} do mã tải về để đối chiếu câu trích."""
    if not isinstance(raw, dict):
        return None, ["script phải là một đối tượng"]
    err = []
    hooks = [_line(h, 240) for h in (raw.get("hooks") or []) if isinstance(h, str) and h.strip()][:3]
    if len(hooks) != 2 or _plain(hooks[0]) == _plain(hooks[1]):
        err.append("cần đúng hai câu mở đầu khác nhau trong hooks, mỗi câu là một chuỗi")
    body = {"title": _line(raw.get("title"), 120), "hooks": [{"id": f"h{n}", "text": h} for n, h in enumerate(hooks, 1)], "scenes": [], "facts": []}
    if not body["title"]:
        err.append("thiếu title")
    for n, s in enumerate([s for s in (raw.get("scenes") or []) if isinstance(s, dict)][:14], 1):
        x = {"id": f"s{n}", "voice": _line(s.get("voice"), 500), "visual": _line(s.get("visual"), 400), "how": s.get("how"), "prompt": _line(s.get("prompt"), 700)}
        if not x["voice"] or not x["visual"] or x["how"] not in HOW:
            err.append(f"s{n}: cần voice, visual và how là một trong {', '.join(HOW)}")
            continue
        if x["how"] in ("ai_image", "ai_video") and not x["prompt"]:
            err.append(f"s{n}: hình AI cần prompt để dán vào công cụ tạo hình")
        x["seconds"] = seconds(x["voice"])
        if x["seconds"] > 14:
            err.append(f"s{n}: đọc mất {x['seconds']} giây trên một hình, tách thành hai cảnh")
        body["scenes"].append(x)
    if len(body["scenes"]) < 4:
        err.append("cần ít nhất 4 cảnh")
    total = sum(s["seconds"] for s in body["scenes"]) + max((seconds(h) for h in hooks), default=0)
    if body["scenes"] and not SECONDS[0] <= total <= SECONDS[1]:
        err.append(f"cả bài đọc mất khoảng {round(total)} giây, cần từ {SECONDS[0]} tới {SECONDS[1]}")
    ids = {x["id"] for x in body["hooks"] + body["scenes"]}
    for n, f in enumerate([f for f in (raw.get("facts") or []) if isinstance(f, dict)][:14], 1):
        x = {"id": f"f{n}", "text": _line(f.get("text"), 300), "about": "product" if f.get("about") == "product" else "general", "quote": _line(f.get("quote"), 400),
             "used_in": [str(i) for i in (f.get("used_in") or []) if str(i) in ids]}
        if not x["text"] or not x["used_in"]:
            err.append(f"f{n}: cần text và used_in là mã cảnh hoặc mở đầu, ví dụ ['s2']")
        url, e = str(f.get("url") or "").strip()[:500], evidence.get(str(f.get("source") or "").lstrip("Ee"))
        if e:
            ok, at = find_quote(x["quote"], e["text"])
            x.update(url=e["url"], source=e["id"], at=at, kind=e["kind"], matched=e["matched"])
            if not ok:
                err.append(f"f{n}: câu trích không có nguyên văn trong nguồn E{e['id']}")
            elif e["kind"] != "spec" and x["about"] == "general":
                x["weak"] = True             # lời một video hay một bình luận, không phải nguồn gốc của sự thật
        elif url:
            page = pages.get(url) or "ERROR: chưa đọc được trang"
            x.update(url=url, kind="web", matched="")
            if page.startswith("ERROR"):
                err.append(f"f{n}: {page[7:160].rstrip(' .')}. Dùng nguồn khác mở được, hoặc bỏ sự thật này")
            elif not find_quote(x["quote"], page)[0]:
                err.append(f"f{n}: câu trích không có nguyên văn trên trang {url[:80]}")
        else:
            err.append(f"f{n}: cần url của trang nguồn hoặc source là mã E có trong dữ liệu")
        if x["about"] == "product" and (not has_sku or x.get("matched") != "exact"):
            err.append(f"f{n}: nói về đúng sản phẩm thì cần nguồn đúng mẫu do chủ cung cấp" + ("" if has_sku else ". Chưa có mã hàng nên chỉ nói về nhóm hàng"))
        body["facts"].append(x)
    err += _guard(body)
    post = raw.get("post") if isinstance(raw.get("post"), dict) else {}
    body["post"] = {k: _line(post.get(k), n) for k, n in (("title", 120), ("caption", 900), ("cover", 300), ("cta", 200)) if _line(post.get(k), 1)}
    if not body["post"].get("cta"):
        err.append("post cần cta: câu mời xem sản phẩm")
    body["mention"] = _line(raw.get("mention"), 300)
    return body, err


def _guard(body) -> list:
    """Luật chạy lại mỗi khi câu chữ đổi, dù ai đổi."""
    err, sourced = [], {i for f in body["facts"] if not f.get("weak") for i in f["used_in"]}
    for x in body["hooks"] + body["scenes"]:
        said = x.get("voice") or x.get("text")
        if needs_source(said) and x["id"] not in sourced:
            err.append(f"{x['id']}: có con số hoặc sự thật nặng ký ('{_FACT.search(_COUNT.sub(' ', said))[0]}') mà chưa có fact nào từ trang nguồn gắn vào. Thêm nguồn hoặc bỏ chi tiết đó")
        if _FAKE_TRIAL.search(said):
            err.append(f"{x['id']}: kể như đã dùng thử ('{_FAKE_TRIAL.search(said)[0]}') trong khi không ai thử. Đổi cách nói")
        bad = _FILMING.search(f"{x.get('visual', '')} {x.get('prompt', '')}")
        if bad:
            err.append(f"{x['id']}: hình cần quay hoặc lấy của người khác ('{bad[0]}'). Đổi sang hình tự tạo, đồ hoạ hoặc hình có phép")
    return err


def parts(body: dict) -> dict:
    """Mọi phần người kiểm phải cho ý kiến: {mã: chữ}."""
    return {"title": body["title"], **{h["id"]: h["text"] for h in body["hooks"]}, **{s["id"]: s["voice"] for s in body["scenes"]},
            **{f["id"]: f["text"] for f in body["facts"]}, **{f"post.{k}": v for k, v in body["post"].items()}}


def apply_checks(body: dict, checks: dict):
    """(kịch bản sau khi sửa, đạt hay không, lý do chặn). Người kiểm được thu hẹp câu chữ hoặc bỏ cảnh, không thêm nội dung mới."""
    body, block = json.loads(json.dumps(body)), []
    new = {k: v["replace"] for k, v in checks.items() if v["verdict"] == "narrow"}
    drop = {k for k, v in checks.items() if v["verdict"] == "reject"}
    body["title"] = new.get("title", body["title"])
    for group, key in (("hooks", "text"), ("scenes", "voice"), ("facts", "text")):
        for x in body[group]:
            x[key] = new.get(x["id"], x[key])
    body["post"] = {k: new.get(f"post.{k}", v) for k, v in body["post"].items() if f"post.{k}" not in drop}
    body["facts"] = [f for f in body["facts"] if f["id"] not in drop]
    body["scenes"] = [{**s, "seconds": seconds(s["voice"])} for s in body["scenes"] if s["id"] not in drop]
    if drop & {"title", "h1", "h2"}:
        block.append("tiêu đề hoặc một câu mở đầu bị bác")
    if len(body["scenes"]) < 4:
        block.append("còn dưới 4 cảnh")
    return body, not block and not (left := _guard(body)), block or left


class Content:
    def __init__(self, st):
        self.st = st
        self._step = threading.Lock()
        self._start = threading.Lock()
        with st.db() as c:
            c.executescript(SCHEMA)

    def get(self, rid):
        return self.st.one("SELECT * FROM content_runs WHERE id=?", (str(rid or ""),))

    def set(self, rid, **kw):
        self.st.run(f"UPDATE content_runs SET {','.join(k + '=?' for k in kw)} WHERE id=?", (*kw.values(), rid))

    # ---- xếp lượt tìm, không tốn AI ----
    def start(self, a: dict, brain: str):
        product, sku = _line(a.get("product"), 160), _line(a.get("sku"), 80)
        if len(product) < 2:
            raise ValueError("cần tên sản phẩm")
        with self._start:
            return self._open(a,str(brain or ""),product,sku)

    def _open(self,a,brain,product,sku):
        variant, jp = _line(a.get("variant"),120), int(bool(a.get("ref_jp")))
        spec = str(a.get("spec") or "").strip()[:3000]
        ask = _line(store_mod.redact(str(a.get("question") or ""), 200), 200)
        if not spec and sku:
            old = self.st.one("SELECT e.text FROM content_evidence e JOIN content_runs r ON r.id=e.run WHERE e.kind='spec' AND r.sku=? AND r.variant=? AND r.brain=? AND r.product=? ORDER BY e.id DESC LIMIT 1", (sku,variant,brain,product))
            spec = old["text"] if old else ""
        if not a.get("again"):
            rows=self.st.rows("SELECT * FROM content_runs WHERE brain=? AND sku=? AND variant=? AND ref_jp=? AND created>? AND stage NOT IN ('error','cancelled') ORDER BY created DESC",(brain,sku,variant,jp,time.time()-86400))
            for r in rows:
                if _plain(r["product"]) == _plain(product):
                    prev = self.st.one("SELECT text FROM content_evidence WHERE run=? AND kind='spec' ORDER BY id DESC LIMIT 1",(r["id"],))
                    if (prev or {}).get("text","") == spec and _plain(self.question(r["id"])) == _plain(ask):
                        return r,False
        rid = "nd-" + secrets.token_hex(4)
        self.st.run("INSERT INTO content_runs(id,product,sku,variant,ref_jp,stage,created,brain) VALUES(?,?,?,?,?,'search',?,?)",
                    (rid, product, sku, _line(a.get("variant"), 120), 1 if a.get("ref_jp") else 0, time.time(), str(brain or "")))
        self.add_evidence(rid, "owner", "spec", "", "", "exact", spec)
        if ask:
            self.st.run("INSERT INTO content_asks VALUES(?,?)", (rid, ask))
        # Năm góc mà video thuyết minh hay sống được: nhu cầu chung, sự thật, cách chọn, cách hoạt động, mẹo dùng.
        self.search(rid, product, [("tiktok", product), ("tiktok", f"sự thật về {product}"), ("youtube", f"{product} nên mua loại nào"),
                                   ("youtube", f"{product} sai lầm khi dùng"), ("youtube", f"{product} hoạt động như thế nào")])
        return self.get(rid), True

    def _job(self, rid, product, platform, source, url, comments, read_max):
        return self.st.add_job({"platform": platform, "source": source[:300], "url": url, "read_max": read_max, "keep_top": read_max,
                                "comments": comments, "rule": "", "brain": "", "kind": "research", "origin": "huong", "run_id": rid,
                                "product": product, "market": "VN"})

    def search(self, rid, product, queries, origin=""):
        for platform, q in queries:
            p, url = sources.resolve(platform, q)
            self._job(rid, product, p, origin + q, url, 0, 20)

    def add_evidence(self, rid, origin, kind, key, url, matched, text):
        text = str(text or "").strip()[:12000]
        if text:
            self.st.run("INSERT OR IGNORE INTO content_evidence(run,origin,kind,video_key,url,matched,text,sha,created) VALUES(?,?,?,?,?,?,?,?,?)",
                        (rid, origin, kind, key, url, matched, text, hashlib.sha256(text.encode()).hexdigest()[:16], time.time()))

    # ---- nhìn trạng thái Chrome rồi đẩy bước ----
    def jobs(self, rid):
        return self.st.rows("SELECT id,platform,source,url,status,note FROM jobs WHERE run_id=? ORDER BY id", (rid,))

    def tick(self, r, force=False):
        """Trang tự cập nhật, nút bấm và AI có thể gọi cùng lúc: xếp hàng và đọc lại trạng thái để không bước nào bị kéo lùi."""
        if r["stage"] not in CHROME:
            return r
        with self._step:
            return self._tick(self.get(r["id"]), force)

    def _tick(self, r, force):
        if r["stage"] not in CHROME:
            return r
        js = self.jobs(r["id"])
        for j in js:                                 # nền tảng đang nghỉ (đòi đăng nhập, bị chặn) thì không nằm chờ nó
            if j["status"] == "waiting" and self.st.paused_until(j["platform"]):
                j["status"], j["note"] = "failed", "nền tảng đang nghỉ vì đòi đăng nhập, xác minh hoặc báo hạn chế. Mở Chrome kiểm tra rồi làm lượt mới"
                self.st.run("UPDATE jobs SET status='failed', note=?, finished=? WHERE id=? AND status='waiting'", (j["note"], time.time(), j["id"]))
        left = [j for j in js if j["status"] in ("waiting", "running")]
        if left and not force:
            return r
        if left:
            self.st.run("UPDATE jobs SET status='cancelled', note='Chủ chọn dùng phần đã có' WHERE run_id=? AND status IN ('waiting','running')", (r["id"],))
        if r["stage"] == "search":
            ok = bool(self.candidates(r["id"]))
            self.set(r["id"], stage="pick" if ok else "error", claimed=0, wakes=0,
                     note="" if ok else "Không thu thập được video nào. Đây là lỗi tìm nguồn, chưa nói gì về sản phẩm. "
                     + "; ".join(sorted({f"{j['platform']}: {j['note'] or j['status']}" for j in js if j["status"] != "done"}))[:300])
        elif r["stage"] == "deep" and not force and self.read_channels(r):
            self.set(r["id"], stage="base", wakes=0)
        else:
            self.gather(r)
            self.set(r["id"], stage="rank", claimed=0, wakes=0, note="")
        return self.get(r["id"])

    def candidates(self, rid):
        """Video thấy khi tìm. Video chỉ thấy lúc đọc cả kênh thì không tính là ứng viên."""
        by, skip = {}, {j["id"] for j in self.jobs(rid) if j["source"].startswith("[kênh] ")}
        for o in self.st.rows("SELECT * FROM observations WHERE run_id=? ORDER BY observed_at,id", (rid,)):
            url = sources.video_key(o["url"])[1]
            if url and o["job_id"] not in skip:
                v = by.setdefault(o["video_key"], {"key": o["video_key"], "url": url, "title": "", "platform": o["platform"], "obs": []})
                v["title"] = o["title"] if len(o["title"]) > len(v["title"]) else v["title"]
                v["obs"].append(o)
        return by

    def shortlist(self, r, n=12):
        """Video YouTube đáng đọc lời thoại trước khi AI chọn: tiêu đề có quá nửa số chữ của tên sản phẩm, xem nhiều hoặc lên nhanh."""
        words = set(re.findall(r"\w+", _plain(r["product"])))
        def fit(v):
            return len(words & set(re.findall(r"\w+", _plain(v["title"])))) * 2 >= len(words)
        pool = [v for v in self.candidates(r["id"]).values() if v["platform"] == "youtube" and fit(v)]
        rows = [(v, self.numbers(v["obs"])) for v in pool]
        rows.sort(key=lambda x: -(x[1]["views"] or 0))
        def priority(pair):
            v, stats=pair
            m=self.measure(v,r)
            return -(m.get("recent_per_hour") * 24 if m.get("recent_per_hour") is not None else stats.get("views_per_day") or 0)
        fresh = sorted(rows[n - 5:], key=priority)[:5]       # chừa năm chỗ cho video mới lên nhanh
        big, order = rows[:n - 5], []
        while big or fresh:                          # xen kẽ: YouTube trả lời chậm mà hết giờ thì phần đã đọc vẫn đủ cả hai loại
            order += [q.pop(0)[0] for q in (big, fresh) if q]
        return order

    def picks(self, r):
        return json.loads(r["picks"] or "[]")

    def channel(self, p):
        """Trang liệt kê video cùng dạng của kênh đăng video này, '' khi không biết kênh."""
        obs = self.st.rows("SELECT channel,form FROM observations WHERE video_key=? ORDER BY id DESC", (p["key"],))
        ch = next((o["channel"] for o in obs if o["channel"]), "")
        if not ch or p["platform"] == "tiktok":
            return ch
        return ch + ("/shorts" if any(o["form"] == "short" for o in obs) else "/videos")

    def usual(self, channel: str, key: str, age=None):
        """(lượt xem thường của kênh, số video đã so). Trung vị của lần đọc kênh gần nhất, không tính chính video đang xét.
        Biết tuổi video thì bỏ những video vừa đăng, chưa kịp có người xem, để không thổi phồng độ vượt trội."""
        job = self.st.one("SELECT id FROM jobs WHERE url=? AND origin='huong' AND status='done' AND finished>? ORDER BY id DESC LIMIT 1", (channel, time.time() - REUSE_S)) if channel else None
        rows = self.st.rows("SELECT views,posted_at,observed_at FROM observations WHERE job_id=? AND video_key<>? AND views IS NOT NULL", (job["id"], key)) if job else []
        young = min(7, (age or 0) / 2) * 86400
        ripe = [o for o in rows if not o["posted_at"] or o["observed_at"] - o["posted_at"] >= young]
        seen = [o["views"] for o in (ripe if len(ripe) >= 5 else rows)]
        return (statistics.median(seen) if len(seen) >= 5 else 0), len(seen)

    def read_channels(self, r) -> int:
        todo = {self.channel(p): p["platform"] for p in self.picks(r)}
        todo = {url: platform for url, platform in todo.items() if url and not self.usual(url, "")[1]}
        for url, platform in todo.items():
            self._job(r["id"], r["product"], platform, "[kênh] " + url, url, 0, 30)
        return len(todo)

    @staticmethod
    def numbers(obs) -> dict:
        out = {k: next((x[k] for x in reversed(obs) if x[k] is not None), None) for k in store_mod.COUNTERS}
        at = next((x["posted_at"] for x in obs if x["posted_at"]), None)
        days = (time.time() - at) / 86400 if at else None
        return {**out, "age_days": round(days) if at else None, "views_per_day": round(out["views"] / max(days, 1)) if at and out["views"] is not None else None}

    def measure(self, p, r=None) -> dict:
        obs = self.st.rows("SELECT * FROM observations WHERE video_key=? ORDER BY observed_at,id", (p["key"],))
        out = self.numbers(obs)
        speed = store_mod.growth(obs)
        gaps = speed.get("intervals", [])
        out.update(recent_per_hour=gaps[-1].get("per_hour") if gaps else None,
                   speed_vs_previous=speed.get("speed_vs_previous"),channel_id=re.sub(r"/(?:videos|shorts)$","",self.channel(p)))
        mid, n = self.usual(self.channel(p), p["key"], out["age_days"])
        names = sorted({o["title"] for o in obs if o["title"]}, key=len)
        title = next((t for t in names if len(t) >= 15 and names[-1].startswith(t)), names[-1] if names else "")      # trang chi tiết dính cả phần mô tả
        full = max(obs, key=lambda x: x["read_comments"] or 0, default=None)
        return {**out, "title": title, "lift": round(out["views"] / mid, 1) if mid and out["views"] is not None else None,
                "channel_usual": round(mid) if mid else None, "compared_with": n if mid else 0,
                "read_comments": full["read_comments"] or 0 if full else 0, "want_buy": full["want_buy"] or 0 if full else 0}

    def videos(self, r) -> dict:
        return {p["key"]: {**p, **self.measure(p,r)} for p in self.picks(r)}

    def gather(self, r):
        """Gom bằng chứng của các video đã chọn từ lịch sử quan sát. Lời thoại đọc ở bước chọn được gán đúng nhãn hàng."""
        for p in self.picks(r):
            obs = self.st.rows("SELECT * FROM observations WHERE video_key=? ORDER BY observed_at DESC,id DESC LIMIT 20", (p["key"],))
            self.add_evidence(r["id"], "hub", "caption", p["key"], p["url"], p["match"], max((o["title"] for o in obs), key=len, default=""))
            said = next((json.loads(o["questions"]) for o in obs if o["questions"] not in ("", "[]")), [])
            self.add_evidence(r["id"], "hub", "comments", p["key"], p["url"], p["match"], "\n".join(said))
            self.st.run("UPDATE content_evidence SET matched=? WHERE run=? AND video_key=? AND origin<>'avi'", (p["match"], r["id"], p["key"]))

    def evidence(self, rid, keys=None):
        return {str(e["id"]): e for e in self.st.rows("SELECT * FROM content_evidence WHERE run=? ORDER BY id", (rid,)) if keys is None or not e["video_key"] or e["video_key"] in keys}

    def latest(self, rid, direction=""):
        b = self.st.one("SELECT * FROM content_scripts WHERE run=? AND (?='' OR direction=?) ORDER BY version DESC LIMIT 1", (rid, direction, direction))
        return {**b, "body": json.loads(b["body"]), "checks": json.loads(b["checks"])} if b else None

    def plan(self, r):
        return json.loads(r["plan"] or "{}")

    def direction(self, r, did=None):
        return next((d for d in self.plan(r).get("directions", []) if d["id"] == (did or r["chosen"])), None)

    # ---- nhận việc: mỗi bước chỉ một lượt AI làm ----
    def claim(self, rid, step) -> bool:
        now = time.time()
        return bool(self.st.run("UPDATE content_runs SET claimed=?, wake='', wake_at=0, note='', ai_runs=ai_runs+1 WHERE id=? AND stage=? AND claimed<?",
                                (now, rid, step, now - LEASE_S)))

    def need(self, r):
        return r["stage"] if r["stage"] in AI_STEPS and r["claimed"] < time.time() - LEASE_S else ""

    # ---- AI nộp kết quả từng bước ----
    def pick(self, r, picks, more):
        pool, out = self.candidates(r["id"]), {}
        for p in picks if isinstance(picks, list) else []:
            key = str((p.get("key") if isinstance(p, dict) else p) or "")
            v = pool.get(key)
            if not v:
                return f"ERROR: không có ứng viên {key[:60]}"
            if not isinstance(p, dict) or p.get("match") not in MATCH or not _line(p.get("why"), 1):
                return f"ERROR: {key}: cần match ({', '.join(MATCH)}) và why. Video không nói về loại hàng này thì đừng chọn"
            if p["match"] == "exact" and not r["sku"]:
                return "ERROR: chưa có mã hàng nên chưa thể gọi là đúng mẫu, dùng same_type"
            out[key] = {"key": key, "url": v["url"], "platform": v["platform"], "match": p["match"], "why": _line(p["why"], 200)}
        if len(out) > MAX_DEEP:
            return f"ERROR: tối đa {MAX_DEEP} video"
        todo = [(str(q.get("platform")), _line(q.get("query"), 100)) for q in (more or []) if isinstance(q, dict)][:2]
        if any(p not in ("tiktok", "youtube") or not q for p, q in todo):
            return "ERROR: more cần platform tiktok hoặc youtube và query"
        if todo and not any(j["source"].startswith("[thêm] ") for j in self.jobs(r["id"])):
            self.search(r["id"], r["product"], todo, "[thêm] ")          # tìm thêm đúng một vòng rồi chọn lại trên tập đầy đủ hơn
            self.set(r["id"], stage="search", claimed=0, wakes=0)
            return {"ok": True, "searching_more": len(todo)}
        if not out:
            return "ERROR: cần ít nhất một video trong picks. Chưa có video đúng loại hàng thì dùng more để tìm thêm" + ("" if not todo else " (đã tìm thêm một vòng rồi)")
        queued = 0
        for v in out.values():
            if not self.st.one("SELECT 1 FROM observations WHERE video_key=? AND source_view='detail' AND comments_state IN ('read','none') AND observed_at>?",
                               (v["key"], time.time() - REUSE_S)):      # đã đọc kỹ trong 7 ngày thì dùng lại
                self._job(r["id"], r["product"], v["platform"], v["url"], v["url"], 40, 1)
                queued += 1
        self.set(r["id"], picks=json.dumps(list(out.values()), ensure_ascii=False), stage="deep", claimed=0, wakes=0)
        return {"ok": True, "chosen": len(out), "chrome_jobs": queued}

    def rank(self, r, raw):
        plan, err = check_plan(raw, self.evidence(r["id"]), self.videos(r))
        if err:
            return "ERROR: chưa đạt, sửa rồi gọi lại op=rank:\n- " + "\n- ".join(err[:12])
        self.set(r["id"], plan=json.dumps(plan, ensure_ascii=False), stage="stopped" if plan["decision"] == "stop" else "choose", claimed=0, wakes=0, finished=time.time())
        return {"ok": True, "directions": [f"{d['id']}: {d['name']} ({LEVEL[d['level']]})" for d in plan["directions"]]}

    def choose(self, r, did):
        """Chủ chọn hướng. Hướng đã có kịch bản thì viết bản mới."""
        if r["stage"] not in ("choose", "done", "fix") or not self.direction(r, str(did)):
            raise ValueError("chưa chọn được hướng này")
        self.set(r["id"], chosen=str(did), stage="script", claimed=0, wakes=0, wake="", wake_at=0, note="")

    def script(self, r, raw, pages):
        body, err = check_script(raw, self.evidence(r["id"]), pages, bool(r["sku"]))
        if err:
            return "ERROR: kịch bản chưa đạt, sửa rồi gọi lại op=script:\n- " + "\n- ".join(err[:14])
        return {"ok": True, "version": self._save(r, body, "ai"), "seconds": round(sum(s["seconds"] for s in body["scenes"]) + seconds(body["hooks"][0]["text"]))}

    def _save(self, r, body, author):
        v = (self.st.one("SELECT MAX(version) v FROM content_scripts WHERE run=?", (r["id"],))["v"] or 0) + 1
        self.st.run("INSERT INTO content_scripts(run,version,direction,created,author,body) VALUES(?,?,?,?,?,?)",
                    (r["id"], v, r["chosen"], time.time(), author, json.dumps(body, ensure_ascii=False)))
        self.set(r["id"], stage="check", claimed=0, wakes=0, note="")
        return v

    def check(self, r, version, items):
        b = self.latest(r["id"])
        if not b or b["version"] != version:
            return "ERROR: kịch bản đã có phiên bản khác, gọi lại op=next"
        need, got = parts(b["body"]), {}
        for i in items if isinstance(items, list) else []:
            if isinstance(i, dict) and i.get("id") in need:
                was, v, why, new = need[i["id"]], i.get("verdict"), _line(i.get("reason"), 400), _line(i.get("replace"), 900)
                if v not in ("ok", "narrow", "reject") or (v != "ok" and not why):
                    return f"ERROR: {i['id']}: verdict là ok, narrow hoặc reject; khác ok thì cần reason"
                if v == "narrow" and (not new or len(new) > len(was) * 1.6 + 40):
                    return f"ERROR: {i['id']}: narrow cần replace là câu hẹp hơn, không viết thêm nội dung mới"
                if v == "narrow" and RISKY.search(new):
                    return f"ERROR: {i['id']}: câu thay thế vẫn còn lời hứa tuyệt đối"
                if v == "narrow" and set(re.findall(r"\d+", new)) - set(re.findall(r"\d+", was)):
                    return f"ERROR: {i['id']}: câu thay thế có con số mới"
                if v == "ok" and RISKY.search(was) and not why:
                    return f"ERROR: {i['id']} có từ dễ thành lời hứa quá mức ('{RISKY.search(was)[0]}'). Muốn giữ ok thì nêu reason"
                got[i["id"]] = {"verdict": v, "reason": why, **({"replace": new, "before": was} if v == "narrow" else {"before": was} if v == "reject" else {})}
        left = [k for k in need if k not in got]
        if left:
            return "ERROR: chưa có ý kiến cho: " + ", ".join(left)
        body, ok, block = apply_checks(b["body"], got)
        self.st.run("UPDATE content_scripts SET body=?, checks=?, passed=? WHERE run=? AND version=?",
                    (json.dumps(body, ensure_ascii=False), json.dumps(got, ensure_ascii=False), int(ok), r["id"], version))
        self.set(r["id"], stage="done" if ok else "fix", claimed=0, finished=time.time(), note="" if ok else "Người kiểm chặn: " + "; ".join(block)[:400])
        return {"ok": True, "passed": ok, "blocked_by": [] if ok else block}

    # ---- phần của chủ ----
    def seal(self, r, b) -> str:
        """Dấu của đúng nội dung được duyệt: đổi câu, hình hay mã hàng thì dấu cũ hết hiệu lực."""
        return hashlib.sha256(json.dumps([b["version"], b["body"], r["sku"], r["variant"]], ensure_ascii=False, sort_keys=True).encode()).hexdigest()

    def view(self, r) -> dict:
        r = self.tick(r)
        plan, vids, ev, js = self.plan(r), self.videos(r), self.evidence(r["id"]), self.jobs(r["id"])
        out = {**{k: r[k] for k in ("id", "product", "sku", "variant", "ref_jp", "stage", "note", "ai_runs", "rating", "rating_note", "chosen", "wake")},
               "need": self.need(r), "working": r["stage"] in AI_STEPS and not self.need(r), "jobs": len(js),
               "waiting_jobs": sum(j["status"] in ("waiting", "running") for j in js), "failed": sorted({f"{j['platform']}: {j['note']}" for j in js if j["status"] == "failed"}),
               "sources": {KIND[k]: n for k in KIND if (n := sum(e["kind"] == k for e in ev.values()))},
               "decision": plan.get("decision", ""), "why": plan.get("why", ""), "missing": plan.get("missing", ""), "rejected": plan.get("rejected", []),
               "videos": [{**v, "match_text": MATCH[v["match"]]} for v in vids.values()], "directions": []}
        for d in plan.get("directions", []):
            b = self.latest(r["id"], d["id"])
            s = {"version": b["version"], "author": b["author"], "body": b["body"], "checks": b["checks"], "passed": bool(b["passed"]),
                 "approved": b["approved_sha"] == self.seal(r, b), "expired": bool(b["approved_sha"]) and b["approved_sha"] != self.seal(r, b),
                 "seconds": round(sum(x["seconds"] for x in b["body"]["scenes"]) + max(seconds(h["text"]) for h in b["body"]["hooks"]))} if b else None
            out["directions"].append({**d, "level_text": LEVEL[d["level"]], "script": s})
        out["question"], out["lessons"] = self.question(r["id"]), self.lessons(r)
        out["bindings"]=self.st.rows("SELECT url,version,direction,hook,published FROM published_posts WHERE run=? ORDER BY published DESC LIMIT 50",(r["id"],))
        out["versions"] = self.st.rows("SELECT version,direction FROM content_scripts WHERE run=? AND passed=1 ORDER BY version DESC",(r["id"],))
        out["results"] = [{**x, "per_hour": round((x["commission"]-(x["cost"] or 0)) / x["hours"]) if x["commission"] is not None and x["cost"] is not None and x["hours"] else None}
                          for x in self.st.rows("SELECT x.*,w.period,w.cost,w.confirmed FROM content_results x LEFT JOIN result_windows w ON w.result=x.id WHERE x.run=? ORDER BY x.id DESC", (r["id"],))]
        return out

    def lessons(self, r):
        """Bài học cùng Brain. Đúng sản phẩm rồi đúng câu hỏi đứng trước, phần còn lại giữ và ghi nhãn. Hai dự án khác nhau không đọc của nhau."""
        # Read membership and observations in one snapshot. Rank before LIMIT so
        # unrelated questions cannot evict the relevant lesson from the sample.
        with self.st.db() as db:
            db.execute("BEGIN")
            has_links = db.execute(
                "SELECT 1 FROM sqlite_master WHERE type='table' AND name='vh_sources'"
            ).fetchone()
            scope = "NULL"
            if has_links:
                scope = "(SELECT project FROM vh_sources s WHERE s.kind='content' AND s.ref=r.id LIMIT 1)"
            ask = "(SELECT question FROM content_asks WHERE run=r.id)"
            spec = "COALESCE((SELECT text FROM content_evidence WHERE kind='spec' AND run=r.id ORDER BY id DESC LIMIT 1),'') spec"
            db.create_function("mh_question", 1, lambda s: _line(s, 200).casefold())
            me = db.execute(
                f"SELECT r.*,{spec},{scope} project_id,mh_question({ask}) ask FROM content_runs r WHERE r.id=? AND r.brain=?",
                (r["id"], r["brain"]),
            ).fetchone()
            if not me:
                return []
            # Lượt mới luôn chưa gắn dự án, nên chỉ chặn khi cả hai đã gắn vào hai dự án khác nhau.
            db.create_function("mh_plain", 1, _plain)
            where = f"r.brain=? AND ({scope} IS NULL OR ? IS NULL OR {scope}=?)"
            order = f"mh_plain(r.product)=? DESC,mh_question({ask})=? DESC"
            args = (r["brain"], me["project_id"], me["project_id"], _plain(me["product"]), me["ask"])
            spec += f",mh_question({ask}) ask,{ask} question"
            rated = db.execute(
                f"SELECT r.*,{spec} FROM content_runs r WHERE {where} AND r.rating<>'' ORDER BY {order},r.finished DESC LIMIT 60",
                args,
            ).fetchall()
            done = db.execute(
                f"SELECT x.*,w.period,w.cost,r.product,r.sku,r.variant,{spec} FROM content_results x JOIN result_windows w ON w.result=x.id "
                f"JOIN content_runs r ON x.run=r.id WHERE {where} AND w.confirmed=1 ORDER BY {order},w.period DESC,x.id DESC LIMIT 200",
                args,
            ).fetchall()

        def near(x):
            same = _plain(x["product"]) == _plain(me["product"])
            if same and (x["sku"], x["variant"], x["spec"]) == (
                me["sku"],
                me["variant"],
                me["spec"],
            ):
                return 0
            return 1 if same or (me["sku"] and x["sku"] == me["sku"]) else 2

        def label(x, k):
            return (
                "",
                "[Cùng sản phẩm, khác mã hoặc thông số] ",
                f"[Từ sản phẩm khác: {x['product']}] ",
            )[k] + (
                ""
                if x["ask"] == me["ask"]
                else f"[Khi trả lời câu khác: {store_mod.redact(x['question'], 80)}] "
                if x["ask"]
                else "[Không gắn câu hỏi] "
            )

        out, seen, count = [], set(), {}
        for k in (0, 1, 2):
            for x in [x for x in rated if near(x) == k][: (4, 2, 2)[k]]:
                out.append(
                    label(x, k)
                    + ("Dùng được" if x["rating"] == "good" else "Chưa đạt")
                    + " · "
                    + x["rating_note"]
                )
            for x in done:  # một bài đăng chỉ lấy lần đo dài ngày nhất
                key = x["url"] or (x["run"], x["version"], x["hook"])
                if near(x) != k or key in seen or count.get(k, 0) >= (6, 3, 3)[k]:
                    continue
                seen.add(key)
                count[k] = count.get(k, 0) + 1
                net = (
                    (x["commission"] - (x["cost"] or 0)) / x["hours"]
                    if x["commission"] is not None
                    and x["cost"] is not None
                    and x["hours"]
                    else None
                )
                out.append(
                    label(x, k)
                    + f"{x['direction']} · bản {x['version']} · {x['period']} ngày · {x['hook']} · xem {x['views']}, nhấp {x['clicks']}, đơn {x['orders']}, ròng/giờ {round(net) if net is not None else 'chưa biết'}"
                )
        return out

    # ---- sau khi đăng: tới kỳ thì nhắc, số đã nhập một lần thì nơi khác lấy lại ----

    def question(self, rid) -> str:
        return (self.st.one("SELECT question FROM content_asks WHERE run=?", (rid,)) or {}).get("question", "")

    def due(self, brain) -> list:
        """Bài đã gắn, tới mốc 7 hoặc 30 ngày mà chưa có số. Quá lâu thì thôi nhắc."""
        out, now = [], time.time()
        for p in self.st.rows("SELECT p.run,p.url,p.version,p.direction,p.hook,p.published,r.product,(SELECT MAX(w.period) FROM content_results x JOIN result_windows w ON w.result=x.id "
                              "WHERE x.run=p.run AND x.url=p.url) got FROM published_posts p JOIN content_runs r ON r.id=p.run WHERE p.brain=? AND p.published BETWEEN ? AND ? "
                              "ORDER BY p.published LIMIT 60", (brain, now - 60 * 86400, now - 7 * 86400)):
            step = 30 if now - p["published"] >= 30 * 86400 else 7
            if (p.pop("got") or 0) < step:
                out.append({**p, "period": step})
        return out

    def posts(self, brain) -> list:
        """One menu entry per URL, with each available window kept separate."""
        rows = self.st.rows(
            """WITH recent AS (
                SELECT x.url, MAX(x.noted) AS latest
                FROM content_results x JOIN content_runs r ON r.id=x.run
                JOIN result_windows w ON w.result=x.id
                WHERE r.brain=? GROUP BY x.url ORDER BY latest DESC, x.url LIMIT 30
            )
            SELECT x.id,x.run,x.version,x.hook,x.url,x.views,x.clicks,x.orders,
                   x.commission,x.hours,x.noted,w.period,w.cost,w.confirmed,r.product
            FROM content_results x JOIN result_windows w ON w.result=x.id
            JOIN content_runs r ON r.id=x.run JOIN recent ON recent.url=x.url
            JOIN published_posts p ON p.run=x.run AND p.url=x.url
                AND p.brain=r.brain AND p.version=x.version
            WHERE r.brain=? ORDER BY recent.latest DESC,x.url,w.period DESC,x.id DESC""",
            (brain, brain),
        )
        posts = {}
        for row in rows:
            entry = posts.setdefault(row["url"], dict(row, windows=[]))
            entry["windows"].append(row)
        return list(posts.values())

    def edit(self, r, changes: dict):
        """Chủ sửa câu: ra phiên bản mới và phải kiểm lại, phiên bản cũ giữ nguyên."""
        b = self.latest(r["id"], r["chosen"])
        if not b or r["stage"] not in ("done", "fix"):
            raise ValueError("kịch bản này chưa sửa được")
        body, n = b["body"], 0
        for x, key, name in [(h, "text", h["id"]) for h in body["hooks"]] + [(s, k, f"{s['id']}.{k}") for s in body["scenes"] for k in ("voice", "visual")]:
            new = _line(changes.get(name), 500)
            if new and new != x[key]:
                x[key], n = new, n + 1
        if not n:
            raise ValueError("chưa có câu nào thay đổi")
        for s in body["scenes"]:
            s["seconds"] = seconds(s["voice"])
        self._save(r, body, "chu")

    def act(self, r, act, b):
        """Thao tác của chủ trên trang."""
        if act == "content_force":
            self.tick(r, force=True)
        elif act == "content_cancel":
            self.st.run("UPDATE jobs SET status='cancelled' WHERE run_id=? AND status='waiting'", (r["id"],))
            self.set(r["id"], stage="cancelled", wake="")
        elif act == "content_choose":
            self.choose(r, b.get("direction"))
        elif act == "content_retry":                 # AI hỏng giữa chừng: trả lại lượt. Bị chặn: viết lại
            if r["stage"] == "fix":
                self.set(r["id"], stage="script", claimed=0, wakes=0)
            elif r["stage"] in AI_STEPS:
                self.set(r["id"], claimed=0, wake="", wake_at=0, wakes=0)
        elif act == "content_edit":
            self.edit(r, b.get("changes") if isinstance(b.get("changes"), dict) else {})
        elif act == "content_sku":
            self.set(r["id"], sku=_line(b.get("sku"), 80), variant=_line(b.get("variant"), 120))
            self.add_evidence(r["id"], "owner", "spec", "", "", "exact", str(b.get("spec") or "").strip()[:3000])
        elif act == "content_approve":
            v = self.latest(r["id"], str(b.get("direction") or ""))
            if not v or not v["passed"] or v["version"] != b.get("version"):
                raise ValueError("chỉ duyệt được đúng phiên bản đang xem và đã qua kiểm chứng")
            self.st.run("UPDATE content_scripts SET approved_sha=? WHERE run=? AND version=?", (self.seal(r, v), r["id"], v["version"]))
        elif act == "content_rate":
            if b.get("rating") not in ("good", "bad"):
                raise ValueError("chọn dùng được hoặc không dùng được")
            self.set(r["id"], rating=b["rating"], rating_note=_line(b.get("note"), 400))
        elif act in ("content_result","content_bind"):
            direction = str(b.get("direction") or "")
            version = str(b.get("version") or "")
            if not version.isdigit() or len(version)>8:
                raise ValueError("Hãy chọn phiên bản đã đăng.")
            v = self.st.one("SELECT * FROM content_scripts WHERE run=? AND version=? AND direction=? AND passed=1",(r["id"],int(version),direction))
            if not v:
                raise ValueError("Phiên bản không thuộc hướng này hoặc chưa qua kiểm tra.")
            def number(key):
                raw = b.get(key)
                if raw is None or raw == "":
                    return None
                integer=key in ("views","clicks","orders","period")
                if not re.fullmatch(r"\d{1,12}" if integer else r"\d{1,12}(?:\.\d{1,6})?",str(raw)):
                    raise ValueError("Kiểm tra lại số liệu và số chữ số thập phân.")
                return int(raw) if integer else float(raw)
            nums=[number(k) for k in ("views","clicks","orders","commission","hours")]
            period=number("period")
            if act=="content_result" and period not in (1,7,14,30):
                raise ValueError("Chọn mốc 1, 7, 14 hoặc 30 ngày.")
            url = str(b.get("url") or "").strip()[:500]
            if not sources.platform_of(url) or sources.is_channel(url) or not re.match(r"https?://[^/]+/[^?#]+",url) or (act=="content_result" and not any(x is not None for x in nums)):
                raise ValueError("Cần link bài đã đăng và ít nhất một số đo.")
            key,canonical=sources.video_key(url)
            url = canonical or url
            published=number("published")
            if published is not None and not 0<published<=time.time():
                raise ValueError("Kiểm tra thời điểm đăng.")
            if published is None:
                raise ValueError("Cần thời điểm đăng.")
            hook = next((h["text"] for h in json.loads(v["body"])["hooks"] if h["id"] == b.get("hook")), "")
            if not hook:
                raise ValueError("Không có mở đầu này trong phiên bản đã chọn.")
            with self.st.db() as db:
                db.execute("BEGIN IMMEDIATE")
                old=db.execute("SELECT x.*,w.period FROM content_results x LEFT JOIN result_windows w ON w.result=x.id WHERE x.url=? AND x.run IN (SELECT id FROM content_runs WHERE brain=?)",(url,r["brain"])).fetchall()
                if any(x["run"]!=r["id"] or x["version"]!=v["version"] or (hook and x["hook"] and x["hook"]!=hook) for x in old):
                    raise ValueError("Bài này đã gắn với một phiên bản hoặc mở đầu khác.")
                binding=db.execute("SELECT * FROM published_posts WHERE brain=? AND post_key=?",(r["brain"],key)).fetchone()
                if binding:
                    if (binding["run"],binding["version"],binding["hook"])!=(r["id"],v["version"],b.get("hook")):
                        raise ValueError("Đường dẫn đã gắn với kịch bản khác.")
                    if published and abs(published-binding["published"])>=60:
                        raise ValueError("Thời điểm đăng khác lần đã ghi. Chọn lại bài đã gắn.")
                    published=binding["published"]
                    url=binding["url"]
                elif published:
                    db.execute("INSERT INTO published_posts VALUES(?,?,?,?,?,?,?,?)",(r["brain"],key,url,r["id"],v["version"],direction,b["hook"],published))
                if act=="content_bind":
                    return
                if published and time.time()<published+period*86400:
                    raise ValueError("Bài chưa đủ tuổi cho kỳ đo đã chọn.")
                existing=db.execute("SELECT x.id,w.confirmed FROM content_results x JOIN result_windows w ON x.id=w.result WHERE x.run=? AND x.url=? AND w.period=?",(r["id"],url,period)).fetchone()
                if existing and not existing["confirmed"] and b.get("confirmed") in (True,"on"):
                    # Reconcile a provisional reading without creating a second observation.
                    db.execute("UPDATE content_results SET noted=?,views=COALESCE(?,views),clicks=COALESCE(?,clicks),orders=COALESCE(?,orders),commission=COALESCE(?,commission),hours=COALESCE(?,hours) WHERE id=?",(time.time(),*nums,existing["id"]))
                    db.execute("UPDATE result_windows SET confirmed=1,cost=COALESCE(?,cost) WHERE result=?",(number("cost"),existing["id"]))
                    return
                if existing or any(x["period"]==period for x in old):
                    raise ValueError("Đã ghi mốc này cho bài đăng.")
                idx=db.execute("INSERT INTO content_results(run,version,direction,hook,url,noted,views,clicks,orders,commission,hours) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                               (r["id"],v["version"],(self.direction(r,direction) or {}).get("name",""),hook,url,time.time(),*nums)).lastrowid
                db.execute("INSERT INTO result_windows VALUES(?,?,?,?)",(idx,period,number("cost") or 0,int(b.get("confirmed") in (True,"on"))))
        else:
            raise ValueError("không rõ thao tác")
