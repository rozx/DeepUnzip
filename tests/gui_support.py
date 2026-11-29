"""Helpers shared by the tests of the graphical program's controller.

The controller runs on `InlineThreads`: every engine call happens inside the
`start()` (or `resume()`) call of the test, on the mocked 7-Zip of
test_main.py. A test acts "while the batch runs" from a listener.
"""

import os

from deepunzip.modules import work_pool as wp


def make_root(fake_7z, parent, name, archives=None):
    """A folder with archives the fake 7-Zip can extract.

    `archives` maps an archive name to its files; the default is one archive
    `<name>.7z` holding `<name>.txt`.
    """
    root = parent / name
    root.mkdir(parents=True)
    for archive, files in (archives or {f"{name}.7z": {f"{name}.txt": name}}).items():
        (root / archive).write_bytes(b"dummy")
        fake_7z["contents"][archive] = files
    return root


def states(controller):
    return [
        (os.path.basename(entry.root), entry.state.value)
        for entry in controller.entries
    ]


def when(controller, condition, action):
    """Run `action` once, at the first change after which `condition()` holds."""
    done = []

    def listener(change):
        if not done and condition():
            done.append(True)
            action()

    controller.subscribe(listener)


def entry_of(controller, root):
    return next(e for e in controller.entries if e.root == str(root))


def source_item(item_id, path, **fields):
    return wp.WorkItem(
        id=item_id,
        path=str(path),
        origin=wp.Origin.SOURCE,
        lineage=frozenset({item_id}),
        depth=0,
        rel_base=os.path.dirname(str(path)),
        **fields,
    )


def pool_result(root, items=(), **fields):
    root = str(root)
    return wp.PoolResult(
        root,
        list(items),
        os.path.join(root, "unzipped"),
        os.path.join(root, "temp.deepunzip-test"),
        False,
        **fields,
    )
