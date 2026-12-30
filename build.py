"""Đóng gói bản phát hành: dist/marketing-hub.zip và dist/version.json.

    python build.py 1.10.1 "Sửa: nút Huỷ hiện đúng chỗ" "Thêm ô chọn màu"     tăng phiên bản, ghi CHANGELOG, kiểm và đóng gói
    python build.py                                                           chỉ kiểm và đóng gói lại

Extension có số phiên bản riêng: chỉ tăng khi thư mục extension đổi, để sửa trang thì khỏi phải cập nhật extension trên Chrome."""
import ast
import hashlib
import json
import re
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SRC, DIST = ROOT / "marketing-hub", ROOT / "dist"
YAML, LOG, MANIFEST = SRC / "plugin.yaml", ROOT / "CHANGELOG.md", SRC / "extension" / "manifest.json"


def files(folder):
    return [f for f in sorted(folder.rglob("*")) if f.is_file() and "__pycache__" not in f.parts and f.name != ".DS_Store"]


def num(v):
    return tuple(map(int, v.split(".")))


def ext_sha():
    """Mã của thư mục extension, không tính chính số phiên bản."""
    h = hashlib.sha256()
    for f in files(SRC / "extension"):
        h.update(f.name.encode() + re.sub(rb'"version": "[\d.]+"', b"", f.read_bytes()))
    return h.hexdigest()


def problems():
    """Lỗi hay gặp khi sửa tay: sai cú pháp, trang gọi tới ô không còn tồn tại."""
    out = []
    for f in SRC.glob("*.py"):
        try:
            ast.parse(f.read_text(encoding="utf-8"))
        except SyntaxError as e:
            out.append(f"{f.name}, dòng {e.lineno}: {e.msg}")
    listed = set(re.findall(r"(?m)^- (mkt_\w+)$", YAML.read_text(encoding="utf-8")))
    made = set(re.findall(r'ctx\.register_tool\(\*\*tool\(\s*"(mkt_\w+)"', (SRC / "plugin.py").read_text(encoding="utf-8")))
    out += [f"plugin.yaml: danh sách tools lệch với plugin.py ở {i}" for i in sorted(listed ^ made)]
    page = (SRC / "page.html").read_text(encoding="utf-8")
    have = set(re.findall(r'\bid="([\w-]+)"', page))
    out += [f'page.html: gọi $("{i}") nhưng không có ô nào mang id này' for i in sorted(set(re.findall(r'\$\("([\w-]+)"\)', page)) - have)]
    node, js = shutil.which("node"), {f"page.html, khối script {i}": x for i, x in enumerate(re.findall(r"(?s)<script>(.*?)</script>", page), 1)}
    js |= {f"extension/{f.name}": f.read_text(encoding="utf-8") for f in (SRC / "extension").glob("*.js")}
    for name, code in js.items() if node else ():
        r = subprocess.run([node, "--input-type=module" if re.search(r"(?m)^(import|export) ", code) else "--input-type=commonjs", "--check"], input=code, capture_output=True, text=True, encoding="utf-8")
        if r.returncode:
            out.append(f"{name}: " + " ".join(r.stderr.split("\n")[1:5]).strip()[:300])
    if not node:
        print("Máy này không có node nên chưa kiểm cú pháp JavaScript.")
    return out


version = re.search(r"(?m)^version: ([\d.]+)$", YAML.read_text(encoding="utf-8"))[1]
old = json.loads((DIST / "version.json").read_text(encoding="utf-8")) if (DIST / "version.json").is_file() else {}
if wrong := problems():
    raise SystemExit("Chưa đóng gói, cần sửa:\n- " + "\n- ".join(wrong))
if len(sys.argv) > 1:
    new, lines = sys.argv[1], sys.argv[2:]
    if not re.fullmatch(r"\d+\.\d+\.\d+", new) or num(new) <= num(version) or not lines:
        raise SystemExit(f'Cần số phiên bản lớn hơn {version} và ít nhất một câu nói đã đổi gì, ví dụ: python build.py 1.10.1 "Sửa nút Huỷ"')
    LOG.write_text(LOG.read_text(encoding="utf-8").replace("\n## ", f"\n## {new}\n\n" + "".join(f"- {x}\n" for x in lines) + "\n## ", 1), encoding="utf-8")
    YAML.write_text(re.sub(r"(?m)^version: [\d.]+$", f"version: {new}", YAML.read_text(encoding="utf-8"), count=1), encoding="utf-8")
    version = new
log = re.search(r"(?ms)^## ([\d.]+)\n(.*?)(?=^## |\Z)", LOG.read_text(encoding="utf-8"))
if version != log[1]:
    raise SystemExit(f"Phiên bản lệch nhau: plugin {version}, CHANGELOG {log[1]}")
ext = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
if old.get("extension_sha", ext_sha()) != ext_sha() and num(ext) <= num(old["extension"]):      # extension đổi mã thì phải mang số mới, không thì Chrome không biết mà cập nhật
    ext = version
    MANIFEST.write_text(re.sub(r'"version": "[\d.]+"', f'"version": "{ext}"', MANIFEST.read_text(encoding="utf-8"), count=1), encoding="utf-8")
if num(ext) > num(version):
    raise SystemExit(f"Extension ({ext}) không được mới hơn plugin ({version})")

changes = re.findall(r"(?m)^- (.+)$", log[2])
(SRC / "moi.json").write_text(json.dumps(changes, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
DIST.mkdir(exist_ok=True)
out = DIST / "marketing-hub.zip"
with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
    for f in files(SRC):
        info = zipfile.ZipInfo(f.relative_to(ROOT).as_posix(), (2026, 1, 1, 0, 0, 0))   # cùng mã thì cùng gói
        info.compress_type = zipfile.ZIP_DEFLATED
        z.writestr(info, f.read_bytes())
sha = hashlib.sha256(out.read_bytes()).hexdigest()
(DIST / "version.json").write_text(json.dumps(
    {"version": version, "sha256": sha, "extension": ext, "extension_sha": ext_sha(), "changes": changes}, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
print(f"Bản {version}, extension {ext}, {out.stat().st_size // 1024} KB\n{sha}")
