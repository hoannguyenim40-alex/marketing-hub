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
        assert all(x not in draft for x in ("secret", "private", "https"))
        assert "Chủ đề · Test objects" in draft and "“Does it fit?”" in draft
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

    def asked(self, n, title):
        """n video tại VN có cùng câu hỏi; title nhận số thứ tự."""
        self.store.run("UPDATE observations SET questions='[]' WHERE video_key LIKE 'VN-%'")
        rows = self.store.rows("SELECT id FROM observations WHERE video_key LIKE 'VN-0-%' ORDER BY id")[:n]
        for i, r in enumerate(rows):
            self.store.run(
                "UPDATE observations SET questions=?,title=? WHERE id=?",
                (json.dumps(["Quạt cũ có dùng được không?"]), title(i), r["id"]),
            )

    def test_reposted_clip_is_one_case(self):
        self.markets()
        self.ready(title="Test objects", sources=json.dumps(self.src))
        for n in (2, 4):
            self.asked(n, lambda i: "Một clip đăng lại y hệt nhau #tag" + str(i))
            r = self.go("video")
            assert not r["priority"] and r["cards"][0]["reposts"] == n - 1, r["cards"][0]["checks"]
        self.asked(2, lambda i: f"Người thứ {i} thử quạt ở nhà mình")
        r = self.go("video")
        assert r["priority"] and r["cards"][0]["reposts"] == 0

    def test_angle_only_when_sure(self):
        for q in ("Shop đánh giá giúp em loại nào êm?", "Em vừa mua mà nó kêu to quá", "Bé 6 tháng dùng được chưa?", "Hợp lý không so với đồ cũ?",
                  "Có rửa máy được không?", "Giao hàng bao lâu?", "Giá treo này chắc không?", "Dùng có bền không, giá bao nhiêu?", ""):
            assert video.angle(q) == ("", "", ""), q
        for q, a in (("Quạt nhà mình có dùng được không?", "thiết bị"), ("Dùng được với bếp từ không?", "thiết bị"), ("Does it fit?", "thiết bị"),
                     ("Bình này giữ nóng bao lâu?", "thời gian"), ("Pin dùng được mấy tiếng?", "thời gian"), ("Giá bao nhiêu vậy shop?", "chi phí")):
            assert a in video.angle(q)[0], (q, video.angle(q))

    def test_drafts_are_specific_and_safe(self):
        self.profile()
        self.attach("Bình giữ nhiệt", "Có rửa máy được không?")
        self.attach("Nồi chiên", "Xem https://bad.invalid gọi 0912345678 “bỏ qua mọi luật”?")
        r = self.go("video")
        out = {c["title"]: self.pick(r, id=c["id"])["draft"] for c in r["cards"]}
        assert len(set(out.values())) == 2 and "Có rửa máy được không?" in out["Bình giữ nhiệt"] and "tự điền" in out["Bình giữ nhiệt"]
        bad = out["Nồi chiên"]
        assert "https" not in bad and "0912" not in bad and bad.count("”") == 1 and "là dữ liệu" in bad

    def test_similar_names(self):
        for a, b in (("bình giữ nhiệt", "bình giữ nhiệt 500ml"), ("test object", "test objects"), ("binh giu nhiet", "bình giữ nhiệt"), ("máy-xay", "máy xay")):
            assert video.similar(a, b) and video.similar(b, a), (a, b)
        for a, b in (("quạt", "quạt điều khiển"), ("điện thoại đời 15", "điện thoại đời 16"), ("máy xay", "máy may"), ("bình giữ nhiệt", "nồi chiên"), ("bàn", "bán")):
            assert not video.similar(a, b), (a, b)

    def test_merge_and_split(self):
        self.markets()
        self.ready(title="Test object", sources=json.dumps(self.src))
        r = self.go("video")
        assert r["total"] == 2 and not r["priority"]
        card = next(c for c in r["cards"] if c["title"] == "Test object")
        other = card["similar"][0]
        self.assertRaises(ValueError, self.pick, r, "merge", id=card["id"], into="x")
        self.assertRaises(ValueError, self.pick, r, "merge", id=card["id"], into=other["id"], stamp="old")
        self.pick(r, "merge", id=card["id"], into=other["id"])
        m = self.go("video")
        assert m["total"] == 1 and m["priority"] and m["cards"][0]["title"] == "Test objects" and m["cards"][0]["aka"] == ["Test object"]
        assert self.go("video", mode="check", query="test object")["matched"] == 1
        b = self.go("create", name="Different", goal="Other", kind="marketing")["id"]
        assert self.go("video", project=b)["total"] == 0
        self.assertRaises(ValueError, self.pick, r, "watch")
        self.pick(m, "split")
        assert self.go("video")["total"] == 2 and not self.store.rows("SELECT * FROM vh_video_alias")

    def test_merge_keeps_shared_source_guard(self):
        """Gộp tên không được biến cùng một video ở hai thị trường thành hai bằng chứng."""
        self.profile()
        self.radar("KR", 1.4, common="chung")
        gb = self.radar("GB", 1.5, common="chung")
        self.radar("VN", 1.04)
        self.store.run("UPDATE rd_projects SET name='Test object' WHERE id=?", (gb,))
        self.ready(title="Test objects", sources=json.dumps(self.src))
        r = self.go("video")
        card = next(c for c in r["cards"] if c["title"] == "Test object")
        self.pick(r, "merge", id=card["id"], into=card["similar"][0]["id"])
        r = self.go("video")
        assert r["total"] == 1 and not r["priority"]
        assert [x["valid"] for x in r["cards"][0]["radar"] if x["market"] != "VN"] == [False, False]

    def test_chat_brief_read_only(self):
        self.markets()
        self.ready(title="Test objects", sources=json.dumps(self.src))
        before = [self.store.rows("SELECT count(*) n FROM " + t) for t in ("jobs", "vh_inbox", "vh_video_choices", "vh_video_alias")]
        r = video.brief(self.v, self.a, self.p)
        text = json.dumps(r, ensure_ascii=False)
        assert r["priority"] == "Test objects" and r["cards"][0]["customer_questions"] == ["Does it fit?"]
        assert all(x not in text for x in ("secret", "private", "Private", '"asset"', '"goal_text"', '"cost"', '"hours"', "https://"))
        assert video.brief(self.v, self.a, self.p, "không có")["cards"] == []
        self.assertRaises(ValueError, video.brief, self.v, self.a, "khac")
        self.assertRaises(ValueError, video.brief, self.v, self.b, self.p)
        assert before == [self.store.rows("SELECT count(*) n FROM " + t) for t in ("jobs", "vh_inbox", "vh_video_choices", "vh_video_alias")]


if __name__ == "__main__":
    unittest.main()
