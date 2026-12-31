"""Offline 1.13.0 -> 1.16.1 -> 1.13.0 test. Argument: trusted checkout 1.13.0."""

from kiem_thu_rnd import Context, pl, Path, sys, types, tempfile
import sqlite3
from contextlib import closing


def main(original, temp):
    pkg = types.ModuleType("prior")
    pkg.__path__ = [str(original / "marketing-hub")]
    sys.modules["prior"] = pkg
    from prior import plugin as old

    assert old.VERSION == "1.13.0" and pl.VERSION == "1.16.1"
    brain = temp / "brain"
    brain.mkdir()
    data = temp / "data"
    data.mkdir()
    a = old.store_mod.Store(data)
    oldrd = old.radar.Radar(a)
    r = oldrd.create(
        dict(name="Original", platform="youtube", sources="@gom"), str(brain)
    )
    ct = old.content_mod.Content(a)
    run, _ = ct.start(dict(product="Bình gốm", sku="X"), str(brain))

    def snapshot(st):
        with closing(sqlite3.connect(st.path)) as c:
            names = [
                t[0]
                for t in c.execute(
                    "select name from sqlite_master where type='table' and name not like 'vh_%'"
                )
            ]
            return {
                n: (
                    c.execute(
                        "select sql from sqlite_master where name=?", (n,)
                    ).fetchone(),
                    c.execute('select * from "' + n + '"').fetchall(),
                )
                for n in names
            }

    before = snapshot(a)
    backup = temp / "backup"
    backup.mkdir()
    with (
        closing(sqlite3.connect(a.path)) as src,
        closing(sqlite3.connect(backup / a.path.name)) as dest,
    ):
        src.backup(dest)
    b = pl.store_mod.Store(data)
    v = pl.value.Value(b, pl.radar.Radar(b))
    token = v.dashboard(str(brain))["scope"]
    p = v.action(
        "vh_create",
        dict(scope=token, name="Project", kind="research", goal="Test"),
        str(brain),
    )["id"]
    for kind, ref in (("radar", r), ("content", run["id"])):
        v.action(
            "vh_source", dict(scope=token, project=p, kind=kind, ref=ref), str(brain)
        )
    assert before == snapshot(b)
    prev = old.store_mod.Store(data)
    assert before == snapshot(prev)
    assert old.content_mod.Content(prev).get(run["id"])["sku"] == "X"
    assert old.radar.Radar(prev).project(str(brain), r)["name"] == "Original"
    assert prev.one("pragma integrity_check")["integrity_check"] == "ok"
    assert len(v.dashboard(str(brain))["refs"]) == 2
    restored = old.store_mod.Store(backup)
    assert snapshot(restored) == before
    print(
        "PASS 1.13 -> 1.16.1 -> 1.13: every existing table unchanged, attached legacy records, backup integrity"
    )


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as f:
        main(Path(sys.argv[1]).resolve(), Path(f))
