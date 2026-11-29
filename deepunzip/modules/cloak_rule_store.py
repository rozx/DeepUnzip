"""
Where the uncloaking rules come from, and how a user changes them.
伪装文件名规则的来源，以及用户修改规则的方式。

- The built-in rules ship with the program (`deepunzip/config/`) and are
  read-only.
- The user rules file, `cloaked_file_rules.json` in the program folder,
  replaces them when it exists and is valid. It is the complete rule list,
  never a patch on top of the built-ins.
- When the user file cannot be read or is not valid, the built-in rules are
  used and the file is left as it is.

Every function here returns what went wrong as a value and never reports it:
a caller may load, validate, save and test rules while an extraction runs
without writing into that run's output. `main.extract_files` loads the active
rules once per call and turns "invalid user file" into its one warning.

What a valid rule list is: `cloaked_file_detector.validate_rules`.
"""

import errno
import hashlib
import json
import os
from pathlib import Path
from dataclasses import dataclass
from typing import Any, Optional

from send2trash import send2trash  # type: ignore[import-untyped]

from deepunzip.modules import program_folder
from deepunzip.modules.cloaked_file_detector import (
    CloakedFileDetector,
    RuleProblem,
    validate_rule_document,
    validate_rules,
)
from deepunzip.modules.i18n import t
from deepunzip.modules.utils import write_text_atomic

USER_RULES_FILENAME = "cloaked_file_rules.json"

# Top-level key of a saved user file: the fingerprint of the built-in rules of
# the program version that saved it.
BASED_ON_KEY = "based_on_builtin"

SOURCE_BUILTIN = "builtin"
SOURCE_USER = "user"

# What `state()` reports.
STATE_NO_USER_FILE = "no_user_file"
STATE_CURRENT = "current"  # a user file, saved with these built-in rules
STATE_BUILTIN_CHANGED = "builtin_changed"  # a user file from other built-ins
STATE_INVALID = "invalid"  # a user file that is not used

# What `preview_file()` reports.
OUTCOME_RULE = "rule"
OUTCOME_REPAIR = "repair"
OUTCOME_UNCHANGED = "unchanged"
OUTCOME_INVALID = "invalid"  # the rule list itself is not valid

Rule = dict[str, Any]


@dataclass(frozen=True)
class ActiveRules:
    """The rule list an extraction uses, and how it was arrived at."""

    rules: list[Rule]
    source: str  # SOURCE_USER or SOURCE_BUILTIN
    user_path: str
    builtin_path: str
    user_file_exists: bool = False
    # First problem of a user file that is not used (the built-ins are).
    problem: Optional[RuleProblem] = None
    # The user file was saved with other built-in rules than these.
    builtin_changed: bool = False
    # The built-in file itself is unusable; without a user file: no rule.
    builtin_problem: Optional[RuleProblem] = None

    @property
    def state(self) -> str:
        if not self.user_file_exists:
            return STATE_NO_USER_FILE
        if self.source != SOURCE_USER:
            return STATE_INVALID
        return STATE_BUILTIN_CHANGED if self.builtin_changed else STATE_CURRENT


@dataclass(frozen=True)
class SaveResult:
    """`saved`, or why not: `problems` of the list, or a write `error`."""

    saved: bool
    path: str
    problems: tuple[RuleProblem, ...] = ()
    error: Optional[str] = None

    def message(self) -> str:
        """Why the list was not saved, in the current language."""
        if self.problems:
            return t("rules.save_invalid", problem=self.problems[0].message())
        if self.error is not None:
            return t("rules.save_failed", path=self.path, error=self.error)
        return ""


@dataclass(frozen=True)
class ResetResult:
    """`ok` is False only when the user file exists and could not be removed;
    `removed` says whether there was a file to remove."""

    ok: bool
    removed: bool
    path: str
    error: Optional[str] = None

    def message(self) -> str:
        """Why the reset failed, in the current language."""
        if self.error is None:
            return ""
        return t("rules.reset_failed", path=self.path, error=self.error)


@dataclass(frozen=True)
class FilePreview:
    """What a rule list would do with one file.

    `outcome` is OUTCOME_RULE (renamed by the rule named in `rule`),
    OUTCOME_REPAIR (renamed by the name repair, by no rule), OUTCOME_UNCHANGED,
    or OUTCOME_INVALID (the list has `problems` and was not run). `new_name`
    is the target before collision handling.
    """

    outcome: str
    new_name: Optional[str] = None
    rule: Optional[str] = None
    problems: tuple[RuleProblem, ...] = ()


# ---------- reading ----------


def builtin_rules_path() -> str:
    """The rules shipped with the program (bundled into a release package)."""
    package = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(package, "config", USER_RULES_FILENAME)


def user_rules_path() -> str:
    """The user rules file: in the program folder, next to `passwords.txt`."""
    return str(program_folder.program_folder() / USER_RULES_FILENAME)


@dataclass(frozen=True)
class _Document:
    exists: bool
    content: Optional[dict[str, Any]]  # the JSON object, when there is one
    problems: tuple[RuleProblem, ...]

    @property
    def rules(self) -> list[Rule]:
        """The rule list of a valid document."""
        assert self.content is not None and not self.problems
        rules: list[Rule] = self.content["rules"]
        return rules


def _read(path: str) -> _Document:
    """Read and validate a rules file. UTF-8, with or without a byte order mark."""
    try:
        with open(path, "r", encoding="utf-8-sig") as handle:
            text = handle.read()
    except FileNotFoundError:
        return _Document(False, None, ())
    except (OSError, UnicodeError) as exc:
        return _Document(True, None, (RuleProblem("unreadable", detail=str(exc)),))
    try:
        content = json.loads(text)
    except ValueError as exc:
        return _Document(True, None, (RuleProblem("not_json", detail=str(exc)),))
    problems = tuple(validate_rule_document(content))
    return _Document(True, content if isinstance(content, dict) else None, problems)


def _fingerprint(rules: list[Rule]) -> str:
    """Identify a rule set by content, not by how its file is written."""
    canonical = json.dumps(
        rules, sort_keys=True, ensure_ascii=True, separators=(",", ":")
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def _builtin(document: _Document) -> list[Rule]:
    return [] if document.problems or not document.exists else document.rules


def builtin_rules() -> list[Rule]:
    """The built-in rule list, read anew: a copy an editor may start from."""
    return _builtin(_read(builtin_rules_path()))


def builtin_fingerprint() -> str:
    """Identifies the built-in rule set of this program version."""
    return _fingerprint(_builtin(_read(builtin_rules_path())))


def load_active() -> ActiveRules:
    """Read the user rules file once and say which rules are in effect."""
    builtin_path, user_path = builtin_rules_path(), user_rules_path()
    builtin = _read(builtin_path)
    builtin_problem = builtin.problems[0] if builtin.problems else None
    if not builtin.exists:
        builtin_problem = RuleProblem("unreadable", detail=os.strerror(errno.ENOENT))
    builtin_list = _builtin(builtin)

    user = _read(user_path)
    if not user.exists or user.problems:
        return ActiveRules(
            rules=builtin_list,
            source=SOURCE_BUILTIN,
            user_path=user_path,
            builtin_path=builtin_path,
            user_file_exists=user.exists,
            problem=user.problems[0] if user.problems else None,
            builtin_problem=builtin_problem,
        )
    assert user.content is not None
    based_on = user.content.get(BASED_ON_KEY)
    return ActiveRules(
        rules=user.rules,
        source=SOURCE_USER,
        user_path=user_path,
        builtin_path=builtin_path,
        user_file_exists=True,
        # A file written by hand records nothing; it is not called outdated.
        builtin_changed=(
            isinstance(based_on, str) and based_on != _fingerprint(builtin_list)
        ),
    )


def state() -> str:
    """STATE_NO_USER_FILE, STATE_CURRENT, STATE_BUILTIN_CHANGED or STATE_INVALID."""
    return load_active().state


def create_detector(active: Optional[ActiveRules] = None) -> CloakedFileDetector:
    """A detector for the active rules (loaded now unless given)."""
    if active is None:
        active = load_active()
    return CloakedFileDetector.from_rules(active.rules)


# ---------- changing ----------


def validate(rules: object) -> list[RuleProblem]:
    """Every problem of a rule list; empty when the list can be saved."""
    return validate_rules(rules)


def save(rules: list[Rule]) -> SaveResult:
    """Make `rules` the user rules file, if the list is valid.

    The file is replaced in one step, so a run that starts now reads the old
    list or the new one. Top-level keys of the existing file that the program
    does not know are kept, and the file records the built-in rules of this
    version. On any failure the rules in effect stay as they were.
    """
    path = user_rules_path()
    problems = validate_rules(rules)
    if problems:
        return SaveResult(False, path, problems=tuple(problems))
    existing = _read(path).content
    document: dict[str, Any] = dict(existing) if existing is not None else {}
    document[BASED_ON_KEY] = builtin_fingerprint()
    document["rules"] = rules
    try:
        text = json.dumps(document, ensure_ascii=False, indent="\t") + "\n"
        # The first save creates the folder of the user's files.
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        write_text_atomic(path, text)
    except (OSError, TypeError, ValueError) as exc:
        return SaveResult(False, path, error=str(exc))
    return SaveResult(True, path)


def reset(use_recycle_bin: bool = True) -> ResetResult:
    """Restore the built-in rules by removing the user rules file."""
    path = user_rules_path()
    if not os.path.lexists(path):
        return ResetResult(True, False, path)
    try:
        if use_recycle_bin:
            send2trash(path)
        else:
            os.remove(path)
    except OSError as exc:
        return ResetResult(False, False, path, error=str(exc))
    return ResetResult(True, True, path)


# ---------- trying ----------


def preview_file(path: str, rules: Optional[list[Rule]] = None) -> FilePreview:
    """What `rules` (the active rules unless given) would do with `path`.

    Everything that decides a rename takes part, so the file's content is
    read when the signature gate needs it. Nothing is renamed or changed.
    """
    if rules is None:
        rules = load_active().rules
    problems = validate_rules(rules)
    if problems:
        return FilePreview(OUTCOME_INVALID, problems=tuple(problems))
    decision = CloakedFileDetector.from_rules(rules).explain(path)
    if decision.new_path is None:
        return FilePreview(OUTCOME_UNCHANGED)
    new_name = os.path.basename(decision.new_path)
    if decision.repaired:
        return FilePreview(OUTCOME_REPAIR, new_name)
    return FilePreview(OUTCOME_RULE, new_name, decision.rule)
