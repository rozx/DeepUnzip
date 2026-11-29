"""
The Rename rules page of the graphical program: every decision, no toolkit.
图形界面“改名规则”页：所有决定都在这里，不依赖图形工具包。

`RuleEditor` holds a working copy of the uncloaking rules. The page's views
call its methods for what the user does and render `view()`; `subscribe`
tells them that something changed. Edits change only the working copy; `save`
writes the whole list through `cloak_rule_store`, which is used as it is: it
returns problems as values and reports nothing, so everything here may run
while an extraction does.

The working copy keeps the rules in the order of the file, each with an
identity of its own that is never written into the rule, so a problem the
store reports by position finds its rule. Only the list that is shown is
sorted. A rule is the JSON object the store read: keys the editor does not
know stay in it and are written back.

"Try a file" runs through `Background`, so the toolkit layer can run it off
the interface thread; `InlineBackground` runs it on the calling thread (the
tests). See openspec/changes/archive/2026-11-29-add-gui-rule-editor/design.md.
"""

import copy
import os
from dataclasses import dataclass
from typing import Any, Callable, Optional, Protocol, Sequence

from deepunzip.modules import cloak_rule_store as store
from deepunzip.modules.cloaked_file_detector import MATCHING_TYPES, RuleProblem
from deepunzip.modules.i18n import t

Rule = dict[str, Any]

# What "try a file" answered: the store's outcomes, and "it could not be tried".
OUTCOME_RULE = store.OUTCOME_RULE
OUTCOME_REPAIR = store.OUTCOME_REPAIR
OUTCOME_UNCHANGED = store.OUTCOME_UNCHANGED
OUTCOME_INVALID = store.OUTCOME_INVALID
OUTCOME_FAILED = "failed"

# The question the page waits for an answer to.
QUESTION_RESTORE = "restore"
QUESTION_LEAVE = "leave"

# The fields that are edited as text.
TEXT_FIELDS = ("name", "priority", "type", "filename_pattern", "ext_pattern")

# A rule whose patterns name none of these is broad (design D9).
ARCHIVE_WORDS = ("7z", "rar", "zip")

# A new rule: valid, switched off, and tried before every other rule.
NEW_RULE_NAME = "new_rule"
NEW_RULE_PRIORITY = 100
NEW_RULE_STEP = 10
NEW_RULE_FILENAME_PATTERN = r"^(.+)\.7z$"
NEW_RULE_EXT_PATTERN = r"^(\d{3}).+$"


class Background(Protocol):
    """Runs `job` away from the interface thread and hands what it returned
    to `done` on the interface thread."""

    def run(self, job: Callable[[], Any], done: Callable[[Any], None]) -> None:
        ...


class InlineBackground:
    """Everything on the calling thread: for tests."""

    def run(self, job: Callable[[], Any], done: Callable[[Any], None]) -> None:
        done(job())


# ------------------------------
# The view model
# ------------------------------


@dataclass(frozen=True)
class RuleRow:
    """One rule in the list."""

    id: int
    name: str
    type: str
    priority: str
    enabled: bool
    # "7z · priority 100"
    detail: str
    selected: bool
    # The rule has a problem that keeps the list from being saved.
    invalid: bool


@dataclass(frozen=True)
class FieldView:
    """One field of the selected rule. `key` is its JSON key, shown as
    secondary text; `help` says what it is, for the rule's matching type."""

    key: str
    label: str
    help: str
    value: str
    # False: the rule's matching type does not use the field.
    enabled: bool = True
    problems: tuple[str, ...] = ()


@dataclass(frozen=True)
class Choice:
    value: str
    label: str
    selected: bool


@dataclass(frozen=True)
class RuleForm:
    """The selected rule."""

    id: int
    enabled: bool
    name: FieldView
    priority: FieldView
    type: FieldView
    matching_type: FieldView
    matching_choices: tuple[Choice, ...]
    filename_pattern: FieldView
    ext_pattern: FieldView
    # The rule is broad (design D9); "" when it is not.
    hint: str = ""
    # Problems of the rule that belong to none of the fields above.
    problems: tuple[str, ...] = ()


@dataclass(frozen=True)
class Question:
    """What the page asks before it restores or is left."""

    kind: str
    title: str
    text: str
    # QUESTION_LEAVE: the working copy can be saved.
    can_save: bool = False


@dataclass(frozen=True)
class TrialView:
    """What "Try a file" shows: the file, and what the rules would do with it."""

    explanation: str
    path: str = ""
    running: bool = False
    # "" (no answer yet) or one of the OUTCOME_ values.
    outcome: str = ""
    headline: str = ""
    detail: str = ""
    # OUTCOME_INVALID: the working copy's problems.
    problems: tuple[str, ...] = ()
    can_retry: bool = False


@dataclass(frozen=True)
class PageView:
    """Everything the page shows."""

    # Which rules are in effect: the built-in ones or the user rules file.
    source_text: str
    # The user rules file is not valid and not used (or the built-in rules
    # could not be loaded); "" otherwise.
    file_problem: str
    # The user file was saved with other built-in rules; "" otherwise.
    builtin_changed_text: str
    # Saved rules apply to folders started from now on.
    applies_text: str
    rows: tuple[RuleRow, ...]
    form: Optional[RuleForm]
    # Why the list cannot be saved; "" when it is valid.
    problem_text: str
    # The working copy differs from what was loaded or saved last.
    dirty: bool
    can_save: bool
    can_delete: bool
    can_restore: bool
    # Why the last save or restore failed; "" otherwise.
    error: str
    question: Optional[Question]
    trial: TrialView


@dataclass(frozen=True)
class _Answer:
    """What a trial ended with."""

    outcome: str
    new_name: str = ""
    rule: str = ""
    problems: tuple[str, ...] = ()
    error: str = ""


# ------------------------------
# Pure helpers
# ------------------------------


def _whole_number(value: object) -> Optional[int]:
    """`value` when it is a whole number (a boolean is not), else None."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _priority(text: str) -> Any:
    """The number `text` writes, or `text` itself when it writes none: the
    store then reports the field. Only the plain form of a number counts
    ("7", "-5"), so the field always shows what the rule holds."""
    try:
        number = int(text)
    except ValueError:
        return text
    return number if str(number) == text else text


def _shown(value: object) -> str:
    return value if isinstance(value, str) else str(value)


def _is_enabled(rule: Rule) -> bool:
    return rule.get("enabled", True) is not False


def _pattern_case(rule: Rule) -> str:
    """Which of the four ways of matching the rule has (design D6)."""
    matching_type = rule.get("matching_type")
    if matching_type == "both" and rule.get("ext_pattern") == "":
        return "both_no_ext"
    return matching_type if matching_type in MATCHING_TYPES else "both"


def _used_patterns(rule: Rule) -> tuple[str, ...]:
    """The pattern keys the rule's matching type uses."""
    matching_type = rule.get("matching_type")
    if matching_type == "filename":
        return ("filename_pattern",)
    if matching_type == "ext":
        return ("ext_pattern",)
    return ("filename_pattern", "ext_pattern")


def is_broad(rule: Rule) -> bool:
    """An enabled rule none of whose patterns in use names an archive type:
    it also fits files that come out of archives (design D9)."""
    if not _is_enabled(rule):
        return False
    patterns = [_shown(rule.get(key, "")).lower() for key in _used_patterns(rule)]
    return not any(word in pattern for pattern in patterns for word in ARCHIVE_WORDS)


def map_problems(
    rules: Sequence[Rule], ids: Sequence[int], problems: Sequence[RuleProblem]
) -> tuple[dict[int, dict[str, list[str]]], list[str]]:
    """The store's problems by rule and field (design D3).

    Returns (rule id → JSON key → texts, texts that belong to no rule). A
    problem of a rule that names no field is under the key "". The store
    reports a duplicate name at the later rule only; here every rule that
    carries the name gets it, so it is also shown at the rule being edited.
    """
    by_rule: dict[int, dict[str, list[str]]] = {}
    general: list[str] = []
    duplicated: dict[str, str] = {}
    for problem in problems:
        if problem.code == "duplicate_name" and problem.rule is not None:
            duplicated[problem.rule] = problem.message()
            continue
        if problem.index is None or not 0 <= problem.index < len(ids):
            general.append(problem.message())
            continue
        fields = by_rule.setdefault(ids[problem.index], {})
        fields.setdefault(problem.field or "", []).append(problem.message())
    for rule, rule_id in zip(rules, ids):
        name = rule.get("name")
        if isinstance(name, str) and name in duplicated:
            by_rule.setdefault(rule_id, {}).setdefault("name", []).append(
                duplicated[name]
            )
    return by_rule, general


# ------------------------------
# The editor
# ------------------------------


class RuleEditor:
    """The working copy of the rules, and what the page may do with it."""

    def __init__(self, background: Optional[Background] = None) -> None:
        self._background: Background = background or InlineBackground()
        self._listeners: list[Callable[[], None]] = []
        self._last_id = 0
        # The working copy in file order, and the identity of each rule.
        self._rules: list[Rule] = []
        self._ids: list[int] = []
        # Where a rule stands in the list that is shown: its priority, or
        # the last whole number it had while the field holds something else.
        self._places: dict[int, int] = {}
        # The list as it was loaded or saved last.
        self._saved: list[Rule] = []
        self._selected: Optional[int] = None
        self._error = ""
        self._question: Optional[str] = None
        self._trial_path = ""
        self._trial_token = 0
        self._trial_running = False
        self._trial_answer: Optional[_Answer] = None
        self._active = store.load_active()
        self._adopt(self._active)

    # ------------------------------
    # Loading
    # ------------------------------

    def _adopt(self, active: store.ActiveRules) -> None:
        """Make the rules in effect the working copy; edits are dropped."""
        selected = self._index(self._selected)
        name = self._rules[selected].get("name") if selected is not None else None
        self._active = active
        self._rules = copy.deepcopy(active.rules)
        self._saved = copy.deepcopy(active.rules)
        self._ids = [self._new_id() for _rule in self._rules]
        self._places = {}
        for rule_id, rule in zip(self._ids, self._rules):
            self._places[rule_id] = _whole_number(rule.get("priority")) or 0
        again = [
            rule_id
            for rule_id, rule in zip(self._ids, self._rules)
            if name is not None and rule.get("name") == name
        ]
        order = self._order()
        first = self._ids[order[0]] if order else None
        self._selected = again[0] if again else first
        self._error = ""
        self._question = None
        self._forget_answer()

    def shown(self) -> None:
        """The page is shown (again): read the file as it is now, unless
        edits are open."""
        if self._dirty() or self._question is not None:
            return
        active = store.load_active()
        if active != self._active:
            self._adopt(active)
            self._notify()

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Call `listener` on the interface thread after each change."""
        self._listeners.append(listener)

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    def _new_id(self) -> int:
        self._last_id += 1
        return self._last_id

    def _index(self, rule_id: Optional[int]) -> Optional[int]:
        if rule_id is None or rule_id not in self._ids:
            return None
        return self._ids.index(rule_id)

    def _order(self) -> list[int]:
        """Positions in the working copy in the order the engine tries the
        rules: higher priority first, ties in file order (design D2)."""
        positions = range(len(self._rules))
        return sorted(positions, key=lambda index: -self._places[self._ids[index]])

    def _dirty(self) -> bool:
        return self._rules != self._saved

    def rules(self) -> list[Rule]:
        """A copy of the working copy, in file order."""
        return copy.deepcopy(self._rules)

    # ------------------------------
    # The view model
    # ------------------------------

    def view(self) -> PageView:
        active = self._active
        problems = store.validate(self._rules)
        by_rule, general = map_problems(self._rules, self._ids, problems)
        rows = tuple(
            self._row(index, self._ids[index] in by_rule) for index in self._order()
        )
        selected = self._index(self._selected)
        form = None
        if selected is not None:
            form = self._form(selected, by_rule.get(self._ids[selected], {}))
        if by_rule:
            problem_text = t("gui.rules.problem_count", count=len(by_rule))
        else:
            problem_text = general[0] if general else ""
        return PageView(
            source_text=self._source_text(),
            file_problem=self._file_problem(),
            builtin_changed_text=(
                t("gui.rules.builtin_changed")
                if active.state == store.STATE_BUILTIN_CHANGED
                else ""
            ),
            applies_text=t("gui.rules.applies"),
            rows=rows,
            form=form,
            problem_text=problem_text,
            dirty=self._dirty(),
            can_save=not problems and self._worth_saving(),
            can_delete=selected is not None,
            can_restore=self._can_restore(),
            error=self._error,
            question=self._question_view(not problems),
            trial=self._trial_view(),
        )

    def _source_text(self) -> str:
        if self._active.source == store.SOURCE_USER:
            return t("gui.rules.source.user", path=self._active.user_path)
        return t("gui.rules.source.builtin")

    def _file_problem(self) -> str:
        active = self._active
        if active.state == store.STATE_INVALID and active.problem is not None:
            return t(
                "gui.rules.source.invalid",
                path=active.user_path,
                problem=active.problem.message(),
            )
        if active.builtin_problem is not None:
            return t(
                "gui.rules.source.builtin_failed",
                problem=active.builtin_problem.message(),
            )
        return ""

    def _worth_saving(self) -> bool:
        """There is something a save would change: edits, a user file that
        is not valid (the save replaces it), or a user file from other
        built-in rules (the save keeps the list and ends the note)."""
        states = (store.STATE_INVALID, store.STATE_BUILTIN_CHANGED)
        return self._dirty() or self._active.state in states

    def _can_restore(self) -> bool:
        return self._active.user_file_exists or self._dirty()

    def _row(self, index: int, invalid: bool) -> RuleRow:
        rule, rule_id = self._rules[index], self._ids[index]
        rule_type = _shown(rule.get("type", ""))
        priority = _shown(rule.get("priority", ""))
        return RuleRow(
            id=rule_id,
            name=_shown(rule.get("name", "")),
            type=rule_type,
            priority=priority,
            enabled=_is_enabled(rule),
            detail=t("gui.rules.row.detail", type=rule_type, priority=priority),
            selected=rule_id == self._selected,
            invalid=invalid,
        )

    def _form(self, index: int, problems: dict[str, list[str]]) -> RuleForm:
        rule = self._rules[index]
        case = _pattern_case(rule)
        used = _used_patterns(rule)
        matching_type = _shown(rule.get("matching_type", ""))

        def field(key: str, help_key: str, enabled: bool = True) -> FieldView:
            found = tuple(problems.get(key, ()))
            return FieldView(
                key=key,
                label=t(f"gui.rules.field.{key}"),
                help=t(help_key) if help_key else "",
                value=_shown(rule.get(key, "")),
                # A field that is not used, but has a problem, stays open:
                # the problem keeps the list from being saved.
                enabled=enabled or bool(found),
                problems=found,
            )

        def pattern(key: str, short: str) -> FieldView:
            if key not in used:
                return field(key, "gui.rules.help.unused", enabled=False)
            return field(key, f"gui.rules.help.{short}.{case}")

        shown_fields = (*TEXT_FIELDS, "matching_type")
        other = [
            text
            for key, texts in problems.items()
            if key not in shown_fields
            for text in texts
        ]
        return RuleForm(
            id=self._ids[index],
            enabled=_is_enabled(rule),
            name=field("name", "gui.rules.field.name.help"),
            priority=field("priority", "gui.rules.field.priority.help"),
            type=field("type", "gui.rules.field.type.help"),
            matching_type=field("matching_type", ""),
            matching_choices=tuple(
                Choice(value, t(f"gui.rules.match.{value}"), value == matching_type)
                for value in MATCHING_TYPES
            ),
            filename_pattern=pattern("filename_pattern", "filename"),
            ext_pattern=pattern("ext_pattern", "ext"),
            hint=t("gui.rules.hint.broad") if is_broad(rule) else "",
            problems=tuple(other),
        )

    def _question_view(self, valid: bool) -> Optional[Question]:
        if self._question == QUESTION_RESTORE:
            key = "text_file" if self._active.user_file_exists else "text_edits"
            return Question(
                QUESTION_RESTORE,
                t("gui.rules.restore.title"),
                t(f"gui.rules.restore.{key}"),
            )
        if self._question == QUESTION_LEAVE:
            key = "gui.rules.leave.text" if valid else "gui.rules.leave.text_invalid"
            return Question(
                QUESTION_LEAVE, t("gui.rules.leave.title"), t(key), can_save=valid
            )
        return None

    def _trial_view(self) -> TrialView:
        path = self._trial_path
        name = os.path.basename(path)
        answer = self._trial_answer
        headline = detail = ""
        if self._trial_running:
            headline = t("gui.rules.try.running", name=name)
        elif answer is None:
            pass
        elif answer.outcome in (OUTCOME_RULE, OUTCOME_REPAIR):
            headline = t("gui.rules.try.renamed", name=name, new_name=answer.new_name)
            if answer.outcome == OUTCOME_RULE:
                detail = t("gui.rules.try.by_rule", rule=answer.rule)
            else:
                detail = t("gui.rules.try.by_repair")
        elif answer.outcome == OUTCOME_UNCHANGED:
            headline = t("gui.rules.try.unchanged", name=name)
        elif answer.outcome == OUTCOME_INVALID:
            headline = t("gui.rules.try.invalid", name=name)
        else:
            headline = answer.error
        return TrialView(
            explanation=t("gui.rules.try.explain"),
            path=path,
            running=self._trial_running,
            outcome=answer.outcome if answer is not None else "",
            headline=headline,
            detail=detail,
            problems=answer.problems if answer is not None else (),
            can_retry=bool(path) and not self._trial_running,
        )

    # ------------------------------
    # Editing
    # ------------------------------

    def select(self, rule_id: int) -> None:
        if rule_id in self._ids and rule_id != self._selected:
            self._selected = rule_id
            self._notify()

    def set_field(self, rule_id: int, key: str, text: str) -> None:
        """Type into one of `TEXT_FIELDS`."""
        if key not in TEXT_FIELDS:
            raise ValueError(key)
        self._change(rule_id, key, _priority(text) if key == "priority" else text)

    def set_matching_type(self, rule_id: int, matching_type: str) -> None:
        if matching_type not in MATCHING_TYPES:
            raise ValueError(matching_type)
        self._change(rule_id, "matching_type", matching_type)

    def set_enabled(self, rule_id: int, enabled: bool) -> None:
        index = self._index(rule_id)
        if index is not None and _is_enabled(self._rules[index]) != bool(enabled):
            self._change(rule_id, "enabled", bool(enabled))

    def _change(self, rule_id: int, key: str, value: Any) -> None:
        index = self._index(rule_id)
        if index is None:
            return
        rule = self._rules[index]
        if key in rule and type(rule[key]) is type(value) and rule[key] == value:
            return
        rule[key] = value
        place = _whole_number(value) if key == "priority" else None
        if place is not None:
            self._places[rule_id] = place
        self._edited()

    def _edited(self) -> None:
        self._error = ""
        # An answer was about the rules as they were.
        self._forget_answer()
        self._notify()

    def new_rule(self) -> int:
        """Add a rule and select it; returns its id.

        It is valid, so it does not keep the list from being saved, and
        switched off, so a save before it is finished changes no extraction.
        """
        taken = {rule.get("name") for rule in self._rules}
        name, number = NEW_RULE_NAME, 1
        while name in taken:
            number += 1
            name = f"{NEW_RULE_NAME}_{number}"
        highest = max(self._places.values(), default=NEW_RULE_PRIORITY - NEW_RULE_STEP)
        rule_id = self._new_id()
        self._rules.append(
            {
                "name": name,
                "filename_pattern": NEW_RULE_FILENAME_PATTERN,
                "ext_pattern": NEW_RULE_EXT_PATTERN,
                "priority": highest + NEW_RULE_STEP,
                "matching_type": "both",
                "type": "7z",
                "enabled": False,
            }
        )
        self._ids.append(rule_id)
        self._places[rule_id] = highest + NEW_RULE_STEP
        self._selected = rule_id
        self._edited()
        return rule_id

    def delete(self, rule_id: int) -> None:
        """Remove a rule from the working copy; the rule that takes its
        place in the list is selected."""
        index = self._index(rule_id)
        if index is None:
            return
        place = self._order().index(index)
        del self._rules[index]
        del self._ids[index]
        del self._places[rule_id]
        if self._selected == rule_id:
            order = self._order()
            self._selected = (
                self._ids[order[min(place, len(order) - 1)]] if order else None
            )
        self._edited()

    # ------------------------------
    # Saving and restoring
    # ------------------------------

    def save(self) -> bool:
        """Write the whole working copy to the user rules file.

        False when nothing was written: there was nothing to save, or the
        store refused the list or could not write it; the store's text is
        then in `PageView.error` and the working copy stays as it is.
        """
        if not store.validate(self._rules) and not self._worth_saving():
            return False
        result = store.save(copy.deepcopy(self._rules))
        if not result.saved:
            self._error = result.message()
            self._notify()
            return False
        self._active = store.load_active()
        self._saved = copy.deepcopy(self._rules)
        self._error = ""
        self._notify()
        return True

    def request_restore(self) -> None:
        """Ask whether to restore the built-in rules."""
        if self._can_restore():
            self._question = QUESTION_RESTORE
            self._notify()

    def confirm_restore(self) -> bool:
        """The user confirmed: remove the user rules file and show the
        built-in rules. Always through the recycle bin (design D8)."""
        if self._question != QUESTION_RESTORE:
            return False
        self._question = None
        result = store.reset(use_recycle_bin=True)
        if not result.ok:
            self._error = result.message()
            self._notify()
            return False
        self._adopt(store.load_active())
        self._notify()
        return True

    # ------------------------------
    # Leaving the page
    # ------------------------------

    def request_leave(self) -> bool:
        """The user leaves the page. True: it may be left now. False: there
        are unsaved edits and the page asks what to do with them."""
        if not self._dirty():
            return True
        self._question = QUESTION_LEAVE
        self._notify()
        return False

    def leave_save(self) -> bool:
        """Answer "save". True when the page may be left."""
        if self._question != QUESTION_LEAVE:
            return False
        self._question = None
        if self.save():
            return True
        self._notify()
        return False

    def leave_discard(self) -> bool:
        """Answer "discard": the rules in effect are the working copy again."""
        if self._question != QUESTION_LEAVE:
            return False
        self._adopt(store.load_active())
        self._notify()
        return True

    def close_question(self) -> None:
        """The question was closed: nothing is restored, the page is not left."""
        if self._question is not None:
            self._question = None
            self._notify()

    # ------------------------------
    # Try a file
    # ------------------------------

    def try_file(self, path: str) -> None:
        """Say what the working copy would do with the file at `path`.
        Nothing is renamed."""
        self._trial_path = path
        self._try()

    def try_again(self) -> None:
        """Try the file that was chosen last with the rules as they are now."""
        if self._trial_path and not self._trial_running:
            self._try()

    def _forget_answer(self) -> None:
        """Drop the answer, and the one that may still be on its way."""
        self._trial_token += 1
        self._trial_running = False
        self._trial_answer = None

    def _try(self) -> None:
        self._forget_answer()
        token, path = self._trial_token, self._trial_path
        problems = store.validate(self._rules)
        if problems:
            texts = tuple(problem.message() for problem in problems)
            self._trial_answer = _Answer(OUTCOME_INVALID, problems=texts)
            self._notify()
            return
        if not os.path.isfile(path):
            error = t("gui.rules.try.not_a_file", path=path)
            self._trial_answer = _Answer(OUTCOME_FAILED, error=error)
            self._notify()
            return
        # The job runs on another thread: it gets its own copy of the rules.
        rules = copy.deepcopy(self._rules)

        def job() -> Any:
            try:
                return store.preview_file(path, rules)
            except Exception as exc:
                return exc

        def done(result: Any) -> None:
            if token != self._trial_token:
                return  # the rules changed, or another file was chosen
            self._trial_running = False
            self._trial_answer = self._answer(path, result)
            if self._trial_answer.outcome == OUTCOME_RULE:
                self._select_named(self._trial_answer.rule)
            self._notify()

        self._trial_running = True
        self._notify()
        self._background.run(job, done)

    def _answer(self, path: str, result: Any) -> _Answer:
        if not isinstance(result, store.FilePreview):
            name = os.path.basename(path)
            error = t("gui.rules.try.failed", name=name, error=result)
            return _Answer(OUTCOME_FAILED, error=error)
        return _Answer(
            result.outcome,
            new_name=result.new_name or "",
            rule=result.rule or "",
            problems=tuple(problem.message() for problem in result.problems),
        )

    def _select_named(self, name: str) -> None:
        """Select the rule that decided (design D4)."""
        for rule_id, rule in zip(self._ids, self._rules):
            if rule.get("name") == name:
                self._selected = rule_id
                return
