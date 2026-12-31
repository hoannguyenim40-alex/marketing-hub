"""Regression tests for 1.16.1. Temporary SQLite stores, synthetic posts, no network."""

import json
import time
import unittest
from datetime import date, timedelta
from unittest.mock import patch

import kiem_thu_daily as daily
from kiem_thu_rnd import pl
from mh import direction, foresight, outlook, value


class Future(date):
    @classmethod
    def today(cls):
        return date.today() + timedelta(days=10)


class Regression(unittest.TestCase):
    setUp = daily.Daily.setUp
    go = daily.Daily.go
    profile = daily.Daily.profile
    ready = daily.Daily.ready
    create = daily.Daily.create
    radar = daily.Daily.radar
    markets = daily.Daily.markets
    first = daily.Daily.first
    vote = daily.Daily.vote

    def count(self, n):
        for i in range(4):
            self.store.run(
                "UPDATE observations SET questions=? WHERE video_key=?",
                (json.dumps(["Does it fit?"] if i < n else []), f"VN-0-{i}"),
            )
        return self.go("outlook")["summary"]

    def test_crossing_both_ways_and_repeat_after_skip(self):
        self.markets()
        old = self.count(1)
        self.go("seen", mark=old["mark"])
        for previous, current in [(1, 2), (2, 1), (1, 2), (2, 3)]:
            s = self.count(current)
            self.assertEqual(s["groups"][0]["eligible"], current >= 2)
            self.assertEqual([x["market"] for x in s["updates"]], ["VN"])
            self.assertIn(f"{previous} → {current} video", s["updates"][0]["reason"])
            self.assertEqual(self.first()["kind"], "market" if current >= 2 else "gap")
            self.assertRaises(ValueError, self.go, "seen", mark=old["mark"])
            if current == 2:
                self.vote("skip")
            self.go("seen", mark=json.loads(json.dumps(s["mark"])))
            self.assertEqual(self.go("outlook")["summary"]["updates"], [])
            old = s

    def test_legacy_mark_removal_and_new_target(self):
        self.markets()
        mark = self.go("outlook")["summary"]["mark"]
        legacy = {ref: entry[:6] for ref, entry in mark.items()}
        self.go("seen", mark=mark)
        self.store.run("UPDATE vh_seen SET body=?", (json.dumps(legacy),))
        self.assertRaises(ValueError, self.go, "seen", mark=legacy)
        s = self.go("outlook")["summary"]
        self.assertTrue(all("Mốc cũ" in u["reason"] for u in s["updates"]))
        self.go("seen", mark=s["mark"])
        self.assertEqual(self.first()["kind"], "quiet")
        self.profile(target="JP")
        self.assertRaises(ValueError, self.go, "seen", mark=s["mark"])
        s = self.go("outlook")["summary"]
        self.assertIn("VN → JP", s["updates"][0]["reason"])
        self.go("seen", mark=s["mark"])
        ref = next(k for k, v in mark.items() if v[0] == "GB")
        self.go("unbind", kind="radar", ref=ref)
        s = self.go("outlook")["summary"]
        self.assertTrue(s["updates"][0]["removed"])
        self.assertEqual(self.first()["kind"], "gap")

    def test_tied_questions_no_order_noise(self):
        self.markets()
        self.store.run("UPDATE observations SET questions=?", ('["Why?", "How?"]',))
        s = self.go("outlook")["summary"]
        self.go("seen", mark=s["mark"])
        self.store.run("UPDATE observations SET questions=?", ('["How?", "Why?"]',))
        t = self.go("outlook")["summary"]
        self.assertEqual(t["updates"], [])
        self.assertEqual(t["groups"][0]["gap"], s["groups"][0]["gap"])

    def start(self, **kw):
        cid = self.ready(**kw)
        self.go("start", case=cid, revision=2)
        return cid

    def finish(self, cid, **kw):
        with (patch.object(value, "date", Future), patch.object(outlook, "date", Future),
              patch.object(foresight, "date", Future)):
            self.go("finish", case=cid, revision=3, **dict(self.result, **kw))
            return self.go("paths")["cases"][0]

    def test_cap_exceeded_changes_note_focus_and_export(self):
        self.profile(hours=2, cap=10)
        cid = self.start()
        self.profile(hours=40, cap=200)
        c = self.finish(cid, hours=3, cost=11)
        self.assertEqual(c["decision"]["outcome_code"], "over_limit")
        self.assertNotIn("Đạt một lần", self.go("preview")["text"])
        self.assertIn("Vượt nguồn lực", self.go("paths")["anchors"][0]["reason"])
        self.assertFalse(self.go("outlook")["snapshot"]["last"]["hit"])
        self.assertIn("Vượt nguồn lực", self.first()["what"])
        c.pop("decision")
        for h, cost, expected in [(2,10,"hit"), (2.01,10,"over_limit"), (2,10.01,"over_limit")]:
            c["result"].update(hours=h, cost=cost)
            self.assertEqual(direction.decide(json.loads(json.dumps(c)), self.today)["outcome_code"], expected)

    def test_tighter_plan_and_later_profile_not_retroactive(self):
        self.profile(hours=6, cap=12)
        cid = self.start(available=3, cap=20)
        self.profile(hours=1, cap=0)
        c = self.finish(cid, hours=3, cost=12)
        self.assertEqual((c["available"], c["cap"]), (3, 12))
        self.assertEqual(c["decision"]["outcome_code"], "hit")
        self.assertTrue(self.go("outlook")["snapshot"]["last"]["hit"])

    def test_zero_cap_and_no_client_override(self):
        self.profile(hours=2, cap=0)
        cid = self.ready(cost=0)
        self.go("start", case=cid, revision=2, locked_limits=dict(cost=100, hours=50))
        c = self.finish(cid, hours=1, cost=1)
        self.assertEqual(c["decision"]["outcome_code"], "over_limit")

    def test_old_trial_does_not_infer_historical_brain(self):
        cid = self.start()
        c = self.go("paths")["cases"][0]
        c.pop("decision")
        c.pop("locked_limits")
        self.store.run("UPDATE vh_directions SET body=? WHERE id=?", (json.dumps(c), cid))
        self.profile()
        self.assertEqual(self.finish(cid)["decision"]["outcome_code"], "unverified")
        self.assertFalse(self.go("outlook")["snapshot"]["last"]["hit"])

    def test_export_keeps_profile_block_until_recomputed(self):
        self.profile(hours=1)
        cid = self.ready()
        c = self.go("paths")["cases"][0]
        c.pop("decision")
        self.assertFalse(direction.decide(c, self.today)["ready"])
        self.assertRaises(ValueError, self.go, "start", case=cid, revision=2)
        self.profile()
        self.go("start", case=cid, revision=2)

    def post(self, n=1, *, period=7, checked=1, brain=None, orders=8, commission=50, run=None):
        ct = pl.content_mod.Content(self.store)
        root = str(brain or self.a)
        if not run:
            run = ct.start(dict(product="Post", again=True), root)[0]["id"]
        url = f"https://www.tiktok.com/@test/video/{n}"
        with self.store.db() as db:
            db.execute("INSERT OR IGNORE INTO published_posts VALUES(?,?,?,?,1,'d1','h1',?)",
                       (root, str(n), url, run, time.time()-31*86400))
            ref = db.execute(
                "INSERT INTO content_results(run,version,hook,url,noted,views,orders,commission,hours) VALUES(?,1,'h',?,?,500,?,?,2)",
                (run, url, time.time(), orders, commission),
            ).lastrowid
            db.execute("INSERT INTO result_windows VALUES(?,?,5,?)", (ref, period, checked))
        return dict(post_result=str(ref), evidence=f"{period} ngày · {url}", hours=2, cost=5, actual=orders)

    def test_wrong_source_or_window_rolls_back_finish(self):
        cid = self.start(days=7)
        a = self.post()
        b = self.post(2, orders=None)
        for wrong in [dict(b, actual=8), dict(a, evidence=b["evidence"]), dict(a, actual=9),
                      dict(a, hours=1), dict(a, cost=0), self.post(3, period=30),
                      self.post(4, checked=0), self.post(5, brain=self.b)]:
            with self.subTest(wrong=wrong):
                self.assertRaises(ValueError, self.finish, cid, **wrong)
        self.assertEqual(len(self.go("paths")["anchors"]), 1)
        c = self.finish(cid, **a)
        self.assertEqual(c["result"]["post_result"], int(a["post_result"]))
        self.assertEqual(c["decision"]["outcome_code"], "hit")

    def test_margin_must_match_net_not_gross(self):
        cid = self.start(days=7, metric="margin")
        a = self.post()
        self.assertRaises(ValueError, self.finish, cid, **dict(a, actual=50))
        self.assertEqual(self.finish(cid, **dict(a, actual=45))["result"]["actual"], 45)

    def test_keep_seven_day_reading_with_longer_window(self):
        a = self.post()
        run = self.store.one("SELECT run FROM content_results")["run"]
        self.post(period=30, run=run, checked=0)
        entries = pl.content_mod.Content(self.store).posts(str(self.a))
        self.assertEqual(len(entries), 1)
        self.assertEqual([r["period"] for r in entries[0]["windows"]], [30, 7])
        self.assertEqual(entries[0]["windows"][1]["id"], int(a["post_result"]))

    def test_radar_does_not_mix_commission_or_views(self):
        post = self.post()
        incomplete = self.post(2, commission=None)
        project = self.radar("VN", 1.1)
        def act(op, **kw):
            return self.v.rd.action("rd_"+op, dict(project=project, **kw), str(self.a))
        for metric in ("profit", "shares"):
            act("plan", days=7, baseline=1, target=2, metric=metric,
                hypothesis="New hook test", counter="Seasonal effects")
            t = act("report")["tests"][0]
            data = dict(trial=t["id"], memo="Learn", net=50, views=500, actions=2,
                        hours=2, cost=5, post_result=post["post_result"])
            with patch("time.time", return_value=t["due"] + 1):
                if metric == "profit":
                    self.assertRaises(ValueError, act, "outcome", **dict(data,post_result=incomplete["post_result"]))
                    self.assertRaises(ValueError, act, "outcome", **dict(data, net=49))
                else:
                    self.assertRaises(ValueError, act, "outcome", **dict(data, views=501))
                act("outcome", **data)
                self.assertEqual(act("report")["tests"][0]["snapshot"]["post_result"], int(post["post_result"]))


if __name__ == "__main__":
    unittest.main()
