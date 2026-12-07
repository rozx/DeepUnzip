"""The work pool is split over several modules; `work_pool` still offers every
name its callers use, as the very same objects."""

import pytest

from deepunzip.modules import (
    output_move,
    pool_assembly,
    pool_types,
    work_dirs,
    work_pool,
)

REEXPORTED = {
    pool_types: [
        "CANCELLED",
        "UNUSED_VOLUME",
        "Origin",
        "Kind",
        "State",
        "PasswordRef",
        "Outcome",
        "Engine",
        "RelocationLog",
        "MemoryRelocationLog",
        "SKIP_ALL",
        "PromptAnswer",
        "WorkItem",
        "PoolResult",
    ],
    work_dirs: [
        "group_input_roots",
        "leftover_work_dirs",
        "OWNER_FILE",
        "mark_work_dir",
        "work_dir_in_use",
        "live_work_dir_overlapping",
    ],
    output_move: ["PARTIAL_PREFIX", "move_file"],
}


@pytest.mark.parametrize(
    "module, name",
    [(module, name) for module, names in REEXPORTED.items() for name in names],
)
def test_work_pool_reexports(module, name):
    assert getattr(work_pool, name) is getattr(module, name)


def test_work_pool_assembles_sets_through_the_mixin():
    assert issubclass(work_pool.WorkPool, pool_assembly.SetAssembly)
    assert "_try_volumes" not in vars(work_pool.WorkPool)
