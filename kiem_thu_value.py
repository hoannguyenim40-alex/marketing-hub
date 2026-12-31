"""Offline HTTP/tool integration checks using isolated temporary Brains."""

from kiem_thu_rnd import Context, pl, Request, asyncio, json, tempfile, Path
from datetime import date, timedelta
import math
import os
import sqlite3


async def main(tmp):
    root = Path(tmp)
    a = root / "Brain A"
    b = root / "Brain B"
    a.mkdir()
    b.mkdir()
    data = root / "data"
    data.mkdir()
    ctx = Context(str(data))
    ctx.vault_root = str(a)
    pl.register(ctx)
    st = pl.store_mod.Store(str(data))

    async def call(action, **kw):
        payload = dict(action=action, **kw)

        async def read():
            return dict(
                type="http.request", body=json.dumps(payload).encode(), more_body=False
            )

        req = Request(
            dict(
                type="http",
                method="POST",
                path="/ext/marketing-hub/action",
                query_string=b"",
                headers=[(b"content-type", b"application/json")],
                client=("127.0.0.1", 1),
            ),
            read,
        )
        ans = ctx.http["action"](req, ctx)
        if asyncio.iscoroutine(ans):
            ans = await ans
        if isinstance(ans, dict):
            return ans
        if action.startswith("vh_") and ans.status_code == 200:
            assert ans.headers["cache-control"] == "no-store"
        return json.loads(ans.body)

    async def ok(action, **kw):
        r = await call(action, **kw)
        assert not r.get("error"), (action, r)
        return r

    async def reject(action, **kw):
        r = await call(action, **kw)
        assert r.get("error"), (action, r)

    scope = (await ok("vh_dashboard"))["scope"]

    async def v(action, **kw):
        return await ok("vh_" + action, scope=scope, **kw)

    async def no(action, **kw):
        await reject("vh_" + action, scope=scope, **kw)

    p = (
        await v(
            "create",
            name="Video",
            kind="marketing",
            goal="Đo khách hàng",
            asset="Dữ liệu riêng",
        )
    )["id"]
    q = (await v("create", name="Engine", kind="software", goal="Giảm giờ công"))["id"]
    await no("create", name=" VIDEO ", kind="marketing", goal="x")
    await v("link", project=p, other=q, reason="Quy trình dùng chung")
    await v("link", project=q, other=p, reason="Cập nhật")
    await no("link", project=p, other=p, reason="x")
    await v(
        "edit", project=p, goal="Đo khách hàng", asset="Dữ liệu riêng", state="active"
    )
    r = (
        await ok(
            "rd_create",
            name="Nghiên cứu mẫu",
            platform="facebook",
            sources="https://www.facebook.com/nhagom",
        )
    )["id"]
    await v("source", project=p, kind="radar", ref=r)
    await no("source", project=q, kind="radar", ref=r)
    opp = await v("opportunities", project=p)
    assert opp["market"][0]["decision"] == "Chưa có dữ liệu", opp
    for event in ("case1", "case2"):
        await v(
            "friction",
            project=p,
            task="Gom dữ liệu",
            event=event,
            minutes=15,
            evidence="Nhật ký",
        )
    await no(
        "friction",
        project=p,
        task="Gom dữ liệu",
        event="case1",
        minutes=15,
        evidence="Nhật ký",
    )
    assert (await v("opportunities", project=p))["software"][0]["minutes"] == 30
    assert len((await v("dashboard"))["links"]) == 1
    assert not st.rows("SELECT * FROM jobs")
    print("PASS map, source ownership, evidence-based opportunities, zero new jobs")
    await v(
        "note",
        project=p,
        kind="decision",
        title="Thử nhỏ",
        reason="Lý do",
        evidence="PRIVATE-EVIDENCE",
        next="Đo lại",
    )
    prev = await v("preview", project=p)
    assert "PRIVATE-EVIDENCE" not in prev["text"] and "Lý do" in prev["text"]
    assert not list(a.iterdir())
    await no("export", project=p, digest="bad")
    path = a / "Marketing Hub - Tri thuc"
    if os.name != "nt":
        path.symlink_to(b, target_is_directory=True)
        await no("export", project=p, digest=prev["digest"])
        assert not list(b.iterdir())
        path.unlink()
    ans = await v("export", project=p, digest=prev["digest"])
    note = a / ans["note"]
    assert note.read_text(encoding="utf-8") == prev["text"]
    await no("export", project=p, digest=prev["digest"])
    await v(
        "note",
        project=p,
        kind="lesson",
        title="Mới",
        reason="Kết quả",
        evidence="sổ",
        next="Lặp",
    )
    await no("export", project=p, digest=prev["digest"])
    print("PASS private preview, no overwrite, stale digest, symlink protection")
    today = date.today()
    sample = dict(
        project=p,
        work="work-1",
        begin=str(today - timedelta(days=2)),
        end=str(today),
        revenue=100,
        saved=20,
        cost=30,
        hours=3,
        evidence="Chứng từ",
        confirmed=True,
    )
    await v("measure", **sample)
    await no("measure", **dict(sample, project=q, work="WORK 1"))
    await no(
        "measure", **dict(sample, work="future", end=str(today + timedelta(days=1)))
    )
    await no("measure", **dict(sample, work="nan", revenue="NaN"))
    await v("measure", **dict(sample, work="estimate", revenue=9999, confirmed=False))
    d = await v("dashboard")
    x = next(x for x in d["projects"] if x["id"] == p)
    assert (x["net"], x["hours"], x["n"]) == (90, 3, 1)
    rec = next(x for x in d["measures"] if x["confirmed"])
    await v("void", kind="measure", record=rec["id"], reason="Sai")
    await v("measure", **dict(sample, revenue=50, hours=-1))
    assert (
        next(x for x in (await v("dashboard"))["projects"] if x["id"] == p)["net"] == 40
    )
    print(
        "PASS actual value, estimates excluded, overlapping periods, corrections, invalid values"
    )
    m = today.strftime("%Y-%m")
    base = dict(month=m, provider="codex", unit="calls")
    assert (await v("check_budget", **base, amount=1))["allowed"] is None
    await v("budget", **base, amount=10)
    await v("usage", **base, amount=7, ref="batch 1", project=p)
    await no("usage", **base, amount=7, ref="batch 1", project=q)
    await no("usage", **base, amount=1.5, ref="decimal")
    await v("usage", **dict(base, unit="tokens"), amount=888, ref="batch 1")
    assert (await v("check_budget", **base, amount=4))["allowed"] is False
    assert (await v("check_budget", **base, amount=3))["allowed"] is True
    d = await v("dashboard", month=m)
    assert next(x for x in d["quotas"] if x["unit"] == "calls")["remaining"] == 3
    await v(
        "void",
        kind="usage",
        record=next(x for x in d["usage"] if x["unit"] == "calls")["id"],
        reason="Sai",
    )
    assert (await v("check_budget", **base, amount=10))["allowed"] is True
    print(
        "PASS quota separation, no budget assumption, duplicate prevention, correction"
    )
    assert p in await ctx.tools["mkt_value"]({}, ctx)
    assert "PRIVATE-EVIDENCE" not in await ctx.tools["mkt_value"](
        {"view": "directions", "project": p}, ctx
    )
    ctx.vault_root = str(b)
    # The tool uses active Brain; dashboard can select its own Brain through existing settings.
    assert p not in await ctx.tools["mkt_value"]({}, ctx)
    await ok("brain", brain=str(b))
    d = await ok("vh_dashboard")
    assert not d["projects"] and not d["research"] and d["scope"] != scope
    await no("edit", project=p, goal="bad", state="active")
    await reject("vh_preview", scope=d["scope"], project=p)
    await reject("vh_source", scope=d["scope"], project=p, kind="radar", ref=r)
    assert not list(b.iterdir())
    await ok("brain", brain=str(a))
    ctx.vault_root = str(a)
    assert len((await v("dashboard"))["projects"]) == 2
    pl.register(ctx)
    assert len((await v("dashboard"))["projects"]) == 2
    print("PASS active Brain separation, stale scope, database reopen")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        asyncio.run(main(tmp))
