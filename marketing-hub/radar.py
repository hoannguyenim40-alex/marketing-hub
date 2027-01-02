"""Nghiên cứu cục bộ. Đọc lịch sử theo dự án. Chỉ scan mới tạo việc Chrome."""

from __future__ import annotations

import json
import re
import secrets
import statistics
import time
import unicodedata
from collections import Counter, defaultdict
from urllib.parse import urlsplit, parse_qs

from . import sources, store

DAY = 86400
SCHEMA = """
CREATE TABLE IF NOT EXISTS rd_projects(
 id TEXT PRIMARY KEY, brain TEXT, name TEXT, market TEXT, platform TEXT, sources TEXT,
 keywords TEXT, objective TEXT, created REAL, UNIQUE(brain,name,market,platform));
CREATE TABLE IF NOT EXISTS rd_tags(
 project TEXT, video TEXT, plot TEXT, ending TEXT, answer TEXT, duplicate INTEGER, owner TEXT, PRIMARY KEY(project,video));
CREATE TABLE IF NOT EXISTS rd_tests(
 id TEXT PRIMARY KEY, project TEXT, created REAL, snapshot TEXT, hypothesis TEXT, counter TEXT,
 metric TEXT, target REAL, days INTEGER, baseline REAL, measured REAL, finished REAL, memo TEXT, cost REAL, hours REAL);
CREATE INDEX IF NOT EXISTS rd_by_project ON rd_tests(project,created);
CREATE INDEX IF NOT EXISTS jobs_by_run ON jobs(run_id,status);
"""
METRICS = {
    "shares": "Chia sẻ / 1.000 xem",
    "finish": "Xem hết (%)",
    "profit": "Ròng / giờ (đồng)",
    "follow": "Theo dõi mới / 1.000 xem",
}
PLATFORMS = ("youtube", "tiktok", "facebook")
STYLE = [
    ("So sánh", r"so sánh|khác nhau|hay là|\bvs\b|đắt hay rẻ"),
    ("Giải thích", r"vì sao|tại sao|bí mật|hoạt động|nguyên lý"),
    ("Hướng dẫn", r"cách |bước|hướng dẫn|mẹo"),
    ("Đảo tình thế", r"chê |cười nhạo|không ngờ|đến khi|hóa ra|nào ngờ|hoá ra"),
    ("Kiểm chứng", r"thử |thực hư|kiểm chứng|có thật|sự thật"),
]


def clean(s, limit=200):
    return store.redact(str(s or ""), limit)


def norm(s):
    return " ".join(re.findall(r"\w+", unicodedata.normalize("NFC", str(s or "")).casefold()))


def number(b, k, maximum=1e12, minimum=0):
    try:
        n = float(b.get(k))
    except (ValueError, TypeError):
        raise ValueError("Điền đủ số liệu cho " + k) from None
    if not minimum <= n <= maximum:
        raise ValueError("Số ngoài khoảng cho phép ở " + k)
    return n


def channel_id(raw, platform):
    """Không dùng tên hiển thị, URL bài hay URL nhóm để đếm tác giả."""
    raw = str(raw or "").strip()
    if raw.startswith("@"):
        raw = sources.resolve(platform, raw)[1]
    if sources.platform_of(raw) != platform:
        return ""
    u = urlsplit(raw)
    path = u.path.rstrip("/")
    if platform == "facebook":
        if path == "/profile.php":
            i = parse_qs(u.query).get("id", [""])[0]
            return "fb:" + i if i.isdigit() else ""
        if not re.fullmatch(r"/[\w.\-]+", path) or path.lower() in {
            "/groups",
            "/reel",
            "/watch",
            "/videos",
            "/messages",
            "/marketplace",
            "/search",
            "/share",
        }:
            return ""
        return "fb:" + path[1:].lower()
    if not sources.is_channel(raw):
        return ""
    key = path.split("/")[1]
    if key == "channel":
        return "yt:" + path.split("/")[2]
    if key == "c":
        return "yt:" + path.split("/")[2].casefold()
    return platform + ":" + key.lower()


def reading_score(points, now):
    """So hai khoảng gần nhất của cùng bề mặt. Không extrapolate số liệu cũ."""
    lanes = defaultdict(list)
    for p in points:
        if p["views"] is not None:
            lanes[p["source_view"]].append(p)
    usable = [v for v in lanes.values() if len(v) >= 2 and now - v[-1]["observed_at"] <= 3 * DAY]
    if not usable:
        return None, None
    lane = max(usable, key=lambda x: x[-1]["observed_at"])
    g = store.growth(lane[-3:])
    gaps = g.get("intervals", [])
    if not gaps or gaps[-1]["hours"] > 72:
        return None, None
    ratio = g.get("speed_vs_previous") if len(gaps) > 1 and gaps[-2]["hours"] <= 72 else None
    return gaps[-1].get("per_hour"), ratio


def describe(points, tag, project, now):
    last = points[-1]
    title = next((p["title"] for p in reversed(points) if p["title"]), "")
    channel = channel_id(tag.get("owner"), project["platform"]) or next(
        (
            channel_id(p["channel"], project["platform"])
            for p in reversed(points)
            if channel_id(p["channel"], project["platform"])
        ),
        "",
    )
    comments = list(
        dict.fromkeys(
            q for p in reversed(points) for q in json.loads(p["questions"] or "[]") if store._QUESTION.search(q)
        )
    )[:20]
    plot = tag.get("plot", "")
    ending = tag.get("ending", "")
    style = next((k for k, pat in STYLE if re.search(pat, title.casefold())), "Chưa rõ")
    key = norm(plot + " " + ending) if plot else norm(re.sub(r"#\S+", "", title))
    speed, ratio = reading_score(points, now)
    words = [norm(k) for k in project["keywords"].split(",") if norm(k)]
    text = " " + norm(title + " " + plot + " " + ending) + " "
    return dict(
        key=last["video_key"],
        engagement=store.score_of(*(last.get(k) for k in ("likes", "comments", "shares", "views")))
        if any(last.get(k) is not None for k in store.COUNTERS)
        else None,
        url=last["url"],
        title=title or "Chưa đọc được tiêu đề",
        channel=channel,
        owner=tag.get("owner", ""),
        posted=next((p["posted_at"] for p in reversed(points) if p["posted_at"]), None),
        plot=plot,
        ending=ending,
        style=style,
        answer=tag.get("answer", ""),
        duplicate=bool(tag.get("duplicate")),
        signature=("tag:" if plot else "title:") + key if plot or len(key.split()) >= 5 else "",
        # Cùng tiêu đề đủ dài thì coi là một nội dung đăng lại. Nhãn tình tiết thủ công không dùng để gộp.
        clip=norm(re.sub(r"#\S+", "", title)) if len(norm(re.sub(r"#\S+", "", title)).split()) >= 5 else last["video_key"],
        speed=speed,
        ratio=ratio,
        comments=comments,
        points=len(points),
        first=points[0]["observed_at"],
        match=not words or any(" " + k + " " in text for k in words),
        observed=last["observed_at"],
    )


def windows(buckets, vids, now):
    """Hai kỳ 7 ngày. So video được đọc khi 1–7 ngày tuổi, cùng loại, cùng kênh và loại trang."""
    periods = [{}, {}]
    for key, pts in buckets.items():
        if not vids[key]["channel"] or vids[key]["duplicate"]:
            continue
        for p in pts:
            if (
                not p["form"]
                or not p["posted_at"]
                or p["views"] is None
                or p.get("posted_precision") in ("week", "month", "year")
            ):
                continue
            age = (p["observed_at"] - p["posted_at"]) / DAY
            k = int((now - p["observed_at"]) // (7 * DAY))
            if k in (0, 1) and 1 <= age <= 7:
                cohort = (vids[key]["channel"], p["form"], p["source_view"], int(age))
                periods[k][cohort, key] = p["views"] / age
    bins = [defaultdict(list), defaultdict(list)]
    for k in (0, 1):
        for (cohort, key), rate in periods[k].items():
            if vids[key]["match"]:
                bins[k][cohort].append(rate)
    pairs = defaultdict(list)
    for cohort, values in bins[0].items():
        if bins[1].get(cohort):
            prev = statistics.median(bins[1][cohort])
            if prev > 0:
                pairs[cohort[0]].append(statistics.median(values) / prev)
    rates = [statistics.median(v) for v in pairs.values()]
    return len(rates), round(statistics.median(rates), 2) if len(rates) >= 3 else None


def analyse(rows, tags, project, now):
    buckets = defaultdict(list)
    for p in rows:
        buckets[p["video_key"]].append(p)
    vids = {k: describe(v, tags.get(k, {}), project, now) for k, v in buckets.items()}
    eligible = [v for v in vids.values() if v["match"] and not v["duplicate"]]
    live = [v for v in eligible if now - v["observed"] < 7 * DAY]
    channels = {v["channel"] for v in live if v["channel"]}
    by = defaultdict(list)
    for v in live:
        if v["ratio"] is not None and v["channel"] and v["posted"] and 0 <= now - v["posted"] <= 14 * DAY:
            by[v["channel"]].append(v["ratio"])
    rising = sum(statistics.median(rs) >= 1.25 for rs in by.values())
    # A channel counts once, even if it uploaded ten variations.
    spread = []
    for i in (0, 1):
        seen = {
            k
            for k, pts in buckets.items()
            if any(i * 7 * DAY <= now - p["observed_at"] < (i + 1) * 7 * DAY for p in pts)
        }
        population = {vids[k]["channel"] for k in seen if vids[k]["channel"] and not vids[k]["duplicate"]}
        active = {
            vids[k]["channel"] for k in seen if vids[k]["match"] and not vids[k]["duplicate"] and vids[k]["channel"]
        }
        spread.append((population, active))
    overlap = spread[0][0] & spread[1][0]
    reach = [len(active & overlap) for _, active in spread]
    common, change = windows(buckets, vids, now)
    clusters = defaultdict(list)
    for v in live:
        if v["signature"]:
            clusters[v["signature"]].append(v)
    repeated = [
        dict(
            name=a[0]["plot"] or a[0]["title"],
            count=len(a),
            channels=len({v["channel"] for v in a if v["channel"]}),
            verified=bool(a[0]["plot"]),
            urls=[v["url"] for v in a[:5]],
        )
        for a in clusters.values()
        if len(a) > 1
    ]
    repeated.sort(key=lambda x: (-x["channels"], -x["count"]))
    known = [v for v in live if v["signature"] and v["channel"]]
    repeat_rate = round(100 * sum(len(clusters[v["signature"]]) > 1 for v in known) / len(known)) if known else None
    # Only manually reviewed plot labels support a saturation warning.
    labelled = [v for v in known if v["plot"]]
    cross = {k for k, group in clusters.items() if len({t["channel"] for t in group if t["channel"]}) >= 2}
    dup = sum(v["signature"] in cross for v in labelled)
    groups = defaultdict(list)
    for v in live:
        for q in v["comments"]:
            if norm(q):
                groups[norm(q)].append((q, v))
    gaps = []
    answered = {norm(line) for v in eligible for line in v["answer"].splitlines() if line.strip()}
    for key, group in groups.items():
        if key in answered:
            continue
        gaps.append(
            dict(
                question=group[0][0],
                videos=len({v["key"] for _, v in group}),
                clips=len({v["clip"] for _, v in group}),
                url=group[0][1]["url"],
            )
        )
    gaps.sort(key=lambda q: (-q["clips"], -q["videos"], norm(q["question"])))
    caution = []
    if len(channels) < 3:
        caution.append("Chưa xác định được ba kênh khác nhau.")
    if len(by) < 3:
        caution.append("Chưa đủ ba kênh có ba mốc hợp lệ cho video đăng trong 14 ngày.")
    if len(overlap) < 3 or change is None:
        caution.append("Thiếu mẫu cùng kênh, tuổi và định dạng cho hai kỳ 7 ngày.")
    if len(labelled) < 6:
        caution.append("Chưa xác minh tình tiết của sáu video. Tiêu đề trùng chỉ là gợi ý.")
    if any(not v["posted"] for v in live):
        caution.append(
            "Thiếu ngày đăng. Video này chỉ góp vào phân tích nội dung, không tính tăng tốc hay hiệu suất theo tuổi."
        )
    if len(known) < len(live):
        caution.append("Một số video chưa đủ dữ liệu để so cách kể.")
    if not gaps:
        caution.append("Chưa có câu hỏi chưa giải quyết trong phần bình luận đọc được.")
    unknown = sum(not v["channel"] for v in live)
    sparse = unknown > len(live) * 0.25 or len(overlap) < 0.7 * max(len(a) for a, _ in spread)
    if sparse:
        caution.append("Mẫu kênh thay đổi hoặc thiếu nhiều định danh. Hoãn đánh giá thị trường.")
    repeated_verified = len(labelled) >= 6 and dup * 2 >= len(labelled) and len(labelled) >= 0.6 * len(live)
    decision, why = "Theo dõi", "Đo lại các video cùng nguồn sau 24 giờ. Chưa đủ dấu hiệu để tăng sản lượng."
    if not live:
        why = "Chưa có video phù hợp trong 7 ngày. Kiểm tra nguồn và cụm từ."
    elif not sparse and repeated_verified and change is not None and change <= 0.8 and reach[0] >= reach[1]:
        decision, why = (
            "Đổi góc",
            "Nhiều tình tiết đã xác minh lặp giữa các kênh và lượt xem/ngày giảm trong mẫu tương đương. Kiểm tra một cách giải thích khác.",
        )
    elif not sparse and rising >= 3 and rising * 2 >= len(by) and not repeated_verified:
        decision, why = (
            "Thử nhỏ",
            "Tốc độ tăng ít nhất 25% ở nhiều kênh. Chọn một câu hỏi, làm một phép thử có đối chứng trước khi nhân rộng.",
        )
    elif repeated:
        why = (
            "Đã có dấu hiệu lặp trong mẫu. Kiểm chứng tình tiết và xem hiệu suất bài mới trước khi kết luận bão hòa."
        )
    counter = "Đảo thứ tự mở đầu hoặc đổi thời điểm đăng có thể tạo cùng hiệu ứng. So các bài tương đương, chỉ thay một biến mỗi lần thử."
    if decision == "Đổi góc":
        counter = "Có thể do mùa vụ hoặc thay đổi phân phối. So thêm một chủ đề đối chứng trên cùng các kênh."
    elif rising:
        counter = (
            "Có thể các kênh đăng lại cùng một clip. Xác nhận nguồn và bỏ kênh mạnh nhất xem tín hiệu còn hay không."
        )
    if gaps:
        counter += " Kiểm tra lời thoại và hình trước khi khẳng định chưa ai trả lời câu hỏi."
    cards = sorted(vids.values(), key=lambda v: (not v["match"], v["duplicate"], -(v["ratio"] or 0), -v["observed"]))
    # Compare one concrete counterexample with the leading signal.
    candidates = [
        x
        for x in cards
        if x["match"]
        and not x["duplicate"]
        and x["channel"] in by
        and x["engagement"] is not None
        and x["ratio"] is not None
        and x["posted"]
        and 0 <= now - x["posted"] <= 14 * DAY
    ]
    contrasts = []
    if candidates:
        first = candidates[0]
        low = next(
            (x for x in reversed(candidates) if x["channel"] != first["channel"] and x["ratio"] < first["ratio"]),
            None,
        )
        for x in [first, low]:
            if x:
                contrasts.append({k: x[k] for k in ("url", "channel", "ratio", "title")})

    # Giữ cùng mẫu có đủ ba mốc để so thứ hạng, mỗi bên tối đa một bài mỗi kênh.
    def top(field):
        picked = {}
        for x in sorted(candidates, key=lambda x: -x[field]):
            picked.setdefault(x["channel"], {k: x[k] for k in ("url", "title", "channel", "ratio", "engagement")})
            if len(picked) == 3:
                break
        return list(picked.values())

    return dict(
        benchmark={"speed": top("ratio"), "score": top("engagement")},
        contrasts=contrasts,
        samples=len(rows),
        videos=len(vids),
        matched=len(live),
        channels=len(channels),
        unknown=unknown,
        rising=rising,
        comparable=len(by),
        common=common,
        change=change,
        overlap=len(overlap),
        reach=reach,
        repeated=repeated[:6],
        repeat_rate=repeat_rate,
        known=len(known),
        labelled=len(labelled),
        styles=Counter(v["style"] for v in live),
        gaps=gaps[:8],
        decision=decision,
        why=why,
        caution=caution,
        counter=counter,
        cards=cards,
    )


class Radar:
    def __init__(self, st):
        self.st = st
        with st.db() as db:
            db.executescript(SCHEMA)

    def projects(self, brain):
        return self.st.rows(
            "SELECT id,name,platform,market,objective FROM rd_projects WHERE brain=? ORDER BY created DESC", (brain,)
        )

    def project(self, brain, ident, *, reader=None):
        p = (reader or self.st).one("SELECT * FROM rd_projects WHERE brain=? AND id=?", (brain, str(ident or "")))
        if not p:
            raise ValueError("Không có nghiên cứu này trong Brain đang chọn.")
        p.pop("brain")
        p["sources"] = json.loads(p["sources"])
        return p

    def create(self, b, brain):
        name = clean(b.get("name"), 100)
        kind = b.get("platform")
        market = str(b.get("market", "VN")).upper().strip()
        if len(name) < 2 or kind not in PLATFORMS or not re.fullmatch("[A-Z]{2}", market):
            raise ValueError("Cần tên chủ đề, nền tảng và mã thị trường hai chữ.")
        urls = []
        for line in str(b.get("sources") or "").strip().splitlines():
            line = line.strip()
            if not line:
                continue
            if line.lower().startswith("ai:") or sources.is_saved(line) or len(line) > 500:
                raise ValueError("Nhập kênh, liên kết công khai hoặc từ khóa trực tiếp.")
            plat, url = sources.resolve(kind, line)
            parts = urlsplit(url)
            if (
                plat != kind
                or parts.username
                or parts.password
                or re.search(r"/(?:messages|messenger|saved|settings)(?:/|$)", parts.path, re.I)
            ):
                raise ValueError("Hãy chọn nguồn công khai cùng nền tảng.")
            if not parts.query:
                url = url.rstrip("/")
            if url not in urls:
                urls.append(url)
        if not 1 <= len(urls) <= 10:
            raise ValueError("Nhập từ 1 đến 10 nguồn để giới hạn chi phí.")
        ident = "rd-" + secrets.token_hex(8)
        with self.st.db() as db:
            cur = db.execute(
                "INSERT OR IGNORE INTO rd_projects VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    ident,
                    brain,
                    name,
                    market,
                    kind,
                    json.dumps(urls),
                    clean(b.get("keywords"), 240),
                    clean(b.get("objective"), 160),
                    time.time(),
                ),
            )
            if not cur.rowcount:
                raise ValueError("Tên nghiên cứu đã có ở thị trường này.")
        return ident

    def queue(self, p, repeat):
        now = time.time()
        interval = 24 if repeat else 0
        with self.st.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if db.execute(
                "SELECT 1 FROM jobs WHERE run_id=? AND (status IN ('waiting','running') OR (status='done' AND finished>?))",
                (p["id"], now - 3600),
            ).fetchone():
                raise ValueError("Đã có lịch hoặc vừa quét trong một giờ. Dùng lại kết quả để tránh đọc trùng.")
            for url in p["sources"]:
                self.st._add_job(
                    db,
                    dict(
                        platform=p["platform"],
                        url=url,
                        source=url[:300],
                        read_max=20,
                        keep_top=20,
                        comments=20,
                        kind="research",
                        brain="",
                        origin="radar",
                        product=p["name"],
                        market=p["market"],
                        run_id=p["id"],
                        run_at=now,
                        repeat_h=interval,
                        until=now + 14 * DAY if repeat else 0,
                        chrome="",
                        rule="",
                    ),
                )

    def report(self, p, offset=0, *, reader=None):
        reader = reader or self.st
        pid = p["id"]
        jobs = reader.rows(
            "SELECT id,status,source,finished,run_at,repeat_h,found,note FROM jobs WHERE run_id=? ORDER BY id DESC LIMIT 100",
            (pid,),
        )
        active = [j for j in jobs if j["status"] in ("waiting", "running")]
        now = time.time()
        rows = reader.rows(
            "SELECT * FROM observations WHERE run_id=? AND job_id IN (SELECT id FROM jobs WHERE origin='radar' AND run_id=?) AND observed_at BETWEEN ? AND ? ORDER BY observed_at DESC,id DESC LIMIT 6001",
            (pid, pid, now - 14 * DAY, now),
        )
        tags = {v["video"]: v for v in reader.rows("SELECT * FROM rd_tags WHERE project=?", (pid,))}
        report = analyse(list(reversed(rows[:6000])), tags, p, now)
        recent = {}
        for j in jobs:
            if j["status"] in ("done", "failed") and (j["finished"] or 0) >= now - 7 * DAY:
                recent.setdefault(j["source"], j["status"])
        faults = sum(x == "failed" for x in recent.values())
        if not recent and not rows and not any(j["finished"] for j in jobs):
            report.update(
                decision="Chưa có dữ liệu",
                why="Chờ Chrome trả kết quả."
                if active
                else "Quét một lượt để kiểm tra từng nguồn trước khi đặt lịch.",
            )
        elif len(rows) > 6000 or faults or len(recent) < len(p["sources"]):
            report["caution"].insert(
                0, "Có nguồn chưa đọc đủ hoặc chạm trần 6.000 quan sát. Kiểm tra trước khi quyết định."
            )
            report.update(
                decision="Kiểm tra nguồn", why="Mẫu chưa đủ. Không coi lỗi thu thập là tín hiệu nhu cầu giảm."
            )
        report["cards"] = report["cards"][offset : offset + 20]
        report["offset"] = offset
        tests = reader.rows("SELECT * FROM rd_tests WHERE project=? ORDER BY created DESC LIMIT 60", (pid,))
        learning = defaultdict(list)
        for t in tests:
            t["snapshot"] = json.loads(t["snapshot"])
            t["due"] = t["created"] + t["days"] * DAY
            if t["measured"] is not None:
                budget = t["snapshot"].get("budget")
                t["over"] = budget is not None and t["cost"] > budget
                t["hit"] = t["measured"] >= t["target"] and not t["over"]
                t["delta"] = round(t["measured"] - t["baseline"], 3)
                learning[(t["metric"], t["days"], t["snapshot"]["decision"])].append(t)
        lessons = []
        for (metric, days, decision), group in learning.items():
            successes = sum(t["hit"] for t in group)
            lessons.append(
                dict(
                    metric=METRICS[metric],
                    days=days,
                    decision=decision,
                    n=len(group),
                    hits=successes,
                    delta=round(statistics.median(t["delta"] for t in group), 2),
                    memo=group[0]["memo"],
                    advice="Chưa đủ ba lần thử."
                    if len(group) < 3
                    else "Tạm dừng và đổi giả thuyết."
                    if successes * 2 < len(group)
                    else "Thử lại với mẫu khác trước khi mở rộng.",
                )
            )
            if len(group) >= 3 and successes * 2 < len(group) and decision == report["decision"]:
                report["caution"].insert(
                    0, f"{METRICS[metric]} · {days} ngày chỉ đạt {successes}/{len(group)} lần. Cần đổi giả thuyết."
                )
                if decision == "Thử nhỏ":
                    report.update(
                        decision="Xem lại giả thuyết",
                        why="Dữ liệu thị trường đang tăng nhưng các thử nghiệm trước của dự án này thường hụt mục tiêu.",
                    )
        usage = reader.one(
            "SELECT COALESCE(SUM(attempts),0) attempts,COALESCE(SUM(kept),0) kept FROM jobs WHERE run_id=? AND created>=?",
            (pid, now - 14 * DAY),
        )
        return dict(
            usage=usage,
            coverage=sum(x == "done" for x in recent.values()),
            project=p,
            analysis=report,
            tests=tests,
            lessons=lessons,
            jobs=jobs[:10],
            pending=len(active),
            failed=faults,
            scheduled=any(j["repeat_h"] for j in active),
            metrics=METRICS,
        )

    def summary(self, brain, pid):
        if not pid:
            return self.projects(brain)[:25]
        try:
            d = self.report(self.project(brain, pid))
        except ValueError as e:
            return {"error": str(e)}
        a = d["analysis"]
        a["cards"] = [{k: x[k] for k in ("url", "title", "ratio", "speed")} for x in a["cards"][:3]]
        a.pop("benchmark", None)
        a["repeated"] = a["repeated"][:3]
        a["gaps"] = a["gaps"][:3]
        return {"analysis": a, "lessons": d["lessons"][:3]}

    def action(self, act, b, brain):
        if act == "rd_sample":
            return sample()
        if act == "rd_list":
            return {"projects": self.projects(brain)}
        if act == "rd_create":
            return {"id": self.create(b, brain)}
        p = self.project(brain, b.get("project"))
        pid = p["id"]
        if act == "rd_report":
            return self.report(p, max(0, min(6000, int(b.get("offset", 0)))))
        if act == "rd_scan":
            self.queue(p, b.get("repeat") is True)
        elif act == "rd_stop":
            self.st.run(
                "UPDATE jobs SET repeat_h=0,status=CASE WHEN status='waiting' THEN 'cancelled' ELSE status END WHERE run_id=? AND origin='radar' AND status IN ('waiting','running')",
                (pid,),
            )
        elif act == "rd_tag":
            key = str(b.get("key", ""))
            if not self.st.one("SELECT id FROM observations WHERE run_id=? AND video_key=? LIMIT 1", (pid, key)):
                raise ValueError("Video không thuộc nghiên cứu này.")
            owner = str(b.get("owner") or "").strip()[:300]
            if owner and not channel_id(owner, p["platform"]):
                raise ValueError("Nhập URL kênh công khai đúng nền tảng hoặc để trống.")
            self.st.run(
                "INSERT OR REPLACE INTO rd_tags VALUES(?,?,?,?,?,?,?)",
                (
                    pid,
                    key,
                    clean(b.get("plot"), 120),
                    clean(b.get("ending"), 120),
                    "\n".join(clean(q, 200) for q in str(b.get("answer") or "")[:600].splitlines()),
                    int(b.get("duplicate") in ("on", True)),
                    owner,
                ),
            )
        elif act == "rd_plan":
            d = self.report(p)["analysis"]
            hypothesis, counter = clean(b.get("hypothesis"), 300), clean(b.get("counter"), 300)
            metric = str(b.get("metric"))
            days = number(b, "days")
            if metric not in METRICS or days not in (1, 7, 14, 30) or min(len(hypothesis), len(counter)) < 8:
                raise ValueError("Ghi giả thuyết và một lý do có thể khiến nó sai (ít nhất 8 ký tự).")
            high = 100 if metric == "finish" else 1e12
            floor = -1e12 if metric == "profit" else 0
            base, target = number(b, "baseline", high, floor), number(b, "target", high, floor)
            if base >= target:
                raise ValueError("Mục tiêu phải cao hơn mốc so sánh.")
            snap = {
                k: d[k]
                for k in ("decision", "why", "samples", "channels", "rising", "change", "repeat_rate", "caution")
            }
            snap["benchmark"] = d["benchmark"]
            snap["proof"] = clean(b.get("proof"), 300)
            snap["stop"] = clean(b.get("stop"), 240)
            snap["budget"] = number(b, "budget") if b.get("budget") not in (None, "") else None
            snap["sources"] = [x["url"] for x in d["cards"] if x["match"] and not x["duplicate"]][:5]
            self.st.run(
                "INSERT INTO rd_tests(id,project,created,snapshot,hypothesis,counter,metric,target,days,baseline) VALUES(?,?,?,?,?,?,?,?,?,?)",
                (
                    secrets.token_hex(8),
                    pid,
                    time.time(),
                    json.dumps(snap, ensure_ascii=False),
                    hypothesis,
                    counter,
                    metric,
                    target,
                    int(days),
                    base,
                ),
            )
        elif act == "rd_outcome":
            trial = self.st.one("SELECT * FROM rd_tests WHERE project=? AND id=?", (pid, str(b.get("trial", ""))))
            if not trial or trial["finished"]:
                raise ValueError("Không tìm thấy phép thử còn mở.")
            if time.time() < trial["created"] + DAY * trial["days"]:
                raise ValueError("Chưa đến mốc đối chiếu. Giữ nguyên dự báo.")
            metric = trial["metric"]
            cost = number(b, "cost")
            hours = number(b, "hours", 1e5, 0.01)
            if metric == "profit":
                value = (number(b, "net") - cost) / hours
            elif metric == "finish":
                value = number(b, "measured", 100)
            else:
                actions, views = number(b, "actions"), number(b, "views", minimum=1)
                if not actions.is_integer() or not views.is_integer():
                    raise ValueError("Lượt xem và lượt hành động phải là số nguyên.")
                value = 1000 * actions / views
            memo = clean(b.get("memo"), 300)
            if not memo:
                raise ValueError("Ghi điều học được sau khi đối chiếu.")
            with self.st.db() as db:
                db.execute("BEGIN IMMEDIATE")
                post = store.linked_post(db, b, brain, trial["days"])
                snapshot = json.loads(trial["snapshot"])
                if post:
                    store.check_post_values(post, cost=cost, hours=hours)
                    if metric == "profit":
                        store.check_post_values(post, commission=number(b, "net"))
                    elif metric != "finish":
                        store.check_post_values(post, views=views)
                    snapshot["post_result"] = post["id"]
                updated = db.execute(
                    """UPDATE rd_tests SET measured=?,memo=?,finished=?,cost=?,hours=?,snapshot=?
                       WHERE id=? AND project=? AND finished IS NULL""",
                    (round(value, 5), memo, time.time(), cost, hours, json.dumps(snapshot, ensure_ascii=False), trial["id"], pid),
                )
                if not updated.rowcount:
                    raise ValueError("Kết quả đã được ghi.")
        else:
            raise ValueError("Không rõ thao tác.")
        return {"ok": True}


def sample():
    """Simulated observations are never inserted into the user's store."""
    now = time.time()
    p = dict(
        name="Nghề gốm",
        objective="Ví dụ giả lập · Có nên giải thích vì sao người thợ đi quanh khối đất?",
        market="VN",
        platform="youtube",
        keywords="",
    )
    rows = []
    for i in range(4):
        for week in (1, 0):
            for day, v in enumerate((100, 180, 350) if not week else (90, 170, 260)):
                rows.append(
                    dict(
                        video_key=f"demo-{week}-{i}",
                        observed_at=now - (week * 7 + 2 - day) * DAY,
                        posted_at=now - (week * 7 + 3) * DAY,
                        source_view="list",
                        views=v + i,
                        form="short",
                        channel=f"https://www.youtube.com/@gom{i}",
                        title=f"Vì sao người thợ xoay quanh đất {i}",
                        questions='["Làm sao giữ miệng bình tròn đều?"]',
                        url="",
                    )
                )
    return {"sample": True, "project": p, "analysis": analyse(rows, {}, p, now)}
