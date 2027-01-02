"""Private local decision and value register. No external calls, schedules or AI."""

from __future__ import annotations

import hashlib
import json
import os
import re
import secrets
import time
from datetime import date, timedelta
from pathlib import Path

from .radar import norm, number
from . import direction, outlook, strategy, store, video

SCHEMA = """
CREATE TABLE IF NOT EXISTS vh_strategy_reviews(
 brain TEXT,project TEXT,stamp TEXT,note TEXT NOT NULL,verdict TEXT NOT NULL,subject TEXT NOT NULL,
 PRIMARY KEY(brain,project,stamp));
CREATE TABLE IF NOT EXISTS vh_pair_context(
 pair TEXT PRIMARY KEY,context TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS vh_directions(
 id TEXT PRIMARY KEY, brain TEXT NOT NULL, project TEXT NOT NULL, body TEXT NOT NULL, created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS vh_directions_scope ON vh_directions(brain,project,created);
CREATE TABLE IF NOT EXISTS vh_projects(
 id TEXT PRIMARY KEY, brain TEXT NOT NULL, name TEXT NOT NULL, name_key TEXT NOT NULL,
 kind TEXT NOT NULL, goal TEXT NOT NULL, asset TEXT NOT NULL, state TEXT NOT NULL,
 created REAL NOT NULL, UNIQUE(brain,name_key));
CREATE TABLE IF NOT EXISTS vh_links(
 brain TEXT NOT NULL, a TEXT NOT NULL, b TEXT NOT NULL, reason TEXT NOT NULL,
 PRIMARY KEY(brain,a,b));
CREATE TABLE IF NOT EXISTS vh_sources(
 brain TEXT NOT NULL, project TEXT NOT NULL, kind TEXT NOT NULL, ref TEXT NOT NULL,
 PRIMARY KEY(brain,kind,ref));
CREATE INDEX IF NOT EXISTS vh_source_ref ON vh_sources(kind,ref);
CREATE TABLE IF NOT EXISTS vh_notes(
 id TEXT PRIMARY KEY, brain TEXT NOT NULL, project TEXT NOT NULL, kind TEXT NOT NULL,
 title TEXT NOT NULL, reason TEXT NOT NULL, evidence TEXT NOT NULL, next TEXT NOT NULL,
 created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS vh_notes_scope ON vh_notes(brain,project,created);
CREATE TABLE IF NOT EXISTS vh_friction(
 id TEXT PRIMARY KEY, brain TEXT NOT NULL, project TEXT NOT NULL, task TEXT NOT NULL,
 task_key TEXT NOT NULL, event TEXT NOT NULL, minutes REAL NOT NULL, evidence TEXT NOT NULL,
 created REAL NOT NULL, UNIQUE(brain,project,event));
CREATE TABLE IF NOT EXISTS vh_pairs(
 id TEXT PRIMARY KEY,brain TEXT NOT NULL,project TEXT NOT NULL,batch TEXT NOT NULL,
 ref TEXT NOT NULL,before_min REAL NOT NULL,after_min REAL NOT NULL,setup REAL NOT NULL,
 old_calls INTEGER NOT NULL,new_calls INTEGER NOT NULL,quality TEXT NOT NULL,
 created REAL NOT NULL,void_reason TEXT NOT NULL DEFAULT '');
CREATE UNIQUE INDEX IF NOT EXISTS vh_active_pairs ON vh_pairs(brain,project,batch,ref) WHERE void_reason='';
CREATE TABLE IF NOT EXISTS vh_measures(
 id TEXT PRIMARY KEY, brain TEXT NOT NULL, project TEXT NOT NULL, work TEXT NOT NULL,
 begin TEXT NOT NULL, end TEXT NOT NULL, revenue REAL NOT NULL, saved REAL NOT NULL,
 cost REAL NOT NULL, hours REAL NOT NULL, evidence TEXT NOT NULL, confirmed INTEGER NOT NULL,
 void_reason TEXT NOT NULL DEFAULT '', created REAL NOT NULL);
CREATE INDEX IF NOT EXISTS vh_measures_scope ON vh_measures(brain,project,begin,end);
CREATE TABLE IF NOT EXISTS vh_budget(
 brain TEXT NOT NULL, month TEXT NOT NULL, provider TEXT NOT NULL, unit TEXT NOT NULL,
 cap REAL NOT NULL, PRIMARY KEY(brain,month,provider,unit));
CREATE TABLE IF NOT EXISTS vh_usage(
 id TEXT PRIMARY KEY, brain TEXT NOT NULL, project TEXT NOT NULL, month TEXT NOT NULL,
 provider TEXT NOT NULL, unit TEXT NOT NULL, amount REAL NOT NULL, ref TEXT NOT NULL,
 void_reason TEXT NOT NULL DEFAULT '', created REAL NOT NULL, UNIQUE(brain,month,provider,unit,ref));
CREATE INDEX IF NOT EXISTS vh_usage_scope ON vh_usage(brain,month,provider,unit);
"""
KINDS = {
    "marketing": "Marketing",
    "software": "Phần mềm",
    "business": "Kinh doanh",
    "operations": "Vận hành",
    "research": "Nghiên cứu",
}
STATES = {
    "idea": "Ý tưởng",
    "active": "Đang làm",
    "hold": "Tạm dừng",
    "done": "Hoàn thành",
}
NOTES = {
    "strategy": "Chiến lược",
    "asset": "Lợi thế riêng",
    "decision": "Quyết định",
    "lesson": "Bài học",
    "opportunity": "Cơ hội",
    "software": "Nhu cầu phần mềm",
}
PROVIDERS = {
    "codex": "Codex",
    "claude": "Claude",
    "antigravity": "Antigravity",
    "other": "AI khác",
}
UNITS = {"calls": "Lượt", "tokens": "Token", "vnd": "Đồng"}
MAX_PROJECTS = 100


def field(b, key, limit, required=True):
    raw = b.get(key, "")
    if not isinstance(raw, str):
        raise ValueError("Trường chữ không hợp lệ.")
    s = re.sub(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]+", " ", raw).strip()
    if len(s) > limit or (required and not s):
        raise ValueError("Kiểm tra nội dung trường " + key)
    return s


def choice(b, name, choices):
    value = b.get(name)
    if not isinstance(value, str) or value not in choices:
        raise ValueError("Chọn giá trị hợp lệ cho " + name)
    return value


def day(b, key):
    s = field(b, key, 10)
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        raise ValueError("Ngày theo định dạng YYYY-MM-DD.")
    return date.fromisoformat(s)


def month(b):
    s = field(b, "month", 7)
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", s) or s[:4] < "2000":
        raise ValueError("Chọn tháng hợp lệ.")
    return s


def num(b, key, hi=1e12, lo=0):
    if isinstance(b.get(key), bool):
        raise ValueError("Cần số liệu.")
    return number(b, key, hi, lo)


def now_month():
    return date.today().strftime("%Y-%m")


def identity(root):
    """Only server-selected Brain paths, never a request path."""
    if not root:
        raise ValueError("Chọn Brain trong Cài đặt trước.")
    p = Path(root)
    if not p.is_absolute() or not p.is_dir():
        raise ValueError("Brain chưa có thư mục hợp lệ trên máy Javis.")
    p = p.resolve(strict=True)
    return str(p), hashlib.sha256(os.fsencode(p)).hexdigest()[:32]


def slug():
    return "vh-" + secrets.token_hex(12)


class Value:
    def __init__(self, st, rd):
        self.st, self.rd = st, rd
        with st.db() as db:
            db.executescript(SCHEMA + outlook.DDL + video.DDL)

    def project(self, db, brain, pid):
        row = db.execute(
            "SELECT * FROM vh_projects WHERE brain=? AND id=?", (brain, pid)
        ).fetchone()
        if not row:
            raise ValueError("Dự án không thuộc Brain đang chọn.")
        return dict(row)

    def scope(self, raw):
        root, token = identity(raw)
        # Preserve exact legacy Brain identity for sources on all platforms.
        return root, token, tuple(dict.fromkeys((str(raw), root)))

    def legacy(self, db, paths):
        wild = ",".join("?" for _ in paths)
        rd = db.execute(
            f"SELECT id,name,platform,market FROM rd_projects WHERE brain IN ({wild}) ORDER BY created DESC LIMIT 100",
            paths,
        )
        rd = [dict(x) for x in rd]
        ct = db.execute(
            f"SELECT id,product,sku,stage,ai_runs FROM content_runs WHERE brain IN ({wild}) ORDER BY created DESC LIMIT 100",
            paths,
        )
        ct = [dict(x) for x in ct]
        count = db.execute(
            f"SELECT COALESCE(SUM(ai_runs),0) FROM content_runs WHERE brain IN ({wild})",
            paths,
        ).fetchone()[0]
        return rd, ct, count

    def waiting(self, raw):
        """Đếm việc chờ chủ trong Brain này cho mục Đang chờ bạn. Không có Brain hợp lệ thì coi như không có gì."""
        try:
            brain, _, paths = self.scope(raw)
        except (ValueError, OSError):
            return dict(agent=0, tests=0, trials=0)
        wild, today = ",".join("?" for _ in paths), date.today().isoformat()
        with self.st.db() as db:
            agent = db.execute(
                "SELECT COUNT(*) FROM vh_inbox WHERE brain=? AND status='review'", (brain,)
            ).fetchone()[0]
            tests = db.execute(
                f"""SELECT COUNT(*) FROM rd_tests t JOIN rd_projects p ON p.id=t.project
                WHERE p.brain IN ({wild}) AND t.finished IS NULL AND t.created+t.days*86400<=?""",
                (*paths, time.time()),
            ).fetchone()[0]
            cases = [
                json.loads(r[0])
                for r in db.execute(
                    "SELECT body FROM vh_directions WHERE brain=?", (brain,)
                )
            ]
        trials = sum(
            bool(c.get("started") and c["due"] <= today)
            and not c.get("result")
            and not c.get("cancelled")
            for c in cases
        )
        return dict(agent=agent, tests=tests, trials=trials)

    def posts(self, db, brain, paths):
        """Bài đã đối soát hoa hồng ở Hướng nội dung mà sổ giá trị chưa cộng kỳ đo đó. Mỗi bài lấy kỳ dài nhất."""
        wild = ",".join("?" for _ in paths)
        rows = db.execute(
            f"""SELECT x.id,x.run,x.version,x.url,x.commission,w.period,w.cost,p.published,r.product,
            (SELECT s.project FROM vh_sources s WHERE s.brain=? AND s.kind='content' AND s.ref=x.run) project
            FROM content_results x JOIN result_windows w ON w.result=x.id JOIN content_runs r ON r.id=x.run
            JOIN published_posts p ON p.run=x.run AND p.url=x.url AND p.brain=r.brain
            WHERE r.brain IN ({wild}) AND w.confirmed=1 AND x.commission IS NOT NULL
            ORDER BY w.period DESC,x.id DESC LIMIT 200""",
            (brain, *paths),
        )
        out = {}
        for r in rows:
            if r["url"] in out:
                continue
            x = dict(r, work=norm("bài đã đăng " + hashlib.sha256(r["url"].encode()).hexdigest()[:12]))
            begin = date.fromtimestamp(x.pop("published"))
            x.update(
                begin=begin.isoformat(),
                end=(begin + timedelta(days=x["period"])).isoformat(),
            )
            old = db.execute(
                "SELECT id,end FROM vh_measures WHERE brain=? AND work=? AND void_reason='' ORDER BY end DESC",
                (brain, x["work"]),
            ).fetchone()
            x["old"] = old["id"] if old else ""
            out[r["url"]] = None if old and old["end"] >= x["end"] else x
        return [x for x in out.values() if x]

    def values(self, db, brain):
        rows = db.execute(
            """SELECT project,COUNT(*) n,SUM(revenue) revenue,SUM(saved) saved,SUM(cost) cost,SUM(hours) hours
          FROM vh_measures WHERE brain=? AND confirmed=1 AND void_reason='' GROUP BY project""",
            (brain,),
        )
        return {
            r["project"]: {k: r[k] for k in ("n", "revenue", "saved", "cost", "hours")}
            for r in rows
        }

    def quotas(self, db, brain, m):
        budgets = {
            (r["provider"], r["unit"]): r["cap"]
            for r in db.execute(
                "SELECT * FROM vh_budget WHERE brain=? AND month=?", (brain, m)
            )
        }
        usage = {
            (r["provider"], r["unit"]): r["used"]
            for r in db.execute(
                """SELECT provider,unit,SUM(amount) used FROM vh_usage WHERE brain=? AND month=? AND void_reason=''
            GROUP BY provider,unit""",
                (brain, m),
            )
        }
        return [
            dict(
                provider=p,
                unit=u,
                cap=budgets.get((p, u)),
                used=usage.get((p, u), 0),
                remaining=round(budgets[p, u] - usage.get((p, u), 0), 6)
                if (p, u) in budgets
                else None,
            )
            for p, u in sorted(budgets.keys() | usage.keys())
        ]

    def dashboard(self, raw, m=None):
        brain, token, paths = self.scope(raw)
        m = m or now_month()
        with self.st.db() as db:
            projects = [
                dict(x)
                for x in db.execute(
                    "SELECT id,name,kind,goal,asset,state FROM vh_projects WHERE brain=? ORDER BY created DESC",
                    (brain,),
                )
            ]
            links = [
                dict(x)
                for x in db.execute(
                    "SELECT a,b,reason FROM vh_links WHERE brain=?", (brain,)
                )
            ]
            refs = [
                dict(x)
                for x in db.execute(
                    "SELECT project,kind,ref FROM vh_sources WHERE brain=?", (brain,)
                )
            ]
            rd, ct, calls = self.legacy(db, paths)
            money = self.values(db, brain)
            friction = [
                dict(x)
                for x in db.execute(
                    """SELECT project,MIN(task) task,COUNT(*) n,ROUND(SUM(minutes),2) minutes
                FROM vh_open_friction WHERE brain=? GROUP BY project,task_key HAVING COUNT(*)>=2 ORDER BY minutes DESC LIMIT 20""",
                    (brain,),
                )
            ]
            quotas = self.quotas(db, brain, m)
            posts = self.posts(db, brain, paths)[:30]
            notes = [
                dict(x)
                for x in db.execute(
                    "SELECT id,project,kind,title,reason,evidence,next,created FROM vh_notes WHERE brain=? ORDER BY created DESC,id DESC LIMIT 100",
                    (brain,),
                )
            ]
            measures = [
                dict(x)
                for x in db.execute(
                    """SELECT id,project,work,begin,end,revenue,saved,cost,hours,evidence,confirmed,void_reason
                FROM vh_measures WHERE brain=? ORDER BY created DESC LIMIT 100""",
                    (brain,),
                )
            ]
            usage = [
                dict(x)
                for x in db.execute(
                    """SELECT id,project,provider,unit,amount,ref,void_reason FROM vh_usage
                WHERE brain=? AND month=? ORDER BY created DESC LIMIT 100""",
                    (brain, m),
                )
            ]
        for p in projects:
            p.update(money.get(p["id"], dict(n=0, revenue=0, saved=0, cost=0, hours=0)))
            p["net"] = round(p["revenue"] + p["saved"] - p["cost"], 2)
        return dict(
            brain=Path(brain).name,
            scope=token,
            projects=projects,
            links=links,
            refs=refs,
            research=rd,
            scripts=ct,
            ai_runs=calls,
            friction=friction,
            notes=notes,
            measures=measures,
            posts=posts,
            month=m,
            quotas=quotas,
            usage=usage,
            providers=PROVIDERS,
            units=UNITS,
            kinds=KINDS,
            states=STATES,
            note_kinds=NOTES,
        )

    def opportunities(self, raw, pid):
        brain, _, paths = self.scope(raw)
        with self.st.db() as db:
            self.project(db, brain, pid)
            sources = [
                dict(r)
                for r in db.execute(
                    "SELECT kind,ref FROM vh_sources WHERE brain=? AND project=?",
                    (brain, pid),
                )
            ]
            rr, _, _ = self.legacy(db, paths)
            lookup = {r["id"]: r for r in rr}
            pains = [
                dict(r)
                for r in db.execute(
                    """SELECT MIN(task) task,COUNT(*) n,ROUND(SUM(minutes),2) minutes
                  FROM vh_open_friction WHERE brain=? AND project=? GROUP BY task_key HAVING COUNT(*)>=2 ORDER BY minutes DESC LIMIT 10""",
                    (brain, pid),
                )
            ]
        out = []
        for s in sources:
            if s["kind"] != "radar" or s["ref"] not in lookup:
                continue
            row = self.st.one(
                "SELECT id,brain FROM rd_projects WHERE id=?", (s["ref"],)
            )
            if not row or row["brain"] not in paths:
                continue
            report = self.rd.report(self.rd.project(row["brain"], row["id"]))[
                "analysis"
            ]
            out.append(
                dict(
                    source=s["ref"],
                    title=lookup[s["ref"]]["name"],
                    decision=report["decision"],
                    why=report["why"],
                    caution=report["caution"],
                    samples=report["samples"],
                    channels=report["channels"],
                    gaps=[
                        {k: q[k] for k in ("question", "videos", "clips", "url")}
                        for q in report["gaps"][:3]
                    ],
                )
            )
        return {"market": out, "software": pains}

    def project_notes(self, raw, pid):
        brain, _, _ = self.scope(raw)
        return self.st.rows(
            "SELECT id,project,kind,title,reason,evidence,next,created FROM vh_notes WHERE brain=? AND project=? ORDER BY created DESC,id DESC LIMIT 8",
            (brain, pid),
        )

    def directions(self, db, brain, pid, today):
        rows = db.execute(
            "SELECT body FROM vh_directions WHERE brain=? AND project=? ORDER BY created DESC,id DESC",
            (brain, pid),
        )
        project = self.project(db, brain, pid)
        cfg = outlook.profile(db, brain, project)
        ready_today = outlook.available(db, brain, pid)
        cases = []
        for row in rows:
            c = json.loads(row[0])
            decision = direction.decide(c, today)
            if not c.get("started") and (
                c["context"] != dict(goal=project["goal"], asset=project["asset"])
                or project["state"] in {"hold", "done"}
            ):
                decision.update(ready=False, state="Cần xem lại dự án")
                decision["next"].insert(
                    0,
                    "Xem lại trạng thái, mục tiêu và tài sản hiện tại. Đối chiếu lại trước khi thử.",
                )
            if (
                not c.get("started")
                and cfg["anchor"]
                and (
                    cfg["changed"]
                    or (c.get("anchor") and not outlook.foresight.same_context(c,cfg,project))
                    or c["target"] != cfg["target"]
                    or c["hours"] > cfg["hours"]
                    or c["cost"] > cfg["cap"]
                )
            ):
                decision.update(ready=False, state="Chưa phù hợp với hồ sơ Brain")
                decision["next"].insert(
                    0,
                    "Đối chiếu lại căn cứ Brain, thị trường, mục tiêu, trần thời gian và chi phí trong hồ sơ.",
                )
            if not c.get("started") and not ready_today:
                decision.update(ready=False, state="Tạm ngưng thử mới")
                decision["next"].insert(0, "Kiểm tra lại điều kiện trong thẻ hôm nay.")
            # The portable export strips decision. Preserve the host veto,
            # without storing a transient veto in the database.
            if not c.get("started"):
                c["proposed_limits"] = direction.resource_limits(c, cfg)
                if decision["state"] in {
                    "Cần xem lại dự án", "Chưa phù hợp với hồ sơ Brain", "Tạm ngưng thử mới"
                }:
                    c["start_block"] = decision["state"]
            cases.append(dict(c, decision=decision))
        return cases

    def direction_action(self, act, b, raw):
        brain, token, _ = self.scope(raw)
        if b.get("scope") != token:
            raise ValueError("Brain đã đổi.")
        pid = field(b, "project", 40)
        today = date.today().isoformat()
        with self.st.db() as db:
            db.execute("BEGIN IMMEDIATE" if act != "vh_paths" else "BEGIN")
            p = self.project(db, brain, pid)
            cases = self.directions(db, brain, pid, today)
            if act == "vh_paths":
                anchors = [
                    dict(r)
                    for r in db.execute(
                        "SELECT id,kind,title,reason,next FROM vh_notes WHERE brain=? AND project=? ORDER BY created DESC LIMIT 100",
                        (brain, pid),
                    )
                ]
                return dict(
                    cases=cases,
                    priority=direction.prioritize(cases),
                    anchors=anchors,
                    metrics=direction.METRICS,
                    seed=direction.SEED,
                    workflow_seed=direction.WORKFLOW_SEED,
                    schema=direction.SCHEMA,
                    today=today,
                )
            if act == "vh_propose":
                if len(cases) >= 60:
                    raise ValueError("Đã có 60 hướng trong dự án.")
                c = direction.validate(
                    dict(b, signals=direction.parse_items(b.get("sources"))), today
                )
                if any(norm(x["title"]) == norm(c["title"]) for x in cases) or not norm(
                    c["title"]
                ):
                    raise ValueError("Đặt tên riêng cho mỗi hướng hoặc phiên bản thử.")
                anchor = field(b, "anchor", 40, False)
                if anchor:
                    n = db.execute(
                        "SELECT id,kind,title,reason,next FROM vh_notes WHERE brain=? AND project=? AND id=?",
                        (brain, pid, anchor),
                    ).fetchone()
                    if not n:
                        raise ValueError("Ghi nhớ không thuộc dự án.")
                    c["anchor"] = dict(n)
                c.update(
                    id=slug(),
                    created=today,
                    revision=1,
                    context=dict(goal=p["goal"], asset=p["asset"]),
                )
                db.execute(
                    "INSERT INTO vh_directions VALUES(?,?,?,?,?)",
                    (
                        c["id"],
                        brain,
                        pid,
                        json.dumps(c, ensure_ascii=False),
                        time.time(),
                    ),
                )
                return {"ok": True, "id": c["id"]}
            cid = field(b, "case", 40)
            c = next((x for x in cases if x["id"] == cid), None)
            if not c or str(c["revision"]) != str(b.get("revision")):
                raise ValueError("Hướng đã thay đổi hoặc không thuộc dự án. Tải lại.")
            decision = c.pop("decision")
            c.pop("start_block", None)
            limits = c.pop("proposed_limits", None)
            if act == "vh_review":
                if c.get("started"):
                    raise ValueError("Phép thử đã khóa.")
                if not c.get("anchor"):
                    n = db.execute(
                        "SELECT id,kind,title,reason,next FROM vh_notes WHERE brain=? AND project=? AND id=?",
                        (brain, pid, field(b, "anchor", 40)),
                    ).fetchone()
                    if not n:
                        raise ValueError("Cần chọn ghi nhớ thuộc dự án.")
                    c["anchor"] = dict(n)
                if b.get("sources"):
                    c["signals"] = direction.signals(
                        direction.parse_items(b["sources"]), c["target"], today
                    )
                c["review"] = dict(
                    date=today,
                    verdict=choice(b, "verdict", {"try", "stop"}),
                    finding=field(b, "finding", 450),
                    counter=field(b, "counter", 450),
                )
                c["context"] = dict(goal=p["goal"], asset=p["asset"])
            elif act == "vh_start":
                if (
                    not decision["ready"]
                    or c["context"] != dict(goal=p["goal"], asset=p["asset"])
                    or p["state"] in ("hold", "done")
                ):
                    raise ValueError(
                        "Xem xét lại căn cứ, trạng thái và nguồn lực trước khi thử."
                    )
                if any(
                    x.get("started") and not x.get("cancelled") and not x.get("result")
                    for x in cases
                ):
                    raise ValueError(
                        "Đã có một phép thử đang chạy trong dự án. Đối chiếu kết quả trước."
                    )
                # Calculated from the live profile under this same BEGIN IMMEDIATE.
                # Keep old readers safe too: cap/available now hold effective ceilings.
                c["locked_limits"] = limits
                c["available"], c["cap"] = limits["hours"], limits["cost"]
                c["started"] = today
                c["due"] = (
                    date.fromisoformat(today) + timedelta(days=int(c["days"]))
                ).isoformat()
            elif act == "vh_finish":
                if (
                    c.get("cancelled")
                    or not c.get("started")
                    or c.get("result")
                    or today < c["due"]
                ):
                    raise ValueError("Chỉ kết luận một lần khi đã đến hạn.")
                c["result"] = dict(direction.outcome(b, c), date=today)
                post = store.linked_post(db, b, str(raw), c["days"])
                if post:
                    linked = db.execute(
                        "SELECT project FROM vh_sources WHERE brain=? AND kind='content' AND ref=?",
                        (brain, post["run"]),
                    ).fetchone()
                    if linked and linked[0] != pid:
                        raise ValueError("Bài đăng đã gắn với dự án khác.")
                    result = c["result"]
                    store.check_post_values(post, hours=result["hours"], cost=result["cost"])
                    if c["metric"] == "orders":
                        store.check_post_values(post, orders=result["actual"])
                    elif c["metric"] == "margin":
                        if post["commission"] is None or result["actual"] != post["commission"] - post["cost"]:
                            raise ValueError("Lãi không khớp số đã đối soát.")
                    evidence = f"{post['period']} ngày · {post['url']}"[:200]
                    if result["evidence"] != evidence:
                        raise ValueError("Mã đối chiếu không khớp bài đăng.")
                    result["post_result"] = post["id"]
                state = direction.decide(c, today)["state"]
                r = c["result"]
                db.execute(
                    "INSERT INTO vh_notes VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        slug(),
                        brain,
                        pid,
                        "lesson",
                        c["title"],
                        state + " · " + r["lesson"],
                        r["evidence"],
                        r["next"],
                        time.time(),
                    ),
                )
            elif act == "vh_cancel":
                if c.get("cancelled") or not c.get("started") or c.get("result"):
                    raise ValueError("Không có thử nghiệm đang chạy.")
                reason = field(b, "reason", 400)
                c["cancelled"] = dict(date=today, reason=reason)
                db.execute(
                    "INSERT INTO vh_notes VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        slug(),
                        brain,
                        pid,
                        "lesson",
                        c["title"],
                        "Dừng sớm · " + reason,
                        cid,
                        "Kiểm tra nguyên nhân trước khi thử lại.",
                        time.time(),
                    ),
                )
            else:
                raise ValueError("Thao tác không hợp lệ.")
            c["revision"] += 1
            db.execute(
                "UPDATE vh_directions SET body=? WHERE brain=? AND project=? AND id=?",
                (json.dumps(c, ensure_ascii=False), brain, pid, cid),
            )
            return {"ok": True, "id": cid}

    def strategy_view(self, raw, pid, selected="", review=None):
        brain, _, _ = self.scope(raw)
        today = date.today().isoformat()
        with self.st.db() as db:
            db.execute("BEGIN IMMEDIATE" if review is not None else "BEGIN")
            p = self.project(db, brain, pid)
            cfg = outlook.profile(db, brain, p)
            cases = self.directions(db, brain, pid, today)
            batches = outlook.batches(db, brain, pid)
            context = outlook.topic_context(cfg)
            bound = {
                r[0]
                for r in db.execute(
                    """SELECT q.id FROM vh_pairs q JOIN vh_pair_context t ON q.id=t.pair
                   WHERE q.brain=? AND q.project=? AND t.context=? AND q.void_reason='' """,
                    (brain, pid, context),
                )
            }
            for batch in batches:
                batch["matched"] = all(row["id"] in bound for row in batch["rows"])
            money = self.values(db, brain).get(pid)
            report = strategy.assess(
                p,
                cfg,
                cases,
                batches,
                outlook.available(db, brain, pid),
                money,
                today,
                selected,
            )
            # Preserve the pilot's decision key across budget edits. A form,
            # however, is valid only for the context the reviewer actually saw.
            decision_key = report["stamp"]
            report["stamp"] = outlook.foresight.focus_id(
                decision_key, "review", [p["state"], cfg, money, report["layers"]]
            )
            saved = db.execute(
                """SELECT n.title,n.reason,n.next FROM vh_strategy_reviews s JOIN vh_notes n
                    ON n.brain=s.brain AND n.project=s.project AND n.id=s.note
                    WHERE s.brain=? AND s.project=? AND s.stamp=?""",
                (brain, pid, decision_key),
            ).fetchone()
            if saved:
                report.update(
                    phase="recorded",
                    step=strategy.STEPS["recorded"],
                    choices={},
                    saved=dict(saved),
                )
            if review is None:
                return report
            if (
                not selected
                or selected != report["selected"]
                or review.get("stamp") != report["stamp"]
                or not report["choices"]
            ):
                raise ValueError(
                    "Kết quả chưa đủ, đã thay đổi hoặc đã có quyết định. Tải lại trước khi ghi."
                )
            verdict = choice(review, "verdict", report["choices"])
            note = slug()
            db.execute(
                "INSERT INTO vh_notes VALUES(?,?,?,?,?,?,?,?,?)",
                (
                    note,
                    brain,
                    pid,
                    "decision",
                    strategy.VERDICTS[verdict] + " · " + report["name"],
                    field(review, "reason", 400),
                    decision_key,
                    field(review, "next", 400),
                    time.time(),
                ),
            )
            db.execute(
                "INSERT INTO vh_strategy_reviews VALUES(?,?,?,?,?,?)",
                (brain, pid, decision_key, note, verdict, selected),
            )
            return {"ok": True, "id": note}

    def direction_brief(self, raw, pid):
        brain, _, _ = self.scope(raw)
        with self.st.db() as db:
            self.project(db, brain, pid)
            cases = self.directions(db, brain, pid, date.today().isoformat())
        return [
            dict(
                title=c["title"],
                target=c["target"],
                state=c["decision"]["state"],
                next=c["decision"]["next"],
                metric=direction.METRICS[c["metric"]],
                due=c.get("due"),
                lesson=c.get("result", {}).get("lesson"),
            )
            for c in cases[:10]
        ]

    def summary(self, raw, pid=None):
        """Explicit tool call in the active Brain. No bulk raw data, no writes."""
        d = self.dashboard(raw)
        if not pid:
            return {
                "brain": d["brain"],
                "projects": [
                    {
                        k: p[k]
                        for k in ("id", "name", "kind", "state", "net", "hours", "n")
                    }
                    for p in d["projects"][:30]
                ],
                "ai_runs": d["ai_runs"],
                "quotas": d["quotas"],
            }
        p = next((p for p in d["projects"] if p["id"] == pid), None)
        if not p:
            return {"error": "Dự án không thuộc Brain đang chọn."}
        return dict(
            project=p,
            notes=self.project_notes(raw, pid),
            links=[l for l in d["links"] if pid in (l["a"], l["b"])][:12],
            opportunities=self.opportunities(raw, pid),
            directions=self.direction_brief(raw, pid),
        )

    def preview(self, raw, pid):
        """Explicit export only: Markdown from our own approved project data, no arbitrary file reads."""
        data = self.dashboard(raw)
        p = next((x for x in data["projects"] if x["id"] == pid), None)
        if not p:
            raise ValueError("Dự án không thuộc Brain đang chọn.")
        # Avoid including raw evidence references, links, and ledger data in Brain exports.
        text = (
            f"# Marketing Hub · {p['name']}\n\n"
            f"> Bản ghi dự án do chủ Brain chọn lưu. Các nhận định cần kiểm chứng.\n\n"
            f"- Mục tiêu: {p['goal']}\n- Lợi thế: {p['asset']}\n- Trạng thái: {STATES[p['state']]}\n"
            f"- Số kỳ đo đã xác nhận: {p['n']}\n\n## Quyết định và bài học gần nhất\n"
        )
        for n in self.project_notes(raw, pid):
            text += f"\n- {NOTES[n['kind']]} · {n['title']}\n  - Lý do: {n['reason']}\n  - Việc tiếp: {n['next']}\n"
        with self.st.db() as db:
            root, _, _ = self.scope(raw)
            cfg = outlook.profile(db, root, self.project(db, root, pid))
        if cfg["anchor"]:
            text += (
                "\n## Căn cứ định hướng\n\n- Thị trường: "
                + cfg["target"]
                + "\n- Ghi nhớ đã chọn: "
                + cfg["anchor"]["title"]
                + "\n- Điều kiện: "
                + cfg["boundary"]
                + "\n"
            )
        briefs = self.direction_brief(raw, pid)
        if briefs:
            text += "\n## Định hướng và điều kiện xem lại\n"
            for item in briefs:
                text += f"\n- {item['title']} · {item['target']} · {item['state']} · {item['metric']}\n"
                if item["due"]:
                    text += "  - Hạn đối chiếu: " + item["due"] + "\n"
                for step in item["next"]:
                    text += "  - " + step + "\n"
        text += (
            "\nNguồn chi tiết và số liệu kinh tế vẫn trong kho cục bộ Marketing Hub.\n"
        )
        digest = hashlib.sha256(text.encode("utf-8")).hexdigest()
        return {"text": text, "digest": digest, "filename": f"{pid}-{digest[:16]}.md"}

    def export(self, raw, b):
        pid = field(b, "project", 40)
        p = self.preview(raw, pid)
        if b.get("digest") != p["digest"]:
            raise ValueError("Bản xem trước đã đổi. Xem lại trước khi lưu.")
        root, _, _ = self.scope(raw)
        target = Path(root) / "Marketing Hub - Tri thuc"
        # Refuse symlinks, including Windows junctions where Python supports them.
        if target.is_symlink() or getattr(target, "is_junction", lambda: False)():
            raise ValueError("Thư mục ghi chú là liên kết. Không ghi ra ngoài Brain.")
        target.mkdir(exist_ok=True)
        if target.resolve().parent != Path(root) or not target.is_dir():
            raise ValueError("Thư mục ghi chú không nằm trong Brain.")
        path = target / p["filename"]
        try:
            # Exclusive creation: never overwrite existing Brain notes or follow a final symlink.
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
            if (
                os.name == "posix"
                and hasattr(os, "O_NOFOLLOW")
                and hasattr(os, "O_DIRECTORY")
            ):
                # Pin the directory descriptor, so a concurrent symlink swap cannot redirect the write.
                parent = os.open(root, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
                try:
                    folder = os.open(
                        target.name,
                        os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW,
                        dir_fd=parent,
                    )
                    try:
                        fd = os.open(
                            path.name, flags | os.O_NOFOLLOW, 0o600, dir_fd=folder
                        )
                    finally:
                        os.close(folder)
                finally:
                    os.close(parent)
            else:
                fd = os.open(path, flags, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write(p["text"])
        except FileExistsError:
            raise ValueError(
                "Ghi chú cùng phiên bản đã tồn tại. Không ghi đè."
            ) from None
        return {"ok": True, "note": "Marketing Hub - Tri thuc/" + p["filename"]}

    def action(self, action, b, raw):
        brain, token, paths = self.scope(raw)
        if action == "vh_dashboard":
            return self.dashboard(raw, month(b) if b.get("month") else None)
        if token != b.get("scope"):
            raise ValueError("Brain đã đổi. Tải lại mục Giá trị trước khi thao tác.")
        if action in {
            "vh_outlook",
            "vh_feedback",
            "vh_profile",
            "vh_ticket",
            "vh_moderate",
            "vh_seen",
        }:
            return outlook.action(self, raw, action, b)
        if action in {
            "vh_paths",
            "vh_propose",
            "vh_review",
            "vh_start",
            "vh_finish",
            "vh_cancel",
        }:
            return self.direction_action(action, b, raw)
        if action in ("vh_video", "vh_video_pick"):
            return video.action(self, raw, action, b)
        if action in ("vh_strategy","vh_strategy_review"):
            return self.strategy_view(raw,field(b,"project",40),field(b,"selected",64,False),
                      b if action=="vh_strategy_review" else None)
        if action == "vh_opportunities":
            return self.opportunities(raw, field(b, "project", 40))
        if action == "vh_preview":
            return self.preview(raw, field(b, "project", 40))
        if action == "vh_export":
            return self.export(raw, b)
        pid = b.get("project")
        ident = slug()
        now = time.time()
        with self.st.db() as db:
            db.execute("BEGIN IMMEDIATE")
            if action == "vh_create":
                if (
                    db.execute(
                        "SELECT COUNT(*) FROM vh_projects WHERE brain=?", (brain,)
                    ).fetchone()[0]
                    >= MAX_PROJECTS
                ):
                    raise ValueError("Brain đã có 100 dự án.")
                name = field(b, "name", 120)
                key = norm(name)
                if (
                    not key
                    or db.execute(
                        "SELECT 1 FROM vh_projects WHERE brain=? AND name_key=?",
                        (brain, key),
                    ).fetchone()
                ):
                    raise ValueError("Tên dự án đã có hoặc không hợp lệ.")
                db.execute(
                    "INSERT INTO vh_projects VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        ident,
                        brain,
                        name,
                        key,
                        choice(b, "kind", KINDS),
                        field(b, "goal", 500),
                        field(b, "asset", 500, False),
                        "idea",
                        now,
                    ),
                )
                return {"ok": True, "id": ident}
            if action in ("vh_budget", "vh_usage", "vh_check_budget"):
                m, p, u = (
                    month(b),
                    choice(b, "provider", PROVIDERS),
                    choice(b, "unit", UNITS),
                )
                amount = num(b, "amount", 1e12, 0.000001)
                if u in ("calls", "tokens") and not amount.is_integer():
                    raise ValueError("Lượt và token phải là số nguyên.")
                if action == "vh_budget":
                    db.execute(
                        "INSERT INTO vh_budget VALUES(?,?,?,?,?) ON CONFLICT(brain,month,provider,unit) DO UPDATE SET cap=excluded.cap",
                        (brain, m, p, u, amount),
                    )
                elif action == "vh_usage":
                    if pid:
                        self.project(db, brain, pid)
                    ref = field(b, "ref", 200)
                    if db.execute(
                        "SELECT 1 FROM vh_usage WHERE brain=? AND month=? AND provider=? AND unit=? AND ref=?",
                        (brain, m, p, u, ref),
                    ).fetchone():
                        raise ValueError("Mã đối soát đã được ghi cho đơn vị này.")
                    db.execute(
                        "INSERT INTO vh_usage VALUES(?,?,?,?,?,?,?,?,?,?)",
                        (ident, brain, pid or "", m, p, u, amount, ref, "", now),
                    )
                else:
                    q = next(
                        (
                            q
                            for q in self.quotas(db, brain, m)
                            if (q["provider"], q["unit"]) == (p, u)
                        ),
                        None,
                    )
                    return {
                        "allowed": None
                        if not q or q["cap"] is None
                        else q["remaining"] >= amount,
                        "remaining": q["remaining"] if q else None,
                        "note": "Kiểm tra ngân sách ghi sổ, không gọi AI.",
                    }
                return {"ok": True}
            if action == "vh_void":
                table = {"measure": "vh_measures", "usage": "vh_usage"}.get(
                    b.get("kind", "")
                )
                if not table:
                    raise ValueError("Loại bản ghi không hợp lệ.")
                count = db.execute(
                    f"UPDATE {table} SET void_reason=? WHERE brain=? AND id=? AND void_reason=''",
                    (field(b, "reason", 300), brain, field(b, "record", 40)),
                ).rowcount
                if not count:
                    raise ValueError("Không có bản ghi còn hiệu lực trong Brain.")
                return {"ok": True}
            self.project(db, brain, pid)
            if action == "vh_edit":
                db.execute(
                    "UPDATE vh_projects SET goal=?,asset=?,state=? WHERE brain=? AND id=?",
                    (
                        field(b, "goal", 500),
                        field(b, "asset", 500, False),
                        choice(b, "state", STATES),
                        brain,
                        pid,
                    ),
                )
            elif action == "vh_state":
                db.execute(
                    "UPDATE vh_projects SET state=? WHERE brain=? AND id=?",
                    (choice(b, "state", STATES), brain, pid),
                )
            elif action == "vh_link":
                other = field(b, "other", 40)
                self.project(db, brain, other)
                if other == pid:
                    raise ValueError("Không nối dự án với chính nó.")
                a, z = sorted((pid, other))
                db.execute(
                    """INSERT INTO vh_links VALUES(?,?,?,?) ON CONFLICT(brain,a,b) DO UPDATE SET reason=excluded.reason""",
                    (brain, a, z, field(b, "reason", 240)),
                )
            elif action == "vh_unlink":
                other = field(b, "other", 40)
                self.project(db, brain, other)
                a, z = sorted((pid, other))
                db.execute(
                    "DELETE FROM vh_links WHERE brain=? AND a=? AND b=?", (brain, a, z)
                )
            elif action == "vh_source":
                kind = choice(b, "kind", {"radar", "content"})
                ref = field(b, "ref", 80)
                rows = self.legacy(db, paths)[0 if kind == "radar" else 1]
                if not any(x["id"] == ref for x in rows):
                    raise ValueError("Nguồn chưa thuộc Brain này.")
                linked = db.execute(
                    "SELECT project FROM vh_sources WHERE brain=? AND kind=? AND ref=?",
                    (brain, kind, ref),
                ).fetchone()
                if linked and linked["project"] != pid:
                    raise ValueError(
                        "Nguồn đã gắn một dự án khác. Dùng liên kết dự án."
                    )
                if (
                    not linked
                    and db.execute(
                        "SELECT COUNT(*) FROM vh_sources WHERE brain=? AND project=?",
                        (brain, pid),
                    ).fetchone()[0]
                    >= 10
                ):
                    raise ValueError("Mỗi dự án gắn tối đa 10 nguồn.")
                db.execute(
                    "INSERT OR IGNORE INTO vh_sources VALUES(?,?,?,?)",
                    (brain, pid, kind, ref),
                )
            elif action == "vh_unbind":
                db.execute(
                    "DELETE FROM vh_sources WHERE brain=? AND project=? AND kind=? AND ref=?",
                    (
                        brain,
                        pid,
                        choice(b, "kind", {"radar", "content"}),
                        field(b, "ref", 80),
                    ),
                )
            elif action == "vh_note":
                db.execute(
                    "INSERT INTO vh_notes VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        ident,
                        brain,
                        pid,
                        choice(b, "kind", NOTES),
                        field(b, "title", 180),
                        field(b, "reason", 800),
                        field(b, "evidence", 400),
                        field(b, "next", 400),
                        now,
                    ),
                )
            elif action == "vh_friction":
                task = field(b, "task", 160)
                event = field(b, "event", 140)
                if (
                    not norm(task)
                    or db.execute(
                        "SELECT 1 FROM vh_friction WHERE brain=? AND project=? AND event=?",
                        (brain, pid, event),
                    ).fetchone()
                ):
                    raise ValueError(
                        "Lần xảy ra đã được ghi hoặc tên công việc không hợp lệ."
                    )
                db.execute(
                    "INSERT INTO vh_friction VALUES(?,?,?,?,?,?,?,?,?)",
                    (
                        ident,
                        brain,
                        pid,
                        task,
                        norm(task),
                        event,
                        num(b, "minutes", 10080, 0.01),
                        field(b, "evidence", 400),
                        now,
                    ),
                )
            elif action == "vh_cancel_pair":
                count = db.execute(
                    "UPDATE vh_pairs SET void_reason=? WHERE brain=? AND project=? AND id=? AND void_reason=''",
                    (field(b, "reason", 300), brain, pid, field(b, "record", 40)),
                ).rowcount
                if not count:
                    raise ValueError("Cặp đo đã hủy hoặc ngoài dự án.")
            elif action == "vh_pair":
                batch, ref = (
                    outlook.foresight.key(field(b, k, 80)) for k in ("batch", "ref")
                )
                previous = db.execute(
                    "SELECT ref FROM vh_pairs WHERE brain=? AND project=? AND batch=? AND void_reason=''",
                    (brain, pid, batch),
                ).fetchall()
                if len(previous) >= 5 or any(row[0] == ref for row in previous):
                    raise ValueError(
                        "Trùng mã cặp hoặc đợt đã đủ 5 cặp. Kiểm tra lại trước khi ghi."
                    )
                minutes = [
                    num(b, k, 10080, 0 if k == "setup" else 0.01)
                    for k in ("before_min", "after_min", "setup")
                ]
                if any(round(x, 2) != x for x in minutes):
                    raise ValueError("Số phút tối đa hai chữ số thập phân.")
                calls = [num(b, k, 100000) for k in ("old_calls", "new_calls")]
                if not all(x.is_integer() for x in calls):
                    raise ValueError("Cần số lượt AI nguyên.")
                db.execute(
                    "INSERT INTO vh_pairs(id,brain,project,batch,ref,before_min,after_min,setup,old_calls,new_calls,quality,created) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        ident,
                        brain,
                        pid,
                        batch,
                        ref,
                        *minutes,
                        *calls,
                        choice(b, "quality", {"pass", "fail"}),
                        now,
                    ),
                )
                cfg=outlook.profile(db,brain,self.project(db,brain,pid))
                if cfg["anchor"] and not cfg["changed"]:
                    db.execute("INSERT INTO vh_pair_context VALUES(?,?)",(ident,outlook.topic_context(cfg)))
            elif action == "vh_from_post":
                post = next(
                    (x for x in self.posts(db, brain, paths) if str(x["id"]) == str(b.get("result"))),
                    None,
                )
                if not post:
                    raise ValueError("Bài này đã được cộng hoặc chưa đối soát hoa hồng.")
                if post["project"] and post["project"] != pid:
                    raise ValueError("Kịch bản của bài này đang gắn với dự án khác.")
                if not post["project"]:
                    if (
                        db.execute(
                            "SELECT COUNT(*) FROM vh_sources WHERE brain=? AND project=?",
                            (brain, pid),
                        ).fetchone()[0]
                        >= 10
                    ):
                        raise ValueError("Mỗi dự án gắn tối đa 10 nguồn.")
                    db.execute(
                        "INSERT INTO vh_sources VALUES(?,?,'content',?)",
                        (brain, pid, post["run"]),
                    )
                # Số 30 ngày đã gồm số 7 ngày: thay bản cũ, không cộng dồn.
                db.execute(
                    "UPDATE vh_measures SET void_reason=? WHERE brain=? AND work=? AND void_reason=''",
                    (f"Thay bằng kỳ {post['period']} ngày của cùng bài", brain, post["work"]),
                )
                db.execute(
                    "INSERT INTO vh_measures VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        ident,
                        brain,
                        pid,
                        post["work"],
                        post["begin"],
                        post["end"],
                        post["commission"],
                        0,
                        post["cost"] or 0,
                        0,
                        f"{post['product']} · bản {post['version']} · {post['period']} ngày · {post['url']}"[:500],
                        1,
                        "",
                        now,
                    ),
                )
            elif action == "vh_measure":
                begin, end = day(b, "begin"), day(b, "end")
                if not begin < end <= date.today():
                    raise ValueError(
                        "Chọn kỳ đã kết thúc, ngày kết thúc không tính vào kỳ."
                    )
                work = field(b, "work", 150)
                # One work reference per period, across projects, to prevent duplicate aggregates.
                # Estimated and confirmed entries cannot overlap for the same work.
                overlap = db.execute(
                    """SELECT 1 FROM vh_measures WHERE brain=? AND work=? AND void_reason='' AND begin<? AND end>?""",
                    (brain, norm(work), end.isoformat(), begin.isoformat()),
                ).fetchone()
                if not norm(work) or overlap:
                    raise ValueError(
                        "Mã công việc trùng kỳ. Hủy số sai trước khi nhập lại."
                    )
                db.execute(
                    "INSERT INTO vh_measures VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (
                        ident,
                        brain,
                        pid,
                        norm(work),
                        begin.isoformat(),
                        end.isoformat(),
                        num(b, "revenue"),
                        num(b, "saved"),
                        num(b, "cost"),
                        num(b, "hours", 100000, -100000),
                        field(b, "evidence", 500),
                        int(b.get("confirmed") in (True, "on")),
                        "",
                        now,
                    ),
                )
            else:
                raise ValueError("Không rõ thao tác.")
        return {"ok": True, "id": ident}
