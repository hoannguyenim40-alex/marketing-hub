"""python kiem_thu_nang_cap.py PATH_TO_ORIGINAL_REPOSITORY (trusted 1.12.0 only)."""

from kiem_thu_rnd import pl, Path, sys, types, item, tempfile
import sqlite3


def main(original, temp):
    pkg = types.ModuleType("prior")
    pkg.__path__ = [str(original / "marketing-hub")]
    sys.modules["prior"] = pkg
    from prior import plugin as old

    assert old.VERSION == "1.12.0", old.VERSION
    a = old.store_mod.Store(temp)
    c = old.content_mod.Content(a)
    r, _ = c.start(dict(product="Bình gốm", variant="đỏ", sku="G1", spec="Cao 20cm"), "project")
    a.put("settings", {"daily": 17, "brain": "project"})
    j = a.add_job(
        dict(
            platform="facebook",
            source="test",
            url="https://www.facebook.com/test",
            kind="viral",
            origin="test",
            brain="",
        )
    )
    x = old._clean_item(item(12345, likes=14))
    old.store_mod.annotate_lift([x], False)
    idx = a.save_item(x, j)
    a.observe([x], "old", "list", a.one("select * from jobs where id=?", (j,)))
    a.run(
        "insert into content_results(run,version,direction,hook,url,noted,views) values(?,?,?,?,?,?,?)",
        (r["id"], 1, "D", "H", "https://example.org", 1, 15),
    )
    backup = temp / "backup"
    backup.mkdir()
    with sqlite3.connect(a.path) as source, sqlite3.connect(backup / a.path.name) as target:
        source.backup(target)
    b = pl.store_mod.Store(temp)
    updated = pl.content_mod.Content(b)
    radar = pl.radar.Radar(b)
    assert updated.get(r["id"])["variant"] == "đỏ" and b.settings()["daily"] == 17
    assert updated.view(updated.get(r["id"]))["results"][0]["period"] is None
    assert not updated.lessons(updated.get(r["id"]))
    x = pl._clean_item(item(12345, likes=18))
    pl.store_mod.annotate_lift([x], False)
    assert b.save_item(x, j) == idx
    assert len(b.rows("select * from items")) == 1
    assert b.one("select likes from observations")["likes"] == 14
    radar.create(dict(name="Test", platform="youtube", sources="@gom"), "project")
    for folder, likes in [(temp, 18), (backup, 14)]:
        prev = old.store_mod.Store(folder)
        assert prev.one("select likes from items")["likes"] == likes
        assert old.content_mod.Content(prev).get(r["id"])["product"] == "Bình gốm"
        y = old._clean_item(item(12346, likes=22))
        old.store_mod.annotate_lift([y], False)
        prev.save_item(y, j)
        assert len(prev.rows("select * from items")) == 2
        assert prev.one("pragma integrity_check")["integrity_check"] == "ok"
    assert len(pl.radar.Radar(pl.store_mod.Store(temp)).projects("project")) == 1
    print("PASS 1.12 -> 1.13 -> 1.12 SQLite read/write, backup restore, re-open")


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as f:
        main(Path(sys.argv[1]), Path(f))
