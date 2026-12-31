"""Pilot decisions against real SQLite and Radar, no agent or live Brain."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
import unittest
from unittest.mock import patch
import kiem_thu_foresight as legacy
from mh import foresight, value, outlook


class Daily(unittest.TestCase):
    setUp = legacy.Outlook.setUp
    profile = legacy.Outlook.profile
    ticket = legacy.Outlook.ticket
    go = legacy.Outlook.go
    radar = legacy.Outlook.radar
    ready = legacy.Outlook.ready
    create = legacy.Outlook.create

    def first(self):
        items = self.go("outlook")["summary"]["actions"]
        self.assertEqual(len(items), 1)
        return items[0]

    def vote(self, verdict):
        view = self.go("outlook")
        snap = view["snapshot"]
        choice = (
            snap["reviewed"][0]
            if verdict == "undo"
            else view["summary"]["actions"][0].get("key")
        )
        self.go("feedback", revision=snap["revision"], choice=choice, verdict=verdict)

    def friction(self, i, task="Compare", minutes=5):
        self.go(
            "friction", event=str(i), task=task, evidence="Receipt", minutes=minutes
        )

    def markets(self):
        self.profile()
        for m, r in [("VN", 1.05), ("KR", 1.5), ("GB", 1.4)]:
            self.radar(m, r)
        assert self.first()["kind"] == "market"

    def pair(self, i, **kw):
        data = dict(
            batch="Review",
            ref=f"case-{i}",
            before_min=7,
            after_min=4,
            setup=0,
            old_calls=1,
            new_calls=1,
            quality="pass",
        )
        return self.go("pair", **dict(data, **kw))["id"]

    def test_pairs(self):
        for i in range(5):
            self.pair(i, setup=7 if i == 0 else 0)
        report = self.go("outlook")
        batch = report["batches"][0]
        assert batch["net"] == 8 and batch["median"] == 3 and batch["extra_calls"] == 0
        assert "độc lập" in batch["outcome"]
        assert not self.go("dashboard")["measures"] and "case-0" not in str(
            report["snapshot"]
        )
        self.assertRaises(ValueError, self.pair, 6)
        assert self.go("outlook")["remaining"] == 3
        p = self.go("create", name="Other", kind="business", goal="Test")["id"]
        assert not self.go("outlook", project=p)["batches"]
        self.assertRaises(
            ValueError,
            self.go,
            "cancel_pair",
            record=batch["rows"][0]["id"],
            reason="Wrong",
            project=p,
        )

    def test_pair_guardrails(self):
        record = self.pair(1, quality="fail")
        assert "Dừng" in self.go("outlook")["batches"][0]["outcome"]
        self.assertRaises(ValueError, self.pair, 1, batch="  REVIEW ")
        for invalid in [
            dict(new_calls=1.5),
            dict(before_min=-1),
            dict(setup=0.001),
            dict(after_min="NaN"),
            dict(setup=-1),
            dict(quality="yes"),
            dict(old_calls=False),
        ]:
            self.assertRaises(ValueError, self.pair, 2, **invalid)
        self.go("cancel_pair", record=record, reason="Wrong")
        self.assertRaises(
            ValueError, self.go, "cancel_pair", record=record, reason="Again"
        )
        assert not self.go("outlook")["batches"]
        self.pair(1, new_calls=5)
        assert "Chưa đủ" in self.go("outlook")["batches"][0]["outcome"]
        for i in range(2, 6):
            self.pair(i)
        assert "chi phí AI" in self.go("outlook")["batches"][0]["outcome"]

    def test_outlier_or_setup_eats_benefit(self):
        for i in range(5):
            self.pair(i, before_min=60 if i == 0 else 3)
        batch = self.go("outlook")["batches"][0]
        assert (
            batch["net"] > 0 and batch["median"] < 0 and "Chưa có" in batch["outcome"]
        )
        for i in range(5):
            self.pair(i, batch="Setup", setup=20 if i == 0 else 0)
        batch = self.go("outlook")["batches"][0]
        assert (
            batch["net"] < 0 and batch["median"] > 0 and "Chưa có" in batch["outcome"]
        )

    def test_research_limited_to_original_context(self):
        self.profile()
        ticket = self.ticket()
        outlook.submit(self.v, self.a, legacy.Outlook.payload(self, ticket))
        self.go("moderate", ticket=ticket["id"], verdict="approved")
        assert self.first()["kind"] == "research"
        alternative = self.go(
            "note",
            kind="asset",
            title="Other",
            reason="Separate",
            evidence="Proof",
            next="Test",
        )["id"]
        self.profile(anchor=alternative)
        assert self.first()["kind"] == "quiet"
        assert self.go("outlook")["inbox"][0]["status"] == "approved"
        self.profile()
        assert self.first()["kind"] == "research"

    def test_seen_and_reversal(self):
        self.markets()
        self.go("seen", mark=self.go("outlook")["summary"]["mark"])
        assert self.first()["kind"] == "quiet"
        self.store.run("UPDATE observations SET views=70 WHERE video_key LIKE 'GB-0-%'")
        assert self.first()["what"] == "Tín hiệu trái chiều"

    def test_ignore_jitter_but_surface_different_question(self):
        self.markets()
        self.vote("known")
        self.store.run(
            "UPDATE observations SET views=155 WHERE video_key LIKE 'KR-0-%'"
        )
        assert self.first()["kind"] == "quiet"
        self.store.run(
            """UPDATE observations SET questions='["Which size?"]' WHERE video_key LIKE 'VN-%'"""
        )
        assert "Which size" in self.first()["why"]
        self.assertRaises(ValueError, self.vote, "solved")
        assert self.go("outlook")["feedback"] == {"known": 1}

    def test_block_resume_start_and_ticket(self):
        self.profile()
        cid = self.ready()
        for reason in ("time", "access"):
            self.vote(reason)
            assert self.first()["kind"] == "blocked"
            self.assertRaises(ValueError, self.go, "start", case=cid, revision=2)
            self.assertRaises(ValueError, self.ticket)
            assert self.go("outlook")["remaining"] == 3
            self.vote("ready")
        self.go("start", case=cid, revision=2)
        self.vote("time")
        assert self.first()["kind"] == "wait"
        snap = self.go("outlook")["snapshot"]
        assert (
            foresight.evaluate(snap, snap["running"]["due"])["actions"][0]["kind"]
            == "due"
        )

    def test_resolve_recurrence_and_undo(self):
        self.profile()
        for i in range(2):
            self.friction(i)
        self.vote("solved")
        assert self.first()["kind"] == "quiet"
        assert (
            not self.go("dashboard")["friction"]
            and not self.go("opportunities")["software"]
        )
        self.vote("undo")
        assert self.go("outlook")["snapshot"]["pain"]["minutes"] == 10
        self.vote("solved")
        self.friction(2)
        assert self.first()["kind"] == "quiet"
        self.friction(3)
        assert self.first()["kind"] == "pain"
        assert self.go("opportunities")["software"][0]["minutes"] == 10
        assert len(self.store.rows("SELECT * FROM vh_friction")) == 4
        self.vote("solved")
        assert self.go("outlook")["feedback"] == {"solved": 2}

    def test_project_and_brain(self):
        self.profile()
        other = self.go("create", name="B", kind="business", goal="New")["id"]
        self.vote("time")
        assert self.go("outlook", project=other)["snapshot"]["availability"] == "ready"
        self.assertRaises(
            ValueError, self.go, "feedback", verdict="ready", revision=1, project=other
        )
        self.assertRaises(
            ValueError,
            self.v.action,
            "vh_feedback",
            dict(
                scope=self.v.dashboard(self.b)["scope"],
                project=self.p,
                revision=1,
                verdict="ready",
            ),
            self.b,
        )
        assert self.first()["kind"] == "blocked"

    def test_next_task_and_no_fake_return(self):
        self.profile()
        for i in range(2):
            self.friction(i)
            self.friction(i + 2, "Fix", 3)
        self.vote("changed")
        assert "Fix" in self.first()["why"]
        self.vote("skip")
        assert self.first()["kind"] == "quiet"
        assert self.go("outlook")["feedback"] == {"changed": 1, "skip": 1}
        assert not self.go("dashboard")["measures"]
        for table in ("vh_usage", "vh_inbox", "jobs"):
            assert not self.store.rows("SELECT * FROM " + table)
        with patch("time.time", return_value=outlook.time.time() + 31 * 86400):
            assert self.go("outlook")["feedback"] == {}
            assert self.first()["kind"] == "quiet"

    def test_stale_feedback(self):
        self.profile()
        for i in range(2):
            self.friction(i)
        key = self.first()["key"]
        self.friction(2)
        self.assertRaises(
            ValueError, self.go, "feedback", choice=key, revision=0, verdict="solved"
        )
        assert self.go("outlook")["snapshot"]["pain"]["n"] == 3

    def test_concurrent_feedback(self):
        self.profile()
        for i in range(2):
            self.friction(i)
        key = self.first()["key"]

        def submit(_):
            try:
                return self.go("feedback", verdict="changed", choice=key, revision=0)[
                    "ok"
                ]
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=3) as pool:
            assert sum(pool.map(submit, range(3))) == 1
        assert self.go("outlook")["feedback"] == {"changed": 1}

    def test_success_relevant_only(self):
        self.profile()
        cid = self.ready()
        self.go("start", case=cid, revision=2)
        future = date.today() + timedelta(days=3)

        class Clock(date):
            @classmethod
            def today(cls):
                return future

        with (
            patch.object(value, "date", Clock),
            patch.object(outlook, "date", Clock),
            patch.object(foresight, "date", Clock),
        ):
            self.go("finish", case=cid, revision=3, **self.result)
            assert "độc lập" in self.first()["what"]
            assert "private receipt" not in str(self.go("outlook")["snapshot"])
            n = self.go(
                "note",
                kind="asset",
                title="Own process",
                reason="Internal",
                evidence="Other",
                next="Retest",
            )["id"]
            self.profile(anchor=n)
            assert self.first()["kind"] == "quiet"

    def test_unrelated_cancel_and_hold(self):
        self.profile()
        cid = self.ready()
        self.go("start", case=cid, revision=2)
        self.go("cancel", case=cid, revision=3, reason="Invalid")
        assert self.first()["why"] == "Invalid"
        self.profile(target="GB")
        assert self.first()["kind"] == "quiet"
        self.go("edit", state="hold", goal="Other", asset="Other")
        assert self.first()["kind"] == "quiet"


if __name__ == "__main__":
    unittest.main()
