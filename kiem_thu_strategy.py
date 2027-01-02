"""Real SQLite, synthetic Brain, no agent or external services."""

import asyncio
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from unittest.mock import patch

import kiem_thu_daily as previous
from kiem_thu_rnd import Context, pl
from mh import value, strategy


class Strategy(unittest.TestCase):
    setUp = previous.Daily.setUp
    go = previous.Daily.go
    create = previous.Daily.create
    ready = previous.Daily.ready
    profile = previous.Daily.profile
    pair = previous.Daily.pair
    vote = previous.Daily.vote

    def read(self):
        return self.go("strategy")

    def decide(self, r, v="repeat", **kw):
        data = dict(
            selected=r["selected"],
            stamp=r["stamp"],
            verdict=v,
            reason="Actual result",
            next="On new evidence",
        )
        return self.go("strategy_review", **dict(data, **kw))

    def finish(self, **kwargs):
        cid = self.ready()
        self.go("start", case=cid, revision=2)

        class Future(date):
            @classmethod
            def today(cls):
                return date.today() + timedelta(days=3)

        with patch.object(value, "date", Future):
            assert self.read()["phase"] == "due"
            self.go("finish", case=cid, revision=3, **dict(self.result, **kwargs))
        return self.read()

    def test_no_signal_or_host_writes(self):
        assert self.read()["phase"] == "setup"
        self.profile()
        assert self.read()["phase"] == "empty"
        assert len(self.read()["layers"]) == 6
        assert not self.read()["choices"]
        self.assertRaises(ValueError, self.decide, self.read())
        for table in ("jobs", "vh_inbox", "vh_usage", "vh_measures"):
            assert self.store.rows("SELECT * FROM " + table) == []
        assert not list(self.a.iterdir())

    def test_case_review_and_repeat(self):
        self.profile()
        r = self.finish()
        assert r["phase"] == "hit" and "repeat" in r["choices"]
        assert "private receipt" not in str(r)
        self.decide(r)
        assert self.read()["phase"] == "recorded"
        assert self.read()["saved"]["reason"] == "Actual result"
        assert not self.go("outlook")["snapshot"]["last"]
        self.assertRaises(ValueError, self.decide, r)
        assert not self.go("dashboard")["measures"] and not list(self.a.iterdir())
        assert "Actual result" in self.go("preview")["text"]

    def test_short_sample(self):
        self.profile()
        r = self.finish(sample=1)
        assert r["phase"] == "small_sample"
        self.assertRaises(ValueError, self.decide, r)
        self.decide(r, "revise")

    def test_limits(self):
        self.profile()
        r = self.finish(cost=13)
        assert r["phase"] == "over_limit"
        self.assertRaises(ValueError, self.decide, r)

    def test_miss(self):
        self.profile()
        r = self.finish(actual=0)
        assert r["phase"] == "miss"
        self.assertRaises(ValueError, self.decide, r)
        self.decide(r, "stop")

    def test_active_priority_and_cancel(self):
        self.profile()
        self.pair(1)
        other = self.read()
        cid = self.ready()
        assert self.read()["phase"] == "choose"
        self.go("start", case=cid, revision=2)
        self.vote("time")
        assert self.go("strategy", selected=other["selected"])["phase"] == "wait"
        self.go("cancel", case=cid, revision=3, reason="Stop")
        assert self.read()["phase"] == "paused"
        self.vote("ready")
        case = next(x for x in self.read()["options"] if x["kind"] == "case")
        r = self.go("strategy", selected=case["id"])
        assert r["phase"] == "cancelled"
        self.assertRaises(ValueError, self.decide, r)

    def test_switch_anchor(self):
        self.profile()
        cid = self.ready()
        assert self.read()["phase"] == "ready"
        other = self.go(
            "note",
            kind="asset",
            title="Other",
            reason="New",
            evidence="Proof",
            next="Test",
        )["id"]
        self.profile(anchor=other)
        assert self.read()["phase"] == "context"
        self.assertRaises(ValueError, self.go, "start", case=cid, revision=2)
        self.go("edit", goal="Changed", asset="New", state="active")
        assert self.read()["phase"] == "stale"

    def test_pairs_validated_in_context(self):
        self.profile()
        self.pair(1)
        assert self.read()["phase"] == "collect"
        for i in range(2, 6):
            self.pair(i)
        r = self.read()
        assert r["phase"] == "replicate"
        self.profile(target="US")
        assert self.read()["phase"] == "context"
        self.assertRaises(ValueError, self.decide, r)

    def test_invalidated_and_legacy(self):
        self.profile()
        for i in range(4):
            self.pair(i)
        record = self.pair(4)
        r = self.read()
        self.go("cancel_pair", record=record, reason="Correction")
        self.assertRaises(ValueError, self.decide, r)
        self.store.run("DELETE FROM vh_pair_context")
        self.pair(5)
        assert self.read()["phase"] == "context"

    def test_pair_warning(self):
        self.profile()
        self.pair(1, quality="fail")
        r = self.read()
        assert r["phase"] == "quality"
        self.assertRaises(ValueError, self.decide, r)
        self.decide(r, "stop")
        assert self.read()["phase"] == "recorded"

    def test_quota(self):
        self.profile()
        for i in range(5):
            self.pair(i, new_calls=4)
        assert self.read()["phase"] == "quota"
        self.assertRaises(ValueError, self.decide, self.read())

    def test_review_race_and_separation(self):
        self.profile()
        for i in range(5):
            self.pair(i)
        r = self.read()
        p = self.go("create", name="B", kind="marketing", goal="Other")["id"]
        self.assertRaises(ValueError, self.decide, r, project=p)
        self.assertRaises(ValueError, self.go, "strategy", scope="stale")
        self.assertRaises(ValueError, self.v.strategy_view, self.b, self.p)

        def attempt(_):
            try:
                return self.decide(r)["ok"]
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=3) as pool:
            assert sum(pool.map(attempt, range(3))) == 1
        assert len(self.store.rows("SELECT * FROM vh_strategy_reviews")) == 1

    def test_javis_brief(self):
        self.profile()
        self.ready(title="secret-text")
        ctx = Context(str(self.root))
        ctx.vault_root = str(self.a)
        pl.register(ctx)

        def invoke():
            return asyncio.run(
                ctx.tools["mkt_value"](dict(view="strategy", project=self.p), ctx)
            )

        result = invoke()
        assert "ready" in result and "phase" in result
        assert all(
            s not in result
            for s in [
                "secret",
                "Own process",
                "private context",
                "Internal",
                "http",
                "Discounts",
                str(self.a),
            ]
        )
        assert len(strategy.brief(self.read())) == 5
        ctx.vault_root = str(self.b)
        assert "phase" not in invoke()
        assert not self.store.get("brain")

    def test_opposing_signal_and_rejected_review(self):
        self.profile()
        data = self.src + [
            dict(
                self.src[-1],
                kind="against",
                fact="Different promotion",
                url="https://example.org/price",
            )
        ]
        import json

        cid = self.ready(sources=json.dumps(data))
        r = self.read()
        assert r["phase"] == "counter" and "Different promotion" in str(r["layers"])
        self.go(
            "review",
            case=cid,
            revision=2,
            verdict="stop",
            finding="No demand",
            counter="Biased",
        )
        assert self.read()["phase"] == "rejected"
        self.assertRaises(ValueError, self.go, "start", case=cid, revision=3)

    def test_review_requires_current_profile(self):
        self.profile()
        report = self.finish()
        for change in (dict(cap=30), dict(cap=30, hours=4),
                       dict(cap=30, hours=4, boundary="No uploads")):
            self.profile(**change)
            self.assertRaises(ValueError, self.decide, report)
            report = self.read()
            assert report["phase"] == "hit"
        self.decide(report)
        self.profile()
        assert self.read()["phase"] == "recorded"
        assert len(self.store.rows("SELECT * FROM vh_strategy_reviews")) == 1

    def test_review_requires_current_value_even_when_net_positive(self):
        self.profile()
        old = self.finish()
        assert "Chưa có kỳ đo" in str(old["layers"])
        self.go(
            "measure",
            begin=(date.today() - timedelta(days=1)).isoformat(),
            end=date.today().isoformat(),
            work="Internal",
            revenue=0, saved=123456, cost=5, hours=0,
            evidence="Private voucher", confirmed=True,
        )
        current = self.read()
        assert current["phase"] == old["phase"] == "hit"
        assert "chưa bù chi phí" in str(current["layers"])
        assert "123,456" in str(current["layers"])
        assert "Private voucher" not in str(current)
        assert "123" not in str(strategy.brief(current))
        self.assertRaises(ValueError, self.decide, old)
        self.decide(current)
        assert self.read()["phase"] == "recorded"

    def test_money_guard(self):
        self.profile()
        for i in range(5):
            self.pair(i)
        r = self.read()
        self.go(
            "measure",
            begin=(date.today() - timedelta(days=1)).isoformat(),
            end=date.today().isoformat(),
            work="Negative",
            revenue=0,
            saved=0,
            cost=5,
            hours=0,
            evidence="Proof",
            confirmed=True,
        )
        assert self.read()["phase"] == "cost"
        self.assertRaises(ValueError, self.decide, r)

    def test_older_relevant_evidence(self):
        ct = pl.content_mod.Content(self.store)
        with self.store.db() as db:
            for n in range(65):
                db.execute(
                    "INSERT INTO content_runs(id,product,sku,variant,brain,rating,rating_note,finished) VALUES(?,?,?,?,?,?,?,?)",
                    (
                        str(n),
                        "Test",
                        "",
                        "",
                        str(self.a),
                        "good",
                        "Keep" if n == 0 else "Unrelated",
                        n,
                    ),
                )
                db.execute(
                    "INSERT INTO content_asks VALUES(?,?)",
                    (str(n), "Correct" if n == 0 else "Other"),
                )
        me = ct.start(dict(product="Test", question="correct"), str(self.a))[0]
        got = ct.lessons(me)          # câu đúng đứng đầu dù cũ nhất, câu khác có nhãn và không đẩy mất
        assert got[0] == "Dùng được · Keep" and len(got) == 4
        assert all(x.startswith("[Khi trả lời câu khác: Other] ") for x in got[1:])

    def test_content_question_and_project(self):
        ct = pl.content_mod.Content(self.store)

        def new(question):
            return ct.start(
                dict(product="Bottle", question=question, again=True), str(self.a)
            )[0]

        first = new("Wash?")
        self.store.run(
            "UPDATE content_runs SET rating='good',rating_note='Private note' WHERE id=?",
            (first["id"],),
        )
        with self.store.db() as db:
            idx = db.execute(
                "INSERT INTO content_results(run,version,direction,hook,url,orders,commission,hours) VALUES(?,1,'A','Intro','post',7,900,1)",
                (first["id"],),
            ).lastrowid
            db.execute("INSERT INTO result_windows VALUES(?,7,NULL,1)", (idx,))
        same = new(" WASH? ")
        assert len(ct.lessons(same)) == 2 and "chưa biết" in ct.lessons(same)[1]
        for q in ("How hot?", ""):
            got = ct.lessons(new(q))
            assert len(got) == 2 and all("[Khi trả lời câu khác: Wash?]" in x for x in got)
        # Gắn bài cũ vào dự án không được làm lượt mới, luôn chưa gắn, mất bài học.
        self.go("source", kind="content", ref=first["id"])
        assert len(ct.lessons(same)) == 2
        self.go("source", kind="content", ref=same["id"])
        assert len(ct.lessons(same)) == 2
        b = self.go("create", name="other", kind="marketing", goal="test")["id"]
        other = new("Wash?")
        self.go("source", kind="content", ref=other["id"], project=b)
        assert not ct.lessons(other)


if __name__ == "__main__":
    # The cross-platform strategy job also covers video decisions.
    from kiem_thu_video import Video  # noqa: F401

    unittest.main()
