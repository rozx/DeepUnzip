"""
Command line interface.
命令行界面。

`run` drives one CLI invocation: it picks the renderer (terminal view, plain
lines or --json), reports fatal errors as events, and returns the exit code:
0 when everything is resolved, 1 when something is unresolved, 2 on a fatal
or usage error. User-facing text comes from `modules/i18n.py`.
"""

import os
import platform
import sys
import time
from dataclasses import dataclass
from typing import Annotated, Callable, List, Mapping, Optional, TextIO

import typer

from . import __version__
from .modules import (
    archive_utils,
    cloak_rule_store,
    events,
    file_utils,
    output_location,
    password_util,
    work_pool,
)
from .classes.PasswordBook import PasswordBook, PasswordBooks
from .modules.i18n import t
from .modules.pool_engine import SevenZipEngine
from .modules.rename_history import KIND_RELOCATION, RelocationLog, RenameHistory
from .modules.render import create_renderer
from .modules.run_control import RunControl

EXIT_OK = 0
EXIT_UNRESOLVED = 1
EXIT_FATAL = 2
RECOVERY_LIST_LIMIT = 10

app = typer.Typer(help=t("cli.help"))


# ------------------------------
# Prompts
# ------------------------------


def _windows_console(stream: TextIO) -> bool:
    """True unless the stream is provably not a console (e.g. `< NUL`)."""
    try:
        import ctypes
        import msvcrt

        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = ctypes.c_uint32()
        kernel32 = getattr(ctypes, "windll").kernel32
        return bool(kernel32.GetConsoleMode(handle, ctypes.byref(mode)))
    except (AttributeError, ImportError, OSError, ValueError):
        return True  # no real handle (test doubles): trust isatty()


def _stdin_is_terminal() -> bool:
    stream = sys.stdin
    if stream is None or not stream.isatty():
        return False
    # Windows reports the NUL device as a TTY; only a console can answer.
    return sys.platform != "win32" or _windows_console(stream)


def _ask(prompt: str, strip: bool = True) -> Optional[str]:
    """Read one answer; end of input or Ctrl+C means "take the default"."""
    try:
        answer = input(prompt)
    except (EOFError, KeyboardInterrupt):
        sys.stdout.write("\n")  # end the unanswered prompt line
        return None
    return answer.strip() if strip else answer


def _prompt_for_password(archive_path: str) -> work_pool.PromptAnswer:
    """Ask what to do with an archive whose password is unknown.

    Returns the typed password, None to skip this archive, or SKIP_ALL to skip
    every further prompt. End of input means skip.
    """
    events.notice("warning", "prompt.title", name=os.path.basename(archive_path))
    events.notice("info", "prompt.choices")
    while True:
        choice = _ask(t("prompt.choose"))
        if choice is None or choice in ("", "2"):
            return None
        if choice == "3":
            return work_pool.SKIP_ALL
        if choice == "1":
            return _ask(t("prompt.password"), strip=False)
        events.notice("warning", "prompt.invalid")


@dataclass(frozen=True)
class RecoveryQuestion:
    """What the interrupted-run question is about.

    `restored` is how many moved source volumes were put back without asking.
    `renames` are the pending renames as (current path, original path), in
    the order they were recorded. `other_root` is the folder the history was
    written for when that is not `root` (the folder was moved or renamed).
    """

    root: str
    restored: int
    renames: tuple[tuple[str, str], ...]
    other_root: Optional[str] = None


# Answers the interrupted-run question: True reverts the renames, False
# keeps the current names (the default).
RecoveryAsk = Callable[[RecoveryQuestion], bool]


def recovery_path(path: str, root: str) -> str:
    """A pending rename's path as the question shows it: inside `root`
    (recovery keeps only those), so relative to it."""
    return os.path.relpath(path, root)


def _console_recovery_question(interactive: bool) -> RecoveryAsk:
    """The command line's question: list the renames, then read stdin.

    Without a terminal the list is still printed and the answer is "keep".
    """

    def ask(question: RecoveryQuestion) -> bool:
        events.notice("warning", "recovery.pending", count=len(question.renames))
        if question.other_root is not None:
            events.notice("warning", "recovery.other_root", root=question.other_root)
        for renamed, original in question.renames[:RECOVERY_LIST_LIMIT]:
            events.notice(
                "info",
                "recovery.entry",
                renamed=recovery_path(renamed, question.root),
                original=recovery_path(original, question.root),
            )
        if len(question.renames) > RECOVERY_LIST_LIMIT:
            more = len(question.renames) - RECOVERY_LIST_LIMIT
            events.notice("info", "recovery.more", count=more)
        choice = _ask(t("recovery.ask")) if interactive else None
        return (choice or "").lower() in ("y", "yes")

    return ask


def _maybe_recover_pending_renames(
    input_root: str, interactive: bool = True, ask: Optional[RecoveryAsk] = None
) -> list[dict]:
    """Recover what an interrupted run left in `input_root`.

    Leftover work directories are reported. Source volumes that were moved
    for multipart assembly are restored without asking; uncloak renames are
    only reverted if `ask` says so. `ask` gets the question's data and is
    only called when renames are pending. Without one the command line's
    question is used: it lists the renames and reads stdin when
    `interactive` (default, and non-interactive: keep the names). A caller's
    own `ask` is used whether or not the run is interactive.

    Returns the relocation entries that could not be restored, so the caller
    can carry them into this run's history instead of losing them.
    """
    for leftover in work_pool.leftover_work_dirs(input_root):
        if work_pool.work_dir_in_use(leftover):
            events.notice("warning", "recovery.work_dir_in_use", path=leftover)
        else:
            events.notice("warning", "recovery.work_dir", path=leftover)

    pending = RenameHistory.load_pending(input_root)
    if pending is None:
        return []
    # Nothing outside the input root is renamed or moved back.
    pending.confine_to_root()
    if not pending.has_entries():
        pending.delete_file()
        return []

    restored = pending.restore_relocations()
    if restored:
        events.notice("info", "recovery.restored", count=restored)
    stranded = [e for e in pending.entries if e.get("kind") == KIND_RELOCATION]
    if not pending.uncloak_entries():
        pending.delete_file()
        return stranded

    if ask is None:
        ask = _console_recovery_question(interactive)
    question = RecoveryQuestion(
        root=input_root,
        restored=restored,
        renames=tuple((e["renamed"], e["original"]) for e in pending.entries),
        other_root=(
            None if pending.root_matches(input_root) else pending.recorded_root
        ),
    )
    if not ask(question):
        events.notice("info", "recovery.skipped")
        return stranded

    total = 0
    for group_key in pending.bound_group_keys():
        count, _ = pending.revert_group(group_key)
        total += count
    unbound_count, _ = pending.revert_unbound()
    total += unbound_count
    pending.delete_file()
    events.notice("info", "recovery.reverted", count=total)
    return [e for e in pending.entries if e.get("kind") == KIND_RELOCATION]


def _ask_for_user_input_and_exit(exit_code: int = 0, json_mode: bool = False) -> None:
    """Exit; a frozen Windows program in a terminal waits for Enter first."""
    if (
        not json_mode
        and getattr(sys, "frozen", False)
        and platform.system() == "Windows"
        and _stdin_is_terminal()
        and sys.stdout is not None
        and sys.stdout.isatty()
    ):
        try:
            input(t("cli.pause"))
        except (EOFError, KeyboardInterrupt):
            pass
    sys.exit(exit_code)


# ------------------------------
# Commands
# ------------------------------


def _version_text() -> str:
    return t("version", product=t("product"), version=__version__)


def _sanitize_cli_paths(paths: List[str]) -> List[str]:
    """Drop dash-prefixed tokens that are not existing paths.

    Such tokens are mistyped/misplaced options, never real input paths.
    """
    kept: List[str] = []
    for token in paths:
        if token.startswith("-") and not os.path.exists(token):
            typer.echo(t("cli.unknown_option", token=token), err=True)
            continue
        kept.append(token)
    return kept


# Options must be accepted after paths too (drag-and-drop puts paths first).
@app.callback(
    invoke_without_command=True,
    context_settings={"allow_interspersed_args": True},
)
def main_callback(
    ctx: typer.Context,
    paths: Annotated[
        Optional[List[str]],
        typer.Argument(help=t("cli.paths"), show_default=False),
    ] = None,
    version: bool = typer.Option(False, "--version", "-v", help=t("cli.version")),
    permanent_delete: bool = typer.Option(
        False, "--permanent-delete", "-pd", help=t("cli.permanent_delete")
    ),
    json_mode: bool = typer.Option(False, "--json", help=t("cli.json")),
    # Long form only: a short -o would turn a mistyped `-old.zip` into an option.
    output: Optional[str] = typer.Option(
        None, "--output", metavar="DIR", help=t("cli.output"), show_default=False
    ),
) -> None:
    if version:
        typer.echo(_version_text())
        _ask_for_user_input_and_exit(EXIT_OK, json_mode)
        return

    if ctx.invoked_subcommand is not None:
        return
    # The variadic `paths` argument swallows subcommand names, so dispatch
    # `version` here unless it names a real file/folder.
    if paths == ["version"] and not os.path.exists("version"):
        version_command()
        return
    paths = _sanitize_cli_paths(paths or [])
    if not paths and not json_mode:
        typer.echo(ctx.get_help())
        _ask_for_user_input_and_exit(EXIT_OK)
        return
    code = run(
        paths,
        use_recycle_bin=not permanent_delete,
        json_mode=json_mode,
        output=output,
    )
    _ask_for_user_input_and_exit(code, json_mode)


@app.command("version", help=t("cli.version_command"))
def version_command() -> None:
    typer.echo(_version_text())
    _ask_for_user_input_and_exit()


# ------------------------------
# Run
# ------------------------------


def _output_dirs(
    roots: list[tuple[str, list[str]]], output: Optional[str]
) -> Optional[dict[str, str]]:
    """Give the `--output` folder to the run's one input root.

    Raises OutputRefused when the run has several roots (one folder cannot be
    the output of several roots without mixing their files) or when the
    folder cannot be used.
    """
    if output is None:
        return None
    if len(roots) != 1:
        raise output_location.OutputRefused(output_location.MULTIPLE_ROOTS, output)
    output_dirs = {path: output for _root, paths in roots for path in paths}
    output_location.resolve_output_dirs(roots, output_dirs)
    return output_dirs


def run(
    paths: List[str],
    use_recycle_bin: bool = True,
    json_mode: bool = False,
    output: Optional[str] = None,
) -> int:
    """Extract `paths` with the renderer for this terminal; return the exit code.

    `output` is the folder of `--output`: where the one input root's files go
    instead of `<root>/unzipped/`.
    """
    interactive = not json_mode and _stdin_is_terminal()
    renderer = create_renderer(json_mode, recycle_bin=use_recycle_bin)
    events.set_sink(renderer)
    started = time.monotonic()
    results: list[work_pool.PoolResult] = []
    code = EXIT_FATAL
    try:
        existing = [path for path in paths if os.path.exists(path)]
        roots = work_pool.group_input_roots(existing)
        events.emit(events.RunStarted(__version__, tuple(r for r, _ in roots)))
        for path in paths:
            if existing and path not in existing:
                events.notice("warning", "notice.missing_path", path=path)
        try:
            if not existing:
                events.emit(
                    events.RunFailed(
                        "no_input", t("error.no_input", paths=", ".join(paths))
                    )
                )
            else:
                # The output folder, then the engine, are checked before
                # anything touches the inputs.
                output_dirs = _output_dirs(roots, output)
                archive_utils.resolve_seven_zip_path()
                results = extract_files(
                    existing, use_recycle_bin, interactive, output_dirs=output_dirs
                )
                unresolved = any(result.unresolved for result in results)
                code = EXIT_UNRESOLVED if unresolved else EXIT_OK
        except output_location.OutputRefused as refused:
            detail = t(f"error.{refused.code}", **refused.params)
            events.emit(events.RunFailed(refused.code, detail))
        except archive_utils.SevenZipNotFoundError as exc:
            events.emit(
                events.RunFailed("engine_missing", t("error.engine", detail=exc))
            )
        except KeyboardInterrupt:
            events.emit(events.RunFailed("cancelled", t("error.cancelled")))
        except Exception as exc:  # reported as an event, then exit code 2
            events.emit(
                events.RunFailed("unexpected", t("error.unexpected", detail=exc))
            )
        events.emit(
            events.RunFinished(tuple(results), code, time.monotonic() - started)
        )
    finally:
        renderer.close()
        events.set_sink(None)
    return code


def _reconcile_history(history: RenameHistory, result: work_pool.PoolResult) -> None:
    """Forget renames of deleted sources; put kept sources' names back."""
    history.clear_many(list(result.deleted_sources))
    count, _sample = history.revert_unbound()
    if count:
        events.notice("info", "history.reverted", count=count)
    history.finalize()


def _is_within(path: str, folder: str) -> bool:
    path, folder = (os.path.normcase(os.path.abspath(p)) for p in (path, folder))
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def _remove_leftover_work_dirs(
    leftovers: list[str],
    result: work_pool.PoolResult,
    history: RenameHistory,
    remove: Callable[[str], bool],
    use_recycle_bin: bool,
) -> None:
    """Remove work directories of interrupted runs once this run removed its own.

    This run extracted the root's sources again, so what an interrupted run
    left behind is redundant. A leftover is kept while a rename-history entry
    still points into it (a source volume that could not be moved home) or
    while the run that owns it is still going, and all are kept when this run
    had to keep its own work directory or was cancelled (a cancelled run did
    not extract everything again).
    """
    if result.work_dir_kept or result.cancelled:
        return
    held = [entry["renamed"] for entry in history.entries]
    key = (
        "recovery.work_dir_recycled" if use_recycle_bin else "recovery.work_dir_deleted"
    )
    for folder in leftovers:
        if any(_is_within(path, folder) for path in held):
            continue
        if work_pool.work_dir_in_use(folder):
            continue
        if remove(folder):
            events.notice("info", key, path=folder)


def _save_passwords(book: PasswordBook) -> None:
    """Save the changed files of a root's books and say what happened."""
    for file in book.files():
        if not file.has_unsaved_changes():
            continue
        try:
            report = file.save()
        except OSError as exc:
            events.notice(
                "warning", "summary.passwords_failed", path=file.path, error=exc
            )
            continue
        events.notice("info", "summary.passwords_saved", path=file.path)
        if report is not None and report.backup is not None:
            events.notice("info", "notice.passwords_backup", path=report.backup)
    if book.folder_unavailable is not None and book.unsaved_folder_passwords():
        events.notice(
            "warning", "summary.folder_book_linked_out", path=book.folder_unavailable
        )


def _report_rules(active: cloak_rule_store.ActiveRules) -> None:
    """Say, once per call, that the user's uncloaking rules are not used, or
    that the built-in rules have changed since they were saved."""
    if active.builtin_problem is not None:
        events.notice(
            "warning",
            "notice.rules_failed",
            path=active.builtin_path,
            error=active.builtin_problem.message(),
        )
    if active.problem is not None:
        events.notice(
            "warning",
            "notice.rules_invalid",
            path=active.user_path,
            problem=active.problem.message(),
        )
    elif active.builtin_changed:
        events.notice("info", "notice.rules_builtin_changed", path=active.user_path)


def _root_may_start(control: Optional[RunControl], root: str) -> bool:
    """The pause and cancel point before an input root.

    Waits while the run is paused (the root before it is finalized by then);
    False once the run is cancelled: `root` is then not touched at all.
    """
    if control is None:
        return True
    if control.wait_if_paused(lambda: events.emit(events.RunPaused(root))):
        if not control.cancelled:
            events.emit(events.RunResumed(root))
    return not control.cancelled


def extract_files(
    paths: List[str],
    use_recycle_bin: bool = True,
    interactive: bool = True,
    books: Optional[PasswordBooks] = None,
    save_destination: Optional[Callable[[], str]] = None,
    output_dirs: Optional[Mapping[str, str]] = None,
    control: Optional[RunControl] = None,
    prompt: Optional[Callable[[str], work_pool.PromptAnswer]] = None,
    recover: Optional[RecoveryAsk] = None,
    on_root_books: Optional[Callable[[str, PasswordBook], None]] = None,
) -> list[work_pool.PoolResult]:
    """Run one work pool per input root; return the results in root order.

    Each root is tried with the global password book and its own folder book.
    A caller may pass the `books` it holds, to share them with the run, and
    `save_destination`, which says where a typed password that worked is
    saved: "global" (the default), "folder" (the root's own book) or "run"
    (tried for the rest of the run, saved to no book).

    `output_dirs` maps an input path, as given in `paths`, to the output
    folder chosen for the root that path belongs to; a root without one
    writes to `<root>/unzipped/`. Every chosen folder is checked before any
    root is touched: `output_location.OutputRefused` says why one is refused.

    With a `control` (`modules/run_control.py`) the caller can pause the run
    between two archives and cancel it. A cancelled root is still finalized
    and its result says `cancelled`; roots that have not started are not
    started, so the list can be shorter than the roots. A control is used for
    one call only.

    `prompt` asks for the password of one archive; the default reads stdin
    when `interactive`. A caller's own prompt is used whether or not stdin is
    interactive, and a caller that cancels must also end the prompt it is
    showing (by returning None): the answer is then not tried.

    `on_root_books(root, view)` is told the password books each root runs
    with, as soon as the root starts.

    `recover` answers the interrupted-run question of a root (see
    `RecoveryQuestion`); the default lists the pending renames and reads
    stdin when `interactive`. A caller's own `recover` is used whether or
    not stdin is interactive, so with `prompt` and `recover` nothing reads
    stdin.
    """
    chosen_output = output_location.resolve_output_dirs(
        work_pool.group_input_roots(paths), output_dirs or {}
    )
    if books is None:
        books = password_util.open_books()
    # One rule set for the whole call: the user rules file is read once, and
    # the sibling preview in read_dir uses the detector that renames.
    active_rules = cloak_rule_store.load_active()
    _report_rules(active_rules)
    detector = file_utils.create_cloaked_detector(active_rules)
    results: list[work_pool.PoolResult] = []
    if prompt is None and interactive:
        prompt = _prompt_for_password

    for index, (root, root_paths) in enumerate(
        work_pool.group_input_roots(paths), start=1
    ):
        if not _root_may_start(control, root):
            break
        events.emit(events.RootStarted(index, root))
        password_book = books.for_root(root)
        if on_root_books is not None:
            # The view this root runs with, fixed now: a prompt asked later
            # must describe it, not what the disk says by then.
            on_root_books(root, password_book)

        def save_books(book: PasswordBook = password_book) -> None:
            _save_passwords(book)

        def password_growth(book: PasswordBook = password_book) -> int:
            return book.growth

        # A password that worked is saved at once, so an interruption cannot
        # lose it.
        engine = SevenZipEngine(
            password_book,
            emit=events.emit,
            on_learn=save_books,
            save_destination=save_destination,
            control=control,
        )
        leftovers = work_pool.leftover_work_dirs(root)
        stranded = _maybe_recover_pending_renames(root, interactive, recover)

        history = RenameHistory(root)
        for entry in stranded:
            # Retried by _reconcile_history once this run finishes.
            history.record(entry["original"], entry["renamed"], kind=KIND_RELOCATION)
        sources = file_utils.read_dir(
            root_paths, output_dir=chosen_output.get(root), detector=detector
        )

        def uncloak(
            path: str, is_source: bool, history: RenameHistory = history
        ) -> str:
            return detector.uncloak_file(path, history=history if is_source else None)

        def remove(path: str) -> bool:
            return file_utils.safe_remove(
                path,
                use_recycle_bin=use_recycle_bin,
                error_callback=lambda detail: events.notice(
                    "warning", "notice.remove_failed", detail=detail
                ),
            )

        pool = work_pool.WorkPool(
            root,
            sources,
            engine,
            prompt=prompt,
            uncloak=uncloak,
            remove=remove,
            output_dir=chosen_output.get(root),
            relocations=RelocationLog(history),
            emit=events.emit,
            password_growth=password_growth,
            control=control,
        )
        result = pool.run()
        _reconcile_history(history, result)
        _remove_leftover_work_dirs(leftovers, result, history, remove, use_recycle_bin)
        results.append(result)
        _save_passwords(password_book)

    return results


def cli() -> None:
    """Command line entry point."""
    app()


def main() -> None:
    """Application entry point."""
    try:
        cli()
    except KeyboardInterrupt:
        typer.echo(t("error.cancelled"), err=True)
        _ask_for_user_input_and_exit(EXIT_FATAL)


if __name__ == "__main__":
    main()
