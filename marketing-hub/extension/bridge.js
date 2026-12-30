// Chạy trong trang Marketing Hub của chính Javis đã ghép: chuyển cú bấm trên trang tới extension này. Không đọc gì từ trang.
if (!globalThis.marketingHubBridge && location.pathname.startsWith("/ext/marketing-hub")) {
  globalThis.marketingHubBridge = true;
  const tell = (d) => window.postMessage({ mkt: "answer", ...d }, location.origin);
  const ask = async (m) => { try { tell({ do: m.do, ...(await chrome.runtime.sendMessage({ type: "bridge", do: m.do, kinds: m.kinds })) }); } catch { tell({ do: m.do, ok: false }); } };
  window.addEventListener("message", (e) => {
    if (e.source === window && e.origin === location.origin && e.data?.mkt === "ask" && ["hello", "run", "auto", "assist", "update"].includes(e.data.do)) ask(e.data);
  });
  ask({ do: "hello" });
}
