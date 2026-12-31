"""Standalone decision rules. Only the Python standard library. No network or host state."""

from __future__ import annotations

import json
import math
import re
from datetime import date
from urllib.parse import urlsplit

SCHEMA = "direction/1"
WINDOW = 180
KINDS = {
    "abroad": "Thị trường tham khảo",
    "local": "Thị trường đích",
    "against": "Bằng chứng ngược",
}
METRICS = {
    "orders": "Đơn hợp lệ",
    "qualified": "Liên hệ phù hợp",
    "minutes": "Phút mỗi việc",
    "errors": "Lỗi mỗi lô",
    "margin": "Lãi đóng góp (đ)",
    "rate": "Tỷ lệ chuyển đổi (%)",
}
LOWER = {"minutes", "errors"}
SEED = [
    dict(
        kind="abroad",
        market="KR",
        published="2026-11-30",
        url="https://blog.youtube/intl/ko-kr/news-and-events/youtube-shopping-gmarket/",
        fact="YouTube Hàn Quốc báo cáo hơn 4 triệu video gắn sản phẩm lũy kế. Đây là độ phủ, chưa đo hiệu quả của từng video.",
    ),
    dict(
        kind="abroad",
        market="GB",
        change=55,
        series="Doanh số LIVE so với năm trước",
        published="2026-11-12",
        url="https://newsroom.tiktok.com/tiktokshoplivereport?lang=en-GB",
        fact="TikTok Shop Anh cho biết doanh số LIVE tăng 55% trong một năm. Cần tách hiệu ứng ưu đãi và khác biệt giữa live với video quay sẵn.",
    ),
    dict(
        kind="local",
        market="VN",
        published="2026-11-09",
        url="https://vnexpress.net/tiktok-shop-ap-sat-ngoi-vuong-thi-phan-cua-shopee-5142534.html",
        fact="VnExpress dẫn YouNet ECI về tăng trưởng TikTok Shop quý III. Quy mô sàn chưa chứng minh nhu cầu với mã hàng cụ thể.",
    ),
]


WORKFLOW_SEED = [
    dict(
        kind="abroad",
        market="GB",
        published="2026-07-20",
        url="https://www.ons.gov.uk/businessindustryandtrade/business/businessservices/articles/artificialintelligenceinukbusinesses/2023to2026",
        fact="ONS ghi nhận tỷ lệ tự khai dùng AI ở doanh nghiệp từ 10 nhân viên tăng từ khoảng 12% lên 35% kể từ cuối 2023. Việc dùng nhiều hơn chưa chứng minh hiệu quả.",
        series="Tỷ lệ doanh nghiệp dùng AI, từ cuối 2023 đến kỳ báo cáo 2026",
        change=23,
        unit="pp",
    ),
    dict(
        kind="abroad",
        market="US",
        published="2026-08-11",
        url="https://www.census.gov/library/stories/2026/08/ai-use-at-work.html",
        fact="Khảo sát của Census Bureau hỏi thời gian ước tính nếu thiếu AI. Tự khai có thể khác thời gian thực đo, cần tính cả công kiểm tra và sửa.",
    ),
    dict(
        kind="local",
        market="VN",
        published="2026-12-03",
        url="https://vnexpress.net/nhieu-doanh-nghiep-viet-than-trong-voi-ai-5151873.html",
        fact="Khảo sát VinUni và Cục Thống kê trên 1.509 tổ chức, doanh nghiệp cho thấy 55,9% chưa định áp dụng AI. Kiểm chứng nhu cầu với người dùng cụ thể trước khi thương mại hóa.",
    ),
]


def text(b, k, n=400):
    s = b.get(k)
    if (
        not isinstance(s, str)
        or not s.strip()
        or len(s) > n
        or re.search(r"[\x00-\x1f\x7f\u202a-\u202e\u2066-\u2069]", s)
    ):
        raise ValueError("Kiểm tra trường " + k)
    return s.strip()


def iso(b, k):
    d = text(b, k, 10)
    if date.fromisoformat(d).isoformat() != d:
        raise ValueError("Ngày cần có dạng YYYY-MM-DD.")
    return d


def country(b, k):
    c = text(b, k, 2).upper()
    if not re.fullmatch("[A-Z]{2}", c):
        raise ValueError("Dùng mã thị trường hai chữ cái, ví dụ VN, JP, US.")
    return c


def quantity(b, k):
    v = b.get(k)
    if isinstance(v, bool):
        raise ValueError("Cần số liệu.")
    try:
        x = float(v)
    except (TypeError, ValueError, OverflowError):
        raise ValueError("Thiếu số liệu " + k) from None
    if (
        not math.isfinite(x)
        or not (
            -1e12
            if b.get("metric") == "margin" and k in {"baseline", "goal", "actual"}
            else 0
        )
        <= x
        <= 1e12
    ):
        raise ValueError("Kiểm tra số liệu " + k)
    return x


def domain(url):
    h = urlsplit(url).hostname
    return h.removeprefix("www.").lower().rstrip(".")


def publisher(url):
    parts = domain(url).split(".")
    return ".".join(
        parts[-3:]
        if parts[-2] in {"co", "com", "news", "org", "net", "gov", "edu"}
        and len(parts[-1]) == 2
        else parts[-2:]
    )


def signals(items, target, today):
    if not isinstance(items, list) or not 1 <= len(items) <= 16:
        raise ValueError("Cần 1–16 tín hiệu.")
    seen = set()
    result = []
    for a in items:
        if not isinstance(a, dict):
            raise ValueError("Tín hiệu cần có cấu trúc.")
        u = text(a, "url", 450)
        p = urlsplit(u)
        if (
            p.scheme != "https"
            or not re.fullmatch(r"[a-zA-Z0-9.-]+\.[A-Za-z]{2,}", p.netloc)
            or "\\" in u
            or any(c.isspace() for c in u)
            or ".." in p.netloc
        ):
            raise ValueError(
                "Cần liên kết HTTPS công khai, không kèm thông tin đăng nhập."
            )
        key = (domain(u), p.path.rstrip("/"))
        if key in seen:
            raise ValueError("Trùng nguồn. Kiểm tra đường dẫn và tham số.")
        seen.add(key)
        d = iso(a, "published")
        if d > today:
            raise ValueError("Nguồn có ngày trong tương lai.")
        m = country(a, "market")
        k = text(a, "kind", 12)
        if (
            k not in KINDS
            or (k == "local" and m != target)
            or (k == "abroad" and m == target)
        ):
            raise ValueError(
                "Phân loại thị trường tham khảo và thị trường đích chưa khớp."
            )
        signal = dict(kind=k, market=m, published=d, url=u, fact=text(a, "fact", 500))
        if "change" in a or "series" in a:
            signal["series"] = text(a, "series", 140)
            v = a.get("change")
            if (
                isinstance(v, bool)
                or not isinstance(v, (int, float))
                or not -100 <= v <= 100000
            ):
                raise ValueError("Cần mức thay đổi % có kỳ so sánh rõ ràng.")
            unit = a.get("unit", "percent")
            if unit not in ("percent", "pp") or (unit == "pp" and abs(v) > 100):
                raise ValueError("Kiểm tra đơn vị tăng trưởng.")
            signal["unit"] = unit
            signal["change"] = v
        result.append(signal)
    return result


def parse_items(raw):
    try:
        if not isinstance(raw, str) or len(raw) > 24000:
            raise ValueError
        return json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError(
            "Cần dán danh sách JSON hợp lệ từ agent, tối đa 24.000 ký tự."
        ) from None


def validate(b, today):
    """Normalize research draft and the proposed small test, without inferring suitability."""
    obj = {
        k: text(b, k, n)
        for k, n in [
            ("title", 140),
            ("mechanism", 450),
            ("adapt", 450),
            ("risk", 400),
            ("method", 450),
            ("metric", 15),
        ]
    }
    obj["target"] = country(b, "target")
    obj["signals"] = signals(b.get("signals"), obj["target"], today)
    for k in (
        "baseline",
        "goal",
        "hours",
        "available",
        "cost",
        "cap",
        "days",
        "minimum",
    ):
        obj[k] = quantity(b, k)
    if not (
        1 <= obj["days"] <= 90
        and obj["days"].is_integer()
        and 1 <= obj["minimum"] <= 1000000
        and obj["minimum"].is_integer()
        and 0 < obj["hours"] <= 2160
    ):
        raise ValueError(
            "Chọn 1–90 ngày, số mẫu tối thiểu nguyên dương và giờ thử lớn hơn 0."
        )
    metric = obj["metric"]
    if metric not in METRICS or (
        metric == "rate" and max(obj["baseline"], obj["goal"]) > 100
    ):
        raise ValueError("Kiểm tra chỉ tiêu.")
    if not (
        obj["goal"] < obj["baseline"]
        if metric in LOWER
        else obj["goal"] > obj["baseline"]
    ):
        raise ValueError("Đích phải tốt hơn mức ban đầu theo chiều của chỉ tiêu.")
    return obj


def resource_limits(case, profile):
    """Capture numeric constraints, never the private text of a Brain note."""
    anchor = profile.get("anchor")
    return dict(
        hours=min(case["available"], profile["hours"]) if anchor else case["available"],
        cost=min(case["cap"], profile["cap"]) if anchor else case["cap"],
        brain_anchor=anchor["id"] if anchor else None,
        planned_hours=case["available"], planned_cost=case["cap"],
    )


def decide(case, today):
    """No weighted popularity score. Missing evidence produces a concrete question."""
    fresh = [
        s
        for s in case["signals"]
        if 0
        <= (date.fromisoformat(today) - date.fromisoformat(s["published"])).days
        <= WINDOW
    ]
    abroad = [s for s in fresh if s["kind"] == "abroad"]
    countries = sorted({s["market"] for s in abroad})
    domains = {publisher(s["url"]) for s in abroad}
    objections = [s["fact"] for s in case["signals"] if s["kind"] == "against"]
    series = [s for s in fresh if "change" in s]
    growing = {s["market"] for s in series if s["kind"] == "abroad" and s["change"] > 0}
    trend = "Chưa có so sánh theo thời gian"
    if series:
        trend = "Chưa thấy tăng tại thị trường tham khảo"
        if growing:
            trend = (
                "Có tăng ở "
                + ", ".join(sorted(growing))
                + " · chưa suy ra hiệu quả của anh"
            )
        if growing and any(s["change"] <= 0 for s in series):
            trend = "Tín hiệu trái chiều · kiểm tra kỳ, mùa vụ và chỉ tiêu"
    missing = []
    if not growing:
        missing.append(
            "Tìm số liệu tăng có kỳ so sánh tại thị trường tham khảo. Lượt tích lũy chưa đủ."
        )
    if len(countries) < 2 or len(domains) < 2:
        missing.append(
            "Tìm hai thị trường tham khảo với hai miền nguồn khác nhau trong 180 ngày. Kiểm tra cả nguồn gốc số liệu."
        )
    if not any(s["kind"] == "local" for s in fresh):
        missing.append(
            "Kiểm chứng nhu cầu ở " + case["target"] + " bằng nguồn địa phương còn hạn."
        )
    if not case.get("anchor"):
        missing.append(
            "Chọn một ghi nhớ có căn cứ về năng lực hoặc vấn đề thực tế của dự án."
        )
    if not case.get("review"):
        missing.append(
            "Đọc nguồn, kiểm tra giả thuyết ngược và ghi kết quả đối chiếu thực tế."
        )
    if case["hours"] > case["available"] or case["cost"] > case["cap"]:
        missing.append("Thu nhỏ phép thử vì vượt thời gian hoặc ngân sách.")
    state = "Cần bổ sung" if missing else "Có thể thử nhỏ"
    if (case.get("review") or {}).get("verdict") == "stop":
        state = "Tạm dừng"
        missing.insert(0, "Xem lại điều kiện đã bác bỏ trước khi tạo hướng mới.")
    if not case.get("started") and case.get("start_block"):
        state = case["start_block"]
        missing.insert(0, "Đối chiếu lại dự án, hồ sơ Brain và điều kiện hôm nay.")
    outcome_code = None
    if case.get("started"):
        state = "Đến hạn đối chiếu" if today >= case["due"] else "Đang thử"
        missing = [
            "Đối chiếu kết quả và chi phí vào "
            + case["due"]
            + ". Không thay chuẩn sau khi bắt đầu."
        ]
    if case.get("result"):
        r = case["result"]
        hit = (
            r["actual"] <= case["goal"]
            if case["metric"] in LOWER
            else r["actual"] >= case["goal"]
        )
        limits = case.get("locked_limits")
        max_cost = limits["cost"] if limits else case["cap"]
        max_hours = limits["hours"] if limits else case["available"]
        if r["cost"] > max_cost or r["hours"] > max_hours:
            state, outcome_code = "Vượt nguồn lực · thu nhỏ", "over_limit"
        elif r["sample"] < case["minimum"]:
            state, outcome_code = "Chưa đủ mẫu", "small_sample"
        elif not hit:
            state, outcome_code = "Chưa đạt · đổi cách làm", "miss"
        elif case.get("started") and not limits:
            # A later profile cannot tell us which limits applied to an old trial.
            state, outcome_code = "Cần đối soát trần lúc bắt đầu · bản cũ", "unverified"
        else:
            state, outcome_code = "Đạt một lần · thử lại độc lập", "hit"
        missing = [r["next"]]
    if case.get("cancelled"):
        state, outcome_code = "Đã dừng sớm", "cancelled"
        missing = [case["cancelled"]["reason"]]
    return dict(
        state=state,
        outcome_code=outcome_code,
        trend=trend,
        next=missing,
        countries=countries,
        domains=len(domains),
        expired=len(case["signals"]) - len(fresh),
        against=objections,
        ready=state == "Có thể thử nhỏ",
    )


def prioritize(cases):
    """Compare resource needs only for like-for-like tests. Preserve meaningful tradeoffs."""
    running = [
        c
        for c in cases
        if c.get("started") and not c.get("result") and not c.get("cancelled")
    ]
    if running:
        return (
            "Hoàn tất “"
            + running[0]["title"]
            + "” trước khi mở phép thử khác. Hạn "
            + running[0]["due"]
            + "."
        )
    options = [c for c in cases if c["decision"]["ready"]]
    if not options:
        return "Chưa có hướng đủ căn cứ để thử. Xem điều kiện còn thiếu ở từng hướng."
    if len(options) == 1:
        return "Hướng đủ điều kiện thử nhỏ · " + options[0]["title"]

    def basis(c):
        return tuple(
            c[k] for k in ("target", "metric", "baseline", "goal", "minimum", "days")
        )

    if len({basis(c) for c in options}) > 1:
        return "Có nhiều hướng đủ điều kiện nhưng khác chuẩn đo. Chọn cùng mục tiêu, kỳ và cỡ mẫu để so chi phí."

    def dominates(a, b):
        return (
            a["hours"] <= b["hours"]
            and a["cost"] <= b["cost"]
            and (a["hours"] < b["hours"] or a["cost"] < b["cost"])
        )

    best = [c for c in options if not any(dominates(a, c) for a in options)]
    if len(best) == 1:
        return (
            "Ưu tiên thử “"
            + best[0]["title"]
            + "” vì cùng chuẩn đo, ít tốn nguồn lực dự kiến hơn. Hiệu quả còn cần đo."
        )
    return (
        "Cân nhắc thời gian và tiền giữa các phương án cùng chuẩn đo · "
        + " / ".join(c["title"] for c in best[:5])
    )


def outcome(b, case):
    r = {
        k: quantity(dict(b, metric=case["metric"]), k)
        for k in ("actual", "cost", "hours", "sample")
    }
    if (
        not r["sample"].is_integer()
        or r["sample"] < 1
        or (case["metric"] == "rate" and r["actual"] > 100)
    ):
        raise ValueError("Kiểm tra cỡ mẫu hoặc tỷ lệ.")
    r.update({k: text(b, k) for k in ("evidence", "lesson", "next")})
    return r


if __name__ == "__main__":
    import sys
    from pathlib import Path

    data = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    if data.get("schema") != SCHEMA:
        raise SystemExit("Sai phiên bản dữ liệu.")
    today = date.today().isoformat()
    for case in data["cases"]:
        validate(case, today)
        print(
            json.dumps(
                {"title": case["title"], **decide(case, today)}, ensure_ascii=False
            )
        )
