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
        gap = min(
            # Một clip đăng lại ở nhiều kênh chỉ là một lần hỏi. Dữ liệu cũ chưa có clips thì dùng videos.
            (g for r in local for g in r["gaps"] if g.get("clips", g["videos"]) >= 2),
            key=lambda g: (-g.get("clips", g["videos"]), key(g["question"])),
            default=None,
        )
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
    """Keep the legacy prefix readable on rollback. Never infer missing counts."""
    mark = {}
    for r in snapshot["radar"]:
        gaps = sorted([[key(g["question"]), g["videos"]] for g in r["gaps"]])
        info = dict(version=2, name=r["name"], platform=r["platform"],
                    target=snapshot["profile"]["target"], gaps=gaps,
                    duplicate=bool(r.get("duplicate")))
        # Scope dismissals to a specific observation cycle. A repeat crossing
        # after acknowledgement must be visible, even if the old key was skipped.
        prior = _details(snapshot.get("seen", {}).get(r["ref"]))
        info["cycle"] = prior.get("cycle", 0) + int(prior.get("gaps") != gaps)
        mark[r["ref"]] = [
            r["market"], r["valid"], r["change"], r["common"], r["decision"],
            [q for q, _ in gaps], info,
        ]
    return mark


def _details(row):
    return row[6] if row and len(row) > 6 else {}


def changes(mark, seen):
    updates, changed = [], set()
    for ref in sorted(mark.keys() | seen.keys()):
        old, new = seen.get(ref), mark.get(ref)
        if old == new:
            continue
        before, after = _details(old), _details(new)
        for info in (before, after):
            if info:
                changed.add((key(info["name"]), info["platform"]))
        reasons = []
        if not new:
            reasons.append("Đã gỡ nguồn")
        elif not old:
            reasons.append("Nguồn mới")
        elif not before:
            reasons.append("Mốc cũ chưa lưu số video. Xác nhận lại một lần.")
        else:
            if before["target"] != after["target"]:
                reasons.append(f"Đích {before['target']} → {after['target']}")
            left, right = dict(before["gaps"]), dict(after["gaps"])
            for q in sorted(left.keys() | right.keys()):
                if q not in left:
                    reasons.append(f"Thêm “{q}” · {right[q]} video")
                elif q not in right:
                    reasons.append(f"Không còn trong nhóm đầu · {q}")
                elif left[q] != right[q]:
                    reasons.append(f"“{q}” · {left[q]} → {right[q]} video")
            if old[1] != new[1] or before["duplicate"] != after["duplicate"]:
                reasons.append("Nguồn hợp lệ" if new[1] else "Cần kiểm tra nguồn")
            if old[3] != new[3]:
                reasons.append(f"{old[3]} → {new[3]} kênh")
            if old[4] != new[4]:
                reasons.append(f"{old[4]} → {new[4]}")
        updates.append(dict(
            name=(after or before).get("name", ref), market=(new or old)[0],
            previous=old[2] if old and old[1] else None,
            current=new[2] if new and new[1] else None,
            reason=" · ".join(reasons), removed=new is None,
        ))
    return updates, changed


def research_actions(packs, today):
    """Use the latest approved response per topic. Reprints never count as independent outlets."""
    actions = []
    for pack in latest_by_topic(packs):
        name = pack["topic"]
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


def compare_pairs(rows):
    """Paired pilot screen only. No writes to the actual savings or quota ledger."""
    from statistics import median

    diffs = [round(r["before_min"] - r["after_min"], 2) for r in rows]
    saved = round(sum(diffs) - sum(r["setup"] for r in rows), 2)
    middle = median(diffs)
    extra = sum(r["new_calls"] - r["old_calls"] for r in rows)
    if any(r["quality"] != "pass" for r in rows):
        code, outcome = "quality", "Dừng và kiểm tra chất lượng"
    elif len(rows) < 5:
        code, outcome = "collect", "Chưa đủ 5 cặp"
    elif saved <= 0 or middle <= 0:
        code, outcome = "time", "Chưa có lợi ích thời gian ổn định"
    elif extra > 0:
        code, outcome = "quota", "Cân nhắc chi phí AI tăng thêm"
    else:
        code, outcome = "replicate", "Thử lại độc lập trước khi mở rộng"
    return dict(code=code, net=saved, median=middle, extra_calls=extra, outcome=outcome)


def focus_id(context, kind, evidence):
    import hashlib

    payload = json.dumps([context, kind, evidence], sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(payload.encode()).hexdigest()


def same_context(case, cfg, project):
    """Legacy cases lack a note ID. Match all preserved fields, never title alone."""
    anchor = cfg.get("anchor")
    old = case.get("anchor")
    if not anchor or not old or case.get("target") != cfg.get("target"):
        return False
    if case.get("context") != {k: project[k] for k in ("goal", "asset")}:
        return False
    if old.get("id"):
        return old["id"] == anchor["id"]
    return all(old.get(k) == anchor[k] for k in ("title", "reason", "next"))


def evaluate(snapshot, today=None):
    if snapshot.get("schema") != SCHEMA:
        raise ValueError("Sai phiên bản hồ sơ.")
    today = today or date.today().isoformat()
    cfg = snapshot["profile"]
    groups = screen(snapshot["radar"], cfg["target"])
    mark = marker(snapshot)
    new, changed = changes(mark, snapshot.get("seen", {}))

    def show(kind, what, why, do="", evidence=None, allow=False):
        a = dict(kind=kind, what=what, why=why, do=do)
        if cfg.get("boundary"):
            a["limit"] = cfg["boundary"]
        if kind == "market":
            a["topic"], a["platform"] = evidence[:2]
        if allow:
            a["key"] = focus_id(cfg, kind, evidence)
            if a["key"] in snapshot.get("reviewed", []):
                return show(
                    "quiet",
                    "Chưa có điều gì làm đổi quyết định",
                    "Đã ghi nhận phản hồi. Xem lại khi căn cứ hoặc điều kiện thay đổi.",
                )
        return dict(
            actions=[a], groups=groups, as_of=snapshot["as_of"], mark=mark, updates=new
        )

    run = snapshot.get("running")
    if run:
        due = today >= run["due"]
        return show(
            "due" if due else "wait",
            "Chốt phép thử" if due else "Giữ nguyên phép thử",
            run["title"],
            "Đối chiếu đúng kỳ " + run["due"] + " trước khi mở hướng khác.",
        )
    if snapshot["state"] in ("hold", "done"):
        return show(
            "quiet", "Dự án đang tạm dừng hoặc đã hoàn thành", "Không đề xuất việc mới."
        )
    if snapshot.get("net") is not None and snapshot["net"] < 0:
        return show(
            "cost",
            "Rà lại chi phí",
            "Các kỳ xác nhận đang âm ròng.",
            "Đối chiếu khoản phát sinh trước khi chi thêm.",
        )
    if not cfg["anchor"]:
        return show(
            "profile",
            "Chọn căn cứ trong Brain",
            "Chưa có ghi nhớ được chọn cho chu kỳ này.",
            "Chọn một vấn đề thật, tài sản riêng hoặc bài học đã kiểm tra.",
        )
    if cfg.get("changed"):
        return show(
            "profile",
            "Cập nhật định hướng",
            "Mục tiêu hoặc tài sản của dự án đã đổi.",
            "Xem lại giới hạn và ghi nhớ trước khi áp dụng tín hiệu cũ.",
        )
    mode = snapshot.get("availability", "ready")
    if mode != "ready":
        reason = {
            "time": "Chưa có thời gian.",
            "access": "Chưa có mẫu hoặc quyền sử dụng.",
        }
        return show(
            "blocked",
            "Tạm ngưng đề xuất thử mới",
            reason.get(mode, "Chưa đủ điều kiện."),
            "Khi điều kiện thay đổi, chọn Có thể thử để đánh giá lại.",
        )
    age = (date.fromisoformat(today) - date.fromisoformat(snapshot["as_of"])).days
    if age < 0 or age > 1:
        return show(
            "stale",
            "Đọc lại dữ liệu",
            "Hồ sơ không còn mới.",
            "Tạo bản xuất mới trước khi chọn việc.",
        )
    # Topical counterevidence outranks speculative new work. One reviewed item
    # must not permanently hide a different actionable issue in this project.
    pending = []

    def offer(kind, what, why, do, evidence):
        proposal = show(kind, what, why, do, evidence, True)
        if proposal["actions"][0]["kind"] != "quiet":
            pending.append(proposal)
        else:
            dismissed.append(proposal)

    dismissed = []
    packs = snapshot.get("research", [])
    tasks = research_actions(packs, today)
    for task, pack in zip(tasks, latest_by_topic(packs)):
        if task[0] == "Đọc phản chứng trước":
            offer("warning", *task, pack)
    last = snapshot.get("last")
    if last:
        offer(
            "lesson",
            {
                "over_limit": "Vượt nguồn lực · rà lại giờ và chi phí",
                "unverified": "Đối soát trần của phép thử cũ",
            }.get(last.get("outcome_code"),
                  "Thử lại độc lập trước khi nhân rộng" if last["hit"]
                  else "Kiểm tra nguyên nhân lần trước"),
            last["why"],
            last["next"],
            last,
        )
    pain = snapshot.get("pain")
    if pain:
        offer(
            "pain",
            "Kiểm tra nhu cầu phần mềm",
            f"{pain['task']} · {pain['n']} lần · {pain['minutes']:g} phút đã quan sát.",
            "Thử bỏ một thao tác. Đo cùng loại việc, tính cả kiểm tra và sửa lỗi. Dừng nếu chất lượng giảm.",
            pain,
        )
    for task, pack in zip(tasks, latest_by_topic(packs)):
        if task[0] != "Đọc phản chứng trước":
            offer("research", *task, [task[0], pack])
    for g in groups:
        if (key(g["topic"]), g["platform"]) not in changed:
            continue
        question = g["gap"]["question"] if g["gap"] else ""
        evidence = [
            g["topic"],
            g["platform"],
            g["state"],
            g["growth"],
            g["declines"],
            key(question),
            sorted((r["ref"], _details(mark[r["ref"]])["cycle"])
                   for r in g["rows"] if r["market"] == cfg["target"]),
        ]
        if g["eligible"]:
            offer(
                "market",
                "Kiểm tra nhu cầu tại " + cfg["target"],
                g["topic"] + " · " + question,
                "Tìm một ca thật cho câu hỏi này. Giữ nguyên sản phẩm và ưu đãi, chỉ đổi cách chứng minh. Đo đơn hợp lệ trên cùng lượng tiếp cận.",
                evidence,
            )
        else:
            offer(
                "gap",
                g["state"],
                g["topic"] + " · " + g["platform"],
                "Kiểm tra dữ liệu còn thiếu và phản chứng trước khi sản xuất.",
                evidence,
            )
    if not groups and any(row["removed"] for row in new):
        offer("gap", "Đã gỡ nguồn Radar", "Không còn nhóm đối chiếu.",
              "Kiểm tra lại các nguồn đã gắn.", new)
    if pending:
        return pending[0]
    if dismissed:
        return dismissed[0]
    return show(
        "quiet",
        "Chưa có việc mới cần quyết định",
        "Đã xem các nguồn hiện có." if groups else "Chưa có tín hiệu đủ để ưu tiên.",
        "Nếu vừa gặp một việc tốn công, ghi lại thời gian thực tế.",
    )


def latest_by_topic(packs):
    seen = set()
    for pack in packs:
        k = key(pack["topic"])
        if k not in seen:
            seen.add(k)
            yield pack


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
