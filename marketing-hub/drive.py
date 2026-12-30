"""Đưa thư mục của từng bài lên Google Drive qua kết nối Google Workspace có sẵn trong Javis.

Tệp đi thẳng từ Brain lên Drive của chủ, không đi qua mô hình AI. Plugin không giữ mật khẩu hay token Google nào. Chỉ tạo
thư mục và tệp mới: không sửa, không xoá, không chia sẻ gì trên Drive."""
from __future__ import annotations

import base64
import re
import time
from pathlib import Path

CONNECTOR = "google-workspace-official"
FOLDER = "application/vnd.google-apps.folder"
TYPES = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".webp": "image/webp"}
FILE_MAX = 5 * 1024 * 1024
BUDGET_S = 80              # một lần gọi công cụ không chạy quá lâu: còn thì gọi tiếp
_ID = re.compile(r'"id"\s*:\s*"([\w-]{10,})"')


def tool_name() -> str:
    """Tên công cụ tạo tệp trên Drive trong Javis, hoặc '' khi chưa nối Google Workspace."""
    try:
        import mcp_store
        on = [x for x in mcp_store.list_connections() if x.get("enabled") and x.get("connector_id") == CONNECTOR]
    except Exception:       # noqa: BLE001 - bản Javis khác không có thì coi như chưa nối
        return ""
    if not on:
        return ""
    one = next((x for x in on if x.get("is_default")), on[0])
    return (CONNECTOR if len(on) == 1 else f"{CONNECTOR}-{one.get('slug')}") + "__drive_create_file"


def pending(st, job: int = 0, ids=()) -> list:
    """Bài đã có thư mục trong Brain mà thư mục đó chưa lên Drive."""
    where, vals = ["NOT EXISTS (SELECT 1 FROM job_exclusions x WHERE x.job=i.job AND x.item=i.id)", "i.folder<>''", "i.folder<>i.drive_folder"], []
    if job:
        where.append("i.job=?")
        vals.append(job)
    if ids:
        where.append(f"i.id IN ({','.join('?' * len(ids))})")
        vals += list(ids)
    return st.rows(f"SELECT i.*, j.brain FROM items i JOIN jobs j ON j.id=i.job WHERE j.brain<>'' AND {' AND '.join(where)} "
                   "ORDER BY i.saved DESC, i.score DESC LIMIT 200", vals)


async def upload(st, call, tool: str, rows: list) -> dict:
    """Tải từng bài lên, nhớ phần đã lên nên gọi lại không tạo trùng. Dừng ở lỗi đầu tiên và nói rõ lỗi."""
    dirs, end, done = st.get("drive_dirs") or {}, time.time() + BUDGET_S, []

    async def make(key: str, args: dict) -> str:
        if key in dirs:
            return dirs[key]
        out = str(await call(tool, args))
        got = _ID.search(out)
        if out.startswith("ERROR") or not got:
            if re.search(r"not ?found|404", out, re.I):        # thư mục cha đã bị xoá trên Drive: quên đi để lần sau tạo lại
                dirs.clear()
            raise RuntimeError("Google đang chờ chủ duyệt thao tác này" if "APPROVAL NEEDED" in out else out.removeprefix("ERROR:").strip()[:300])
        dirs[key] = got[1]
        st.put("drive_dirs", dirs)
        return got[1]

    error = ""
    for it in rows:
        if time.time() > end:
            break
        src = Path(it["brain"]) / it["folder"]
        if not src.is_dir():                                   # chủ đã dọn thư mục này trong Brain
            st.run("UPDATE items SET drive_folder=folder WHERE id=?", (it["id"],))
            continue
        try:
            parent, path = "", ""
            for part in Path(it["folder"]).parts:
                path = f"{path}/{part}"
                parent = await make(path, {"title": part, "contentMimeType": FOLDER, **({"parentId": parent} if parent else {})})
            files = [f for f in sorted(src.iterdir()) if f.is_file()]
            for f in files:
                kind = TYPES.get(f.suffix.lower())
                if f.name == "bai.md":                         # thành Google Tài liệu để đọc được ngay trên điện thoại
                    await make(f"{path}/{f.name}", {"title": "Nội dung và số liệu", "parentId": parent, "contentMimeType": "text/plain",
                                                    "textContent": f.read_text(encoding="utf-8")})
                elif kind and f.stat().st_size <= FILE_MAX:
                    await make(f"{path}/{f.name}", {"title": f.name, "parentId": parent, "contentMimeType": kind, "disableConversionToGoogleType": True,
                                                    "base64Content": base64.b64encode(f.read_bytes()).decode()})
        except (RuntimeError, OSError) as e:
            error = str(e)[:300]
            break
        for k in [k for k in dirs if k.startswith(path + "/")]:
            del dirs[k]                                        # bài đã đủ tệp: chỉ cần nhớ thư mục
        while len(dirs) > 500:
            del dirs[next(iter(dirs))]
        st.put("drive_dirs", dirs)
        st.run("UPDATE items SET drive=?, drive_folder=folder WHERE id=?", (parent, it["id"]))
        done.append({"id": it["id"], "link": f"https://drive.google.com/drive/folders/{parent}"})
    return {"uploaded": done, "error": error}
