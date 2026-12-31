"""Optional isolated Playwright test. No real account, network, or browser profile."""

from kiem_thu_rnd import Context, pl, Request, asyncio, json, tempfile, Path
from playwright.async_api import async_playwright
import re
import shutil


async def test(temp):
    ctx = Context(temp)

    async def connected(name, args):
        assert name == "fb_pages_list", name
        return "[]"

    ctx.call_tool = connected
    pl.register(ctx)
    st = pl.store_mod.Store(temp)
    ct = pl.content_mod.Content(st)
    run, _ = ct.start(dict(product="Bình gốm", sku="B1"), "")
    direction = dict(
        id="d1",
        name="Thử độ bền",
        angle="So sánh",
        why_watch="Thử thực tế",
        visuals="Minh họa",
        sell="Không bán",
        level=1,
        effort="low",
        videos=[],
        quotes=[],
    )
    ct.set(run["id"], stage="done", chosen="d1", plan=json.dumps(dict(directions=[direction])))
    st.run("delete from jobs where run_id=?", (run["id"],))
    for version in (1, 2):
        body = dict(
            title="Đất",
            hooks=[dict(id="h1", text=f"Mở {version}"), dict(id="h2", text=f"Khác {version}")],
            scenes=[],
            facts=[],
            post={},
        )
        st.run(
            "insert into content_scripts(run,version,direction,body,passed) values(?,?,?,?,1)",
            (run["id"], version, "d1", json.dumps(body)),
        )
    errors = []

    async def serve(route):
        req = route.request
        if not req.url.startswith("https://test.invalid/ext/marketing-hub/"):
            return await route.fulfill(json={})
        key = req.url.split("marketing-hub/")[1].split("?")[0]
        if key not in ("", "data", "action"):
            return await route.fulfill(body="")

        async def read():
            return dict(type="http.request", body=req.post_data_buffer or b"", more_body=False)

        q = Request(
            dict(
                type="http",
                method=req.method,
                path="/ext/marketing-hub/" + key,
                query_string=b"",
                headers=[(b"content-type", b"application/json")],
                client=("127.0.0.1", 1),
            ),
            read,
        )
        try:
            ans = ctx.http[key](q, ctx)
            if asyncio.iscoroutine(ans):
                ans = await ans
            if isinstance(ans, dict):
                return await route.fulfill(json=ans)
            return await route.fulfill(body=ans.body, status=ans.status_code, headers=dict(ans.headers))
        except Exception as e:
            import traceback

            traceback.print_exc()
            errors.append(str(e))
            await route.abort()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = await browser.new_page(viewport={"width": 1280, "height": 850})
        page.set_default_timeout(3500)
        page.on("pageerror", lambda e: errors.append(str(e)))
        await page.route("**/*", serve)
        await page.goto("https://test.invalid/ext/marketing-hub/")

        async def click(name):
            tab = page.get_by_role("tab", name=re.compile(rf"^{re.escape(name)}\s*\d*$"))      # tab có thể kèm số việc đang chờ
            await (tab if await tab.count() else page.get_by_text(name, exact=True)).first.click()

        async def field(name, text):
            await page.locator(f'#rd [name="{name}"]').first.fill(text)

        async def width():
            dims = await page.evaluate("() => [document.documentElement.scrollWidth,innerWidth]")
            assert dims[0] <= dims[1] + 1, dims

        try:
            await click("Nghiên cứu")
            await page.locator("#rdNew[open]").wait_for()
            await page.click("#rdSample")
            await page.locator("#rd .rdBig").wait_for()
            assert "Thử nhỏ" in await page.inner_text("#rdBoard")
            assert not st.rows("SELECT * FROM jobs")
            await width()
            await click("Trở về dữ liệu của tôi")
            await field("name", "Nghiên cứu đồ gốm")
            await field("sources", "@gom1")
            await page.locator("#rdForm button").first.click()
            await click("Mỗi 24 giờ trong 14 ngày")
            await page.get_by_text("Dừng lịch và việc chờ", exact=True).wait_for()
            j = st.one("select * from jobs where origin='radar'")
            assert j["repeat_h"] == 24
            await click("Dừng lịch và việc chờ")
            await page.get_by_text("Quét một lượt", exact=True).wait_for()
            assert st.one("select status from jobs")["status"] == "cancelled"
            it = pl._clean_item(
                dict(
                    url="https://www.youtube.com/shorts/abcde123456",
                    channel="https://www.youtube.com/@gom1",
                    text="Mẫu gốm thử nghiệm",
                    comment_texts=["Làm thế nào để đất không nứt?"],
                    views=500,
                )
            )
            st.observe([it], "ui-test", "list", j)
            await click("Cập nhật báo cáo")
            await click("Mẫu gốm thử nghiệm")
            await field("plot", "Thử hai loại đất")
            await click("Lưu nhãn")
            await page.get_by_text("Đã gắn tình tiết", exact=False).first.wait_for(state="attached")
            await page.locator("#rd details:not([open]) [name=plot]").first.wait_for(state="attached")
            assert await page.input_value("#rd [name=plot]") == "Thử hai loại đất"
            await click("Dùng để thử")
            assert "nứt" in await page.input_value("#rdHyp")
            await field("counter", "Có thể vì nhiệt độ lò")
            await field("baseline", "3")
            await field("target", "5")
            await click("Chốt dự báo")
            await page.locator(".rdTest").wait_for()
            assert len(st.rows("select * from rd_tests")) == 1
            await width()
            await page.set_viewport_size({"width": 390, "height": 844})
            await width()
            await page.set_viewport_size({"width": 1280, "height": 850})
            for name in ("Hướng nội dung", "Kho bài", "Tổng quan", "Nghiên cứu"):
                await click(name)
            await click("Hướng nội dung")
            await click("Kết quả sau khi đăng (0)")
            await page.select_option(".script [name=version]", "1")
            await page.fill(".script [name=url]", "https://www.facebook.com/reel/12345678/")
            await page.select_option(".script [name=hook]", "h2")
            await page.fill(".script [name=published]", "2025-06-01T02:00")
            await click("Gắn bài vừa đăng")
            await page.get_by_text("Dùng bài bản 1", exact=False).first.click()
            await page.fill(".script [name=orders]", "2")
            await page.locator(".script button").filter(has_text="Ghi kết quả").first.click()
            await page.get_by_text("Kết quả sau khi đăng (1)", exact=True).wait_for()
            assert st.one("SELECT version,hook,orders FROM content_results") == dict(
                version=1, hook="Khác 1", orders=2
            )
            assert not errors, errors
            print("PASS UI desktop, mobile, plan, tag, scheduling & navigation")
        except Exception:
            print(errors, await page.inner_text("#rdError"), (await page.inner_text("body"))[:650])
            raise
        finally:
            await browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as f:
        asyncio.run(test(Path(f)))
