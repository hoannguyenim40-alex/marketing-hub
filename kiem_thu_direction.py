"""Offline tests for the portable decision rules and their Brain adapter."""

from kiem_thu_rnd import Context, pl, Path, tempfile, json
from mh import direction as core, value
import unittest, sys, subprocess
from unittest.mock import patch
from datetime import date, timedelta


class Directions(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.a = self.root / "a"
        self.a.mkdir()
        self.b = self.root / "b"
        self.b.mkdir()
        self.store = pl.store_mod.Store(self.root)
        pl.content_mod.Content(self.store)
        self.v = value.Value(self.store, pl.radar.Radar(self.store))
        self.today = date.today().isoformat()
        self.scope = self.v.dashboard(self.a)["scope"]
        self.p = self.go(
            "create",
            name="A",
            kind="marketing",
            goal="Learning",
            asset="private context",
        )["id"]
        self.anchor = self.go(
            "note",
            kind="asset",
            title="Own process",
            reason="Internal",
            evidence="secret-voucher",
            next="Retest",
        )["id"]
        self.src = [dict(x, published=self.today) for x in core.SEED]
        self.plan = dict(
            title="Test",
            target="VN",
            mechanism="Show a comparison",
            adapt="Local model",
            risk="Discounts",
            method="Same product",
            metric="orders",
            baseline=1,
            goal=2,
            minimum=10,
            days=2,
            hours=2,
            available=4,
            cost=10,
            cap=20,
            sources=json.dumps(self.src),
            anchor=self.anchor,
        )
        self.result = dict(
            actual=3,
            sample=20,
            cost=11,
            hours=3,
            lesson="Keep evidence",
            evidence="private receipt",
            next="Repeat with controls",
        )

    def go(self, op, **kw):
        b = dict(scope=self.scope, project=getattr(self, "p", ""))
        b.update(kw)
        return self.v.action("vh_" + op, b, self.a)

    def create(self, **kw):
        return self.go("propose", **dict(self.plan, **kw))["id"]

    def read(self):
        return self.go("paths")["cases"][0]

    def ready(self, **kw):
        cid = self.create(**kw)
        self.go(
            "review",
            case=cid,
            revision=1,
            verdict="try",
            finding="Local evidence",
            counter="Price confounder",
        )
        return cid

    def test_separation(self):
        cid = self.ready()
        with self.assertRaises(ValueError):
            self.v.action("vh_paths", dict(scope=self.scope, project=self.p), self.b)
        with self.assertRaises(ValueError):
            self.v.action(
                "vh_paths",
                dict(scope=self.v.dashboard(self.b)["scope"], project=self.p),
                self.b,
            )
        other = self.go("create", name="B", kind="business", goal="New")["id"]
        with self.assertRaises(ValueError):
            self.go("propose", project=other, **self.plan)
        with self.assertRaises(ValueError):
            self.go("start", project=other, case=cid, revision=2)
        preview = self.go("preview")["text"]
        assert (
            "Có thể thử nhỏ" in preview
            and "secret-voucher" not in preview
            and self.src[0]["url"] not in preview
        )
        assert not list(self.a.iterdir()) and not self.store.rows("select * from jobs")

    def test_sources(self):
        for bad in [
            None,
            [],
            [{}],
            [self.src[0], dict(self.src[0], url=self.src[0]["url"] + "?copy=1")],
            [dict(self.src[0], published="9999-12-31")],
            [dict(self.src[0], market="VN")],
            [dict(self.src[0], url="https://token@example.org")],
            [dict(self.src[0], url="javascript:alert(1)")],
            [dict(self.src[0], change=float("nan"), series="x")],
        ]:
            with self.assertRaises(ValueError):
                self.create(sources=json.dumps(bad))
        assert self.go("paths")["cases"] == []

    def test_gates(self):
        plan = core.validate(dict(self.plan, signals=self.src), self.today)
        plan["anchor"] = {"title": "Test evidence"}
        plan["review"] = {"verdict": "try"}
        for mod in [
            dict(cost=200),
            dict(hours=10),
            dict(anchor=None),
            dict(review=None),
            dict(signals=self.src[:2]),
            dict(signals=self.src[1:]),
            dict(
                signals=[
                    self.src[0],
                    dict(self.src[1], url="https://other.blog.youtube/duplicate"),
                    self.src[2],
                ]
            ),
            dict(signals=[self.src[0], dict(self.src[1], change=0), self.src[2]]),
        ]:
            assert not core.decide(dict(plan, **mod), self.today)["ready"], mod
        assert core.decide(plan, self.today)["ready"]
        assert not core.decide(plan, (date.today() + timedelta(days=181)).isoformat())[
            "ready"
        ]
        contrary = dict(
            self.src[2],
            kind="against",
            url="https://other.example/study",
            change=-5,
            series="decline",
        )
        report = core.decide(dict(plan, signals=self.src + [contrary]), self.today)
        assert report["against"] and "trái chiều" in report["trend"]

    def test_no_brain_no_start(self):
        cid = self.create(anchor="")
        with self.assertRaises(ValueError):
            self.go("start", case=cid, revision=1)
        self.go(
            "review",
            case=cid,
            revision=1,
            verdict="stop",
            finding="local",
            counter="changed",
            anchor=self.anchor,
        )
        assert self.read()["decision"]["state"] == "Tạm dừng"
        with self.assertRaises(ValueError):
            self.go("start", case=cid, revision=2)

    def test_stale_review(self):
        cid = self.ready()
        with self.assertRaises(ValueError):
            self.go("start", case=cid, revision=1)
        self.go("edit", goal="Updated", asset="x", state="active")
        with self.assertRaises(ValueError):
            self.go("start", case=cid, revision=2)

    def test_lock_cancel(self):
        cid = self.ready()
        self.go("start", case=cid, revision=2)
        with self.assertRaises(ValueError):
            self.go(
                "review", case=cid, revision=3, verdict="try", finding="x", counter="z"
            )
        other = self.ready(title="Other")
        with self.assertRaises(ValueError):
            self.go("start", case=other, revision=2)
        self.go("cancel", case=cid, revision=3, reason="No inventory")
        with self.assertRaises(ValueError):
            self.go("finish", case=cid, revision=4, **self.result)
        self.go("start", case=other, revision=2)
        assert self.read()["decision"]["state"] == "Đang thử"

    def test_result(self):
        cid = self.ready()
        self.go("start", case=cid, revision=2)
        with self.assertRaises(ValueError):
            self.go("finish", case=cid, revision=3, **self.result)
        future = date.today() + timedelta(days=3)

        class Clock(date):
            @classmethod
            def today(cls):
                return future

        with patch.object(value, "date", Clock):
            self.go("finish", case=cid, revision=3, **self.result)
            with self.assertRaises(ValueError):
                self.go("finish", case=cid, revision=4, **self.result)
            assert self.read()["decision"]["state"].startswith("Đạt một lần")
            assert self.go("paths")["anchors"][0]["kind"] == "lesson"
            assert not self.go("dashboard")["measures"]
            assert "private receipt" not in self.go("preview")["text"]
            assert "private receipt" not in str(self.v.direction_brief(self.a, self.p))

    def test_outcomes(self):
        self.ready(metric="minutes", baseline=40, goal=20)
        case = self.read()
        for change, prefix in [
            (dict(actual=21), "Chưa đạt"),
            (dict(sample=1), "Chưa đủ"),
            (dict(hours=5), "Vượt"),
            (dict(cost=21), "Vượt"),
            (dict(actual=20), "Đạt một lần"),
        ]:
            assert core.decide(
                dict(case, result=dict(self.result, **change)), self.today
            )["state"].startswith(prefix)
        for change in [
            dict(actual="NaN"),
            dict(sample=0),
            dict(sample=2.2),
            dict(hours=-1),
        ]:
            with self.assertRaises(ValueError):
                core.outcome(dict(self.result, **change), case)
        assert (
            core.outcome(dict(self.result, actual=-10), dict(case, metric="margin"))[
                "actual"
            ]
            == -10
        )

    def test_seed(self):
        sources = core.signals(core.WORKFLOW_SEED, "VN", "2026-12-31")
        assert sources[0]["unit"] == "pp" and sources[0]["change"] == 23
        assert len(core.signals(core.SEED, "VN", "2026-12-31")) == 3

    def test_priority(self):
        self.ready(title="Large")
        self.ready(title="Small", hours=1, cost=6)
        assert "Small" in self.go("paths")["priority"]
        self.ready(title="Other metric", metric="qualified")
        assert "khác chuẩn" in self.go("paths")["priority"]
        self.go("edit", goal="Different", asset="New", state="active")
        assert not any(c["decision"]["ready"] for c in self.go("paths")["cases"])

    def test_portable(self):
        self.ready()
        f = self.root / "directions.json"
        f.write_text(
            json.dumps(dict(schema=core.SCHEMA, cases=[self.read()])), encoding="utf-8"
        )
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-X",
                "utf8",
                str(Path(core.__file__).resolve()),
                str(f),
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=True,
        )
        assert (
            json.loads(result.stdout)["ready"]
            and "private context" not in result.stdout
        )


if __name__ == "__main__":
    unittest.main()
