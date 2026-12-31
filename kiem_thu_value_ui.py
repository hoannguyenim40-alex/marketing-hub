"""Optional isolated Playwright test. No real account, network, or browser profile."""

from kiem_thu_rnd import Context, pl, Request, asyncio, json, tempfile, Path
from playwright.async_api import async_playwright, expect
import shutil


async def test(temp):
    ctx = Context(temp)

    async def connected(name, args):
        assert name == "fb_pages_list", name
        return "[]"

    ctx.call_tool = connected
    brain = Path(temp) / "Brain UI"
    brain.mkdir()
    ctx.vault_root = str(brain)
    pl.register(ctx)
    errors = []

    async def serve(route):
        req = route.request
        if not req.url.startswith("https://test.invalid/ext/marketing-hub/"):
            return await route.fulfill(json={})
        key = req.url.split("marketing-hub/")[1].split("?")[0]
        if key not in ("", "data", "action"):
            return await route.fulfill(body="")

        async def read():
            return dict(
                type="http.request", body=req.post_data_buffer or b"", more_body=False
            )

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
            return await route.fulfill(
                body=ans.body, status=ans.status_code, headers=dict(ans.headers)
            )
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
            await page.get_by_text(name, exact=True).first.click()

        async def field(name, text):
            await page.locator(f'#rd [name="{name}"]').first.fill(text)

        async def width():
            dims = await page.evaluate(
                "() => [document.documentElement.scrollWidth,innerWidth]"
            )
            assert dims[0] <= dims[1] + 1, dims

        try:
            await page.goto(
                "https://test.invalid/ext/marketing-hub/#Gi%C3%A1%20tr%E1%BB%8B"
            )
            await click("Giá trị")
            await expect(page.locator("#vhBrain")).to_contain_text("Brain UI")

            async def create(name, kind):
                f = page.locator("#vhNew")
                if not await page.locator("#vhCreate").evaluate("(e)=>e.open"):
                    await page.locator("#vhCreate summary").click()
                await f.locator("[name=name]").fill(name)
                await f.locator("[name=kind]").select_option(kind)
                await f.locator("[name=goal]").fill("Mục tiêu có căn cứ")
                await f.locator("button").click()
                await (
                    page.locator("#vhMap")
                    .get_by_role("button", name=name, exact=True)
                    .wait_for()
                )

            await create("Mẫu thử riêng", "marketing")
            await create("Phần mềm mẫu", "software")
            await (
                page.locator("#vhMap")
                .get_by_role("button", name="Mẫu thử riêng", exact=True)
                .click()
            )
            await page.get_by_text("Liên kết dự án và nguồn", exact=True).click()
            f = page.locator("#vhDetail form").filter(
                has=page.get_by_role("button", name="Liên kết dự án", exact=True)
            )
            await f.locator("[name=reason]").fill("Dùng chung quy trình")
            await f.get_by_role("button", name="Liên kết dự án", exact=True).click()
            await expect(page.locator("#vhMap")).to_contain_text("Dùng chung quy trình")
            await page.get_by_text("Ghi quyết định hoặc bài học", exact=True).click()
            f = page.locator("#vhDetail form").filter(
                has=page.get_by_role("button", name="Lưu ghi nhớ")
            )
            for key, value in (
                ("title", "Quyết định mẫu"),
                ("reason", "Vấn đề"),
                ("evidence", "PRIVATE UI"),
                ("next", "Thử nhỏ"),
            ):
                await f.locator("[name=" + key + "]").fill(value)
            await f.get_by_role("button", name="Lưu ghi nhớ").click()
            await page.get_by_text("Chiến lược · Quyết định mẫu", exact=True).wait_for()
            await page.get_by_role("button", name="Xem trước ghi chú Brain").click()
            await page.get_by_role("button", name="Xác nhận lưu vào Brain").wait_for()
            assert "PRIVATE UI" not in await page.locator("#vhDetail pre").inner_text()
            assert not list(brain.iterdir())
            await page.get_by_role("button", name="Xác nhận lưu vào Brain").click()
            await expect(page.locator("#vhMessage")).to_contain_text(
                "Đã lưu Marketing Hub"
            )
            assert len(list(brain.rglob("*.md"))) == 1
            await page.get_by_text("Ghi một kỳ đo", exact=True).click()
            f = page.locator("#vhDetail form").filter(
                has=page.get_by_role("button", name="Lưu kết quả")
            )
            for key, value in (
                ("work", "test-ui"),
                ("revenue", "300"),
                ("saved", "50"),
                ("cost", "100"),
                ("hours", "2"),
                ("evidence", "Chứng từ giả lập"),
            ):
                await f.locator("[name=" + key + "]").fill(value)
            await f.locator("[name=confirmed]").check()
            await f.get_by_role("button", name="Lưu kết quả").click()
            await expect(page.locator("#vhTotals")).to_contain_text("250")
            await page.get_by_text("Đặt ngân sách tháng", exact=True).click()
            f = page.locator("#vhQuota form").filter(
                has=page.get_by_role("button", name="Lưu ngân sách")
            )
            await f.locator("[name=amount]").fill("5")
            await f.get_by_role("button", name="Lưu ngân sách").click()
            await expect(page.locator("#vhQuota")).to_contain_text("Còn 5")
            await width()
            await page.set_viewport_size({"width": 390, "height": 844})
            await width()
            assert not errors, errors
            print(
                "PASS Value UI: create, map, note preview/export, measure, quota, desktop/mobile"
            )
        finally:
            await browser.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as f:
        asyncio.run(test(Path(f)))
