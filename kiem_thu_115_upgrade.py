"""Regression test against a trusted checkout of the 1.14.0 release branch."""

from kiem_thu_rnd import pl, Path, sys, types, tempfile, json
from datetime import date


def test(path, root):
    pkg = types.ModuleType("prior14")
    pkg.__path__ = [str(path / "marketing-hub")]
    sys.modules["prior14"] = pkg
    from prior14 import plugin as old

    assert old.VERSION in ("1.14.0", "1.15.0", "1.15.1", "1.15.2", "1.16.0", "1.16.1", "1.17.0", "1.18.0") and pl.VERSION == "1.18.1"
    brain = root / "private"
    brain.mkdir()

    def open_version(module):
        store = module.store_mod.Store(root)
        module.content_mod.Content(store)
        return module.value.Value(store, module.radar.Radar(store))

    v = open_version(old)
    scope = v.dashboard(brain)["scope"]

    def run(op, **b):
        return v.action("vh_" + op, dict(scope=scope, **b), brain)

    p = run(
        "create",
        name="Legacy",
        kind="operations",
        goal="Reduce time",
        asset="Experience",
    )["id"]
    n = run(
        "note",
        project=p,
        kind="asset",
        title="Asset",
        reason="Proof",
        next="Test",
        evidence="Internal",
    )["id"]
    src = [
        dict(s, published=date.today().isoformat()) for s in old.value.direction.SEED
    ]
    item = run(
        "propose",
        project=p,
        anchor=n,
        metric="minutes",
        baseline=15,
        goal=10,
        minimum=5,
        hours=1,
        available=2,
        cost=5,
        cap=8,
        days=5,
        target="VN",
        title="Trial",
        mechanism="Manual",
        method="Compare",
        adapt="Procedure",
        risk="Quality",
        sources=json.dumps(src),
    )["id"]
    run(
        "review",
        project=p,
        case=item,
        revision=1,
        verdict="try",
        finding="Verified",
        counter="Repeat",
    )
    run("start", project=p, case=item, revision=2)
    run("budget", provider="codex", unit="calls", month="2026-12", amount=10)
    prior = run("dashboard", month="2026-12")
    raw = v.st.rows("select * from vh_directions")
    v = open_version(pl)
    now = run("dashboard", month="2026-12")
    if "posts" not in prior:
        assert now.pop("posts") == []
    assert now == prior
    run("profile", project=p, anchor=n, target="VN", boundary="Limit", hours=2, cap=8)
    assert run("outlook", project=p)["snapshot"]["running"]["title"] == "Trial"
    run("feedback", project=p, revision=0, verdict="time")
    run(
        "pair",
        project=p,
        batch="test",
        ref="first",
        before_min=8,
        after_min=3,
        setup=1,
        old_calls=0,
        new_calls=0,
        quality="pass",
    )
    v = open_version(old)
    assert v.st.rows("select * from vh_directions") == raw
    assert run("dashboard", month="2026-12") == prior
    run(
        "note",
        project=p,
        kind="lesson",
        title="Reverted",
        reason="Rollback",
        next="Check",
        evidence="Log",
    )
    v = open_version(pl)
    assert run("outlook", project=p)["snapshot"]["profile"]["boundary"] == "Limit"
    assert run("outlook", project=p)["batches"][0]["net"] == 4
    assert run("outlook", project=p)["snapshot"]["availability"] == "time"
    assert len(run("dashboard")["notes"]) == 2
    assert v.st.one("pragma integrity_check")["integrity_check"] == "ok"
    print(
        f"PASS {old.VERSION} -> {pl.VERSION} -> {old.VERSION} -> {pl.VERSION}, trial, budget, profile, pairs, SQLite integrity"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as tmp:
        test(Path(sys.argv[1]).resolve(), Path(tmp))
