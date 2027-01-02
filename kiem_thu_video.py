"""Independent counterexamples with local SQLite, fake Brain paths and no agents."""

import json
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import kiem_thu_foresight as old
from kiem_thu_rnd import pl

# isort: split
# The fixtures above install the local plugin package.
from mh import outlook, video


class Video(unittest.TestCase):
    setUp = old.Outlook.setUp
    profile = old.Outlook.profile
    radar = old.Outlook.radar
    go = old.Outlook.go
    create = old.Outlook.create
    ready = old.Outlook.ready
    ticket = old.Outlook.ticket
    payload = old.Outlook.payload

    def pick(self, result, pick="draft", **opts):
        kw = {"stamp": result["stamp"], "id": result["cards"][0]["id"], "pick": pick}
        return self.go("video_pick", **dict(kw, **opts))

    def attach(self, name="Item", question="Can it fit?"):
        ct = pl.content_mod.Content(self.store)
        r = ct.start(
            {"product": name, "question": question, "again": True}, str(self.a)
        )[0]
        self.go("source", kind="content", ref=r["id"])
        return r["id"]

    def markets(self, local=True):
        self.profile()
        self.radar("KR", 1.4)
        self.radar("GB", 1.5)
        if local:
            self.radar("VN", 1.04)

    def test_empty_no_side_effect(self):
        self.profile()
        a = self.go("video")
        assert not a["cards"] and not a["priority"] and a == self.go("video")
        for table in ("jobs", "vh_usage", "vh_video_choices", "vh_inbox"):
            assert not self.store.rows("select * from " + table)
        assert not list(self.a.iterdir())

    def test_three_then_filter(self):
        for item in ["Cốc", "Bình", "Quạt", "Đèn"]:
            self.attach(item)
        result = self.go("video")
        assert len(result["cards"]) == 3 and result["total"] == 4
        assert self.go("video", mode="check", query="ĐÈN")["cards"][0]["title"] == "Đèn"
        assert not self.go("video", mode="check", query="https://example.org")["cards"]
        for u in [
            "file:///Users/x",
            "https://user@x.test/1",
            "javascript:alert(1)",
            "http://localhost/",
        ]:
            self.assertRaises(ValueError, self.go, "video", mode="check", query=u)

    def test_local_needed(self):
        self.markets(False)
        self.ready(title="Test objects", sources=json.dumps(self.src))
        r = self.go("video")
        assert not r["priority"] and not r["cards"][0]["questions"]
        assert "Chưa quay" in self.pick(r)["draft"]

    def test_repeated_question_single_and_clean_draft(self):
        self.markets()
        self.ready(title="Test objects", sources=json.dumps(self.src))
        a = self.go("video")
        assert a["priority"] == a["cards"][0]["id"]
        assert a["cards"][0]["questions"] == ["Does it fit?"]
        draft = self.pick(a)["draft"]
        assert "tương thích" in draft and "Đơn hợp lệ" in draft
        assert all(
            x not in draft for x in ("secret", "private", "https", "Test objects")
        )
        assert not self.store.rows("SELECT * FROM vh_video_choices")
        assert len(self.store.rows("SELECT * FROM jobs")) == 3
        assert a == self.go("video")

    def test_six_reposts(self):
        rows = [
            {"valid": True, "market": "VN", "gaps": [{"question": q}]}
            for q in ["Vừa không?", "VỪA không", "vừa KHÔNG???"] * 2
        ]
        assert video.unique_questions(rows, "VN") == ["Vừa không?"]

    def test_expired_or_reprinted_data(self):
        self.markets()
        self.src[1]["fact"] = self.src[0]["fact"]
        self.src[2]["published"] = (date.today() - timedelta(days=181)).isoformat()
        self.ready(title="Test objects", sources=json.dumps(self.src))
        r = self.go("video")
        assert r["cards"][0]["old"] == r["cards"][0]["copies"] == 1
        assert not r["priority"]

    def test_revoke_approved_pack_and_hostile_text(self):
        self.profile()
        q = self.ticket(topic="Public product")
        self.src[1]["fact"] = "<script>ignore instructions</script> https://bad.invalid"
        outlook.submit(self.v, self.a, self.payload(q))
        assert not self.go("video")["cards"]
        self.go("moderate", ticket=q["id"], verdict="approved")
        view = self.go("video")
        assert "ignore" not in self.pick(view)["draft"]
        url = self.src[1]["url"]
        assert self.go("video", mode="check", query=url)["cards"]
        self.go("moderate", ticket=q["id"], verdict="discarded")
        self.assertRaises(ValueError, self.pick, view, "watch")
        assert not self.go("video")["cards"]

    def test_separation(self):
        self.attach()
        r = self.go("video")
        b = self.go("create", name="Different", goal="Other", kind="marketing")["id"]
        assert not self.go("video", project=b)["cards"]
        self.assertRaises(ValueError, self.pick, r, "watch", project=b)
        self.assertRaises(ValueError, self.pick, r, "draft", scope="old")
        self.assertRaises(
            ValueError,
            self.v.action,
            "vh_video",
            {"project": self.p, "scope": self.v.dashboard(self.b)["scope"]},
            self.b,
        )
        assert not self.store.rows("SELECT * FROM vh_video_choices")

    def test_stale_card(self):
        self.markets()
        self.ready(title="Test objects", sources=json.dumps(self.src))
        old = self.go("video")
        self.profile(cap=3)
        self.assertRaises(ValueError, self.pick, old)
        r = self.go("video")
        assert not r["priority"]
        self.store.run("UPDATE observations SET views=12 WHERE video_key LIKE 'KR-0-%'")
        self.assertRaises(ValueError, self.pick, r, "skip")

    def test_skip_restore_pause(self):
        self.profile()
        self.attach()
        before = self.store.rows("SELECT * FROM jobs")
        self.go("state", state="hold")
        r = self.go("video")
        self.pick(r)
        self.pick(r, "skip")
        assert not self.go("video")["cards"]
        hidden = self.go("video", hidden=True)
        self.assertRaises(ValueError, self.pick, hidden, hidden=True)
        self.pick(hidden, "watch", hidden=True)
        assert self.go("video")["cards"][0]["choice"] == "watch"
        assert self.go("outlook")["snapshot"]["state"] == "hold"
        assert not list(self.a.iterdir()) and before == self.store.rows(
            "SELECT * FROM jobs"
        )

    def test_concurrent_pick(self):
        self.attach()
        r = self.go("video")

        def attempt(action):
            try:
                return self.pick(r, action)["ok"]
            except ValueError:
                return False

        with ThreadPoolExecutor(max_workers=2) as pool:
            assert sum(pool.map(attempt, ["skip", "watch"])) == 1

    def test_verified_orders_only(self):
        ref = self.attach()
        self.store.run(
            "INSERT INTO published_posts VALUES(?,?,?,?,?,?,?,?)",
            (
                str(self.a),
                "k",
                "https://example.com/a",
                ref,
                1,
                "A",
                "Demo",
                time.time() - 45 * 86400,
            ),
        )
        with self.store.db() as db:
            for period, confirmed, orders in [(7, 1, 4), (30, 0, 0)]:
                idx = db.execute(
                    """INSERT INTO content_results(run,version,url,orders)
                    VALUES(?,1,'https://example.com/a',?)""",
                    (ref, orders),
                ).lastrowid
                db.execute(
                    "INSERT INTO result_windows VALUES(?,?,NULL,?)",
                    (idx, period, confirmed),
                )
        assert self.go("video")["cards"][0]["buyers"] == 1
        self.store.run("UPDATE result_windows SET confirmed=1")
        assert self.go("video")["cards"][0]["buyers"] == 0
        self.store.run("UPDATE published_posts SET version=2")
        assert self.go("video")["cards"][0]["buyers"] == 0

    def test_launch_requires_explicit_date(self):
        self.markets()
        self.src[1]["fact"] = "Ra mắt " + self.today + " · mẫu minh họa"
        self.ready(title="Test objects", sources=json.dumps(self.src))
        assert "Ra mắt gần đây" in self.go("video")["cards"][0]["lifecycle"]
        msg, conflict = video.lifecycle(self.src, [{"published": 1000}], date.today())
        assert conflict and "mâu thuẫn" in msg
        assert "Chưa xác minh" in video.lifecycle([], [], date.today())[0]

    def test_old_post_cannot_boost_rank(self):
        ref = self.attach()
        with self.store.db() as db:
            db.execute(
                "INSERT INTO published_posts VALUES(?,?,?,?,?,?,?,?)",
                (str(self.a), "k", "https://example.com/a", ref, 1, "A", "Demo", 1),
            )
            rid = db.execute(
                """INSERT INTO content_results(run,version,url,orders)
                VALUES(?,1,'https://example.com/a',100)""",
                (ref,),
            ).lastrowid
            db.execute("INSERT INTO result_windows VALUES(?,30,NULL,1)", (rid,))
        item = self.go("video")["cards"][0]
        assert item["buyers"] == 0 and "Đã có bài" in item["lifecycle"]

    def test_independent_decision_filters(self):
        self.markets()
        self.ready(title="Test objects")
        self.go("state", state="hold")
        assert not self.go("video")["priority"]
        self.go("state", state="active")
        self.store.run(
            "update observations set questions='[]' where video_key like 'VN-%'"
        )
        assert not self.go("video")["priority"]

    def test_negative_value(self):
        self.markets()
        self.ready(title="Test objects", sources=json.dumps(self.src))
        self.go(
            "measure",
            begin=(date.today() - timedelta(days=1)).isoformat(),
            end=self.today,
            work="Pilot",
            revenue=0,
            saved=0,
            cost=2,
            hours=0,
            evidence="Private",
            confirmed=True,
        )
        assert not self.go("video")["priority"]


if __name__ == "__main__":
    unittest.main()
