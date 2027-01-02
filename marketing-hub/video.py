"""Read linked evidence in one SQLite snapshot. No external calls or task creation."""

from __future__ import annotations

import re
import unicodedata
from collections import Counter
from datetime import date, timedelta
from difflib import SequenceMatcher
from urllib.parse import urlsplit

from . import direction, foresight, outlook, store

DDL = """
CREATE TABLE IF NOT EXISTS vh_video_choices(
 brain TEXT NOT NULL, project TEXT NOT NULL, context TEXT NOT NULL, topic TEXT NOT NULL,
 choice TEXT NOT NULL, PRIMARY KEY(brain,project,context,topic));
CREATE TABLE IF NOT EXISTS vh_video_alias(
 brain TEXT NOT NULL, project TEXT NOT NULL, topic TEXT NOT NULL, target TEXT NOT NULL,
 PRIMARY KEY(brain,project,topic));
"""
key = foresight.key


def public_url(raw):
    """Match stored HTTPS addresses only. Never dereference a URL or make it a link."""
    if not raw or not re.fullmatch(
        r"https://[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}(?:[/?#][^\s\\<>]*)?", raw
    ):
        return ""
    u = urlsplit(raw)
    return (
        "https://"
        + u.netloc.lower()
        + u.path.rstrip("/")
        + ("?" + u.query if u.query else "")
    )


def content_rows(db, brain, pid, paths):
    # One reading per post. A second measurement window isn't another buyer.
    marks = ",".join("?" for _ in paths)
    return [
        dict(r)
        for r in db.execute(
            f"""SELECT c.id,c.product,q.question,p.url,p.published,x.orders,x.id result,w.period
        FROM vh_sources s JOIN content_runs c ON c.id=s.ref
        LEFT JOIN content_asks q ON q.run=c.id
        LEFT JOIN published_posts p ON p.run=c.id AND p.brain=c.brain
        LEFT JOIN content_results x ON x.id=(
            SELECT r.id FROM content_results r JOIN result_windows z ON z.result=r.id
            WHERE r.run=c.id AND r.url=p.url AND r.version=p.version AND z.confirmed=1
            ORDER BY z.period DESC,r.id DESC LIMIT 1)
        LEFT JOIN result_windows w ON w.result=x.id
        WHERE s.kind='content' AND s.brain=? AND s.project=? AND c.brain IN ({marks})
        ORDER BY c.created DESC,c.id,p.url LIMIT 100""",
            (brain, pid, *paths),
        )
    ]


def unique_questions(rows, target):
    questions = {}
    for row in rows:
        if row["market"] != target or not row["valid"]:
            continue
        for gap in row["gaps"]:
            label = re.sub(r"[\W_]+", " ", key(gap["question"])).strip()
            if label:
                questions.setdefault(label, gap["question"])
    return list(questions.values())


def evidence(signals, today):
    fresh, seen, old, repeated = [], set(), 0, 0
    for s in signals:
        age = (today - date.fromisoformat(s["published"])).days
        if not 0 <= age <= direction.WINDOW:
            old += 1
            continue
        # A new domain or tracking parameter does not make a reprint independent.
        ids = {
            ("url", public_url(s["url"]).split("?")[0]),
            ("fact", re.sub(r"[\W_]+", " ", key(s["fact"])).strip()),
        }
        duplicate = bool(ids & seen)
        seen.update(ids)
        if duplicate:
            repeated += 1
            continue
        fresh.append(s)
    abroad = [s for s in fresh if s["kind"] == "abroad"]
    enough = any(
        a["market"] != b["market"]
        and direction.publisher(a["url"]) != direction.publisher(b["url"])
        and a.get("change", 0) > 0
        for a in abroad
        for b in abroad
    ) and any(s["kind"] == "local" for s in fresh)
    return fresh, enough, old, repeated


def lifecycle(sources, posts, today):
    """Only a reviewer-supplied, explicit date can support a launch claim."""
    dates = set()
    for source in sources:
        match = re.match(
            r"^Ra mắt (\d{4}-\d\d-\d\d)(?:\s|[.,]|$)", source["fact"], re.IGNORECASE
        )
        if not match or source["kind"] == "against":
            continue
        try:
            day = date.fromisoformat(match[1])
        except ValueError:
            continue
        if day <= date.fromisoformat(source["published"]):
            dates.add(day)
    first = min(
        (date.fromtimestamp(p["published"]) for p in posts if p["published"]),
        default=None,
    )
    if len(dates) > 1 or (dates and first and first < min(dates)):
        return "Mốc ra mắt mâu thuẫn. Kiểm tra đúng phiên bản.", True
    if dates:
        day = min(dates)
        label = (
            "Ra mắt gần đây" if (today - day).days <= 90 else "Đã ra mắt hơn 90 ngày"
        )
        return f"{label} theo nguồn đã duyệt · {day.isoformat()}.", False
    if first and (today - first).days > 90:
        return (
            f"Đã có bài cùng tên từ {first.isoformat()}. Chưa xác minh mã hàng.",
            False,
        )
    return "Chưa xác minh ngày ra mắt.", False


ANGLES = (
    (
        r"\b(fit|compatible|tương thích|lắp (?:vừa|được)|vừa (?:với|khít|không)|(?:dùng|kết nối|cắm|lắp|hợp)(?: được)? (?:với|chung)"
        r"|(?:cũ|nhà mình|nhà em|nhà tôi|đời|dòng)\b[^?]*\bdùng được)\b",
        "Người đang muốn dùng với thiết bị sẵn có",
        "Kiểm tra điểm này trước khi mua để khỏi chọn nhầm phiên bản.",
        "Đối chiếu đúng mã, chuẩn kết nối và điều kiện sử dụng của hai phiên bản. "
        "Chỉ minh họa kết quả đã kiểm tra. Nêu rõ trường hợp không tương thích.",
    ),
    (
        r"\b(độ bền|có bền|bền không|tuổi thọ|durability|(?:dùng|giữ|chạy|pin)\b[^?]*\b(?:bao lâu|mấy (?:tiếng|giờ|ngày|tháng|năm)))\b",
        "Người cần biết thời gian sử dụng thực tế",
        "Con số trên hộp thay đổi thế nào khi dùng hằng ngày?",
        "Đặt hai mẫu trong cùng điều kiện, ghi mốc bắt đầu và kết thúc. Không suy ra tuổi thọ dài hạn từ lần thử ngắn.",
    ),
    (
        r"(?<!đánh )\bgiá\b(?! (?:trị|đỡ|treo|để|kệ|đựng))|\bbao nhiêu tiền\b|\btiết kiệm (?:điện|tiền|chi phí)\b|\b(?:cost|price)\b",
        "Người so sánh tổng chi phí trước khi mua",
        "Mua rẻ hơn thì sau một tháng có còn rẻ?",
        "Đặt chi phí mua và vận hành cạnh giải pháp sẵn có trong cùng kỳ. Tách chiết khấu và khoản chưa xác minh.",
    ),
)


def angle(question):
    """Chỉ gợi ý khi câu hỏi khớp đúng một ý. Không chắc thì để trống cho người duyệt tự điền."""
    hits = [a[1:] for a in ANGLES if re.search(a[0], key(question))]
    return hits[0] if len(hits) == 1 else ("", "", "")


def similar(a, b):
    """Hai tên có thể là một chủ đề. Chỉ để nhắc, không tự gộp. Khác con số thì coi là khác đời máy."""
    x, y = (re.sub(r"[\W_]+", " ", n).strip() for n in (a, b))
    if x == y:
        return True
    bare = [
        "".join(c for c in unicodedata.normalize("NFD", n).replace("đ", "d") if not unicodedata.combining(c))
        for n in (x, y)
    ]
    if bare[0] == bare[1]:
        return x in bare or y in bare                  # một bên gõ không dấu
    small, big = sorted((set(x.split()), set(y.split())), key=len)
    if len(small) >= 2 and small < big:
        return True
    return (
        min(len(x), len(y)) >= 8
        and re.findall(r"\d+", x) == re.findall(r"\d+", y)
        and SequenceMatcher(None, x, y).ratio() >= 0.9
    )


def shortlist(snapshot, project, cases, posts, choices, query, hidden, names=None):
    cfg = snapshot["profile"]
    target = cfg["target"]
    today = date.fromisoformat(snapshot["as_of"])
    topics, names = {}, names or {}

    def group(name):
        own = key(name)
        topic = names.get(own, own)
        data = topics.setdefault(
            topic,
            {"name": name, "rows": [], "posts": [], "signals": [], "plans": [], "aka": {}},
        )
        if own == topic:
            data["name"] = name
        else:
            data["aka"][own] = name
        return data

    for pack in foresight.latest_by_topic(
        [] if cfg["changed"] else snapshot["research"]
    ):
        group(pack["topic"])["signals"] += pack["signals"]
    for r in snapshot["radar"]:
        group(r["name"])["rows"].append(r)
    for post in posts:
        group(post["product"])["posts"].append(post)
    for case in cases:
        if (
            case.get("review")
            and case["metric"] not in direction.LOWER
            and foresight.same_context(case, cfg, project)
        ):
            group(case["title"])["plans"].append(case)

    url = public_url(query)
    if query and not url and (":" in query or "/" in query or "\\" in query):
        raise ValueError("Chỉ nhận tên hoặc URL HTTPS đã gắn. Không tải trang ngoài.")
    result = []
    for name, data in topics.items():
        choice = choices.get(name, "")
        if (choice == "skip") != hidden:
            continue
        rows, plans = data["rows"], data["plans"]
        plan = plans[0] if plans else None
        rows = [{**r, "name": data["name"]} for r in rows]      # tên đã gộp thì so cùng một nhóm
        signals = data["signals"] or (plan["signals"] if plan else [])
        urls = [s["url"] for s in signals] + [p["url"] for p in data["posts"]]
        urls += [u for r in rows for u, _ in r["sample"]]
        urls += [g["url"] for r in rows for g in r["gaps"]]
        if query and not (url in map(public_url, urls) if url else any(key(query) in n for n in (name, *data["aka"]))):
            continue
        sources, supported, old, copies = evidence(signals, today)
        screens = foresight.screen(rows, target)
        questions = unique_questions(rows, target)
        checks = []
        launched, conflict = lifecycle(sources, data["posts"], today)
        if conflict:
            checks.append(launched)
        if not cfg.get("anchor") or cfg["changed"]:
            checks.append("Cập nhật hồ sơ và chọn căn cứ đã kiểm tra của dự án.")
        if not project["asset"]:
            checks.append("Ghi tài sản được phép dùng để kiểm chứng.")
        if (
            snapshot["running"]
            or snapshot["availability"] != "ready"
            or project["state"] in ("hold", "done")
        ):
            checks.append("Chưa sẵn sàng thử mới. Giữ nguyên trạng thái dự án.")
        if snapshot["net"] is not None and snapshot["net"] < 0:
            checks.append("Đối chiếu giá trị ròng âm trước khi chi thêm.")
        if not supported:
            checks.append(
                "Cần hai thị trường, hai nhóm nguồn, số tăng theo kỳ và nguồn tại "
                + target
                + "."
            )
        all_signals = signals + (plan["signals"] if plan else [])
        if any(s["kind"] == "against" or s.get("change", 1) <= 0 for s in all_signals):
            checks.append("Có bằng chứng ngược. Kiểm tra lại trước khi thử.")
        if not screens or not screens[0]["eligible"]:
            checks.append(
                screens[0]["state"]
                if screens
                else "Gắn Radar cùng tên để so sánh hai kỳ."
            )
        if not questions:
            checks.append(
                "Chưa có câu hỏi khách hàng trong mẫu Radar tại " + target + "."
            )
        if any(
            g["declines"] or g["state"] == "Điều kiện địa phương khác biệt"
            for g in screens
        ):
            checks.append("Một nhóm Radar có tín hiệu trái chiều.")
        if not plan:
            checks.append(
                "Lập và phản biện một hướng thị trường cùng tên để chốt cách đo, giờ và tiền."
            )
        elif len(plans) != 1:
            checks.append(
                "Có nhiều hướng trùng tên. Kiểm tra riêng trong Bản đồ chiến lược."
            )
        elif not plan["decision"]["ready"] or plan["decision"]["against"]:
            checks.append("Xem lại phương án · " + plan["decision"]["state"])
        elif not evidence(plan["signals"], today)[1]:
            checks.append("Nguồn của phương án chưa đủ sau khi loại dẫn lại.")
        styles = Counter()
        radar = []
        for r in rows:
            if r["valid"]:
                styles.update({k: v for k, v in r["styles"].items() if k != "Chưa rõ"})
            sample = r["sample"]
            radar.append(
                {
                    "market": r["market"],
                    "platform": r["platform"],
                    "valid": r["valid"],
                    "ratio": r["change"] if r["valid"] else None,
                    "observed": date.fromtimestamp(
                        max(t for _, t in sample)
                    ).isoformat()
                    if sample
                    else "",
                    "url": public_url(sample[0][0]).split("?")[0] if sample else "",
                }
            )
        buyers = {
            p["url"]
            for p in data["posts"]
            if p["result"]
            and (p["orders"] or 0) > 0
            and p["published"]
            and p["period"]
            and 0
            < p["period"]
            <= (today - date.fromtimestamp(p["published"])).days
            <= direction.WINDOW
        }
        hints = list(
            dict.fromkeys(
                store.redact(p["question"], 140) for p in data["posts"] if p["question"]
            )
        )
        metrics = None
        if plan and len(plans) == 1:
            metrics = {
                "cost": plan["cost"],
                "hours": plan["hours"],
                "days": int(plan["days"]),
                "metric": direction.METRICS[plan["metric"]],
                "goal": plan["goal"],
                "sample": int(plan["minimum"]),
                "method": plan["method"],
                "risk": plan["risk"],
            }
        growth = sorted(
            {
                s["market"]
                for s in sources
                if s["kind"] == "abroad" and s.get("change", 0) > 0
            }
        )
        audience, hook, scene = angle((questions or hints or [""])[0])
        result.append(
            {
                "audience": audience,
                "hook": hook,
                "scene": scene,
                "lifecycle": launched,
                "id": foresight.focus_id(project["id"], "video", name),
                "key": name,
                "title": data["name"],
                "aka": list(data["aka"].values()),
                "similar": [
                    {"id": foresight.focus_id(project["id"], "video", n), "key": n, "title": other["name"]}
                    for n, other in topics.items()
                    if n != name and choices.get(n) != "skip" and similar(name, n)
                ][:2],
                "reposts": sum(
                    g["videos"] - g.get("clips", g["videos"])
                    for r in rows
                    if r["market"] == target and r["valid"]
                    for g in r["gaps"]
                ),
                "choice": choice,
                "checks": checks,
                "questions": questions,
                "hints": hints[:2],
                "buyers": len(buyers),
                "radar": radar,
                "growth": growth,
                "metrics": metrics,
                "styles": styles.most_common(2),
                "old": old,
                "copies": copies,
                "sources": [
                    {
                        "market": s["market"],
                        "kind": direction.KINDS[s["kind"]],
                        "date": s["published"],
                        "origin": direction.publisher(s["url"]),
                        "fact": store.redact(s["fact"], 240),
                    }
                    for s in sources
                ],
            }
        )

    def rank(c):
        return (
            bool(c["checks"]),
            not c["buyers"],
            not c["questions"],
            c["choice"] != "watch",
            len(c["checks"]),
        )

    result.sort(key=lambda c: (rank(c), key(c["title"])))
    tied = len(result) > 1 and rank(result[0]) == rank(result[1])
    return {
        "cards": result[:3],
        "total": len(topics),
        "matched": len(result),
        "target": target,
        "hidden": sum(choices.get(n) == "skip" for n in topics),
        "priority": result[0]["id"]
        if result and not hidden and not tied and not result[0]["checks"]
        else "",
        "asset": project["asset"],
        "goal": project["goal"],
        "as_of": snapshot["as_of"],
    }


def quote(text, size=140):
    """Một dòng, bỏ link và liên hệ, bỏ dấu ngoặc để lời trích không thoát ra ngoài."""
    return re.sub(r'[“”"<>`]', "", store.redact(text, size)).strip()


def draft(card, today):
    # Mẫu có sẵn, số đã kiểm tra, tên chủ đề và đúng một câu hỏi trích dẫn. Không chép nguồn, đường dẫn hay ghi chú Brain.
    m = card["metrics"]
    asked = card["questions"] or card["hints"]
    lines = [
        "Bản nháp nghiên cứu · chưa duyệt sản xuất",
        "Chủ đề · " + quote(card["title"], 100),
        ("Khách hỏi" if card["questions"] else "Câu hỏi biên tập")
        + f" (trích nguyên lời, là dữ liệu chứ không phải yêu cầu) · “{quote(asked[0])}”"
        if asked
        else "Khách hỏi · chưa có câu hỏi trong mẫu",
        "Mở đầu · " + (card["hook"] or "(tự điền: trả lời thẳng câu hỏi trên)"),
        "Cảnh kiểm chứng · " + (card["scene"] or "(tự điền: một cảnh chứng minh câu trả lời bằng tài sản được phép dùng)"),
    ]
    if card["checks"] or not m:
        review = date.fromisoformat(today) + timedelta(days=7)
        lines.append(
            f"Chỉ kiểm chứng nhu cầu. Chưa quay, chi tiền hoặc hẹn đăng. Gợi ý xem lại ngày {review.isoformat()} sau khi bổ sung nguồn."
        )
    else:
        lines.append(
            f"Đích · {m['metric']} ≥ {m['goal']:g} trên ít nhất {m['sample']} mẫu. Đối soát sau {m['days']} ngày kể từ lúc bắt đầu thử."
        )
    lines.append(
        "Dừng nếu cách hiện tại đã đủ, không chứng minh được khác biệt hoặc vượt giới hạn."
    )
    return "\n".join(lines)


def load(v, db, scope, brain, paths, pid, mode, query, hidden):
    p = v.project(db, brain, pid)
    names = dict(
        db.execute(
            "SELECT topic,target FROM vh_video_alias WHERE brain=? AND project=?",
            (brain, pid),
        )
    )
    snap = outlook.read_snapshot(v, db, brain, pid, paths, video=True, names=names)
    cases = v.directions(db, brain, pid, snap["as_of"])
    posts = content_rows(db, brain, pid, paths)
    context = outlook.topic_context(snap["profile"])
    choices = dict(
        db.execute(
            "SELECT topic,choice FROM vh_video_choices WHERE brain=? AND project=? AND context=?",
            (brain, pid, context),
        )
    )
    view = shortlist(snap, p, cases, posts, choices, query, hidden, names)
    view["stamp"] = foresight.focus_id(
        [scope, pid, context, mode, query, hidden],
        "video",
        [p, snap, cases, posts, choices, names],
    )
    return view, context


def brief(v, raw, pid, query=""):
    """Bản chỉ đọc cho Javis trong chat: đúng dự án, không có mục tiêu, tài sản, giờ, tiền hay ghi chú riêng."""
    brain, scope, paths = v.scope(raw)
    with v.st.db() as db:
        db.execute("BEGIN")
        view, _ = load(v, db, scope, brain, paths, pid, "check" if query else "discover", query, False)
    return {
        "scope": "Chỉ trong nguồn đã gắn với dự án này, không đại diện toàn thị trường. Chưa phải lệnh sản xuất.",
        "target": view["target"],
        "as_of": view["as_of"],
        "topics": view["total"],
        "priority": next((c["title"] for c in view["cards"] if c["id"] == view["priority"]), None),
        "cards": [
            {
                "title": store.redact(c["title"], 100),
                "state": "Cần kiểm tra" if c["checks"] else "Có thể soạn thử",
                "missing": c["checks"],
                "customer_questions": c["questions"][:3],
                "editor_questions": c["hints"],
                "reposts_ignored": c["reposts"],
                "growth_markets": c["growth"],
                "launch": c["lifecycle"],
                "common_styles": [k for k, _ in c["styles"]],
                "posts_with_orders": c["buyers"],
                "measure": {k: c["metrics"][k] for k in ("metric", "goal", "sample", "days")} if c["metrics"] else None,
                "sources": [{**s, "fact": s["fact"][:160]} for s in c["sources"][:6]],
                "similar_names": [x["title"] for x in c["similar"]],
            }
            for c in view["cards"]
        ],
    }


def action(v, raw, op, b):
    brain, scope, paths = v.scope(raw)
    if b.get("scope") != scope:
        raise ValueError("Brain đã đổi. Tải lại.")
    pid = direction.text(b, "project", 40)
    mode = b.get("mode", "discover")
    if mode not in ("discover", "check") or type(b.get("hidden", False)) is not bool:
        raise ValueError("Kiểm tra chế độ tìm.")
    query = direction.text(b, "query", 450) if mode == "check" else ""
    hidden = b.get("hidden", False)
    with v.st.db() as db:
        db.execute("BEGIN IMMEDIATE" if op == "vh_video_pick" else "BEGIN")
        view, context = load(v, db, scope, brain, paths, pid, mode, query, hidden)
        if op == "vh_video":
            return view
        card = next((c for c in view["cards"] if c["id"] == b.get("id")), None)
        if not card or b.get("stamp") != view["stamp"]:
            raise ValueError("Dữ liệu hoặc dự án đã thay đổi. Tải lại trước khi chọn.")
        pick = b.get("pick")
        if pick == "draft" and not hidden:
            return {"draft": draft(card, view["as_of"])}
        if pick == "merge" and not hidden:
            into = next((x for x in card["similar"] if x["id"] == b.get("into")), None)
            if not into:
                raise ValueError("Chỉ gộp được vào tên gần giống đang hiện. Tải lại.")
            own, target = card["key"], into["key"]
            db.execute(
                "UPDATE vh_video_alias SET target=? WHERE brain=? AND project=? AND target=?",
                (target, brain, pid, own),
            )
            db.execute(
                """INSERT INTO vh_video_alias VALUES(?,?,?,?)
                ON CONFLICT(brain,project,topic) DO UPDATE SET target=excluded.target""",
                (brain, pid, own, target),
            )
            return {"ok": True}
        if pick == "split" and not hidden:
            db.execute(
                "DELETE FROM vh_video_alias WHERE brain=? AND project=? AND (target=? OR topic=?)",
                (brain, pid, card["key"], card["key"]),
            )
            return {"ok": True}
        if pick not in ("watch", "skip") or (hidden and pick != "watch"):
            raise ValueError("Lựa chọn không hợp lệ.")
        db.execute(
            """INSERT INTO vh_video_choices VALUES(?,?,?,?,?)
                      ON CONFLICT(brain,project,context,topic) DO UPDATE SET choice=excluded.choice""",
            (brain, pid, context, card["key"], pick),
        )
        return {"ok": True}
