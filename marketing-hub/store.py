"""Kho dữ liệu của Marketing Hub: một file SQLite trong thư mục state riêng của plugin (không nằm trong Brain)."""
from __future__ import annotations

import hashlib
import json
import re
import secrets
import statistics
import sqlite3
import threading
import time
from datetime import datetime
from contextlib import contextmanager, suppress
from pathlib import Path

def linked_post(db, form, brain, days):
    """Validate a linked reading inside the transaction that records the outcome."""
    ref = form.get("post_result")
    if ref in ("", None):
        return None  # Manual entry, including older clients.
    if not re.fullmatch(r"[1-9][0-9]{0,18}", str(ref)):
        raise ValueError("Mã kết quả bài đăng không hợp lệ.")
    row = db.execute(
        """SELECT x.*, w.cost, w.period
           FROM content_results x JOIN result_windows w ON w.result=x.id
           JOIN content_runs r ON r.id=x.run JOIN published_posts p
           ON p.run=x.run AND p.url=x.url AND p.version=x.version AND p.brain=r.brain
           WHERE r.brain=? AND x.id=? AND w.period=? AND w.confirmed=1""",
        (brain, str(ref), days),
    ).fetchone()
    if not row:
        raise ValueError("Chọn bài đã đối soát, đúng Brain và đúng kỳ đo.")
    return row


def check_post_values(expected, **actual):
    if any(expected[k] is None or expected[k] != value for k, value in actual.items()):
        raise ValueError("Thiếu số hoặc số không khớp bài đăng. Chọn lại bài hoặc tự nhập.")


CODE_ALPHABET = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
CODE_TTL_S = 600
CODE_MAX_FAILS = 5
JOB_LEASE_S = 900          # việc đã giao cho Chrome mà quá lâu không có kết quả thì xếp lại
JOB_MAX_ATTEMPTS = 3
PAUSE_S = 24 * 3600        # nền tảng báo hạn chế hoặc đòi đăng nhập lại: nghỉ 24 giờ
DEFAULTS = {"daily": 30, "hour_from": 0, "hour_to": 24, "mirror": "", "repo": "", "daily_posts": 10, "daily_replies": 30, "daily_friends": 10,
            "daily_reacts": 20, "daily_messages": 30, "auto_watch": True, "brain": "", "research_dir": "", "voice": "", "avi": False}   # daily: số nguồn mỗi ngày trên mỗi nền tảng
# Loại nick: (tỷ lệ ngày đầu, số ngày tăng dần tới đủ hạn mức). Nick mới hoặc bỏ lâu mà hoạt động dồn dập thì dễ bị khoá.
RAMP = {"new": (0.25, 14), "sleep": (0.4, 10)}
# Loại việc làm lần lượt trên Chrome dùng chung hạn mức nào trong phần cài đặt.
LIMIT = {"post": "daily_posts", "comment": "daily_posts", "reply": "daily_replies", "friend": "daily_friends", "react": "daily_reacts", "message": "daily_messages"}
MSG_EXT = (1, 11)              # extension từ bản này mới biết đọc tin nhắn và điền câu trả lời vào Messenger
MSG_DEFAULTS = {"on": False, "scope": "all", "every": 0.5, "from": 7, "to": 22, "most": 3}    # every: giờ; most: số câu trả lời mỗi người mỗi ngày
# Cột thêm từ 1.1.0: máy đã cài 1.0.0 được thêm cột, giữ nguyên dữ liệu.
ADDED = (("jobs", "run_at", "REAL DEFAULT 0"), ("jobs", "repeat_h", "INTEGER DEFAULT 0"),
         ("jobs", "chrome", "TEXT DEFAULT ''"), ("group_tasks", "list_name", "TEXT DEFAULT ''"),
         # từ 1.2.0
         ("jobs", "kind", "TEXT DEFAULT 'viral'"), ("jobs", "origin", "TEXT DEFAULT 'chat'"),
         ("jobs", "days", "INTEGER DEFAULT 0"), ("jobs", "ai", "INTEGER DEFAULT 0"),
         ("jobs", "analysed", "INTEGER DEFAULT 0"), ("items", "lead", "TEXT DEFAULT ''"),
         ("items", "lead_status", "TEXT DEFAULT ''"), ("items", "lift", "REAL DEFAULT 0"), ("group_tasks", "due", "REAL DEFAULT 0"),
         ("group_tasks", "photos", "TEXT DEFAULT ''"),
         # từ 1.4.0
         ("group_tasks", "kind", "TEXT DEFAULT 'post'"), ("group_tasks", "brain", "TEXT DEFAULT ''"),
         ("group_tasks", "item", "INTEGER DEFAULT 0"), ("items", "author_url", "TEXT DEFAULT ''"),
         ("items", "lead_reply", "TEXT DEFAULT ''"),
         # từ 1.5.0
         ("jobs", "run_id", "TEXT DEFAULT ''"), ("jobs", "product", "TEXT DEFAULT ''"), ("jobs", "market", "TEXT DEFAULT ''"),
         ("items", "lift_basis", "TEXT DEFAULT ''"), ("items", "mixed", "INTEGER DEFAULT 0"), ("items", "posted_ts", "REAL"),
         ("items", "comments_state", "TEXT DEFAULT ''"),
         # từ 1.7.0
         ("observations", "channel", "TEXT DEFAULT ''"), ("observations", "form", "TEXT DEFAULT ''"),
         ("observations", "read_comments", "INTEGER DEFAULT 0"), ("observations", "want_buy", "INTEGER DEFAULT 0"),
         # từ 1.8.0
         ("jobs", "min_inter", "INTEGER DEFAULT 0"), ("items", "numbers_from", "TEXT DEFAULT ''"),
         ("items", "images_missing", "INTEGER DEFAULT 0"), ("items", "drive", "TEXT DEFAULT ''"),
         ("items", "drive_folder", "TEXT DEFAULT ''"), ("jobs", "after_ai", "INTEGER DEFAULT 0"),
         # từ 1.9.0
         ("group_tasks", "who", "TEXT DEFAULT ''"), ("group_tasks", "quote", "TEXT DEFAULT ''"), ("group_tasks", "ref", "TEXT DEFAULT ''"),
         ("group_tasks", "chrome", "TEXT DEFAULT ''"), ("group_tasks", "device", "INTEGER DEFAULT 0"), ("group_tasks", "post_url", "TEXT DEFAULT ''"),
         ("group_tasks", "likes", "INTEGER"), ("group_tasks", "comments", "INTEGER"), ("group_tasks", "shares", "INTEGER"),
         ("inbox", "chrome", "TEXT DEFAULT ''"), ("inbox", "who_url", "TEXT DEFAULT ''"), ("jobs", "until", "REAL DEFAULT 0"),
         ("jobs", "video", "INTEGER DEFAULT 0"), ("items", "video_src", "TEXT DEFAULT ''"), ("items", "video", "TEXT DEFAULT ''"), ("devices", "ext", "TEXT NOT NULL DEFAULT ''"), ("drafts", "brain", "TEXT DEFAULT ''"),
         # từ 1.11.0
         ("drafts", "follow", "TEXT DEFAULT '[]'"), ("drafts", "followed", "INTEGER DEFAULT 0"), ("group_tasks", "follow", "TEXT DEFAULT '[]'"))
COUNTERS = ("likes", "comments", "shares", "views")
JOB_COPY = ("platform", "source", "url", "read_max", "keep_top", "comments", "rule", "brain", "repeat_h", "chrome",
            "kind", "origin", "days", "run_id", "product", "market", "min_inter", "after_ai", "until", "video")
UNITS = (("giây|seconds?|secs?|s", 1), ("phút|minutes?|mins?|m", 60), ("giờ|hours?|hrs?|h", 3600),
         ("ngày|days?|d", 86400), ("tuần|weeks?|w", 604800), ("tháng|months?|mo", 2592000), ("năm|years?|y", 31536000))

SCHEMA = """
CREATE TABLE IF NOT EXISTS kv(k TEXT PRIMARY KEY, v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY, name TEXT, token_sha TEXT UNIQUE, created REAL, seen REAL);
CREATE TABLE IF NOT EXISTS jobs(
  id INTEGER PRIMARY KEY, created REAL, status TEXT, platform TEXT, source TEXT, url TEXT, read_max INTEGER,
  keep_top INTEGER, comments INTEGER, rule TEXT, brain TEXT, attempts INTEGER DEFAULT 0, leased REAL DEFAULT 0,
  device INTEGER, finished REAL, found INTEGER DEFAULT 0, kept INTEGER DEFAULT 0, note TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS items(
  id INTEGER PRIMARY KEY, platform TEXT, url TEXT UNIQUE, author TEXT, text TEXT, likes INTEGER, comments INTEGER,
  shares INTEGER, views INTEGER, score REAL, posted TEXT, images TEXT, comment_texts TEXT, job INTEGER, saved REAL,
  folder TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS items_score ON items(score DESC);
CREATE TABLE IF NOT EXISTS drafts(
  id INTEGER PRIMARY KEY, created REAL, status TEXT, page TEXT, message TEXT, link TEXT, photos TEXT, video TEXT,
  schedule_at TEXT, result TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS group_tasks(
  id INTEGER PRIMARY KEY, created REAL, status TEXT, group_url TEXT, message TEXT, link TEXT, done REAL);
CREATE TABLE IF NOT EXISTS inbox(
  comment_id TEXT PRIMARY KEY, post_id TEXT, post_url TEXT, post TEXT, who TEXT, message TEXT, posted TEXT,
  status TEXT DEFAULT 'new', reply TEXT DEFAULT '', ts REAL);
CREATE TABLE IF NOT EXISTS watched(post_id TEXT PRIMARY KEY, title TEXT, url TEXT, ts REAL);
CREATE TABLE IF NOT EXISTS observations(
  id INTEGER PRIMARY KEY, event_key TEXT UNIQUE NOT NULL, job_id INTEGER, run_id TEXT DEFAULT '', platform TEXT,
  video_key TEXT NOT NULL, url TEXT, observed_at REAL NOT NULL, posted_at REAL, posted_precision TEXT, source_view TEXT,
  likes INTEGER, comments INTEGER, shares INTEGER, views INTEGER, coverage TEXT, comments_state TEXT,
  title TEXT DEFAULT '', questions TEXT DEFAULT '[]');
CREATE INDEX IF NOT EXISTS observations_video ON observations(video_key, observed_at);
CREATE INDEX IF NOT EXISTS observations_run ON observations(run_id);
CREATE TABLE IF NOT EXISTS job_items(job INTEGER, item INTEGER, lift REAL, lift_basis TEXT, PRIMARY KEY(job, item));
CREATE TABLE IF NOT EXISTS job_exclusions(job INTEGER,item INTEGER,PRIMARY KEY(job,item));
CREATE TRIGGER IF NOT EXISTS item_cleanup AFTER DELETE ON items BEGIN
  DELETE FROM job_exclusions WHERE item=OLD.id;
  DELETE FROM job_items WHERE item=OLD.id;
END;
CREATE INDEX IF NOT EXISTS obs_job ON observations(job_id, video_key);
CREATE INDEX IF NOT EXISTS membership ON job_items(item,job);
CREATE TABLE IF NOT EXISTS chats(
  id INTEGER PRIMARY KEY, chrome TEXT, thread TEXT, path TEXT, who TEXT DEFAULT '', request INTEGER DEFAULT 0,
  history TEXT DEFAULT '[]', sig TEXT DEFAULT '', snip TEXT DEFAULT '', status TEXT, reply TEXT DEFAULT '', why TEXT DEFAULT '',
  trust INTEGER DEFAULT 0, ts REAL, UNIQUE(chrome, thread));
CREATE TABLE IF NOT EXISTS replies(comment_id TEXT PRIMARY KEY, status TEXT, message TEXT, ts REAL);
"""


def reach_of(it: dict):
    """Số tương tác của một bài để so với mức tối thiểu, None khi không đọc được. YouTube chỉ hiện lượt xem ở trang danh sách."""
    if it["platform"] == "youtube" and it["views"] is not None:
        return it["views"]
    known = [it[k] for k in ("likes", "comments", "shares") if it[k] is not None]
    return sum(known) if known else None


def lift_of(scores) -> list:
    """Mỗi bài mạnh gấp mấy lần bài thường (trung vị) của chính nguồn đó. Dưới 5 bài có điểm thì không đủ để nói."""
    known = [s for s in scores if s > 0]
    mid = statistics.median(known) if len(known) >= 5 else 0
    return [round(s / mid, 1) if mid else 0 for s in scores]


def annotate_lift(items, one_channel: bool) -> None:
    """Ghi vào từng bài: gấp mấy lần trung vị và so với cái gì. Chỉ gọi là cùng kênh khi thật sự cùng một kênh."""
    known = [i for i in items if i["score"] > 0]
    who = {(i.get("author") or "").strip().lower() for i in known}
    same = one_channel or (len(who) == 1 and "" not in who)
    for i, x in zip(items, lift_of([i["score"] for i in items])):
        i["lift"], i["lift_basis"] = x, (f"{'kenh' if same else 'mau'}:{len(known)}" if x else "")


def growth(rows) -> dict:
    """Tốc độ xem từ các lần đọc của một video (xếp theo thời gian). Chỉ nói điều số liệu cho phép, không gắn nhãn viral."""
    views = {}
    for r in rows:                                   # trang danh sách và trang chi tiết có thể đếm khác nhau: không trộn
        if r["views"] is not None:
            views.setdefault(r["source_view"], []).append(r)
    if not views:
        return {"state": "chưa đọc được lượt xem", "readings": 0}
    pts = max(views.values(), key=len)
    out = {"readings": len(pts), "source_view": pts[0]["source_view"], "views": pts[-1]["views"]}
    age = (pts[-1]["observed_at"] - pts[-1]["posted_at"]) / 86400 if pts[-1]["posted_at"] else 0
    if age >= 1:
        out["average_per_day_since_posted"] = round(pts[-1]["views"] / age)
    if len(pts) == 1:
        return {**out, "state": "mới có một lần đọc: biết quy mô, chưa biết tốc độ"}

    def step(v):
        """Độ làm tròn của số rút gọn: '1,2 N' tới 100, '12 N' tới 1.000, '1,2 Tr' tới 100.000. Số lẻ là số đủ."""
        if v < 1000 or v % 100:
            return 1
        most = 100 if v < 10**4 else 1000 if v < 10**6 else 10**5 if v < 10**7 else 10**6
        return min(most, 10 ** (len(str(v)) - len(str(v).rstrip("0"))))

    gaps = []
    for a, b in zip(pts, pts[1:]):
        hours, more = (b["observed_at"] - a["observed_at"]) / 3600, b["views"] - a["views"]
        g = {"hours": round(hours, 1), "added": more}
        if hours < 1:
            g["check"] = "hai lần đọc cách nhau dưới 1 giờ"
        elif more < 0:
            g["check"] = "bộ đếm giảm bất thường"
        elif more < max(step(a["views"]), step(b["views"])):
            g["check"] = "mức tăng nhỏ hơn độ làm tròn của nền tảng"
        else:
            g["per_hour"] = round(more / hours, 1)
        gaps.append(g)
    out["intervals"] = gaps
    good = [g["per_hour"] for g in gaps if "per_hour" in g]
    if (pts[-1]["observed_at"] - pts[0]["observed_at"]) < 3600:
        return {**out, "state": "các lần đọc còn quá gần nhau: biết quy mô, chưa biết tốc độ"}
    if len(gaps) >= 2 and "per_hour" in gaps[-1] and "per_hour" in gaps[-2] and gaps[-2]["per_hour"] > 0:
        out["speed_vs_previous"] = round(gaps[-1]["per_hour"] / gaps[-2]["per_hour"], 2)
    return {**out, "state": "đo được tốc độ" if good else "cần kiểm tra số liệu"}


def score_of(likes, comments, shares, views) -> float:
    """Điểm tương tác: thích x1, bình luận x2, chia sẻ x3, lượt xem chia 100."""
    return (likes or 0) + 2 * (comments or 0) + 3 * (shares or 0) + (views or 0) / 100


def posted_at(text: str, now: float):
    """Giờ đăng từ '2026-12-20T08:00Z', '3 giờ', '2 ngày trước', '5d'. None khi không đọc được."""
    text = str(text or "").strip().lower()
    if re.match(r"\d{4}-\d\d-\d\d", text):
        try:
            return datetime.fromisoformat(text.replace("z", "+00:00")).timestamp()
        except ValueError:
            return None
    for names, seconds in UNITS:
        m = re.match(rf"(\d+)\s*(?:{names})(?!\w)", text)
        if m:
            return now - int(m[1]) * seconds
    return None


def posted_precision(text: str) -> str:
    """Ngày đăng chắc tới mức nào: 'time', 'day', hoặc đơn vị của chữ kiểu '2 tuần trước'. '' khi không rõ."""
    text = str(text or "").strip().lower()
    if posted_at(text, 0) is None:
        return ""
    if re.match(r"\d{4}-", text):
        return "time" if "t" in text else "day"
    unit = next(sec for names, sec in UNITS if re.match(rf"\d+\s*(?:{names})(?!\w)", text))
    return {1: "minute", 60: "minute", 3600: "hour", 86400: "day", 604800: "week", 2592000: "month"}.get(unit, "year")


_PRIVATE = (r"https?://\S+|www\.\S+", r"[\w.+-]+@[\w-]+\.[\w.]+", r"@[\w.]+", r"(?<!\d)\+?\d(?:[\s.-]?\d){7,}")
WANT_BUY = re.compile(r"xin (giá|link|chỗ mua)|(giá|tiền)\b.{0,14}(bao nhiêu|nhiêu|nhiu|bn|sao|ntn|vậy|thế)|(bao nhiêu|bao nhiu|nhiu|bn)\s.{0,6}(tiền|1 |một|cái|chiếc)|^\W*giá\W*$|mua .{0,20}đâu|"
                      r"(ở )?đâu (có )?bán|có bán|còn hàng|link (mua|sp|sản phẩm|đâu|với|ạ)|cho .{0,15}(link|giá)|muốn (mua|đặt)|đặt (hàng|mua)", re.I)
_QUESTION = re.compile(r"\?|xin giá|giá bán|bao nhiêu|giá sao|ở đâu|thế nào|loại nào|cái nào|có .{0,40}(không|ko|hông|hok)\b|mua .{0,20}đâu|how much|where", re.I)


def redact(text: str, size: int) -> str:
    """Bỏ link, email, @tài khoản và số điện thoại. Tên người viết trong câu thì không nhận ra được."""
    for rule in _PRIVATE:
        text = re.sub(rule, "[đã bỏ]", text)
    return re.sub(r"\s+", " ", text).strip()[:size]


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


# Bài còn hiện trong kho: chưa bị loại ở lượt mới nhất, hoặc còn một lượt khác giữ nó. Bài bị loại vẫn nằm trong dữ liệu để đối chiếu.
KEPT = ("(NOT EXISTS (SELECT 1 FROM job_exclusions x WHERE x.item=items.id AND x.job=items.job) OR EXISTS (SELECT 1 FROM job_items m "
        "WHERE m.item=items.id AND NOT EXISTS (SELECT 1 FROM job_exclusions x WHERE x.item=m.item AND x.job=m.job)))")


class Store:
    def __init__(self, folder: Path):
        folder = Path(folder)
        folder.mkdir(parents=True, exist_ok=True)
        self.path = folder / "marketing-hub.sqlite3"
        self._lock = threading.Lock()
        with self.db() as c:
            c.executescript(SCHEMA)
            with suppress(OSError):                  # kho có bài nháp và bình luận của khách: chỉ chủ máy đọc được
                self.path.chmod(0o600)
            for table, col, kind in ADDED:
                if col not in {r["name"] for r in c.execute(f"PRAGMA table_info({table})")}:
                    c.execute(f"ALTER TABLE {table} ADD COLUMN {col} {kind}")

    @contextmanager
    def db(self):
        with self._lock:
            c = sqlite3.connect(self.path, timeout=15)
            c.row_factory = sqlite3.Row
            try:
                yield c
                c.commit()
            except BaseException:
                c.rollback()
                raise
            finally:
                c.close()

    def rows(self, sql, args=()):
        with self.db() as c:
            return [dict(r) for r in c.execute(sql, args)]

    def one(self, sql, args=()):
        r = self.rows(sql, args)
        return r[0] if r else None

    def run(self, sql, args=()):
        with self.db() as c:
            cur = c.execute(sql, args)
            return cur.lastrowid if sql.lstrip()[:6].upper() == "INSERT" else cur.rowcount

    def get(self, key, default=None):
        r = self.one("SELECT v FROM kv WHERE k=?", (key,))
        return json.loads(r["v"]) if r else default

    def put(self, key, value):
        self.run("INSERT INTO kv(k,v) VALUES(?,?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (key, json.dumps(value)))

    def settings(self) -> dict:
        return {**DEFAULTS, **(self.get("settings") or {})}

    # ---- ghép Chrome ----
    def new_code(self) -> str:
        code = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
        self.put("pair", {"sha": _sha(code), "until": time.time() + CODE_TTL_S, "fails": 0})
        return code

    def redeem(self, code: str, name: str, install: str = ""):
        """Token cho extension, hoặc None. Mã dùng một lần, hết hạn sau 10 phút, sai 5 lần thì huỷ.

        Mỗi hồ sơ Chrome một tên riêng, vì việc được giao theo tên. install là mã ngẫu nhiên của hồ sơ đó: ghép lại thì
        nhận đúng tên cũ và token cũ hết dùng được."""
        with self.db() as c:
            r = c.execute("SELECT v FROM kv WHERE k='pair'").fetchone()
            pair = json.loads(r["v"]) if r else None
            if not pair or pair["until"] < time.time():
                return None
            if not secrets.compare_digest(pair["sha"], _sha(code.strip().upper())):
                pair["fails"] += 1
                if pair["fails"] >= CODE_MAX_FAILS:
                    c.execute("DELETE FROM kv WHERE k='pair'")
                else:
                    c.execute("UPDATE kv SET v=? WHERE k='pair'", (json.dumps(pair),))
                return None
            c.execute("DELETE FROM kv WHERE k='pair'")
            token, now = secrets.token_urlsafe(32), time.time()
            kv = {k: json.loads(r["v"]) if (r := c.execute("SELECT v FROM kv WHERE k=?", (k,)).fetchone()) else {} for k in ("installs", "nicks")}
            known = kv["installs"].get(install) if install else None
            if known and c.execute("UPDATE devices SET token_sha=?, seen=? WHERE name=?", (_sha(token), now, known)).rowcount:
                return token
            first = " ".join(name.split())[:56] or "Chrome"
            taken = {r["name"] for r in c.execute("SELECT name FROM devices")} | set(kv["installs"].values()) | set(kv["nicks"])
            name = known or next(n for n in (first, *(f"{first} {i}" for i in range(2, len(taken) + 3))) if n not in taken)
            if install:
                c.execute("INSERT INTO kv(k,v) VALUES('installs',?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (json.dumps({**kv["installs"], install: name}),))
            c.execute("INSERT INTO devices(name,token_sha,created,seen) VALUES(?,?,?,?)", (name, _sha(token), now, now))
            return token

    def device(self, token: str):
        if not token:
            return None
        d = self.one("SELECT * FROM devices WHERE token_sha=?", (_sha(token),))
        if d:
            self.run("UPDATE devices SET seen=? WHERE id=?", (time.time(), d["id"]))
        return d

    # ---- việc cào bài ----
    def paused_until(self, platform: str) -> float:
        until = float(self.get(f"pause:{platform}", 0) or 0)
        return until if until > time.time() else 0

    def _day_key(self, platform: str, device: int) -> str:
        return f"day:{time.strftime('%Y-%m-%d')}:{platform}:{device}"

    # ---- mỗi Chrome là một nick: Brain, trợ lý và hạn mức riêng ----
    def nick(self, name: str) -> dict:
        return {"type": "normal", "role": "", "since": 0, "brain": "", "agent": "", "voice": "", "knowledge": "", **(self.get("nicks") or {}).get(name, {})}

    # ---- tin nhắn của nick cá nhân: mặc định tắt, bật riêng từng nick ----
    def msg(self, name: str) -> dict:
        return {**MSG_DEFAULTS, **(self.get("msg") or {}).get(name, {})}

    @staticmethod
    def knows_chat(ext: str) -> bool:
        return tuple(int(x) for x in re.findall(r"\d+", ext or "")[:2]) >= MSG_EXT

    def may_read_chats(self, device: dict, hour: int) -> bool:
        """Chrome này đang được đọc tin nhắn không: đã bật, đúng giờ trực, đủ bản, và Facebook không báo hạn chế."""
        m = self.msg(device["name"])
        return bool(m["on"] and m["from"] <= hour < m["to"] and self.knows_chat(device["ext"]) and not self.paused_until("post"))

    def takes(self, name: str, kind: str) -> bool:
        """Việc không chỉ định Chrome nào: Chrome này có nhận không. Nick chỉ đọc thì không đăng gì, nick chỉ đăng thì không đi cào."""
        role = self.nick(name)["role"]
        return not role or kind in ("who", "groups") or (role == "post") == (kind in LIMIT or kind == "cmt")

    def share(self, name: str) -> float:
        """Hôm nay nick này được dùng bao nhiêu phần hạn mức: nick mới và nick bỏ lâu tăng đều từng ngày tới đủ."""
        n = self.nick(name)
        if n["type"] not in RAMP:
            return 1.0
        first, days = RAMP[n["type"]]
        return min(1.0, first + (1 - first) * max(0, int((time.time() - n["since"]) // 86400)) / days)

    def cap(self, limit: str, name: str) -> int:
        return max(1, round(self.settings()[limit] * self.share(name)))

    @staticmethod
    def _add_job(c, job: dict) -> int:
        job = {**job, "created": time.time(), "status": "waiting"}
        return c.execute(f"INSERT INTO jobs({','.join(job)}) VALUES({','.join('?' * len(job))})",
                         tuple(job.values())).lastrowid

    def add_job(self, job: dict) -> int:
        with self.db() as c:
            return self._add_job(c, job)

    def finish(self, job: dict, status: str, note: str, found: int = 0, kept: int = 0) -> None:
        """Đóng một việc. Việc lặp thì xếp luôn lần sau, kể cả khi lần này không xong."""
        now = time.time()
        with self.db() as c:
            done = c.execute("UPDATE jobs SET status=?, finished=?, note=?, found=?, kept=? WHERE id=? AND "
                             "status='running'", (status, now, note, found, kept, job["id"])).rowcount
            if done and job["repeat_h"] and c.execute("SELECT repeat_h FROM jobs WHERE id=?", (job["id"],)).fetchone()[0] and not 0 < job["until"] < now + job["repeat_h"] * 3600:
                self._add_job(c, {**{k: job[k] for k in JOB_COPY}, "run_at": now + job["repeat_h"] * 3600})

    def next_job(self, device: dict, hour: int):
        now, cfg, most = time.time(), self.settings(), self.cap("daily", device["name"])
        for j in self.rows("SELECT * FROM jobs WHERE status='running' AND leased<? AND attempts>=?",
                           (now - JOB_LEASE_S, JOB_MAX_ATTEMPTS)):
            self.finish(j, "failed", "Chrome nhận việc nhưng không trả kết quả")
        self.run("UPDATE jobs SET status='waiting' WHERE status='running' AND leased<?", (now - JOB_LEASE_S,))
        if not cfg["hour_from"] <= hour < cfg["hour_to"]:
            return None
        for j in self.rows("SELECT * FROM jobs WHERE status='waiting' AND run_at<=? AND chrome IN ('',?) AND (kind<>'groups' OR ?<>'') ORDER BY id",
                           (now, device["name"], device["ext"])):
            if j["origin"] == "radar" and j["until"] and j["until"] <= now:
                self.run("UPDATE jobs SET status='cancelled',repeat_h=0 WHERE id=? AND status='waiting'", (j["id"],))
                continue
            if self.paused_until(j["platform"]) or not (j["chrome"] or self.takes(device["name"], j["kind"])):
                continue
            if j["kind"] == "msg" and not self.may_read_chats(device, hour):
                continue
            key = self._day_key(j["platform"], device["id"])
            used = int(self.get(key, 0) or 0)
            # Xem đang là nick nào, đã vào nhóm nào, và đọc bình luận ở bài mình vừa đăng: không tính là một nguồn cào.
            who = j["kind"] in ("who", "groups", "msg") or (j["kind"] == "cmt" and j["until"])
            if used >= most and not who:
                continue
            # Hai Chrome hỏi cùng lúc: chỉ máy nào đổi được trạng thái mới nhận việc.
            if self.run("UPDATE jobs SET status='running', leased=?, attempts=attempts+1, device=? "
                        "WHERE id=? AND status='waiting'", (now, device["id"], j["id"])):
                if not who:
                    self.put(key, used + 1)
                return j
        return None

    def save_item(self, it: dict, job_id=None) -> int:
        """Thêm bài, hoặc cập nhật số tương tác nếu link đã có."""
        with self.db() as c:
            # Cùng một video đã lưu ở kiểu link khác (bản cũ giữ nguyên /shorts/): cập nhật đúng bài đó, không tạo bài thứ hai.
            canonical = it["url"].rstrip("/")
            if it.get("avi_url"):
                same = {canonical, canonical + "/", it.get("seen_url") or canonical}
                platform, _, vid = str(it.get("video_key") or "").partition(":")
                if platform == "youtube":
                    same |= {f"https://{h}/{p}{vid}" for h in ("www.youtube.com", "m.youtube.com", "youtube.com") for p in ("shorts/", "watch?v=", "live/")} | {f"https://youtu.be/{vid}"}
                old = c.execute(f"SELECT url FROM items WHERE url IN ({','.join('?' * len(same))}) ORDER BY id LIMIT 1", tuple(same)).fetchone()
                if old:
                    it = {**it,"url":old["url"]}
            c.execute(
                "INSERT INTO items(platform,url,author,text,likes,comments,shares,views,score,posted,images,"
                "comment_texts,job,saved,lift,author_url,lift_basis,posted_ts,comments_state,numbers_from,images_missing,video_src) VALUES(:platform,:url,:author,:text,:likes,:comments,:shares,:views,:score,"
                ":posted,:images,:comment_texts,:job,:saved,:lift,:author_url,:lift_basis,:posted_ts,:comments_state,:numbers_from,:images_missing,:video_src) ON CONFLICT(url) DO UPDATE SET "
                # Thiếu số mới thì giữ số cũ để tra cứu, và đánh dấu hàng này ghép từ nhiều lần đọc.
                "mixed=" + " OR ".join(f"(excluded.{k} IS NULL AND {k} IS NOT NULL)" for k in COUNTERS) + ", "
                "likes=COALESCE(excluded.likes,likes), comments=COALESCE(excluded.comments,comments), "
                "shares=COALESCE(excluded.shares,shares), views=COALESCE(excluded.views,views), "
                "lift=CASE WHEN excluded.job IS NULL THEN lift ELSE excluded.lift END, "
                "lift_basis=CASE WHEN excluded.job IS NULL THEN lift_basis ELSE excluded.lift_basis END, "
                "author=COALESCE(NULLIF(excluded.author,''),author), posted_ts=COALESCE(excluded.posted_ts,posted_ts), posted=COALESCE(NULLIF(excluded.posted,''),posted), "
                "comments_state=CASE WHEN excluded.comments_state='read' OR comments_state<>'read' THEN excluded.comments_state "
                "ELSE comments_state END, "
                "numbers_from=CASE WHEN excluded.numbers_from<>'' THEN excluded.numbers_from ELSE numbers_from END, "
                # Địa chỉ ảnh của nền tảng hết hạn sau vài ngày nên luôn lấy bộ ảnh mới đọc.
                "images_missing=CASE WHEN excluded.images<>'[]' THEN excluded.images_missing ELSE images_missing END, "
                "images=CASE WHEN excluded.images<>'[]' THEN excluded.images ELSE images END, "
                "video_src=CASE WHEN excluded.video_src<>'' THEN excluded.video_src ELSE video_src END, "
                "author_url=CASE WHEN excluded.author_url<>'' THEN excluded.author_url ELSE author_url END, "
                "text=CASE WHEN length(excluded.text)>length(text) THEN excluded.text ELSE text END, "
                "comment_texts=CASE WHEN length(excluded.comment_texts)>length(comment_texts) "
                "THEN excluded.comment_texts ELSE comment_texts END, job=COALESCE(excluded.job,job), saved=excluded.saved",
                {"lift": 0, "author_url": "", "lift_basis": "", "comments_state": "", "posted_ts": None, "numbers_from": "",
                 "images_missing": 0, "video_src": "", **it, "job": job_id,
                 "saved": time.time()})
            row = c.execute("SELECT id,likes,comments,shares,views,lift,lift_basis FROM items WHERE url=?", (it["url"],)).fetchone()
            # Điểm luôn tính từ đúng các số đang hiện, không giữ lại điểm cao nhất của lần trước.
            c.execute("UPDATE items SET score=? WHERE id=?", (score_of(*(row[k] for k in COUNTERS)), row["id"]))
            if job_id:
                c.execute("INSERT OR REPLACE INTO job_items(job,item,lift,lift_basis) VALUES(?,?,?,?)", (job_id, row["id"], row["lift"], row["lift_basis"]))
            else:                                        # chủ tự tay lưu lại bài từng bị loại: cho hiện lại
                c.execute("DELETE FROM job_exclusions WHERE item=?", (row["id"],))
            return row["id"]

    # ---- lịch sử quan sát: chỉ ghi thêm, không sửa, không gộp ----
    def observe(self, items: list, event: str, source_view: str, job: dict = None) -> int:
        """Ghi từng lần đọc trước mọi bước lọc và gộp. Gửi lại cùng sự kiện thì không đếm hai lần. Trả số dòng mới."""
        now, n, research = time.time(), 0, bool(job and job["kind"] == "research")
        with self.db() as c:
            for it in items:
                said = json.loads(it["comment_texts"]) if research else []
                asked = [redact(t, 200) for t in said if _QUESTION.search(t)][:20]
                if (job or {}).get("origin") == "huong":     # tìm hướng nội dung cần cả lời chê, không chỉ câu hỏi
                    asked += [t for t in (redact(x, 200) for x in said if not _QUESTION.search(x)) if len(t) >= 15][:20]
                channel = it.get("channel") or (it.get("author_url") if it["platform"]=="facebook" else "") or "".join(re.findall(r"^https://www\.tiktok\.com/@[\w.-]+(?=/)", it["url"]))
                n += c.execute(
                    "INSERT OR IGNORE INTO observations(event_key,job_id,run_id,platform,video_key,url,observed_at,posted_at,"
                    "posted_precision,source_view,likes,comments,shares,views,coverage,comments_state,title,questions,"
                    "channel,form,read_comments,want_buy) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (f"{event}:{it['video_key']}", job["id"] if job else None, job["run_id"] if job else "", it["platform"],
                     it["video_key"], it["avi_url"] or it["url"], now, posted_at(it["posted"], now), posted_precision(it["posted"]),
                     source_view, *(it[k] for k in COUNTERS), ",".join(k for k in COUNTERS if it[k] is not None),
                     it["comments_state"], redact(it["text"], 160) if research else "",
                     json.dumps(asked, ensure_ascii=False), channel, it.get("form") or "", len(said), sum(bool(WANT_BUY.search(t)) for t in said))).rowcount
        return n

    # ---- sổ trả lời bình luận: giữ chỗ TRƯỚC khi gửi để không trả lời hai lần ----
    def claim_reply(self, comment_id: str, message: str) -> bool:
        with self.db() as c:
            return c.execute("INSERT OR IGNORE INTO replies VALUES(?,?,?,?)",
                             (comment_id, "sending", message, time.time())).rowcount == 1
