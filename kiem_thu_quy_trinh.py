"""Chuỗi việc nội dung: bài học quay lại, nhắc việc tới kỳ, số nhập một lần, câu hỏi của khách. Chỉ dùng dữ liệu giả trong thư mục tạm.

    python kiem_thu_quy_trinh.py"""
import asyncio
import tempfile
import time
from pathlib import Path

from kiem_thu import Ctx, goi_trang, ok, plugin
import kiem_thu

NGAY = 86400


async def chay(tam: Path):
    brain, khac = tam / "Não", tam / "Não khác"
    brain.mkdir()
    khac.mkdir()
    ctx = Ctx(tam / "kho", brain)
    plugin.register(ctx)
    st = plugin.store_mod.Store(ctx.data_dir)
    ct = plugin.content_mod.Content(st)

    async def bam(viec, **b):
        return await goi_trang(ctx, "action", {"action": viec, **b})

    async def trang():
        return await goi_trang(ctx, "data")

    await bam("brain", brain=str(brain))

    def luot(ten, noi=None, **k):
        return ct.start({"product": ten, **k}, noi or str(brain))[0]

    def dang(r, so, cach, hoa_hong=None, ky=7, chi=0, gio=1, dung=1, kq=True):
        """Bài đã đăng cách đây `cach` ngày; kq=False là chưa có số."""
        url = f"https://www.tiktok.com/@k/video/{so}"
        st.run("INSERT OR IGNORE INTO published_posts VALUES(?,?,?,?,1,'d1','h1',?)", (r["brain"], f"tiktok:{so}", url, r["id"], time.time() - cach * NGAY))
        if kq:
            with st.db() as c:
                i = c.execute("INSERT INTO content_results(run,version,direction,hook,url,noted,views,clicks,orders,commission,hours) VALUES(?,1,'Góc','Câu mở',?,?,100,5,2,?,?)",
                              (r["id"], url, time.time(), hoa_hong, gio)).lastrowid
                c.execute("INSERT INTO result_windows VALUES(?,?,?,?)", (i, ky, chi, dung))
        return url

    # 1. Bài học quay lại
    a = luot("Bình giữ nhiệt")
    st.run("UPDATE content_runs SET rating='good', rating_note='Mở bằng câu hỏi', finished=? WHERE id=?", (time.time(), a["id"]))
    dang(a, 1, 9, 100_000)
    def hoc(ten, **k):
        return ct.lessons(luot(ten, again=True, **k))
    ok("đúng sản phẩm: đủ bài học, không nhãn", len(hoc("Bình giữ nhiệt")) == 2 and not any(x.startswith("[") for x in hoc("Bình giữ nhiệt")))
    ok("gõ khác chữ hoa vẫn là đúng sản phẩm", len(hoc("BÌNH GIỮ NHIỆT")) == 2 and not hoc("BÌNH GIỮ NHIỆT")[0].startswith("["))
    for k in ({"sku": "B1"}, {"variant": "đỏ"}, {"spec": "500ml"}):
        ok(f"thêm {next(iter(k))}: còn bài học, có nhãn cùng sản phẩm", [x.startswith("[Cùng sản phẩm") for x in hoc("Bình giữ nhiệt", **k)] == [True, True])
    ok("bật tham khảo Nhật không làm mất bài học", len(hoc("Bình giữ nhiệt", ref_jp=True)) == 2)
    ok("sản phẩm khác: có nhãn ghi rõ từ đâu", [x.startswith("[Từ sản phẩm khác: Bình giữ nhiệt]") for x in hoc("Máy xay")] == [True, True], hoc("Máy xay"))
    ok("Brain khác không thấy gì", ct.lessons(luot("Bình giữ nhiệt", str(khac))) == [])
    for i in range(20):
        dang(luot(f"Hàng {i}", again=True), 100 + i, 3, 1000)
    ok("bài học không phình vô hạn, đúng sản phẩm đứng đầu", len(hoc("Bình giữ nhiệt")) == 5 and not hoc("Bình giữ nhiệt")[0].startswith("["), len(hoc("Bình giữ nhiệt")))
    dang(a, 90, 9, 5, dung=0)
    ok("số chưa đối soát không thành bài học", len(hoc("Bình giữ nhiệt")) == 5)

    # 2. Tới kỳ đo
    b = luot("Đèn bàn", again=True)
    moi, tuan, thang, cu = dang(b, 201, 6, kq=False), dang(b, 202, 8, kq=False), dang(b, 203, 31, 50_000), dang(b, 204, 61, kq=False)
    han = {x["url"]: x["period"] for x in ct.due(str(brain))}
    ok("nhắc đúng mốc 7 và 30 ngày", han.get(tuan) == 7 and han.get(thang) == 30 and moi not in han and cu not in han, han)
    dang(b, 202, 8, 1, 7)
    ok("ghi số rồi thì thôi nhắc", tuan not in {x["url"] for x in ct.due(str(brain))})
    ok("Brain khác không bị nhắc", ct.due(str(khac)) == [])
    for i in range(14):
        luot(f"Mới {i}", again=True)
    d = await trang()
    ok("lượt cũ có bài tới kỳ vẫn hiện để ghi số", b["id"] in {x["id"] for x in d["content"]} and thang in {x["url"] for x in d["flow"]["due"]})
    ok("trang có đủ mục đếm việc chờ", {"due", "posts", "agent", "tests", "trials"} <= set(d["flow"]) and d["flow"]["agent"] == d["flow"]["tests"] == d["flow"]["trials"] == 0, d["flow"].keys())
    ok("số của bài lấy kỳ dài nhất, mỗi bài một dòng", len({x["url"] for x in d["flow"]["posts"]}) == len(d["flow"]["posts"]))

    # 3. Nhập một lần, sổ giá trị lấy lại
    so = await bam("vh_dashboard")
    da = (await bam("vh_create", scope=so["scope"], name="Kênh gia dụng", kind="marketing", goal="Có đơn đều", asset=""))
    hai = (await bam("vh_create", scope=so["scope"], name="Kênh khác", kind="marketing", goal="Có đơn đều", asset=""))
    ok("tạo được dự án", da.get("id") and hai.get("id"), da)
    x = next(p for p in (await bam("vh_dashboard"))["posts"] if p["url"].endswith("/203"))
    r = await bam("vh_from_post", scope=so["scope"], project=da["id"], result=x["id"])
    sau = await bam("vh_dashboard")
    p = next(p for p in sau["projects"] if p["id"] == da["id"])
    ok("cộng một bấm, đúng tiền, không bịa giờ tiết kiệm", not r.get("error") and (p["net"], p["hours"], p["n"]) == (50_000, 0, 1), (r, p))
    ok("kịch bản được gắn vào dự án", any(s["ref"] == b["id"] and s["project"] == da["id"] for s in sau["refs"]))
    ok("bấm lần hai bị chặn", "error" in await bam("vh_from_post", scope=so["scope"], project=da["id"], result=x["id"]))
    y = next(p for p in sau["posts"] if p["url"].endswith("/202"))
    ok("bài của kịch bản đã gắn không vào nhầm dự án khác", "error" in await bam("vh_from_post", scope=so["scope"], project=hai["id"], result=y["id"]))
    dang(b, 203, 31, 90_000, ky=30, chi=10_000)
    z = next(p for p in (await bam("vh_dashboard"))["posts"] if p["url"].endswith("/203"))
    await bam("vh_from_post", scope=so["scope"], project=da["id"], result=z["id"])
    sau = await bam("vh_dashboard")
    p = next(p for p in sau["projects"] if p["id"] == da["id"])
    ok("số 30 ngày thay số 7 ngày, không cộng dồn", (p["net"], p["n"]) == (80_000, 1), p)
    ok("số chưa đối soát không cộng được", not any(q["url"].endswith("/90") for q in sau["posts"]))
    m = next(m for m in sau["measures"] if not m["void_reason"])
    await bam("vh_void", scope=so["scope"], kind="measure", record=m["id"], reason="ghi nhầm bài")
    ok("huỷ xong thì cộng lại được", any(q["url"].endswith("/203") for q in (await bam("vh_dashboard"))["posts"]))

    # Hỏi trong chat: đọc danh sách ứng viên, không tạo việc, không lộ mục tiêu
    viec = st.one("SELECT COUNT(*) n FROM jobs")["n"]
    ra = await ctx.tools["mkt_value"]({"project": da["id"], "view": "video"}, ctx)
    ok("Javis đọc được danh sách trong chat", "customer_questions" in ra and "Đèn bàn" in ra and "Có đơn đều" not in ra, ra[:400])
    ok("lọc theo tên, sai dự án thì báo lỗi", "Đèn bàn" not in await ctx.tools["mkt_value"]({"project": da["id"], "view": "video", "query": "không có"}, ctx)
       and "error" in await ctx.tools["mkt_value"]({"project": "sai", "view": "video"}, ctx))
    ok("đọc không tạo việc", st.one("SELECT COUNT(*) n FROM jobs")["n"] == viec)

    # 4. Câu hỏi của khách đi theo lượt
    hoi = "Bình này giữ nóng được mấy tiếng?"
    v = await bam("content_start", product="Bình đun", question=hoi)
    ok("câu hỏi được giữ và hiện lại", ct.view(ct.get(v["id"]))["question"] == hoi, v)
    ok("cùng câu hỏi thì dùng lại lượt cũ", (await bam("content_start", product="bình đun", question=hoi))["new"] is False)
    ok("câu hỏi khác thì tìm mới", (await bam("content_start", product="Bình đun", question="Có rửa máy được không?"))["new"] is True)
    st.run("UPDATE jobs SET status='done' WHERE run_id=?", (v["id"],))
    st.run("UPDATE content_runs SET stage='rank', claimed=0 WHERE id=?", (v["id"],))
    ra = await ctx.tools["mkt_content"]({"op": "next", "run": v["id"], "step": "rank"}, ctx)
    ok("AI nhận được câu hỏi và lời dặn về bài học", "audience_question" in ra and hoi in ra and "không lấy làm căn cứ" in ra, ra[:300])


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        asyncio.run(chay(Path(t)))
    raise SystemExit(f"{kiem_thu.hong} câu hỏng" if kiem_thu.hong else print("Tất cả đạt"))
