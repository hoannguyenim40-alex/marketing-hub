"""Bấm thử chuỗi việc trên trang bằng trình duyệt riêng. Không tài khoản thật, không ra mạng.

    python kiem_thu_quy_trinh_ui.py [thư mục lưu ảnh]"""

import shutil
import sys
import time

from playwright.async_api import async_playwright

from kiem_thu_rnd import Context, Path, Request, asyncio, json, pl, tempfile


def body(title):
    return json.dumps(dict(title=title, hooks=[dict(id="h1", text="Câu mở A", why=""), dict(id="h2", text="Câu mở B", why="")], scenes=[], facts=[], mention="",
                           post=dict(title="Tiêu đề", caption="Chú thích <b>đậm</b>", cta="Xem link ở bình luận")), ensure_ascii=False)


async def test(temp, shots):
    brain = Path(temp) / "Não"
    brain.mkdir()
    ctx = Context(temp)
    ctx.vault_root = str(brain)

    async def connected(name, args):
        assert name == "fb_pages_list", name
        return "[]"

    ctx.call_tool = connected
    pl.register(ctx)
    st = pl.store_mod.Store(temp)
    ct = pl.content_mod.Content(st)
    errors, posts = [], []

    async def serve(route):
        req = route.request
        if not req.url.startswith("https://test.invalid/ext/marketing-hub/"):
            if req.method == "POST":
                posts.append(req.url)
            return await route.fulfill(json={})
        key = req.url.split("marketing-hub/")[1].split("?")[0]
        if key not in ("", "data", "action"):
            return await route.fulfill(body="")

        async def read():
            return dict(type="http.request", body=req.post_data_buffer or b"", more_body=False)

        q = Request(dict(type="http", method=req.method, path="/ext/marketing-hub/" + key, query_string=b"", headers=[(b"content-type", b"application/json")],
                         client=("127.0.0.1", 1)), read)
        try:
            ans = ctx.http[key](q, ctx)
            ans = await ans if asyncio.iscoroutine(ans) else ans
            if isinstance(ans, dict):
                return await route.fulfill(json=ans)
            return await route.fulfill(body=ans.body, status=ans.status_code, headers=dict(ans.headers))
        except Exception as e:
            errors.append(repr(e))
            await route.abort()

    async with async_playwright() as pw:
        browser = await pw.chromium.launch(executable_path=shutil.which("chromium"))
        page = await browser.new_page(viewport={"width": 1280, "height": 900}, device_scale_factor=2 if shots else 1)
        page.set_default_timeout(5000)
        page.on("pageerror", lambda e: errors.append(str(e)))
        page.on("dialog", lambda d: asyncio.ensure_future(d.accept()))
        await page.route("**/*", serve)
        url = "https://test.invalid/ext/marketing-hub/"
        await page.goto(url)
        await page.wait_for_function("() => DATA")
        act = lambda **b: page.evaluate("b=>fetch('/ext/marketing-hub/action',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(b)}).then(r=>r.json())", b)
        await act(action="brain", brain=str(brain))
        root = (st.one("SELECT 1 x") and (await act(action="vh_dashboard")))["scope"]

        d1 = dict(id="d1", name="Góc một", angle="a", why_watch="b", visuals="c", sell="d", level=1, effort="low", videos=[], quotes=[])
        runs = {}
        for name, stage, chosen in (("Bình chờ chọn", "choose", ""), ("Đèn chờ duyệt", "done", "d1"), ("Quạt đã duyệt", "done", "d1"), ("Nồi đã đăng", "done", "d1")):
            r, _ = ct.start(dict(product=name), str(brain))
            runs[name] = r["id"]
            ct.set(r["id"], stage=stage, chosen=chosen, plan=json.dumps(dict(directions=[d1])))
            if chosen:
                st.run("INSERT INTO content_scripts(run,version,direction,created,author,body,passed) VALUES(?,1,'d1',1,'ai',?,1)", (r["id"], body(name)))
        st.run("UPDATE jobs SET status='done'")
        for name in ("Quạt đã duyệt", "Nồi đã đăng"):
            r = ct.get(runs[name])
            st.run("UPDATE content_scripts SET approved_sha=? WHERE run=?", (ct.seal(r, ct.latest(r["id"], "d1")), r["id"]))
        post = "https://www.tiktok.com/@k/video/7300000000000000001"
        st.run("INSERT INTO published_posts VALUES(?,?,?,?,1,'d1','h1',?)", (ct.get(runs["Nồi đã đăng"])["brain"], pl.sources.video_key(post)[0], post, runs["Nồi đã đăng"], time.time() - 8 * 86400))

        async def shot(name, sel=None):
            if shots:
                await (page.locator(sel) if sel else page).screenshot(path=str(Path(shots) / f"{name}.png"))

        async def opened(tab):
            await page.goto("about:blank")
            await page.goto(url + "#" + tab)
            await page.wait_for_function("() => DATA")

        # Đang chờ bạn
        await opened("Tổng quan")
        todo = await page.inner_text("#todo")
        for t in ("1 sản phẩm chờ bạn chọn hướng", "1 kịch bản chờ bạn duyệt", "chưa gắn link bài đăng: Quạt đã duyệt", "Tới kỳ đo 7 ngày: Nồi đã đăng"):
            assert t in todo, (t, todo)
        assert todo.count("chưa gắn link") == 1, todo
        await shot("1-dang-cho-ban", "section:has(#todo)")
        await page.get_by_role("button", name="Ghi số").click()
        form = page.locator(f'form[data-result="{runs["Nồi đã đăng"]}d1"]')
        await form.wait_for()
        assert await form.locator("[name=url]").input_value() == post
        assert await form.locator("[name=period]").input_value() == "7"
        for k, v in dict(views=1000, clicks=50, orders=4, commission=200000, cost=20000, hours=3).items():
            await form.locator(f"[name={k}]").fill(str(v))
        await form.locator("[name=confirmed]").check()
        await shot("2-ghi-so")
        await form.locator("button.main, button[type=submit], button:not([type])").last.click()
        await page.wait_for_function("() => !DATA.flow.due.length && DATA.flow.posts.length")

        # Bài viết sẵn sang Đăng bài
        await opened("Tổng quan")
        await page.get_by_role("button", name="Gắn link").click()
        assert await page.evaluate("() => document.activeElement.name") == "url"
        await page.get_by_role("button", name="Đưa sang Đăng bài").first.click()
        text = await page.locator("#wr [name=message]").input_value()
        assert text == "Chú thích <b>đậm</b>\n\nXem link ở bình luận", text
        await shot("3-dang-bai")
        assert not st.rows("SELECT * FROM drafts") and not posts, posts

        # Bài học hiện trong thẻ, câu hỏi từ Nghiên cứu
        c = await act(action="rd_create", name="Đồ bếp", platform="youtube", market="VN", sources="@gom1", keywords="", objective="Tìm nhu cầu")
        await act(action="rd_scan", project=c["id"])
        j = st.one("SELECT * FROM jobs WHERE origin='radar'")
        st.observe([pl._clean_item(dict(url="https://www.youtube.com/shorts/abcde123456", channel="https://www.youtube.com/@gom1", text="Nồi đất", comment_texts=["Làm thế nào để nồi không nứt?"], views=500))], "t", "list", j)
        await opened("Nghiên cứu")
        await page.locator("#rdBoard").get_by_role("button", name="Tìm hướng nội dung").first.click()
        assert "không nứt" in await page.locator("#ctNew [name=question]").input_value() and await page.locator("#ctNew [name=product]").input_value() == "Đồ bếp"
        await shot("4-cau-hoi")
        assert "Bài học AI sẽ đọc" in await page.inner_text("#content")

        # Phép thử lấy lại số
        p = await act(action="rd_plan", project=c["id"], hypothesis="Video nồi đất có lãi", counter="Có thể vì mùa lạnh", metric="profit", target=1000, days=7, baseline=0, budget=100000, proof="Mẫu thử tự làm", stop="Quá 3 giờ")
        assert not p.get("error"), p
        st.run("UPDATE rd_tests SET created=created-8*86400")
        await opened("Tổng quan")
        assert "1 phép thử nghiên cứu tới hạn" in await page.inner_text("#todo")
        await opened("Nghiên cứu")
        f = page.locator("#rdBoard form", has=page.locator("[name=net]"))
        await f.locator("select").first.select_option(index=1)
        got = {k: float(await f.locator(f"[name={k}]").input_value()) for k in ("net", "cost", "hours")}
        assert got == dict(net=200000, cost=20000, hours=3), got
        await f.scroll_into_view_if_needed()
        await shot("5-lay-so")
        # Exercise the real input/validity behaviour without storing a result.
        await page.evaluate("""() => {
          const fixture = document.createElement('form');
          fixture.id = 'testReading';
          for (const name of ['actual','cost','hours','evidence','sample']) {
            const input = document.createElement('input');
            input.name=name;
            if(name!=='evidence') input.type='number';
            fixture.append(input);
          }
          const saved = DATA.flow.posts;
          try {
            DATA.flow.posts = [
              {id:61,period:7,product:'A',confirmed:1,orders:8,cost:5000,hours:2,url:'https://test.invalid/A'},
              {id:62,period:7,product:'B',confirmed:1,orders:null,cost:1000,hours:1,url:'https://test.invalid/B'},
              {id:63,period:30,product:'C',confirmed:1,orders:9,url:'https://test.invalid/C'},
              {id:64,period:7,product:'D',confirmed:0,orders:8,url:'https://test.invalid/D'}
            ];
            fixture.prepend(valuePostPicker(fixture,'orders',7));
            document.body.append(fixture);
          } finally { DATA.flow.posts=saved; }
        }""")
        fixture = page.locator("#testReading")
        source = fixture.locator("select")
        amount = fixture.locator("[name=actual]")
        assert await source.locator("option").count() == 3
        await amount.fill("17")
        await source.select_option("61")
        assert await amount.input_value() == "8"
        assert await fixture.evaluate("el=>new FormData(el).get('post_result')") == "61"
        await source.select_option("62")
        assert await amount.input_value() == ""
        assert (await fixture.locator("[name=evidence]").input_value()).endswith("/B")
        assert not await fixture.evaluate("el=>el.checkValidity()")
        await source.select_option("")
        assert await amount.input_value() == "17" and await amount.is_editable()
        assert await fixture.evaluate("el=>el.checkValidity()")
        await fixture.evaluate("el=>el.remove()")

        # Giá trị: cộng một bấm
        v = await act(action="vh_create", scope=root, name="Kênh bếp", kind="marketing", goal="Có đơn đều", asset="")
        assert v.get("id"), v
        await opened("Giá trị")
        await page.get_by_role("button", name="Cộng vào dự án này").click()
        await page.wait_for_function("() => /180[.,]000/.test(document.querySelector('#vhTotals').innerText)")
        assert not await page.get_by_role("button", name="Cộng vào dự án này").count()
        await shot("6-gia-tri", "#vhDetail")

        # Tìm dự án video: tên gần giống, gộp, đề bài riêng từng chủ đề, tách lại
        extra, _ = ct.start(dict(product="Nồi đã đăng 500ml", question="Có rửa máy được không?"), str(brain))
        await act(action="vh_source", scope=root, project=v["id"], kind="content", ref=extra["id"])
        await opened("Giá trị")
        box = page.locator("#vhVideo")
        await box.locator("summary").first.click()
        await page.wait_for_function("() => document.querySelectorAll('#vhVideo article').length === 2")
        first = box.locator("article", has=page.get_by_text("Nồi đã đăng 500ml", exact=True)).first
        await first.get_by_role("button", name="Soạn đề bài thử").click()
        draft = await first.locator("pre").inner_text()
        assert "Nồi đã đăng 500ml" in draft and "“Có rửa máy được không?”" in draft and "tự điền" in draft, draft
        await shot("7-tim-du-an", "#vhVideo")
        await first.get_by_role("button", name="Gộp vào").click()
        await page.wait_for_function("() => document.querySelectorAll('#vhVideo article').length === 1")
        assert "Đã gộp · Nồi đã đăng 500ml" in await box.inner_text()
        await shot("8-da-gop", "#vhVideo")
        await box.get_by_role("button", name="Tách các tên đã gộp").click()
        await page.wait_for_function("() => document.querySelectorAll('#vhVideo article').length === 2")
        assert not [u for u in posts if "remind" in u or "task" in u], posts

        for tab in ("Tổng quan", "Hướng nội dung", "Nghiên cứu", "Giá trị"):
            await page.set_viewport_size({"width": 390, "height": 844})
            await opened(tab)
            await page.wait_for_timeout(300)
            w = await page.evaluate("() => document.documentElement.scrollWidth - innerWidth")
            assert w <= 1, (tab, w)
        await browser.close()
    assert not errors, errors


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as t:
        asyncio.run(test(t, sys.argv[1] if len(sys.argv) > 1 else ""))
    print("Giao diện quy trình: đạt")
