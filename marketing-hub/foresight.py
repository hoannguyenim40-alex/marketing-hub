"""Portable analysis of a reviewed project snapshot. No host imports or I/O on import."""

from __future__ import annotations
import json
import unicodedata
from collections import defaultdict
from datetime import date

SCHEMA = "foresight/1"
GROWTH = 1.25


def key(text):
    return " ".join(unicodedata.normalize("NFC", text).casefold().split())


def screen(rows, target):
    """Never pool rates from distinct platforms, topics or markets."""
    groups = defaultdict(list)
    for r in rows:
        groups[(key(r["name"]), r["platform"])].append(r)
    result = []
    for (_, platform), group in groups.items():
        usable = [
            r
            for r in group
            if r["valid"] and r["common"] >= 3 and r["change"] is not None
        ]
        abroad = [r for r in usable if r["market"] != target]
        growth = {r["market"] for r in abroad if r["change"] >= GROWTH}
        declines = {r["market"] for r in abroad if r["change"] < 1}
        local = [r for r in usable if r["market"] == target]
        gap = next((g for r in local for g in r["gaps"] if g["videos"] >= 2), None)
        if not growth:
            state = "Thiếu đà tăng có đối chiếu"
        elif declines:
            state = "Tín hiệu trái chiều"
        elif len(growth) < 2:
            state = "Cần kiểm tra ở thị trường thứ hai"
        elif not local:
            state = "Cần mẫu tại " + target
        elif any(
            r["change"] < 1 or r["decision"] in ("Đổi góc", "Xem lại giả thuyết")
            for r in local
        ):
            state = "Điều kiện địa phương khác biệt"
        elif not gap:
            state = "Cần vấn đề lặp của khách hàng"
        else:
            state = "Có câu hỏi đáng xác minh"
        result.append(
            dict(
                topic=group[0]["name"],
                platform=platform,
                state=state,
                growth=sorted(growth),
                declines=sorted(declines),
                gap=gap,
                rows=group,
                eligible=state == "Có câu hỏi đáng xác minh",
            )
        )
    return sorted(
        result, key=lambda r: (not r["eligible"], -len(r["growth"]), r["topic"])
    )


def marker(snapshot):
    return {
        r["ref"]: [
            r["market"],
            r["valid"],
            r["change"],
            r["common"],
            r["decision"],
            [q["question"] for q in r["gaps"]],
        ]
        for r in snapshot["radar"]
    }


def research_actions(packs, today):
    """Use the latest approved response per topic. Reprints never count as independent outlets."""
    actions = []
    seen = set()
    for pack in packs:
        name = pack["topic"]
        if key(name) in seen:
            continue
        seen.add(key(name))
        fresh = [
            s
            for s in pack["signals"]
            if 0
            <= (date.fromisoformat(today) - date.fromisoformat(s["published"])).days
            <= 180
        ]
        abroad = [s for s in fresh if s["kind"] == "abroad"]
        market = {s["market"] for s in abroad}
        domains = {s["publisher"] for s in abroad}
        warnings = [
            s
            for s in pack["signals"]
            if s["kind"] == "against" or s.get("change", 1) <= 0
        ]
        if warnings:
            a = (
                "Đọc phản chứng trước",
                warnings[0]["fact"],
                "Xác định điều kiện khiến kết quả không lặp được ở thị trường đích.",
            )
        elif (
            len(market) < 2
            or len(domains) < 2
            or not any(s.get("change", 0) > 0 for s in abroad)
        ):
            a = (
                "Cập nhật bằng chứng quốc tế",
                "Thiếu hai thị trường, hai nhóm tên miền hoặc số tăng theo kỳ.",
                "Bổ sung đúng phần thiếu. Không tính báo cáo đăng lại thành hai nguồn.",
            )
        elif not any(s["kind"] == "local" for s in fresh):
            a = (
                "Đối chiếu tại nơi áp dụng",
                "Chưa có nguồn nội địa còn hạn.",
                "Tìm dữ liệu về đúng nhu cầu và nhóm khách hàng.",
            )
        else:
            a = (
                "Xác minh trên công việc thật",
                "Tín hiệu tại "
                + ", ".join(sorted(market))
                + " có nguồn địa phương để đối chiếu.",
                "Chọn một căn cứ trong Brain. Kiểm tra khác biệt về chi phí, hành vi và công sức. Đặt phép thử trước khi nhân rộng.",
            )
        actions.append((a[0], name + " · " + a[1], a[2]))
    return actions


def evaluate(snapshot, today=None):
    if snapshot.get("schema") != SCHEMA:
        raise ValueError("Sai phiên bản hồ sơ.")
    today = today or date.today().isoformat()
    cfg = snapshot["profile"]
    groups = screen(snapshot["radar"], cfg["target"])
    actions = []

    def add(what, why, do):
        actions.append(dict(what=what, why=why, do=do))

    run = snapshot.get("running")
    if run:
        add(
            "Chốt phép thử" if today >= run["due"] else "Giữ nguyên phép thử",
            run["title"],
            "Đối chiếu đúng kỳ " + run["due"] + " trước khi mở hướng khác.",
        )
    if snapshot["state"] in ("hold", "done"):
        add(
            "Xem lại trạng thái dự án",
            "Dự án đang tạm dừng hoặc đã hoàn thành.",
            "Chỉ mở hướng mới khi đã xác nhận lại mục tiêu.",
        )
    if not cfg["anchor"]:
        add(
            "Chọn căn cứ trong Brain",
            "Chưa có ghi nhớ được chọn cho chu kỳ này.",
            "Chọn một vấn đề thật, tài sản riêng hoặc bài học đã kiểm tra.",
        )
    if cfg.get("changed"):
        add(
            "Cập nhật định hướng",
            "Mục tiêu hoặc tài sản của dự án đã đổi.",
            "Xem lại giới hạn và ghi nhớ trước khi áp dụng tín hiệu cũ.",
        )
    if snapshot.get("last") and not snapshot["last"]["hit"]:
        last = snapshot["last"]
        add("Kiểm tra nguyên nhân lần trước", last["why"], last["next"])
    if snapshot.get("net") is not None and snapshot["net"] < 0:
        add(
            "Rà lại chi phí",
            "Các kỳ xác nhận đang âm ròng.",
            "Đối chiếu khoản phát sinh trước khi chi thêm.",
        )
    for task in research_actions(snapshot.get("research", []), today):
        add(*task)
    if snapshot.get("pain"):
        pain = snapshot["pain"]
        add(
            "Kiểm tra nhu cầu phần mềm",
            f"{pain['task']} · {pain['n']} lần · {pain['minutes']:g} phút đã quan sát.",
            "Đo thời gian trên từng ca gồm cả sửa lỗi. Thử giảm một thao tác, đối chiếu với cách cũ trước khi viết công cụ.",
        )
    age = (date.fromisoformat(today) - date.fromisoformat(snapshot["as_of"])).days
    if age < 0 or age > 1:
        add(
            "Đọc lại dữ liệu",
            "Ảnh chụp Radar không còn mới.",
            "Tạo bản xuất mới trước khi chọn đề tài.",
        )
    elif groups:
        g = groups[0]
        if g["eligible"]:
            add(
                "Kiểm tra nhu cầu tại " + cfg["target"],
                g["topic"] + " · " + g["gap"]["question"],
                "Chọn một tình huống có thật trong Brain. So cách giải quyết hiện tại với một minh chứng riêng trên cùng sản phẩm và cùng điều kiện.",
            )
        else:
            add(
                g["state"],
                g["topic"] + " · " + g["platform"],
                "Kiểm tra dữ liệu còn thiếu và phản chứng trước khi sản xuất.",
            )
    elif not snapshot.get("research"):
        add(
            "Chọn thị trường đối chiếu",
            "Chưa gắn nhóm nghiên cứu.",
            "Gắn các nghiên cứu cùng tên chủ đề, cùng nền tảng ở hai thị trường tham khảo và "
            + cfg["target"]
            + ".",
        )
    if cfg.get("boundary"):
        for a in actions:
            a["limit"] = cfg["boundary"]
    mark = marker(snapshot)
    new = []
    for r in snapshot["radar"]:
        prior = snapshot.get("seen", {}).get(r["ref"])
        if prior != mark[r["ref"]]:
            new.append(
                dict(
                    name=r["name"],
                    market=r["market"],
                    previous=prior[2] if prior and prior[1] else None,
                    current=r["change"] if r["valid"] else None,
                )
            )
    return dict(
        actions=actions, groups=groups, as_of=snapshot["as_of"], mark=mark, updates=new
    )


if __name__ == "__main__":
    import sys
    from pathlib import Path

    print(
        json.dumps(
            evaluate(json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))),
            ensure_ascii=False,
            indent=2,
        )
    )
