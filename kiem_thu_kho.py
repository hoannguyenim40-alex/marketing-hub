"""Kho bài: loại theo quy tắc, link cùng một video, bài không rõ ngày. Chỉ dùng dữ liệu giả trong thư mục tạm.

    python kiem_thu_kho.py"""
import asyncio
import json
import tempfile
from pathlib import Path

from kiem_thu import Ctx, goi_trang, ok, plugin
import kiem_thu

NHOM = "https://www.facebook.com/groups/1"


async def chay(tam: Path):
    brain = tam / "Não"
    brain.mkdir()
    ctx = Ctx(tam / "kho", brain)
    plugin.register(ctx)
    st = plugin.store_mod.Store(ctx.data_dir)

    async def bam(viec, **b):
        return await goi_trang(ctx, "action", {"action": viec, **b})

    async def kho(**a):
        return json.loads((await ctx.tools["mkt_library"](a, ctx)).split("\n", 1)[-1] if a["op"] == "top" else await ctx.tools["mkt_library"](a, ctx))

    async def trang():
        return await goi_trang(ctx, "data")

    await bam("brain", brain=str(brain))
    await bam("settings", daily=200, hour_from=0, hour_to=24)
    ma = (await bam("code"))["code"]
    token = (await goi_trang(ctx, "api/pair", {"code": ma, "name": "A", "install": "00000001-0000-4000-8000-000000000000"}))["token"]

    async def cao(nguon, items, nen="facebook", **k):
        await bam("collect", kind="viral", platform=nen, sources=[nguon], read_max=20, keep_top=20, comments=False, **k)
        viec = (await goi_trang(ctx, "api/next", {"v": plugin.EXT_VERSION}, token))["job"]
        await goi_trang(ctx, "api/result", {"job": viec["id"], "items": items}, token)
        return viec["id"]

    def bai(i, **k):
        return {"url": f"{NHOM}/posts/{1000000 + i}", "text": f"Bài số {i} đủ dài để đọc", "author": "Ai", "likes": 50 + i, "comments": 1, "shares": 1, "images": [], **k}

    def thu_muc(loai):
        return len([p for p in brain.rglob("bai.md") if ("Đã loại" in p.parts) == loai])

    def ma_so(i):
        return st.one("SELECT id FROM items WHERE url LIKE ?", (f"%{1000000 + i}",))["id"]

    # 1. AI lọc theo quy tắc
    a = await cao(NHOM, [bai(i) for i in range(1, 5)], rule="bỏ bài rao bán")
    r = await kho(op="discard", job=a, ids=[ma_so(1), ma_so(2)])
    ok("bài bị loại chuyển vào Đã loại", (r["excluded"], r["moved"], thu_muc(False), thu_muc(True)) == (2, 2, 2, 2), r)
    d = await trang()
    ok("bài bị loại không còn trong Kho bài", len(d["items"]) == d["totals"]["items"] == (await kho(op="top"))["count"] == 2, len(d["items"]))
    ok("lịch sử vẫn đủ để đối chiếu", st.one("SELECT COUNT(*) n FROM observations")["n"] == st.one("SELECT COUNT(*) n FROM items")["n"] == 4)
    ok("loại lại lần nữa không hỏng gì", (await kho(op="discard", job=a, ids=[ma_so(1)]))["excluded"] == 0 and thu_muc(True) == 2)

    b = await cao(NHOM, [bai(1), bai(3)])
    ok("lượt mới cào lại thì bài hiện lại, có thư mục mới", len((await trang())["items"]) == 3 and st.one("SELECT folder FROM items WHERE id=?", (ma_so(1),))["folder"])
    truoc = thu_muc(True)
    await kho(op="discard", job=a, ids=[ma_so(3)])
    ok("loại ở lượt cũ không đụng bài lượt mới đang giữ", len((await trang())["items"]) == 3 and thu_muc(True) == truoc)
    await kho(op="discard", job=b, ids=[ma_so(3)])
    ok("mọi lượt đều loại thì mới ẩn", len((await trang())["items"]) == 2)
    st.save_item({**plugin._clean_item(bai(3)), "lift": 0, "lift_basis": ""})
    ok("tự tay lưu lại thì bài hiện lại", len((await trang())["items"]) == 3)

    # 2. Một video ở nhiều kiểu link
    kenh, ngan = "https://www.youtube.com/@kenh/shorts", "https://www.youtube.com/shorts/abcdefghijk"
    video = {"url": ngan, "text": "Video ngắn một hai ba", "likes": 5, "views": 100}
    await cao(kenh, [video], "youtube")
    for cu in (ngan, "https://youtu.be/abcdefghijk", "https://www.youtube.com/watch?v=abcdefghijk"):
        st.run("UPDATE items SET url=? WHERE platform='youtube'", (cu,))              # như bản trước đã lưu
        views = st.one("SELECT views FROM items WHERE platform='youtube'")["views"] + 50
        await cao(kenh, [{**video, "views": views}], "youtube")
        x = st.rows("SELECT url,views FROM items WHERE platform='youtube'")
        ok(f"cào lại cập nhật đúng bài cũ: {cu[8:28]}", x == [{"url": cu, "views": views}], x)
    await cao(kenh, [{**video, "url": ngan[:-1] + "K"}], "youtube")
    ok("mã video khác hoa thường là video khác", len(st.rows("SELECT 1 FROM items WHERE platform='youtube'")) == 2)

    # 3. Lọc theo ngày
    c = await cao("https://www.facebook.com/groups/2", [bai(11, posted="2 ngày"), bai(12, posted=""), bai(13, posted=""), bai(14, posted="60 ngày")], days=7)
    j = st.one("SELECT kept,note FROM jobs WHERE id=?", (c,))
    ok("giữ bài không rõ ngày, bỏ bài chắc chắn cũ", j["kept"] == 3 and "2 bài không rõ ngày đăng, vẫn giữ" in j["note"], j)
    ngay = {x["url"][-2:]: bool(x["posted_at"]) for x in (await trang())["items"]}
    ok("trang phân biệt được bài chưa rõ ngày", (ngay["11"], ngay["12"], ngay["13"]) == (True, False, False), ngay)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        asyncio.run(chay(Path(t)))
    raise SystemExit(f"{kiem_thu.hong} câu hỏng" if kiem_thu.hong else print("Tất cả đạt"))
