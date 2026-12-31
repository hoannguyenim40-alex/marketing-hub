"""Kiểm nhanh các chỗ hai hệ điều hành hay lệch nhau: đường dẫn, tên tệp, chữ có dấu, kho dữ liệu, trang và extension.

    pip install starlette httpx
    python kiem_thu.py

Không cần Javis, không gọi mạng. Mọi dữ liệu là giả."""
import asyncio
import io
import json
import re
import sys
import tempfile
import types
import zipfile
from pathlib import Path

from starlette.requests import Request

sys.stdout.reconfigure(encoding="utf-8")
sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
goi = types.ModuleType("mh")
goi.__path__ = [str(ROOT / "marketing-hub")]
sys.modules["mh"] = goi
from mh import plugin  # noqa: E402

hong = 0


def ok(ten, dung, them=""):
    global hong
    hong += not dung
    print("ĐẠT " if dung else "HỎNG", ten, "" if dung else them)


class Ctx:
    """Vừa đủ những gì plugin dùng của Javis."""
    def __init__(self, data_dir, brain):
        self.data_dir, self.vault_root, self.http, self.tools = data_dir, str(brain), {}, {}

    def register_tool(self, name, description="", handler=None, *a, **k):
        self.tools[name] = handler or k.get("func")

    def register_http(self, path, handler, **k):
        self.http[path] = handler

    def __getattr__(self, ten):
        return lambda *a, **k: None


async def goi_trang(ctx, path, body=None, token="", query=""):
    raw = body if isinstance(body, bytes) else json.dumps(body or {}).encode()
    xong = False

    async def receive():
        nonlocal xong
        if xong:
            return {"type": "http.disconnect"}
        xong = True
        return {"type": "http.request", "body": raw, "more_body": False}
    head = [(b"content-type", b"application/json")] + ([(b"authorization", f"Bearer {token}".encode())] if token else [])
    r = ctx.http[path](Request({"type": "http", "method": "POST", "path": "/ext/marketing-hub/" + path, "query_string": query.encode(), "headers": head, "client": ("127.0.0.1", 1)}, receive), ctx)
    r = await r if asyncio.iscoroutine(r) else r
    return r if isinstance(r, dict) else json.loads(r.body) if "json" in (r.media_type or "") else r


async def chay(tam: Path):
    brain, drive = tam / "Bộ não của tôi", tam / "Ổ chung"
    brain.mkdir(), drive.mkdir()
    ctx = Ctx(tam / "dữ liệu", brain)
    plugin.register(ctx)
    d = await goi_trang(ctx, "data")
    ok("biết Javis chạy trên máy nào", d["os"] == {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux"), d.get("os"))
    ok("chọn Brain", (await goi_trang(ctx, "action", {"action": "brain", "brain": str(brain)})).get("ok"))
    caidat = {"action": "settings", "mirror": f'"{drive}"', "repo": "https://github.com/ten-tai-khoan/marketing-hub.git"}
    ok("dán đường dẫn kèm dấu nháy", (await goi_trang(ctx, "action", caidat)).get("ok"))
    d = await goi_trang(ctx, "data")
    ok("lưu đúng đường dẫn và kho", d["settings"]["mirror"] == str(drive) and d["settings"]["repo"] == "ten-tai-khoan/marketing-hub", d["settings"])
    lac = "/Users/ten/Drive" if sys.platform == "win32" else "G:\\My Drive"
    ok("đường dẫn của hệ khác bị từ chối, nói rõ máy nào", d["os"] in (await goi_trang(ctx, "action", {**caidat, "mirror": lac})).get("error", ""))

    ma = (await goi_trang(ctx, "action", {"action": "code"}))["code"]
    may = "0" * 8 + "-0000-4000-8000-" + "0" * 12
    token = (await goi_trang(ctx, "api/pair", {"code": ma, "name": "Chrome Windows", "install": may}))["token"]
    ma = (await goi_trang(ctx, "action", {"action": "code"}))["code"]
    token = (await goi_trang(ctx, "api/pair", {"code": ma, "name": "Chrome Windows", "install": may}))["token"]
    d = await goi_trang(ctx, "data")
    ok("ghép lại sau khi link đổi: vẫn là một Chrome, cùng tên", [x["name"] for x in d["devices"]] == ["Chrome Windows"], d["devices"])

    r = await goi_trang(ctx, "action", {"action": "collect", "kind": "viral", "platform": "facebook", "sources": ["https://www.facebook.com/groups/123"], "read_max": 10, "keep_top": 5, "comments": False})
    viec = (await goi_trang(ctx, "api/next", {"v": plugin.EXT_VERSION}, token))["job"]
    ok("Chrome nhận được việc", bool(viec), r)
    chu = ['Nắp bật: có "rò" không? <hỏi thật> 50/50 | C:\\bình*', "CON", "nul. ", "🔥🔥🔥", "Dài " * 200]
    bai = [{"url": f"https://www.facebook.com/groups/123/posts/{i}", "text": t, "author": "Người lạ", "likes": 100 - i, "comments": 2, "shares": 1, "images": [], "comment_texts": ["giá bao nhiêu ạ"]} for i, t in enumerate(chu, 1)]
    r = await goi_trang(ctx, "api/result", {"job": viec["id"], "items": bai, "covered": True}, token)
    ok("nhận kết quả", r.get("kept") == 5 or r.get("ok"), r)
    luu = sorted(p for p in brain.rglob("bai.md"))
    ok("mỗi bài một thư mục trong Brain, tên tệp hợp lệ", len(luu) == 5, [str(p) for p in luu])
    ok("chữ có dấu còn nguyên", any("Nắp bật" in p.read_text(encoding="utf-8") for p in luu))
    ok("tên không có ký tự Windows cấm", not [p for p in brain.rglob("*") if re.search(r'[<>:"|?*\\/]|[. ]$', p.name)])
    ok("chép thêm bản vào thư mục đồng bộ", len(list(drive.rglob("bai.md"))) == 5)
    dai = max(len(str(p)) - len(str(brain)) for p in brain.rglob("*"))
    ok("đường dẫn đủ ngắn cho Windows", dai + len("/Đã loại/anh-01.jpeg") < 190, dai)
    d = await goi_trang(ctx, "data")
    ok("báo cửa sổ bị che", "che kín" in d["jobs"][0]["note"], d["jobs"][0]["note"])
    ok("đường dẫn trong kho dùng dấu /", all("\\" not in (x.get("folder") or "") for x in plugin_rows(ctx)))
    ids = [x["id"] for x in d["items"][:2]]
    r = await ctx.tools["mkt_library"]({"op": "discard", "ids": ids}, ctx)
    ok("bài loại được chuyển vào Đã loại, ở cả hai nơi", len(list(brain.rglob("Đã loại/*/bai.md"))) == len(list(drive.rglob("Đã loại/*/bai.md"))) == 2, r)

    goi_ext = await goi_trang(ctx, "api/extension", {}, token)
    ok("gửi được extension mới", goi_ext["version"] == plugin.EXT_VERSION and "manifest.json" in goi_ext["files"] and all("\r" not in v for v in goi_ext["files"].values()))
    z = zipfile.ZipFile(io.BytesIO((await goi_trang(ctx, "extension.zip")).body))
    ok("gói extension có một thư mục", {n.split("/")[0] for n in z.namelist()} == {"marketing-hub-extension"})
    trang = (await goi_trang(ctx, "")).body.decode("utf-8")
    ok("trang có dấu tiếng Việt", "Hướng nội dung" in trang)


async def tin_nhan(tam: Path):
    """Tin nhắn nick cá nhân và bình luận viết sẵn dưới bài."""
    brain = tam / "Não"
    brain.mkdir()
    ctx, moi = Ctx(tam / "kho", brain), plugin.EXT_VERSION
    plugin.register(ctx)

    async def bam(action, **b):
        return await goi_trang(ctx, "action", {"action": action, **b})

    async def ghep(ten, so, ban):
        t = (await goi_trang(ctx, "api/pair", {"code": (await bam("code"))["code"], "name": ten, "install": f"{so:08d}-0000-4000-8000-000000000000"}))["token"]
        await goi_trang(ctx, "api/state", {"v": ban}, t)
        return t
    await bam("brain", brain=str(brain))
    a, cu = await ghep("Nick A", 1, moi), await ghep("Nick cũ", 2, "1.10.4")
    bat = {"on": True, "scope": "all", "every": "0.25", "from": 0, "to": 24, "most": 2}
    ok("extension cũ thì chưa bật được tin nhắn", "cập nhật" in (await bam("msg_set", name="Nick cũ", **bat)).get("error", ""))
    ok("mặc định tắt", not (await goi_trang(ctx, "data"))["msg"]["Nick A"]["on"] and not (await goi_trang(ctx, "api/state", {"v": moi}, a))["waiting"])
    ok("chưa từng đặt thì trang mới hỏi bật tin nhắn", not (await goi_trang(ctx, "data"))["msg"]["Nick A"]["set"])
    ok("bật cho một nick", (await bam("msg_set", name="Nick A", **bat)).get("ok"))
    ok("chỉ đúng Chrome đó nhận việc", not (await goi_trang(ctx, "api/next", {"v": "1.10.4"}, cu))["job"])

    async def doc(chats=(), closed=()):
        await bam("msg_now")
        j = (await goi_trang(ctx, "api/next", {"v": moi}, a))["job"]
        await goi_trang(ctx, "api/result", {"job": j["id"], "items": [], "me": {"in": True, "name": "Tôi"}, "chats": list(chats), "closed": list(closed), "v": moi}, a)
        return j, await goi_trang(ctx, "data")

    def cuoc(so, *cau, kind="one", **k):
        return {"path": f"/messages/t/{so}", "who": f"Khách {so}", "kind": kind, "snip": f"{so}ab", "lines": [{"me": m, "text": t} for m, t in cau], **k}
    rieng = "SĐT 0987.654.321, STK 19034567890123, mail a@b.vn, https://x.vn/a, mật khẩu là abc123, giá 350.000.000đ"
    j, d = await doc([cuoc(111, (False, rieng)), cuoc(222, (False, "BÍ MẬT NHÓM"), kind="group"), cuoc(333, (False, "a"), (True, "đã trả lời")), {"path": "https://xau.vn/t/1", "kind": "one", "lines": [{"text": "x"}]}, cuoc(444, (False, "alo"), kind="la")])
    chu = json.dumps(d, ensure_ascii=False)
    ok("chỉ nhận chat riêng mà câu cuối là của khách", [c["who"] for c in d["chats"]] == ["Khách 111"], d["chats"])
    ok("che số điện thoại, tài khoản, mail, link, mật khẩu; giữ giá tiền", not re.search(r"0987|19034|a@b|x\.vn|abc123", chu) and "350.000.000" in chu, d["chats"])
    ok("nội dung nhóm không vào kho", "BÍ MẬT" not in chu and {c["status"] for c in d["chats_off"]} == {"group", "unclear"}, d["chats_off"])
    so = d["chats"][0]["id"]
    T = ctx.tools["mkt_messages"]
    ok("AI chỉ soạn, không có lệnh gửi", "ERROR" in await T({"op": "send", "chat": so}, ctx) and '"ok": true' in await T({"op": "suggest", "chat": so, "message": "Dạ giá 350 triệu ạ"}, ctx))
    ok("câu có số tiền được nhắc kiểm lại", (await goi_trang(ctx, "data"))["chats"][0]["risky"])
    await bam("chat_approve", id=so, reply="Dạ giá 350 triệu ạ")
    st_cu, st_a = await goi_trang(ctx, "api/state", {"v": "1.10.4"}, cu), await goi_trang(ctx, "api/state", {"v": moi}, a)
    ok("việc nhắn chỉ tới đúng nick", not st_cu["groups"] and [g["kind"] for g in st_a["groups"]] == ["message"] and st_a["groups"][0]["group_url"] == "https://www.facebook.com/messages/t/111", st_a["groups"])
    _, d = await doc([cuoc(111, (False, rieng), (False, "thôi ạ"))])
    ok("khách nhắn thêm: bỏ câu soạn cũ", not d["tasks"] and d["chats"][0]["status"] == "new" and not d["chats"][0]["reply"], d["chats"])
    for lan in range(2):
        await bam("chat_approve", id=so, reply=f"câu {lan}")
        t = (await goi_trang(ctx, "api/state", {"v": moi}, a))["groups"][0]
        await goi_trang(ctx, "api/group-done", {"id": t["id"], "done": True, "v": moi}, a)
        d = await goi_trang(ctx, "data")
        ok("gửi xong thì xoá nội dung", not d["chats"] and "câu " + str(lan) not in json.dumps(kho(ctx, "SELECT message, quote FROM group_tasks") + kho(ctx, "SELECT history, reply FROM chats"), ensure_ascii=False))
        if not lan:
            await doc([cuoc(111, (True, "câu 0"), (False, "còn màu khác không"))])
    j, _ = await doc()
    ok("đủ 2 câu trong ngày thì thôi mở người này; nhóm cũng không mở", {"111", "222"} <= set(j["msg"]["skip"]), j["msg"])
    await doc([cuoc(555, (False, "hỏi"))])
    _, d = await doc(closed=["555"])
    ok("chủ tự trả lời trên điện thoại thì đóng", not d["chats"], d["chats"])
    await bam("rename", id=next(x["id"] for x in d["devices"] if x["name"] == "Nick A"), name="Nick bán hàng")
    d = await goi_trang(ctx, "data")
    ok("đổi tên nick vẫn giữ cài đặt", d["msg"]["Nick bán hàng"]["on"] and all(c["chrome"] == "Nick bán hàng" for c in d["chats_off"]))
    await bam("msg_set", name="Nick bán hàng", **{**bat, "on": False})
    ok("tắt là hết việc", not (await goi_trang(ctx, "api/state", {"v": moi}, a))["waiting"] and not (await goi_trang(ctx, "api/next", {"v": moi}, a))["job"])

    # bình luận viết sẵn dưới bài trên Trang: gửi qua công cụ Facebook giả
    gui, loi = [], {}

    async def call_tool(ten, args):
        if ten == "fb_page_post":
            return json.dumps({"ok": True, "post_id": "12345678_999"})
        if ten == "fb_page_posts":
            return json.dumps({"data": [{"id": "12345678_1", "message": "Bài khác"}, {"id": "12345678_2", "message": "Bài  hẹn giờ, nội dung dài"}]})
        if ten == "fb_page_reply" and loi.get(len(gui)):
            return loi.pop(len(gui))
        gui.append((args["post_id"], args["message"]))
        return json.dumps({"ok": True, "reply_id": "1"})
    ctx.call_tool, P, ngu = call_tool, ctx.tools["mkt_post"], asyncio.sleep
    plugin.asyncio = types.SimpleNamespace(**{**vars(asyncio), "sleep": lambda s: ngu(0)})

    async def len_trang(**k):
        i = json.loads(await P({"op": "draft", "message": "Bài mới", "comments": ["một", " ", "hai", "ba"], **k}, ctx))["draft"]
        return i, await P({"op": "publish", "draft": i, "confirm": True}, ctx)
    i, r = await len_trang()
    ok("bài lên rồi gửi bình luận đúng thứ tự 1, 2, 3", gui == [("12345678_999", x) for x in ("một", "hai", "ba")], [gui, r])
    ok("gọi lại không gửi trùng", "ERROR" in await P({"op": "chain", "draft": i, "confirm": True}, ctx) and len(gui) == 3)
    ok("chưa xác nhận thì không gửi", "xác nhận" in await P({"op": "chain", "draft": i}, ctx))
    gui.clear()
    loi[1] = "ERROR: (#200) Permissions error"
    i, r = await len_trang()
    d = next(x for x in (await goi_trang(ctx, "data"))["drafts"] if x["id"] == i)
    ok("Facebook từ chối câu 2: dừng, giữ lại để gửi tiếp", [x[1] for x in gui] == ["một"] and d["followed"] == 1, [gui, d, r])
    await P({"op": "chain", "draft": i, "confirm": True}, ctx)
    ok("gửi tiếp từ câu 2", [x[1] for x in gui] == ["một", "hai", "ba"], gui)
    gui.clear()
    loi[1] = "ERROR: timeout"
    i, r = await len_trang()
    await P({"op": "chain", "draft": i, "confirm": True}, ctx)
    ok("mất mạng giữa chừng: không gửi lại câu có thể đã lên", "có thể đã lên" in r and [x[1] for x in gui] == ["một", "ba"], [gui, r])
    gui.clear()
    i, r = await len_trang(message="Bài hẹn giờ, nội dung dài", schedule_at="2099-01-01T08:00")
    ok("bài hẹn giờ chưa lên thì chưa bình luận", not gui and "chưa lên" in await P({"op": "chain", "draft": i, "confirm": True}, ctx), [gui, r])
    kho(ctx, "UPDATE drafts SET schedule_at='2020-01-01T08:00' WHERE id=?", i)
    await P({"op": "chain", "draft": i, "confirm": True}, ctx)
    ok("bài hẹn giờ đã lên: tìm đúng bài rồi gửi", [x[0] for x in gui] == ["12345678_2"] * 3, gui)


def kho(ctx, sql, *args):
    import sqlite3
    c = sqlite3.connect(next(Path(ctx.data_dir).glob("*.sqlite3")))
    try:
        r = c.execute(sql, args).fetchall()
        c.commit()
        return r
    finally:
        c.close()


def plugin_rows(ctx):
    import sqlite3
    c = sqlite3.connect(next(Path(ctx.data_dir).glob("*.sqlite3")))
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute("SELECT folder FROM items")]
    finally:
        c.close()


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as t:
        asyncio.run(chay(Path(t)))
    with tempfile.TemporaryDirectory() as t:
        asyncio.run(tin_nhan(Path(t)))
    print(f"{hong} chỗ hỏng" if hong else "Tất cả đạt", "trên", sys.platform)
    sys.exit(1 if hong else 0)
