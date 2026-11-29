"""Reservations of output names where hard links are not possible."""

import json
import os

from deepunzip.modules import work_pool as wp


def test_an_empty_placeholder_filled_during_the_check_is_not_a_copy(
    monkeypatch, tmp_path
):
    """The placeholder can be filled and its marker removed between the size
    check and the marker check; the decision must see one consistent file."""
    extracted = tmp_path / "a.txt"
    extracted.write_bytes(b"")
    existing = tmp_path / "out.txt"
    existing.write_bytes(b"")

    def filled_meanwhile(destination):
        replacement = tmp_path / "filled.txt"
        replacement.write_bytes(b"content")
        os.replace(replacement, existing)
        return False  # the marker is already gone

    monkeypatch.setattr(wp, "_being_reserved", filled_meanwhile)

    assert wp._same_content(str(extracted), str(existing), {}) is False


def test_a_reservation_marker_name_is_bounded(tmp_path):
    long_name = "a" * 236 + ".txt"  # 240 bytes
    marker = os.path.basename(wp._reservation_marker(str(tmp_path / long_name)))
    assert len(marker.encode("utf-8")) <= 255
    assert marker.startswith(wp.RESERVING_PREFIX)
    other = os.path.basename(wp._reservation_marker(str(tmp_path / "b.txt")))
    assert other != marker


def _no_links(monkeypatch):
    def no_links(*args, **kwargs):
        raise OSError(1, "hard links are not supported here")

    monkeypatch.setattr(wp.sys, "platform", "linux")
    monkeypatch.setattr(wp.os, "link", no_links)


def _write_marker(destination, owner):
    with open(wp._reservation_marker(str(destination)), "w", encoding="utf-8") as f:
        f.write(owner if isinstance(owner, str) else json.dumps(owner))


def test_a_marker_left_by_a_process_that_is_gone_is_cleared(monkeypatch, tmp_path):
    _no_links(monkeypatch)
    destination = tmp_path / "a.txt"
    _write_marker(destination, {"pid": 4242, "host": wp.socket.gethostname()})
    monkeypatch.setattr(wp, "_process_running", lambda pid: False)
    source = tmp_path / "staged"
    source.write_text("content", encoding="utf-8")

    wp._publish(str(source), str(destination))

    assert destination.read_text(encoding="utf-8") == "content"
    assert not os.path.lexists(wp._reservation_marker(str(destination)))


def test_a_stale_marker_does_not_reserve(monkeypatch, tmp_path):
    destination = tmp_path / "a.txt"
    _write_marker(destination, {"pid": 4242, "host": wp.socket.gethostname()})
    monkeypatch.setattr(wp, "_process_running", lambda pid: False)
    assert wp._being_reserved(str(destination)) is False


def test_a_marker_of_a_live_or_unknown_writer_still_reserves(monkeypatch, tmp_path):
    destination = tmp_path / "a.txt"
    monkeypatch.setattr(wp, "_process_running", lambda pid: True)
    _write_marker(destination, {"pid": 4242, "host": wp.socket.gethostname()})
    assert wp._being_reserved(str(destination)) is True
    monkeypatch.setattr(wp, "_process_running", lambda pid: False)
    _write_marker(destination, {"pid": 4242, "host": "another-computer"})
    assert wp._being_reserved(str(destination)) is True
    _write_marker(destination, "not json")
    assert wp._being_reserved(str(destination)) is True
    assert os.path.lexists(wp._reservation_marker(str(destination)))


def test_a_new_marker_names_its_writer(monkeypatch, tmp_path):
    _no_links(monkeypatch)
    destination = tmp_path / "a.txt"
    source = tmp_path / "staged"
    source.write_text("content", encoding="utf-8")
    seen = {}
    real_replace = os.replace

    def replace(src, dst):
        with open(wp._reservation_marker(str(destination)), encoding="utf-8") as f:
            seen.update(json.load(f))
        real_replace(src, dst)

    monkeypatch.setattr(wp.os, "replace", replace)
    wp._publish(str(source), str(destination))

    assert seen == {"pid": os.getpid(), "host": wp.socket.gethostname()}
