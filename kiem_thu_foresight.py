"""End-to-end offline checks with actual Radar observations and Javis plugin handlers."""

import unittest, asyncio, json, subprocess, sys, time, re
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import kiem_thu_direction as old
from kiem_thu_rnd import Context, pl, Path
from mh import outlook, foresight


class Outlook(unittest.TestCase):
    setUp = old.Directions.setUp
    go = old.Directions.go
    create = old.Directions.create
    ready = old.Directions.ready

    def profile(self, **kw):
        return self.go(
            "profile",
            **dict(
                dict(
                    anchor=self.anchor,
                    boundary="No customer data",
                    target="VN",
                    hours=3,
                    cap=12,
                ),
                **kw,
            ),
        )

    def ticket(self, **kw):
        return self.go(
            "ticket",
            **dict(
                dict(
                    agent="research",
                    markets="GB, KR",
                    topic="Video shopping",
                    target="VN",
                    confirmed=True,
                ),
                **kw,
            ),
        )

    def payload(self, q):
        token = re.search(r"ticket=([a-zA-Z0-9_-]{32})", q["prompt"])[1]
        return dict(ticket=token, sources=json.dumps(self.src))

    def radar(self, market, rate, common=None, n=4):
        rd = self.v.rd
        ref = rd.create(
            dict(
                name="Test objects",
                platform="youtube",
                market=market,
                sources="@source" + market,
            ),
            str(self.a),
        )
        self.go("source", kind="radar", ref=ref)
        p = rd.project(str(self.a), ref)
        now = time.time()
        source = p["sources"][0]
        job = self.store.add_job(
            dict(
                origin="radar",
                kind="research",
                platform="youtube",
                source=source,
                url=source,
                run_id=ref,
                brain="",
            )
        )
        self.store.run(
            "UPDATE jobs SET status='done',finished=? WHERE id=?", (now, job)
        )
        with self.store.db() as db:
            for week in [1, 0]:
                for i in range(n):
                    vid = f"{common or market}-{week}-{i}"
                    observed = now - (7 * week + 1) * 86400
                    db.execute(
                        """insert into observations(event_key,job_id,run_id,platform,video_key,url,observed_at,posted_at,posted_precision,source_view,views,title,questions,channel,form)
                    values(?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                        (
                            market + vid,
                            job,
                            ref,
                            "youtube",
                            vid,
                            "https://www.youtube.com/watch?v=abc" + vid,
                            observed,
                            observed - 1.1 * 86400,
                            "hour",
                            "list",
                            int(100 * rate) if not week else 100,
                            "Item",
                            '["Does it fit?"]',
                            "https://www.youtube.com/@channel" + market + str(i),
                            "short",
                        ),
                    )
        return ref

    def test_agent_evidence(self):
        s = [dict(row, publisher="same") for row in self.src]

        def evaluate():
            return foresight.research_actions(
                [dict(topic="Trial", signals=s)], self.today
            )[0][0]

        self.assertEqual(evaluate(), "Cập nhật bằng chứng quốc tế")
        s[1]["publisher"] = "other"
        self.assertEqual(evaluate(), "Xác minh trên công việc thật")
        s[2]["published"] = "2000-01-01"
        self.assertEqual(evaluate(), "Đối chiếu tại nơi áp dụng")
        s[2]["kind"] = "against"
        self.assertEqual(evaluate(), "Đọc phản chứng trước")
        self.profile()
        args = self.payload(self.ticket())
        args["sources"] = json.dumps([dict(self.src[0], market="DE")])
        self.assertRaises(ValueError, outlook.submit, self.v, self.a, args)

    def test_public_example(self):
        data = self.go("outlook")["example"]
        sources = pl.value.direction.signals(data, "VN", "2026-12-31")
        self.assertEqual([x["market"] for x in sources], ["US", "GB", "VN"])
        self.assertEqual([s.get("change") for s in sources], [10.4, 9.1, None])
        self.assertFalse(self.go("paths")["cases"])

    def test_real_radar(self):
        self.profile()
        for market, growth in [("KR", 1.5), ("GB", 1.4), ("VN", 1.05)]:
            self.radar(market, growth)
        out = self.go("outlook")
        group = out["summary"]["groups"][0]
        self.assertTrue(group["eligible"], group)
        self.assertEqual(group["growth"], ["GB", "KR"])
        mark = out["summary"]["mark"]
        self.go("seen", mark=mark)
        self.assertEqual(self.go("outlook")["summary"]["updates"], [])
        self.store.run("update observations set views=70 where video_key like 'GB-0-%'")
        self.assertRaises(ValueError, self.go, "seen", mark=mark)
        after = self.go("outlook")["summary"]
        self.assertEqual(len(after["updates"]), 1)
        self.assertEqual(after["groups"][0]["state"], "Tín hiệu trái chiều")
        self.assertEqual(len(self.store.rows("select * from jobs")), 3)

    def test_shared_content_and_sparse(self):
        self.radar("US", 2, common="common")
        self.radar("GB", 2, common="common")
        self.radar("VN", 1.1, n=2)
        g = self.go("outlook")["summary"]["groups"][0]
        self.assertFalse(g["eligible"])
        self.assertEqual(g["growth"], [])
        self.assertEqual(sum(bool(r.get("duplicate")) for r in g["rows"]), 2)

    def test_failures(self):
        self.radar("US", 2)
        self.store.run("update jobs set status='failed'")
        self.assertFalse(self.go("outlook")["snapshot"]["radar"][0]["valid"])

    def test_project_constraints(self):
        self.profile(hours=1)
        cid = self.ready()
        self.assertRaises(ValueError, self.go, "start", case=cid, revision=2)
        self.profile()
        self.go("start", case=cid, revision=2)
        self.assertEqual(
            self.go("outlook")["summary"]["actions"][0]["what"], "Giữ nguyên phép thử"
        )
        self.go("cancel", case=cid, revision=3, reason="Not credible")
        self.assertEqual(
            self.go("outlook")["summary"]["actions"][0]["why"], "Not credible"
        )
        self.go("edit", state="active", goal="Updated", asset="Other")
        self.assertRaises(ValueError, self.ticket)

    def test_local_and_export(self):
        self.profile()
        for i in range(2):
            self.go(
                "friction",
                task="Check statements",
                event=str(i),
                evidence="Receipt",
                minutes=5,
            )
        snap = self.go("outlook")["snapshot"]
        self.assertEqual(snap["pain"]["minutes"], 10)
        self.assertNotIn("secret-voucher", str(snap))
        f = self.root / "test.json"
        f.write_text(json.dumps(snap), encoding="utf-8")
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-X",
                "utf8",
                str(Path(foresight.__file__).resolve()),
                str(f),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        self.assertIn("phần mềm", json.loads(result.stdout)["actions"][0]["what"])
        old_date = (date.today() + timedelta(days=3)).isoformat()
        self.assertTrue(
            any(
                a["what"] == "Đọc lại dữ liệu"
                for a in foresight.evaluate(snap, old_date)["actions"]
            )
        )

    def test_approval_and_scope(self):
        self.assertRaises(ValueError, self.ticket)
        self.profile()
        for bad in [
            dict(confirmed=False),
            dict(target="US"),
            dict(markets="KR,KR"),
            dict(topic="test@example.org"),
        ]:
            self.assertRaises(ValueError, self.ticket, **bad)
        q = self.ticket()
        payload = self.payload(q)
        self.assertNotIn("Internal", q["prompt"])
        self.assertNotIn(payload["ticket"], str(self.go("outlook")))
        self.assertRaises(ValueError, outlook.submit, self.v, self.b, payload)
        self.assertRaises(ValueError, self.ticket)
        self.assertRaises(
            ValueError, self.go, "moderate", ticket=q["id"], verdict="approved"
        )
        self.assertRaises(
            ValueError, outlook.submit, self.v, self.a, dict(payload, sources="[]")
        )
        self.assertEqual(outlook.submit(self.v, self.a, payload)["status"], "review")
        self.assertRaises(ValueError, outlook.submit, self.v, self.a, payload)
        self.go("moderate", ticket=q["id"], verdict="approved")
        self.assertEqual(self.go("outlook")["inbox"][0]["status"], "approved")
        self.assertFalse(self.go("paths")["cases"])
        self.assertEqual(
            self.go("outlook")["summary"]["actions"][0]["what"],
            "Xác minh trên công việc thật",
        )
        self.assertFalse(list(self.a.iterdir()))

    def test_atomic_and_cap(self):
        self.profile()

        def request(_):
            try:
                return self.ticket()
            except ValueError:
                return None

        with ThreadPoolExecutor(3) as ex:
            issued = list(filter(None, ex.map(request, range(3))))
        self.assertEqual(len(issued), 1)
        self.go("moderate", ticket=issued[0]["id"], verdict="discarded")
        for i in range(2):
            q = self.ticket()
            self.go("moderate", ticket=q["id"], verdict="discarded")
        self.assertEqual(self.go("outlook")["remaining"], 0)
        self.assertRaises(ValueError, self.ticket)

    def test_expiry_and_tool(self):
        self.profile()
        payload = self.payload(self.ticket())
        with patch("time.time", return_value=time.time() + 3601):
            self.assertRaises(ValueError, outlook.submit, self.v, self.a, payload)
        ctx = Context(str(self.root))
        ctx.vault_root = str(self.a)
        pl.register(ctx)
        answer = asyncio.run(ctx.tools["mkt_future_submit"](payload, ctx))
        self.assertEqual(json.loads(answer)["status"], "review")
        result = asyncio.run(
            ctx.tools["mkt_value"](dict(view="outlook", project=self.p), ctx)
        )
        self.assertNotIn("secret-voucher", result)
        self.assertIn("focus", result)
        self.assertFalse(self.store.get("brain"))
        ctx.vault_root = str(self.b)
        self.assertNotIn(
            "focus",
            asyncio.run(
                ctx.tools["mkt_value"](dict(view="outlook", project=self.p), ctx)
            ),
        )


if __name__ == "__main__":
    unittest.main()
