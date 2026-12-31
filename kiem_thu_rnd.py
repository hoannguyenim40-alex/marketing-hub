"""Run from the root of a trusted Marketing Hub 1.13.0 checkout. Python 3.12, starlette and httpx. Temporary data only."""

import asyncio
import json
import sys
import types
import tempfile
from pathlib import Path
from starlette.requests import Request

sys.dont_write_bytecode = True
root = Path.cwd()
pkg = types.ModuleType("mh")
pkg.__path__ = [str(root / "marketing-hub")]
sys.modules["mh"] = pkg
from mh import plugin as pl  # noqa: E402

ct = pl.content_mod


class Context:
    def __init__(self, dir):
        self.data_dir = dir
        self.vault_root = ""
        self.http = {}
        self.tools = {}

    def register_tool(self, name, description="", handler=None, *a, **k):
        self.tools[name] = handler or k.get("func")

    def register_http(self, path, handler, **k):
        self.http[path] = handler

    def __getattr__(self, k):
        return lambda *a, **k: None


def item(i, posted="1 giờ", **kw):
    return dict(url=f"https://www.facebook.com/reel/{1000000 + i}/", posted=posted, **kw)


def check(k, *args):
    expected = {
        "A": ({"n": 120}, [100, 900, 1300], 20),
        "B": ({"ok": True, "kept": 5}, 1.7),
        "C": (True, False, 0),
        "D": (165, 1),
        "E": ([("author", "a"), ("posted", "1 ngày"), ("likes", 22), ("score", 22)],),
        "F": ([0] * 5,),
        "G": ({"ok": True, "kept": 1}, {"n": 1}, 1),
        "H": ({"ok": True, "kept": 1}, 1),
        "I": (1, 0),
        "J": (1, 1, {"n": 2}),
        "K": ([500], [500, 30]),
        "L": (1,),
        "N": (False, True, "xanh", "/tmp/mock2"),
        "Q": (0,),
        "R": (2,),
        "V": ({"version": 1, "hook": "opening V1", "orders": 0, "commission": 100, "hours": 2},),
        "W": (
            {"video_key": "facebook:1001001", "title": "Nội dung mẫu", "channel": "https://www.facebook.com/test"},
        ),
        "X": (1,),
    }
    if k == "M":
        assert any("trùng góc" in msg for msg in args[0]) and max(args[1]) == 1
    elif k == "O":
        assert {x[0] for x in args[0]} == {"tiktok", "youtube"}
    elif k == "P":
        assert args[0]["speed_vs_previous"] == 0.5 and args[0]["intervals"][-1]["per_hour"] == 16.7
    else:
        assert args == expected.get(k, (False, True)), (k, args)
    print(k, "PASS")


async def main(temp):
    ctx = Context(temp)
    pl.register(ctx)
    st = pl.store_mod.Store(temp)
    c = ct.Content(st)

    async def call(name, data, token=""):
        async def read():
            return dict(type="http.request", body=json.dumps(data).encode(), more_body=False)

        req = Request(
            dict(
                type="http",
                method="POST",
                path="/ext/marketing-hub/" + name,
                query_string=b"",
                headers=[(b"content-type", b"application/json"), (b"authorization", b"Bearer " + token.encode())],
                client=("127.0.0.1", 1),
            ),
            read,
        )
        ans = ctx.http[name](req, ctx)
        if asyncio.iscoroutine(ans):
            ans = await ans
        return ans if isinstance(ans, dict) else json.loads(ans.body)

    code = (await call("action", {"action": "code"}))["code"]
    token = (await call("api/pair", dict(code=code, name="Test", install="00000000-0000-4000-8000-000000000000")))[
        "token"
    ]
    device = st.one("SELECT id FROM devices")["id"]

    async def action(action, **kwargs):
        return await call("action", dict(action=action, **kwargs))

    pid = (
        await action("rd_create", name="Đất nung", platform="facebook", sources="https://www.facebook.com/nhagom")
    )["id"]
    assert not st.rows("select * from jobs")
    assert (await action("rd_scan", project=pid, repeat=True))["ok"]
    job = (await call("api/next", dict(v="1.12.0"), token))["job"]
    assert job["kind"] == "research" and job["comments"] == 20 and job["read_max"] == 20
    batch = [
        item(
            100000 + i,
            text="Chế tác bình gốm",
            views=350,
            author_url="https://www.facebook.com/nhagom",
            comment_texts=["Cần nung ở bao nhiêu độ?", "Liên hệ buyer@example.org?"],
        )
        for i in range(25)
    ]
    assert (await call("api/result", dict(job=job["id"], items=batch), token))["kept"] == 20
    out = await action("rd_report", project=pid)
    assert out["pending"] == 1 and out["scheduled"] and out["coverage"] == 1 and out["usage"]["attempts"] == 1
    assert out["analysis"]["channels"] == 1 and out["analysis"]["videos"] == 20
    assert "buyer@example.org" not in str(out) and not st.rows("select * from items")
    assert (await action("rd_stop", project=pid))["ok"]
    assert not (await action("rd_report", project=pid))["pending"]
    assert (await ctx.tools["mkt_collect"](dict(op="candidates", run_id=pid), ctx)).startswith("ERROR")
    assert "Chế tác" in await ctx.tools["mkt_radar"](dict(project=pid), ctx)
    assert not (await call("api/next", {}, token))["job"]
    st.run("delete from observations where run_id=?", (pid,))
    print("PASS HTTP scan, receive, privacy, cap & stop")

    async def run(items, days=0, top=20, kind="viral"):
        j = st.add_job(
            dict(
                platform="facebook",
                source="test",
                url="https://www.facebook.com/groups/123",
                kind=kind,
                origin="test",
                brain="",
                days=days,
                keep_top=top,
                read_max=40,
            )
        )
        st.run("update jobs set status='running', device=? where id=?", (device, j))
        r = await call("api/result", dict(job=j, items=items), token)
        assert r.get("ok"), r
        return j, r

    async def lib(op="top", **kw):
        ans = await ctx.tools["mkt_library"](dict(op=op, **kw), ctx)
        return json.loads(ans.removeprefix(pl.UNTRUSTED))

    def find(i):
        return st.one("select * from items where url=?", (pl._clean_item(item(i))["url"],))

    for x in (100, 900, 1300):
        j, r = await run([item(i, views=1000 + i) for i in range(1, 40)] + [item(40, views=x)])
    check(
        "A",
        st.one("select count(*) n from observations"),
        [
            o["views"]
            for o in st.rows("select views from observations where video_key='facebook:1000040' order by id")
        ],
        (await lib(job=j - 2))["count"],
    )
    j, r = await run(
        [item(i, likes=(i - 50) * 10) for i in range(51, 56)]
        + [item(i, posted="30 ngày", likes=400) for i in range(56, 62)],
        7,
    )
    check("B", r, find(55)["lift"])
    j, r = await run([item(70, posted="", likes=200), item(71, posted="30 ngày", likes=10)], 7)
    check("C", bool(find(70)), bool(find(71)), (await lib(job=j, posted_days=7))["count"])
    await run([item(80, views=10000, likes=60)])
    await run([item(80, likes=65)])
    check("D", find(80)["score"], find(80)["mixed"])
    await run([item(90, likes=80, posted="2 giờ", author="")])
    await run([item(90, likes=22, posted="1 ngày", author="a")])
    check("E", [(k, find(90)[k]) for k in ["author", "posted", "likes", "score"]])
    check("F", pl.store_mod.lift_of([0, 0, 0, 0, 40]))
    a = item(100, likes=1)
    b = {**a, "url": a["url"].rstrip("/")}
    j, r = await run([a, b])
    check("G", r, st.one("select count(*) n from observations where job_id=?", (j,)), (await lib(job=j))["count"])
    j, r = await run([item(101, likes=4)] * 2, top=2)
    check("H", r, (await lib(job=j))["count"])
    j, r = await run([item(102, posted="30 ngày", likes=700)])
    check("I", (await lib(job=j, days=7))["count"], (await lib(job=j, posted_days=7))["count"])
    k, r = await run([item(102, posted="30 ngày", likes=710)])
    before = (await lib(job=k))["count"]
    await lib(op="discard", ids=[find(102)["id"]], job=j)
    assert (await lib(job=j))["count"] == 0
    check(
        "J",
        before,
        (await lib(job=k))["count"],
        st.one("select count(*) n from observations where video_key=?", ("facebook:1000102",)),
    )
    j, r = await run([item(201, likes=500), item(202, likes=30)])
    await run([item(201, likes=550), item(202, likes=900)])
    check(
        "K",
        [(row["likes"]) for row in (await lib(job=j, limit=1))["items"]],
        [(row["likes"]) for row in (await lib(job=j, limit=2))["items"]],
    )
    v = [dict(age_days=None, lift=4, want_buy=0, views=500), dict(age_days=1, lift=None, want_buy=0, views=None)]
    check("L", ct.level_of(v))
    raw = {
        "decision": "go",
        "directions": [
            dict(
                name=x,
                angle="giống nhau",
                why_watch="giống nhau",
                visuals="ảnh vẽ",
                sell="giống nhau",
                videos=["a", "b"],
                quotes=[],
            )
            for x in ["Góc một", "Góc hai", "Góc ba"]
        ],
    }
    p, err = ct.check_plan(raw, {}, dict(zip("ab", v)))
    check("M", err, [d["level"] for d in p["directions"]])
    r, _ = c.start(dict(product="bình nước", sku="BN", variant="đỏ", spec="nhựa"), "/tmp/mock1")
    s, created = c.start(dict(product="bình nước", sku="BN", variant="xanh", spec="thủy tinh"), "/tmp/mock2")
    check("N", r["id"] == s["id"], created, s["variant"], s["brain"])
    check("O", [(x["platform"], x["source"]) for x in c.jobs(r["id"])])
    check(
        "P",
        pl.store_mod.growth(
            [
                dict(views=x, source_view="list", observed_at=86400 * i, posted_at=None)
                for i, x in enumerate([100, 900, 1300])
            ]
        ),
    )
    check("Q", len([x for x in st.rows("select * from observations where job_id=?", (j,)) if x["title"]]))
    check(
        "R",
        ct.level_of(
            [dict(age_days=1, lift=5, want_buy=0, views=500), dict(age_days=1, lift=0.2, want_buy=0, views=20)]
        ),
    )
    # Separate controls for reusing a run within 24 hours
    for key, override, brain in [
        ("S", dict(variant="xanh"), "/tmp/mock1"),
        ("T", dict(spec="gốm"), "/tmp/mock1"),
        ("U", dict(), "/tmp/mock2"),
    ]:
        other, isnew = c.start({**dict(product="bình nước", sku="BN", variant="đỏ", spec="nhựa"), **override}, brain)
        check(key, r["id"] == other["id"], isnew)
    rid = r["id"]
    c.set(rid, plan=json.dumps(dict(directions=[dict(id="d1", name="minh họa")])), chosen="d1", stage="done")
    for ver in (1, 2):
        st.run(
            "INSERT INTO content_scripts(run,version,direction,body,passed) VALUES(?,?,?,?,?)",
            (rid, ver, "d1", json.dumps(dict(hooks=[dict(id="h1", text=f"opening V{ver}")])), 1),
        )
    c.act(
        c.get(rid),
        "content_result",
        dict(
            version=1,
            published=1700000000,
            period=7,
            direction="d1",
            hook="h1",
            url=item(111)["url"],
            orders="0",
            commission="100",
            hours="2",
        ),
    )
    check("V", st.one("select version,hook,orders,commission,hours from content_results"))
    j, res = await run(
        [
            {
                **item(1001, views=200),
                "text": "Nội dung mẫu",
                "author": "Test",
                "author_url": "https://www.facebook.com/test",
                "channel": "https://www.facebook.com/test",
            }
        ],
        kind="research",
    )
    check("W", st.one("select video_key,title,channel from observations where job_id=?", (j,)))
    check(
        "X",
        ct.level_of(
            [dict(age_days=None, lift=5, want_buy=0, views=500), dict(age_days=1, lift=None, want_buy=0, views=None)]
        ),
    )
    more = dict(
        version=1,
        published=1700000000,
        period=1,
        direction="d1",
        hook="h1",
        url=item(111)["url"],
        commission=500,
        cost=100,
        hours=2,
        confirmed=True,
    )
    for change in (
        dict(version=None),
        dict(version=2),
        dict(period=7, confirmed=False),
        dict(published=None),
        dict(hook=""),
        dict(period=8),
        dict(hook="h2"),
        dict(hours=-3),
        dict(url="bad"),
    ):
        try:
            c.act(c.get(rid), "content_result", {**more, **change})
            raise AssertionError(change)
        except ValueError:
            pass
    c.act(c.get(rid), "content_result", more)
    assert len(c.lessons(c.get(rid))) == 1 and "200" in c.lessons(c.get(rid))[0]
    assert not c.lessons(s)
    c.act(c.get(rid), "content_result", dict(more, period=7, commission=2100))
    assert len(c.lessons(c.get(rid))) == 1 and "1000" in c.lessons(c.get(rid))[0]
    assert st.one("SELECT count(*) n FROM content_results")["n"] == 2
    same, isnew = c.start(dict(product="bình nước", sku="BN", variant="đỏ", spec="nhựa"), "/tmp/mock1")
    assert not isnew and same["id"] == rid
    changed, created = c.start(dict(product="bình nước", sku="BN", variant="đỏ", spec="kim loại"), "/tmp/mock1")
    # Từ 1.16.0: khác thông số vẫn đọc được bài học, nhưng phải có nhãn.
    assert created and [x.startswith("[Cùng sản phẩm, khác mã hoặc thông số] ") for x in c.lessons(changed)] == [True]
    for val in (dict(version=2), dict(hook="h2"), dict(published=1600000000)):
        try:
            c.act(c.get(rid), "content_bind", {**more, **val})
            raise AssertionError(val)
        except ValueError:
            pass
    historical, _ = await run([item(999, posted="30 ngày", likes=180)])
    await run([item(999, posted="1 ngày", likes=30)])
    assert not (await lib(job=historical, posted_days=7))["items"]
    assert (await lib(job=historical))["items"][0]["likes"] == 180
    v = dict(age_days=2, lift=4, compared_with=6, views=501, want_buy=0, channel_id="a")
    assert ct.level_of([v, v]) < 3 and ct.level_of([v, dict(v, channel_id="b")]) == 3
    assert st.one("pragma integrity_check")["integrity_check"] == "ok"
    print("PASS results & evidence")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as f:
        asyncio.run(main(Path(f)))
