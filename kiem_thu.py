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


def plugin_rows(ctx):
    import sqlite3
    c = sqlite3.connect(next(Path(ctx.data_dir).glob("*.sqlite3")))
    c.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in c.execute("SELECT folder FROM items")]
    finally:
        c.close()


with tempfile.TemporaryDirectory() as t:
    asyncio.run(chay(Path(t)))
print(f"{hong} chỗ hỏng" if hong else "Tất cả đạt", "trên", sys.platform)
sys.exit(1 if hong else 0)
