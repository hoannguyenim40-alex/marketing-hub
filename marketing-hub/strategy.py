"""Project strategy. Pure functions, no host calls, no text sent to agents."""

from __future__ import annotations

from . import direction, foresight

VERDICTS = {
    "stop": "Dừng hướng này",
    "revise": "Đổi cách làm",
    "repeat": "Thử lại độc lập",
}
STEPS = {
    "setup": "Chọn một căn cứ đã kiểm tra trong Brain.",
    "stale": "Mục tiêu hoặc tài sản đã đổi. Xem lại hồ sơ.",
    "paused": "Tạm dừng. Chỉ xét lại khi dự án và nguồn lực sẵn sàng.",
    "cost": "Đối chiếu giá trị ròng âm trước khi đầu tư thêm.",
    "choose": "Chọn đúng phép thử hoặc đợt đo. Không gộp các mục tiêu.",
    "empty": "Ghi vấn đề lặp hoặc chọn một giả thuyết thị trường cần kiểm tra.",
    "context": "Căn cứ, mục tiêu hoặc thị trường khác. Giữ kết quả để tham khảo riêng.",
    "evidence": "Bổ sung phần thiếu trong phương án và kiểm tra phản chứng.",
    "rejected": "Đã tạm dừng hướng này sau phản biện. Xem lại lý do trước khi xét tiếp.",
    "counter": "Đọc lại bằng chứng trái chiều trước khi quyết định thử.",
    "ready": "Xem lại tiêu chí và giới hạn trước khi bắt đầu thử nhỏ.",
    "wait": "Giữ nguyên chuẩn và chờ đúng kỳ đo.",
    "due": "Đã đến hạn. Đối soát kết quả của phép thử đang chạy.",
    "hit": "Mới đạt một lần. Thử lại độc lập trước khi mở rộng.",
    "small_sample": "Thiếu mẫu. Xem lại cách lấy mẫu và thiết kế lần thử tiếp.",
    "miss": "Chưa đạt. Chọn một yếu tố cần thay đổi hoặc dừng.",
    "cancelled": "Đã dừng sớm. Xem lại nguyên nhân trước khi làm tiếp.",
    "over_limit": "Vượt trần đã khóa. Thu nhỏ phạm vi hoặc dừng.",
    "unverified": "Chưa xác minh trần ban đầu. Không coi là đã đạt.",
    "quality": "Dừng để kiểm tra vì có ca giảm chất lượng.",
    "collect": "Chưa đủ năm cặp. So thêm các ca tương đương.",
    "time": "Thời gian chưa cải thiện ổn định. Kiểm tra thiết lập và ngoại lệ.",
    "quota": "Lượt AI tăng. Kiểm tra chi phí và token thực trước khi thử lại.",
    "replicate": "Mẫu nhỏ có triển vọng. Thử lại ở đợt khác trước khi viết phần mềm.",
    "recorded": "Đã ghi quyết định cho bộ dữ liệu này. Xem điều kiện xét lại.",
}


def identify(project, kind, ref):
    return foresight.focus_id(project["id"], kind, ref)


def assess(p, cfg, cases, batches, available, money, today, selected=""):
    entries = {}
    active = None
    for c in cases:
        k = identify(p, "case", c["id"])
        entries[k] = ("case", c, c["title"])
        if c.get("started") and not c.get("result") and not c.get("cancelled"):
            active = k
    for b in batches:
        entries[identify(p, "pairs", b["batch"])] = ("pairs", b, b["batch"])
    if selected and selected not in entries:
        raise ValueError("Phương án hoặc đợt đo không còn trong dự án.")
    chosen = active or selected or (next(iter(entries)) if len(entries) == 1 else "")
    kind, item, name = entries.get(chosen, ("none", {}, ""))
    anchor = cfg.get("anchor")
    layers = []

    def layer(label, *parts):
        layers.append(dict(label=label, lines=[s for s in parts if s]))

    layer("Mục tiêu", p["goal"], "Lợi thế · " + (p["asset"] or "Chưa xác định"))
    layer(
        "Căn cứ Brain",
        anchor["title"] if anchor else "Chưa chọn",
        cfg.get("boundary"),
        f"{cfg['target']} · {cfg['hours']:g} giờ · {cfg['cap']:g} đ" if anchor else "",
    )
    phase = "choose" if entries else "empty"
    eligible = False
    due = None
    if kind == "case":
        d = item["decision"]
        review = item.get("review") or {}
        why = d["next"][0] if d["next"] else ""
        result = item.get("result")
        outcome = d["outcome_code"]
        layer(
            "Tín hiệu thị trường",
            d["trend"],
            f"{len(d['countries'])} thị trường tham khảo · {d['domains']} miền nguồn · {d['expired']} nguồn ngoài kỳ",
            "Thị trường · " + ", ".join(d["countries"]) if d["countries"] else "",
            "Đối chiếu tại "
            + item["target"]
            + " · "
            + review.get("finding", "Chưa ghi nhận"),
        )
        layer(
            "Cách áp dụng",
            item["mechanism"],
            item["adapt"],
            "Rủi ro · " + item["risk"],
            "Phản biện · " + review.get("counter", "Chưa kiểm tra"),
            "Bằng chứng ngược · " + d["against"][0] if d["against"] else "",
        )
        layer(
            "Phép thử",
            item["method"],
            f"{direction.METRICS[item['metric']]} · {item['baseline']:g} → {item['goal']:g} · tối thiểu {item['minimum']:g} mẫu · {item['days']:g} ngày",
        )
        layer(
            "Kết quả",
            d["state"],
            result.get("lesson") if result else "",
            f"{result['actual']:g} · {result['sample']:g} mẫu · "
            + (
                "Có đối chiếu bài đăng"
                if result.get("post_result")
                else "Chủ dự án nhập"
            )
            if result
            else "",
            why,
        )
        if outcome:
            phase = outcome
            eligible = True
        elif item.get("started"):
            due = item["due"]
            phase = "due" if today >= due else "wait"
        elif review.get("verdict") == "stop":
            phase = "rejected"
        elif not d["ready"]:
            phase = "evidence"
        elif d["against"] or any(s.get("change", 1) <= 0 for s in item["signals"]):
            phase = "counter"
        else:
            phase = "ready"
        if not due and not foresight.same_context(item, cfg, p):
            phase = "context"
            eligible = False
    elif kind == "pairs":
        rows = item["rows"]
        layer("Vấn đề nội bộ", name, "So công việc cùng độ khó và tiêu chuẩn đầu ra.")
        layer(
            "Thay đổi cần kiểm tra",
            "Mỗi đợt chỉ đổi một thao tác. Kiểm tra có tính cả chờ, sửa và thiết lập.",
        )
        layer(
            "Phép đo",
            f"{len(rows)}/5 cặp · {sum(x['quality'] != 'pass' for x in rows)} cặp giảm chất lượng",
            f"Chênh lệch lượt AI · {item['extra_calls']:+d} · chưa đo token",
        )
        layer(
            "Kết quả",
            f"{item['net']:g} phút ròng sau thiết lập · trung vị {item['median']:g} phút/cặp trước thiết lập",
            item["outcome"],
        )
        phase = item["code"]
        eligible = phase != "collect"
        if not item.get("matched"):
            if phase != "quality":
                phase = "context"
            eligible = False
    else:
        layer(
            "Tìm vấn đề",
            "Tìm câu hỏi của khách tại thị trường đích hoặc ghi một việc tốn công.",
        )
        layer(
            "Cách áp dụng",
            "Dùng điều kiện thực tế để tìm lý do cách làm có thể thất bại.",
        )
        layer(
            "Phép thử",
            "Thị trường · đề xuất một hướng mới. Quy trình · đo 5 cặp công việc.",
        )
        layer("Kết quả", "Chọn một đối tượng để xem riêng từng kết quả.")
    net = None if not money else money["revenue"] + money["saved"] - money["cost"]
    totals = layers[-1]["lines"]
    if not money:
        totals.append("Chưa có kỳ đo giá trị được xác nhận cho dự án.")
    else:
        totals.append(
            f"Lũy kế dự án · doanh thu {money['revenue']:,} đ · "
            f"chi phí {money['cost']:,} đ · tránh chi {money['saved']:,} đ."
        )
        if net >= 0 and money["revenue"] < money["cost"]:
            totals.append(
                "Doanh thu chưa bù chi phí. Khoản tránh chi không tạo tiền về. "
                "Kiểm tra dòng tiền trước khi chi thêm."
            )
    if not due:
        guard = None
        if p["state"] in ("hold", "done") or not available:
            guard = "paused"
        elif net is not None and net < 0:
            guard = "cost"
        elif not anchor:
            guard = "setup"
        elif cfg["changed"]:
            guard = "stale"
        if guard:
            phase = guard
            eligible = False
    stamp = foresight.focus_id(
        [p["id"], p["goal"], p["asset"], (anchor or {}).get("id"), cfg["target"]],
        kind,
        [chosen, item.get("revision"), item.get("rows"), phase],
    )
    choices = ["stop", "revise"] if eligible else []
    if eligible and phase in ("hit", "replicate"):
        choices.append("repeat")
    return dict(
        phase=phase,
        step=STEPS[phase],
        layers=layers,
        kind=kind,
        name=name,
        due=due,
        selected=chosen,
        stamp=stamp,
        choices={k: VERDICTS[k] for k in choices},
        options=[
            dict(id=k, kind=v[0], name=v[2])
            for k, v in entries.items()
            if not active or k == active
        ],
        active=active is not None,
    )


def brief(report):
    """Only fixed labels and host-generated values. No private titles, links or notes."""
    return {k: report[k] for k in ("phase", "step", "kind", "due", "active")}
