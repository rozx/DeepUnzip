"""
The result of a finished entry, for the result view.
已完成条目的结果，供结果视图使用。

Built on the worker thread after `extract_files` has returned, not at the
`RootFinished` event: only then is the rename history reconciled, so a kept
source is listed under the name it has on disk (design D5). The texts and
the rules for locations are those of the console (`render.py`).
"""

import os
from dataclasses import dataclass, field
from typing import Optional, Sequence

from deepunzip.gui import view_model as vm
from deepunzip.gui.updates import password_label
from deepunzip.modules import render
from deepunzip.modules.i18n import t
from deepunzip.modules.work_pool import PoolResult, WorkItem


@dataclass(frozen=True)
class Extracted:
    """What an `ItemOpened` or `SetAssembled` event said: the archive (or the
    primary of the set), the number of files, and the set's volumes."""

    item_id: int
    files: int
    volume_ids: tuple[int, ...] = ()


def failed_result(reason: str) -> vm.ResultView:
    """The result of an entry that was not run, or whose run broke."""
    return vm.ResultView(vm.FAILED, t("gui.result.failed", reason=reason))


def build_result(
    result: PoolResult, recycle_bin: bool, extracted: Sequence[Extracted] = ()
) -> vm.ResultView:
    """The result view of one input root.

    `recycle_bin` is the deletion mode the entry ran with; `extracted` is
    what the run's events reported, in their order, for the lineage.
    """
    rows = tuple(_unresolved_row(result, item) for item in result.unresolved)
    if result.cancelled:
        status, headline = vm.CANCELLED, t("gui.result.cancelled")
    elif rows:
        status = vm.UNRESOLVED
        headline = t("gui.result.unresolved", count=len(rows))
    else:
        status, headline = vm.RESOLVED, t("gui.result.resolved")
    return vm.ResultView(
        status=status,
        headline=headline,
        output_dir=result.output_dir,
        unresolved=rows,
        lineage=_lineage(result, extracted),
        summary=tuple(render.summary_lines(result, recycle_bin)),
        files_written=len(result.output_files),
        sources_removed=len(result.deleted_sources),
        sources_kept=len(result.kept_sources),
        recycle_bin=recycle_bin,
        duplicates_skipped=len(result.duplicates_skipped),
        work_dir_kept=result.work_dir if result.work_dir_kept else "",
    )


# ------------------------------
# Unresolved items
# ------------------------------


def _disk_path(item: WorkItem) -> str:
    """Where a source is now. A kept source that had been uncloaked has its
    disguised name back once the call has returned."""
    if os.path.exists(item.path) or not item.original_name:
        return item.path
    original = os.path.join(os.path.dirname(item.path), item.original_name)
    return original if os.path.exists(original) else item.path


def _unresolved_row(result: PoolResult, item: WorkItem) -> vm.UnresolvedRow:
    if item.output_path:
        # Preserved in the output folder, maybe under a numbered name.
        place, path = vm.PLACE_OUTPUT, item.output_path
        shown = render.output_location(result, item.output_path)
        location = t("gui.place.output", location=shown)
    elif render.was_discarded(result, item):
        place, path = vm.PLACE_DISCARDED, ""
        sources = ", ".join(
            os.path.basename(_disk_path(source)) for source in result.sources_of(item)
        )
        location = t("gui.place.discarded", source=sources)
    elif item.is_source:
        place, path = vm.PLACE_INPUT, _disk_path(item)
        location = t("gui.place.input")
    else:
        place, path = vm.PLACE_WORK_DIR, item.path
        location = t("gui.place.work_dir", path=result.work_dir)
    name = os.path.basename(path) if path else item.name
    reason_text = render.reason_text(item.reason)
    return vm.UnresolvedRow(
        name=name,
        reason=item.reason,
        reason_text=reason_text,
        place=place,
        location=location,
        path=path,
        text=t("tree.unresolved", name=name, reason=reason_text, location=location),
    )


# ------------------------------
# Lineage
# ------------------------------


@dataclass
class _Node:
    item: WorkItem
    record: Extracted
    children: list["_Node"] = field(default_factory=list)


def _note(item: WorkItem) -> str:
    if not item.original_name:
        return ""
    return t("tree.uncloaked", original=item.original_name)


def _volume(result: PoolResult, volume: WorkItem) -> vm.LineageVolume:
    parent: Optional[WorkItem] = None
    if volume.parents and not volume.is_source:
        parent = next((i for i in result.items if i.id == volume.parents[0]), None)
    source = parent.name if parent is not None else t("tree.input")
    label = render.volume_label(volume)
    return vm.LineageVolume(
        label=label,
        source=source,
        original_name=volume.original_name or "",
        text=t("tree.volume", volume=label, source=source),
        note=_note(volume),
    )


def _freeze(result: PoolResult, node: _Node) -> vm.LineageNode:
    item, record = node.item, node.record
    files = render.files_text(record.files)
    password = render.password_text(item.password_ref)
    children = tuple(_freeze(result, child) for child in node.children)
    if not record.volume_ids:
        return vm.LineageNode(
            kind="archive",
            name=item.name,
            files=record.files,
            password=password_label(item.password_ref),
            original_name=item.original_name or "",
            text=t("line.opened", name=item.name, files=files, password=password),
            note=_note(item),
            children=children,
        )
    by_id = {other.id: other for other in result.items}
    volumes = [by_id[i] for i in record.volume_ids if i in by_id]
    name = render.set_name(item)
    return vm.LineageNode(
        kind="set",
        name=name,
        files=record.files,
        password=password_label(item.password_ref),
        original_name="",
        text=t(
            "line.assembled",
            name=name,
            volumes=len(volumes),
            files=files,
            password=password,
        ),
        volumes=tuple(_volume(result, volume) for volume in volumes),
        children=children,
    )


def _lineage(
    result: PoolResult, extracted: Sequence[Extracted]
) -> tuple[vm.LineageNode, ...]:
    """The extracted archives and sets as a tree: what came out of what."""
    by_id = {item.id: item for item in result.items}
    # The node of an archive, and of every volume of a set.
    nodes: dict[int, _Node] = {}
    roots: list[_Node] = []
    for record in extracted:
        item = by_id.get(record.item_id)
        if item is None:
            continue
        node = _Node(item, record)
        parent = next((nodes[p] for p in item.parents if p in nodes), None)
        (parent.children if parent is not None else roots).append(node)
        for item_id in (item.id, *record.volume_ids):
            nodes[item_id] = node
    return tuple(_freeze(result, node) for node in roots)
