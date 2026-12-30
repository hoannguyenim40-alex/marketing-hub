// Chép bản extension mới từ Javis đã ghép vào chính thư mục đang nạp, rồi tải lại extension.
const $ = (id) => document.getElementById(id);
const NAME = /^[a-z][a-z0-9_-]*\.(js|html|json)$/;

function store(mode, fn) {
  return new Promise((ok, no) => {
    const open = indexedDB.open("marketing-hub", 1);
    open.onupgradeneeded = () => open.result.createObjectStore("kv");
    open.onerror = () => no(open.error);
    open.onsuccess = () => {
      const r = fn(open.result.transaction("kv", mode).objectStore("kv"));
      r.onsuccess = () => ok(r.result); r.onerror = () => no(r.error);
    };
  });
}

async function folder() {
  let dir = await store("readonly", (s) => s.get("dir"));
  if (dir && (await dir.requestPermission({ mode: "readwrite" })) !== "granted") dir = null;
  if (!dir) dir = await window.showDirectoryPicker({ id: "marketing-hub", mode: "readwrite" });
  return dir;
}

// Chỉ ghi vào đúng thư mục của extension này: manifest trong đó phải cùng tên và cùng phiên bản đang chạy.
async function check(dir) {
  const mine = chrome.runtime.getManifest();
  let m;
  const read = async (d) => JSON.parse(await (await (await d.getFileHandle("manifest.json")).getFile()).text());
  // Giải nén trên Windows ra hai lớp thư mục cùng tên: chọn lớp ngoài thì tự vào lớp trong.
  try { m = await read(dir); } catch { try { dir = await dir.getDirectoryHandle("marketing-hub-extension"); m = await read(dir); } catch { m = {}; } }
  if (m.name !== mine.name || m.version !== mine.version) throw new Error("Đây không phải thư mục extension đang chạy. Bấm lại và chọn đúng thư mục marketing-hub-extension.");
  return dir;
}

async function write(dir, files) {
  const names = Object.keys(files);
  if (!files["manifest.json"] || names.some((n) => !NAME.test(n) || typeof files[n] !== "string")) throw new Error("Gói cập nhật không hợp lệ");
  JSON.parse(files["manifest.json"]);
  // manifest.json ghi sau cùng: đứt giữa chừng thì phiên bản vẫn là bản cũ và bấm cập nhật lại được.
  for (const n of [...names.filter((x) => x !== "manifest.json"), "manifest.json"]) {
    const w = await (await dir.getFileHandle(n, { create: true })).createWritable();
    await w.write(files[n]); await w.close();
  }
}

(async () => {
  const mine = chrome.runtime.getManifest().version;
  const r = await chrome.runtime.sendMessage({ type: "api", path: "extension" });
  if (!r?.ok) { $("info").textContent = "Không lấy được bản mới: " + (r?.error || "chưa ghép với Javis"); return; }
  if (r.d.version === mine) { $("info").textContent = `Đang dùng bản ${mine}, đã khớp với plugin trong Javis. Muốn có bản mới hơn, cập nhật plugin trong Javis trước.`; return; }
  $("info").textContent = `Đang dùng ${mine}, Javis có bản ${r.d.version}.`;
  $("go").hidden = $("help").hidden = false;
  const go = $("go").onclick = async () => {
    $("go").disabled = true;
    let dir;
    try {
      dir = await folder();
      dir = await check(dir);
      await store("readwrite", (s) => s.put(dir, "dir"));
      await write(dir, r.d.files);
      $("info").textContent = `Đã cập nhật lên ${r.d.version}. Extension đang tải lại.`;
      setTimeout(() => chrome.runtime.reload(), 1200);
    } catch (e) {
      if (/không phải thư mục/.test(e.message)) await store("readwrite", (s) => s.delete("dir"));
      $("info").textContent = e.name === "AbortError" && !dir ? "Đã huỷ chọn thư mục." : /không phải thư mục/.test(e.message) ? e.message
        : `Chrome không ghi được vào thư mục (${e.message}). Làm tay: bấm Tải extension ở Marketing Hub, giải nén, chép đè lên thư mục đang dùng, rồi bấm nút tải lại của Marketing Hub ở chrome://extensions.`;
      $("go").disabled = false;
    }
  };
  // Mở từ nút Cập nhật của Marketing Hub và Chrome còn nhớ quyền vào thư mục: làm luôn, khỏi bấm thêm.
  const dir = location.hash === "#auto" && await store("readonly", (s) => s.get("dir")).catch(() => null);
  if (dir && await dir.queryPermission({ mode: "readwrite" }).catch(() => "") === "granted") go();
})();
