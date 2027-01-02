"""Optional isolated Playwright test. No real account, network, or browser profile."""

from kiem_thu_rnd import Context, pl, Request, asyncio, json, tempfile, Path
from playwright.async_api import async_playwright, expect
import os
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
    requests = []

    async def serve(route):
        req = route.request
        if "NEVER_SEND_THIS" in (req.post_data or ""):
            errors.append("Unexpected raw Brain file")
        if req.url.startswith("https://test.invalid/agents?"):
            return await route.fulfill(
                json={"agents": [{"name": "Research", "slug": "test-research"}]}
            )
        if req.url == "https://test.invalid/reminders" and req.method == "POST":
            import re

            job = req.post_data_json
            requests.append(job)
            assert job["agent"] == "test-research" and job["brain"] == str(brain)
            assert job["delay_min"] == 0 and "cron" not in job
            assert "Asset A" not in job["text"] and "PRIVATE" not in job["text"]
            ticket = re.search(r"ticket=([a-zA-Z0-9_-]{32})", job["text"])[1]
            sources = json.dumps(pl.value.direction.SEED)
            reply = await ctx.tools["mkt_future_submit"](
                dict(ticket=ticket, sources=sources), ctx
            )
            assert json.loads(reply)["status"] == "review", reply
            return await route.fulfill(json={"ok": True, "id": "test-task"})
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
            await (
                page.locator("#vhDetail strong")
                .filter(has_text="Chiến lược · Quyết định mẫu")
                .wait_for()
            )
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
            h = page.locator("#vhDirections")
            await h.get_by_text("Chọn căn cứ từ ghi chú Brain", exact=True).click()
            await h.locator("input[type=file]").set_input_files(
                dict(
                    name="brain.md",
                    mimeType="text/plain",
                    buffer="Asset A NEVER_SEND_THIS".encode(),
                )
            )
            reader = h.get_by_placeholder(
                "Chọn tệp, sau đó bôi đen đúng đoạn muốn dùng."
            )
            await expect(reader).to_have_value("Asset A NEVER_SEND_THIS")
            await reader.evaluate("(el)=>el.setSelectionRange(0,7)")
            await h.get_by_text("Dùng đoạn đã bôi đen", exact=True).click()
            f = h.locator("form").filter(
                has=page.get_by_role("button", name="Lưu căn cứ cục bộ")
            )
            await expect(f.locator("[name=reason]")).to_have_value("Asset A")
            for k, v in [("title", "Asset"), ("evidence", "proof"), ("next", "Try")]:
                await f.locator("[name=" + k + "]").fill(v)
            await f.locator("button").click()
            await expect(
                page.locator("#vhDetail strong").filter(
                    has_text="Lợi thế riêng · Asset"
                )
            ).to_have_count(1)
            video = h.locator("#vhVideo")
            await video.locator("summary").first.click()
            await expect(video).to_contain_text("Gắn Nghiên cứu")
            await video.get_by_text("Thiếu nguồn? Chuẩn bị yêu cầu nghiên cứu").click()
            await video.get_by_label("Nhóm khách và nhu cầu").fill("Public product")
            await video.get_by_text("Điền vào phiếu để xem trước").click()
            await expect(h.get_by_placeholder("Chủ đề công khai cần kiểm chứng")).to_have_value("Public product")
            assert not requests
            await h.get_by_text("Tạo yêu cầu nghiên cứu", exact=True).click()
            brief = await h.get_by_label("Yêu cầu cần duyệt").input_value()
            assert (
                "Public product" in brief
                and "Asset A" not in brief
                and "PRIVATE" not in brief
            )
            assert not requests
            profile = h.locator("#vhOutlook")
            await profile.get_by_text(
                "Chọn căn cứ và giới hạn của anh", exact=True
            ).click()
            await profile.locator("select[name=anchor]").select_option(index=1)
            for k, v in [
                ("boundary", "Không dùng dữ liệu riêng"),
                ("cap", "100"),
                ("hours", "5"),
            ]:
                await profile.locator("[name=" + k + "]").fill(v)
            await profile.get_by_text("Lưu hồ sơ định hướng", exact=True).click()
            await expect(profile).to_contain_text("Không dùng dữ liệu riêng")
            today = h.locator("#vhToday")
            await expect(today).to_contain_text("Chưa có việc mới")
            await today.get_by_text("Điều kiện chưa phù hợp").click()
            await today.get_by_text("Thiếu mẫu hoặc quyền dùng").click()
            await expect(today).to_contain_text("Tạm ngưng")
            await expect(
                h.get_by_text("Gửi một lần qua Javis", exact=True)
            ).to_be_disabled()
            await today.get_by_text("Có thể thử", exact=True).click()
            await expect(today).to_contain_text("Chưa có việc mới")
            for i in range(2):
                await profile.get_by_text("Ghi nhanh việc tốn công", exact=True).click()
                quick = profile.locator("form").filter(has_text="Ghi thời gian")
                for k, v in [
                    ("task", "Đối chiếu mã sản phẩm"),
                    ("minutes", str(8 + i)),
                    ("evidence", "Ca " + str(i)),
                ]:
                    await quick.locator("[name=" + k + "]").fill(v)
                await quick.get_by_text("Ghi thời gian", exact=True).click()
                await expect(quick).to_be_hidden()
            await expect(today).to_contain_text("17 phút")
            await page.set_viewport_size({"width": 390, "height": 844})
            await width()
            await page.set_viewport_size({"width": 1280, "height": 850})
            await today.get_by_text("Đã đổi quyết định").click()
            await expect(profile).to_contain_text("1 lần đổi quyết định")
            await profile.get_by_text(
                "Phản hồi trong 30 ngày", exact=False
            ).first.click()
            await profile.get_by_text("Hoàn tác phản hồi gần nhất").click()
            await expect(today).to_contain_text("17 phút")
            await today.get_by_text("Đã xử lý xong").click()
            await expect(today).to_contain_text("Chưa có việc mới")
            await expect(page.locator("#vhTotals")).to_contain_text("250")
            assert not requests
            await profile.get_by_text("Đo cách làm mới", exact=False).first.click()
            pair = profile.locator("form").filter(has_text="Lưu cặp đo")
            for k, v in dict(
                batch="Check",
                ref="Case-A",
                before_min="8",
                after_min="4",
                setup="3",
                old_calls="0",
                new_calls="1",
            ).items():
                await pair.locator("[name=" + k + "]").fill(v)
            await pair.locator("[name=quality]").select_option("fail")
            await pair.get_by_text("Lưu cặp đo", exact=True).click()
            await expect(profile).to_contain_text("1/5 · Dừng và kiểm tra chất lượng")
            await profile.get_by_text("Đo cách làm mới", exact=False).first.click()
            await profile.locator("summary").filter(has_text="check · 1/5").last.click()
            await expect(profile).to_contain_text("1 phút ròng")
            await expect(page.locator("#vhTotals")).to_contain_text("250")
            await page.set_viewport_size({"width": 390, "height": 844})
            await width()
            await page.set_viewport_size({"width": 1280, "height": 850})
            assert not requests
            roadmap = h.locator("#vhStrategy")
            await roadmap.locator("summary").first.click()
            await expect(roadmap).to_contain_text("Dừng để kiểm tra")
            await expect(roadmap.locator(".vhGrid .vhCard")).to_have_count(6)
            assert await roadmap.locator("option[value=repeat]").count() == 0
            await page.set_viewport_size({"width": 390, "height": 844})
            await width()
            await page.set_viewport_size({"width": 1280, "height": 850})
            await roadmap.locator("[name=verdict]").select_option("stop")
            await roadmap.locator("[name=reason]").fill("Sai mã")
            await roadmap.locator("[name=next]").fill("Khi kiểm tra được ngoại lệ")
            await roadmap.get_by_text("Ghi quyết định vào dự án", exact=True).click()
            await expect(page.locator("#vhDetail")).to_contain_text("Sai mã")
            await roadmap.locator("summary").first.click()
            await expect(roadmap).to_contain_text("Đã ghi quyết định")
            assert not requests
            print(
                "PASS strategy: six layers, veto, local decision, no dispatch, desktop/mobile"
            )
            print(
                "PASS daily decisions, pause, 2 quick entries, vote, undo, resolve, no agent"
            )
            await h.get_by_text(
                "Chuẩn bị yêu cầu cho agent đang có", exact=True
            ).click()
            await h.get_by_placeholder("Chủ đề công khai cần kiểm chứng").fill(
                "Public product"
            )
            await h.locator("[name=researchAgent]").select_option("test-research")
            page.once("dialog", lambda dialog: dialog.dismiss())
            await h.get_by_text("Gửi một lần qua Javis", exact=True).click()
            assert not requests
            page.once("dialog", lambda dialog: dialog.accept())
            await h.get_by_text("Gửi một lần qua Javis", exact=True).click()
            await expect(profile).to_contain_text("Chờ kiểm chứng")
            assert len(requests) == 1
            assert (
                await profile.get_by_text("Dùng cho hướng mới", exact=True).count() == 0
            )
            await profile.get_by_text("Duyệt nguồn", exact=True).click()
            await expect(profile.get_by_text("Dùng cho hướng mới", exact=True)).to_have_count(1)
            video = h.locator("#vhVideo")
            await video.locator("summary").first.click()
            await expect(video.locator("article")).to_have_count(1)
            await expect(video).to_contain_text("Chưa chọn hướng ưu tiên")
            await video.get_by_text("Soạn đề bài thử", exact=True).click()
            await expect(video.locator("pre")).to_contain_text("Chưa quay")
            assert "PRIVATE" not in await video.locator("pre").inner_text()
            for screen in (390, 1280):
                await page.set_viewport_size({"width": screen, "height": 850})
                await width()
                if os.environ.get("VIDEO_SCREENSHOTS") == "1":
                    await video.screenshot(path=f"docs/video-{screen}.png")
            await video.get_by_text("Giữ theo dõi", exact=True).click()
            await expect(video).to_contain_text("ĐANG THEO DÕI")
            await video.get_by_text("Bỏ qua", exact=True).click()
            await expect(video.locator("article")).to_have_count(0)
            await video.locator("input[type=checkbox]").check()
            await video.get_by_text("Khôi phục và theo dõi", exact=True).click()
            await expect(video).to_contain_text("Đã giữ theo dõi")
            await video.locator("input[type=checkbox]").uncheck()
            await video.locator("select").select_option("check")
            await video.locator("input[placeholder^='Tên sản phẩm']").fill("Public product")
            await video.get_by_text("Tìm trong dự án", exact=True).click()
            await expect(video.locator("article")).to_have_count(1)
            await video.locator("summary").first.click()
            assert len(requests) == 1
            print("PASS video discovery, filtered draft, watch, skip, restore, 390 and 1280 px")
            await profile.get_by_text("Dùng cho hướng mới", exact=True).click()
            assert len(requests) == 1
            print(
                "PASS private context, explicit dispatch, one-use receipt, review before reuse"
            )

            form = h.locator("form").filter(
                has=page.get_by_role("button", name="Lưu hướng để đánh giá")
            )
            assert (
                await form.locator("[name=anchor]").input_value()
                == await profile.locator("select[name=anchor]").input_value()
                != ""
            )
            assert json.loads(
                await form.locator("[name=sources]").input_value()
            ) == pl.value.direction.signals(pl.value.direction.SEED, "VN", "2026-12-31")
            from datetime import date

            src = json.loads(await form.locator("[name=sources]").input_value())
            for row in src:
                row["published"] = date.today().isoformat()
            await form.locator("[name=sources]").fill(json.dumps(src))
            for k, v in dict(
                title="Hướng thử",
                mechanism="Why",
                adapt="Fit",
                risk="Price",
                method="Control",
                baseline="1",
                goal="2",
                minimum="10",
                available="5",
                hours="2",
                cap="100",
                cost="10",
            ).items():
                await form.locator("[name=" + k + "]").fill(v)
            await form.get_by_text("Lưu hướng để đánh giá", exact=True).click()
            await h.get_by_text("Cần bổ sung", exact=True).wait_for()
            await h.get_by_text("Đối chiếu và phản biện", exact=True).click()
            for k, v in [
                ("finding", "Fit confirmed"),
                ("counter", "Try another price"),
            ]:
                await h.locator("article [name=" + k + "]").fill(v)
            await h.locator("article [name=verdict]").select_option("try")
            await h.get_by_text("Lưu đối chiếu", exact=True).click()
            await h.get_by_text("Bắt đầu và khóa tiêu chí", exact=True).click()
            await h.get_by_text("Đang thử", exact=True).wait_for()
            await h.get_by_text("Dùng dữ liệu ngoài Javis", exact=True).click()
            async with page.expect_download() as pending:
                await h.get_by_text("Tải dữ liệu định hướng JSON", exact=True).click()
            download = await pending.value
            record = json.loads((await download.path()).read_text(encoding="utf-8"))
            assert record["cases"][0]["started"] and "NEVER_SEND_THIS" not in str(
                record
            )
            await h.get_by_text("Dừng sớm", exact=True).click()
            await h.locator("article [name=reason]").fill("Missing data")
            await h.get_by_text("Dừng thử và ghi lý do").click()
            await h.get_by_text("Đã dừng sớm", exact=True).wait_for()
            print(
                "PASS direction UI: private selection, brief, research, review, start, portable JSON and early stop"
            )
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
