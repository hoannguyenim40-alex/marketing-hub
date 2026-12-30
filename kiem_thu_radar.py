"""Tests use synthetic posts, a temporary database and a controlled clock."""

from kiem_thu_rnd import pl, Path, tempfile
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor
import time

rd = pl.radar
DAY = rd.DAY
NOW = 1800000000
PROJECT = dict(platform="youtube", keywords="")


def fixture(n=6, down=False):
    return [
        dict(
            video_key=f"{week}-{i}",
            observed_at=NOW - (week * 7 + 2 - day) * DAY,
            posted_at=NOW - (week * 7 + 3) * DAY,
            source_view="list",
            views=views,
            form="short",
            channel=f"https://www.youtube.com/@a{i}",
            title="Vì sao người thợ xoay quanh đất",
            questions='["Làm sao để bình tròn?"]',
            url=f"https://www.youtube.com/watch?v=abcde{week}0000{i}",
        )
        for i in range(n)
        for week in (1, 0)
        for day, views in enumerate((100, 180, 250) if week else (20, 40, 65) if down else (100, 180, 350))
    ]


def analyse(rows, tags=None, **kw):
    return rd.analyse(rows, tags or {}, dict(PROJECT, **kw), NOW)


class Signals(unittest.TestCase):
    def test_positive(self):
        a = analyse(fixture())
        self.assertEqual((a["decision"], a["rising"], a["channels"], a["reach"]), ("Thử nhỏ", 6, 6, [6, 6]))
        self.assertEqual(a["gaps"][0]["videos"], 6)
        self.assertEqual(a["cards"][0]["speed"], 7.1)

    def test_benchmark(self):
        rows = fixture()
        for x in rows:
            x["likes"] = 10000 if x["video_key"] == "0-5" else 1
            if x["video_key"] == "0-2" and x["observed_at"] == NOW:
                x["views"] = 900
        table = analyse(rows)["benchmark"]
        self.assertEqual(table["score"][0]["channel"], "youtube:@a5")
        self.assertEqual(table["speed"][0]["channel"], "youtube:@a2")
        self.assertEqual(len(table["speed"]), 3)

    def test_repeat_requires_human(self):
        rows = fixture(down=True)
        self.assertNotEqual(analyse(rows)["decision"], "Đổi góc")
        t = {f"0-{i}": dict(plot="Làm bình", ending="Vỡ bình") for i in range(6)}
        a = analyse(rows, t)
        self.assertEqual((a["decision"], a["labelled"], a["repeat_rate"]), ("Đổi góc", 6, 100))
        t["0-1"].update(duplicate=1, answer="Làm sao để bình tròn?")
        self.assertNotEqual(analyse(rows, t)["decision"], "Đổi góc")
        self.assertTrue(analyse(rows, t)["gaps"])
        t["0-0"].update(answer="Làm sao để bình tròn?")
        self.assertFalse(analyse(rows, t)["gaps"])

    def test_uncertain(self):
        rows = fixture()
        self.assertEqual(analyse(rows, keywords="vật liệu")["matched"], 0)
        for field, value in [("channel", ""), ("posted_at", None), ("views", None), ("channel", "@same")]:
            self.assertNotEqual(analyse([dict(x, **{field: value}) for x in rows])["decision"], "Thử nhỏ")

    def test_no_mixed_counters(self):
        for change in [
            dict(views=100),
            dict(source_view="detail"),
            dict(observed_at=NOW - DAY + 10),
            dict(views=None),
        ]:
            rows = fixture(1)[-3:]
            rows[-1].update(change)
            self.assertIsNone(rd.reading_score(rows, NOW)[1])
        rows = fixture(1)[-3:]
        for r, x in zip(rows, [10000, 11000, 11000]):
            r["views"] = x
        self.assertIsNone(rd.reading_score(rows, NOW)[0])

    def test_format(self):
        rows = fixture()
        for v in rows:
            if v["video_key"].startswith("1-"):
                v["form"] = "long"
        self.assertIsNone(analyse(rows)["change"])

    def test_id(self):
        self.assertEqual(
            rd.channel_id("https://youtube.com/@abc/videos", "youtube"), rd.channel_id("@abc", "youtube")
        )
        self.assertFalse(rd.channel_id("https://facebook.com/groups/123", "facebook"))
        self.assertFalse(rd.channel_id("https://facebook.com/reel/12345", "facebook"))
        self.assertEqual(rd.channel_id("https://facebook.com/profile.php?id=42", "facebook"), "fb:42")


class Study(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.st = pl.store_mod.Store(Path(tmp.name))
        self.r = rd.Radar(self.st)
        self.src = dict(platform="youtube", name="Gốm", sources="@a1\n@a1", market="VN")
        self.pid = self.r.create(self.src, "one")
        self.p = self.r.project("one", self.pid)

    def act(self, action, **kwargs):
        return self.r.action("rd_" + action, dict(project=self.pid, **kwargs), "one")

    def test_scoped(self):
        self.assertEqual(len(self.p["sources"]), 1)
        self.assertEqual(self.r.projects("two"), [])
        self.assertIn("error", self.r.summary("two", self.pid))
        self.assertRaises(ValueError, self.r.project, "two", self.pid)
        self.assertRaises(ValueError, self.r.create, self.src, "one")
        self.assertRaises(ValueError, self.act, "tag", key="missing")
        self.assertEqual(self.act("sample")["analysis"]["samples"], 24)
        self.assertEqual(self.act("report")["analysis"]["samples"], 0)
        self.assertFalse(self.st.rows("select * from jobs"))

    def test_source(self):
        for bad in [
            "",
            "ai:chọn giúp",
            "https://facebook.com/test",
            "https://example.org",
            "\n".join("@a" + str(i) for i in range(11)),
        ]:
            self.assertRaises(ValueError, self.r.create, dict(self.src, sources=bad), "two")

    def test_parallel(self):
        def scan(_):
            try:
                return self.act("scan", repeat=True)["ok"]
            except ValueError:
                return False

        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(scan, range(8))), 1)
        self.assertEqual(self.act("report")["pending"], 1)

    def test_stop_during_run(self):
        self.act("scan", repeat=True)
        j = self.st.next_job(dict(id=1, name="test", ext="1.12.0"), 12)
        self.act("stop")
        self.st.finish(j, "done", "")
        self.assertEqual(self.act("report")["pending"], 0)
        self.assertRaises(ValueError, self.act, "scan")

    def test_expiry(self):
        dev = dict(id=1, name="test", ext="1.12.0")
        for i in range(16):
            with patch("time.time", return_value=NOW + i * DAY):
                if i == 0:
                    self.act("scan", repeat=True)
                j = self.st.next_job(dev, 12)
                if j:
                    self.st.finish(j, "done", "")
        self.assertEqual(len(self.st.rows("select * from jobs where status='done'")), 14)
        self.assertFalse(self.act("report")["scheduled"])

    def test_failed(self):
        self.act("scan", repeat=True)
        j = self.st.next_job(dict(id=1, name="test", ext="1.12.0"), 12)
        self.st.finish(j, "failed", "")
        self.assertEqual(self.act("report")["analysis"]["decision"], "Kiểm tra nguồn")
        self.assertEqual(self.act("report")["pending"], 1)
        self.act("stop")
        self.assertEqual(self.act("report")["pending"], 0)

    def test_prediction(self):
        data = dict(
            days=1,
            baseline=2,
            target=5,
            hypothesis="Minh họa giúp người xem",
            counter="Có thể phụ thuộc vào ngày đăng",
        )
        self.assertRaises(ValueError, self.act, "plan", **data, metric="fake")
        self.assertRaises(ValueError, self.act, "plan", **dict(data, counter=""), metric="profit")
        for metric, actual, expected in [
            ("profit", dict(net=90), 25),
            ("shares", dict(actions=1, views=500), 2),
            ("finish", dict(measured=60), 60),
            ("follow", dict(actions=4, views=1000), 4),
        ]:
            self.act("plan", metric=metric, **data)
            t = self.act("report")["tests"][0]
            result = dict(trial=t["id"], memo="Thay đổi mốc", hours=2, cost=40, **actual)
            self.assertRaises(ValueError, self.act, "outcome", **result)
            with patch("time.time", return_value=t["due"] + 1):
                if metric == "shares":
                    self.assertRaises(ValueError, self.act, "outcome", **dict(result, views=0))
                self.act("outcome", **result)
                self.assertRaises(ValueError, self.act, "outcome", **result)
                saved = self.act("report")["tests"][0]
                self.assertEqual(saved["measured"], expected)
                self.assertEqual(saved["snapshot"], t["snapshot"])
        self.assertEqual(len(self.act("report")["lessons"]), 4)

    def test_budget(self):
        self.act(
            "plan",
            metric="finish",
            baseline=10,
            target=30,
            days=7,
            budget=100,
            hypothesis="So sánh nhiệt độ",
            counter="Vị trí trong lò",
        )
        t = self.act("report")["tests"][0]
        with patch("time.time", return_value=t["due"]):
            self.act("outcome", trial=t["id"], measured=40, memo="Tốn gấp đôi", cost=200, hours=1)
            result = self.act("report")["tests"][0]
            self.assertTrue(result["over"])
            self.assertFalse(result["hit"])

    def test_cap(self):
        self.act("scan")
        j = self.st.next_job(dict(name="t", ext="1.12.0", id=2), 12)
        self.st.finish(j, "done", "")
        now = time.time()
        with self.st.db() as db:
            db.executemany(
                """INSERT INTO observations(event_key,job_id,run_id,video_key,url,observed_at,posted_at,source_view,views,channel,title,form)
                              VALUES(?,?,?,?,?,?,?,?,?,?,?,?)""",
                (
                    (
                        str(i),
                        j["id"],
                        self.pid,
                        "youtube:" + str(i),
                        "https://www.youtube.com/watch?v=" + str(i).zfill(11),
                        now - 100,
                        now - DAY * 2,
                        "list",
                        400,
                        "https://www.youtube.com/@a" + str(i % 5),
                        "Vì sao gốm đổi màu",
                        "short",
                    )
                    for i in range(6001)
                ),
            )
        a = self.act("report", offset=20)["analysis"]
        self.assertEqual(
            (a["samples"], a["decision"], len(a["cards"]), a["offset"]), (6000, "Kiểm tra nguồn", 20, 20)
        )
        self.assertIn("6.000", a["caution"][0])

    def test_negative_learning(self):
        for i in range(3):
            self.act(
                "plan",
                metric="finish",
                baseline=20,
                target=40,
                days=7,
                hypothesis="Kiểm tra thực tế",
                counter="Có thể do ngày đăng",
            )
            t = self.act("report")["tests"][0]
            with patch("time.time", return_value=t["due"]):
                self.act("outcome", trial=t["id"], measured=24, memo="Đổi góc", cost=100, hours=1)
        self.assertIn("Tạm dừng", self.act("report")["lessons"][0]["advice"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
