"""
The one dark theme of the graphical program: constants and a style sheet.
图形界面唯一的深色主题：常量与样式表。

Views name what a widget is (`role`, `state`, `status`, `selected` as Qt
properties, set with `views.widgets`); every colour, size and font is here
(design D12). There is no light theme.
"""

# ---------- colours ----------
WINDOW = "#1B1622"
RAIL = "#17121E"
# The top of the rail, which fades into RAIL.
RAIL_TOP = "#251C31"
SURFACE = "#261F31"
BORDER = "#3A2F4A"
BORDER_SOFT = "#30273C"
CONTROL_BORDER = "#6B5C7E"
TEXT = "#F1ECF6"
TEXT_SECONDARY = "#B3A8C2"
TEXT_DISABLED = "#75698A"
# Primary buttons, selection, overall progress; dark text on it.
ACCENT = "#F0C389"
ACCENT_HOVER = "#F6D3A6"
ACCENT_DISABLED = "#5C4F4A"
ON_ACCENT = "#1B1622"
# Progress of the archive in work.
ACCENT_SECOND = "#B39DDB"
SUCCESS = "#6FD3B4"
SUCCESS_GROUND = "#1D3A37"
WARNING_TEXT = "#FFC27A"
WARNING_GROUND = "#4A3217"
HOVER = "#322A42"

# ---------- sizes (pixels) ----------
WINDOW_SIZE = (1080, 700)
WINDOW_MINIMUM = (860, 540)
RAIL_WIDTH = 196
QUEUE_WIDTH = 270
RADIUS = 9
RADIUS_SMALL = 8
CONTROL_HEIGHT = 36
SPACING = 12
SPACING_LARGE = 20
MARGIN = 24
ICON_SIZE = 96
# Password books: the tabs of the detail pane, the number of a password.
TAB_HEIGHT = 44
NUMBER_WIDTH = 44

# ---------- fonts ----------
# The interface uses the system's own font. Paths and file names use the
# first of these that is installed.
MONO_FAMILIES = (
    "SF Mono",
    "Menlo",
    "Cascadia Mono",
    "Consolas",
    "DejaVu Sans Mono",
    "Liberation Mono",
)
FONT_SIZE = 14
FONT_SIZE_SMALL = 12
FONT_SIZE_MONO = 13
FONT_SIZE_HEADING = 15
FONT_SIZE_TITLE = 21

# ---------- rule editor ----------
RULE_LIST_WIDTH = 300
# The on/off switch of a rule: its track, and the gap around its knob.
SWITCH_SIZE = (34, 20)
SWITCH_GAP = 3


def style_sheet() -> str:
    """The Qt style sheet of the whole program."""
    mono = ", ".join(f'"{family}"' for family in MONO_FAMILIES) + ", monospace"
    button_inner = CONTROL_HEIGHT - 2
    return f"""
QWidget {{
    color: {TEXT};
    font-size: {FONT_SIZE}px;
}}
QMainWindow, QDialog, #page {{
    background: {WINDOW};
}}
QLabel {{
    background: transparent;
}}
QToolTip {{
    background: {SURFACE};
    color: {TEXT};
    border: 1px solid {BORDER};
    padding: 4px 8px;
}}

/* ---------- text roles ---------- */
QLabel[role="secondary"], QLabel[role="hint"] {{
    color: {TEXT_SECONDARY};
}}
QLabel[role="small"] {{
    color: {TEXT_SECONDARY};
    font-size: {FONT_SIZE_SMALL}px;
}}
QLabel[role="title"] {{
    font-size: {FONT_SIZE_TITLE}px;
    font-weight: 600;
}}
QLabel[role="heading"] {{
    font-size: {FONT_SIZE_HEADING}px;
    font-weight: 600;
}}
QLabel[role="section"] {{
    color: {TEXT_SECONDARY};
    font-size: {FONT_SIZE_SMALL}px;
    font-weight: 600;
}}
QLabel[mono="true"] {{
    font-family: {mono};
    font-size: {FONT_SIZE_SMALL}px;
}}
QLabel[role="path"] {{
    font-family: {mono};
    font-size: {FONT_SIZE_MONO}px;
}}
QLabel[tone="secondary"] {{
    color: {TEXT_SECONDARY};
}}
QLabel[tone="success"] {{
    color: {SUCCESS};
}}
QLabel[tone="warning"] {{
    color: {WARNING_TEXT};
}}
QLabel[tone="accent"] {{
    color: {ACCENT};
}}
QLabel[tone="second"] {{
    color: {ACCENT_SECOND};
}}

/* ---------- buttons ---------- */
QPushButton {{
    min-height: {button_inner}px;
    padding: 0 16px;
    border: 1px solid {CONTROL_BORDER};
    border-radius: {RADIUS_SMALL}px;
    background: {SURFACE};
    color: {TEXT};
}}
QPushButton:hover {{
    background: {HOVER};
}}
QPushButton:pressed {{
    background: {BORDER};
}}
QPushButton:focus {{
    border-color: {ACCENT};
}}
QPushButton:disabled {{
    background: transparent;
    color: {TEXT_DISABLED};
    border-color: {BORDER};
}}
QPushButton[role="primary"] {{
    background: {ACCENT};
    border-color: {ACCENT};
    color: {ON_ACCENT};
    font-weight: 600;
}}
QPushButton[role="primary"]:hover, QPushButton[role="primary"]:focus {{
    background: {ACCENT_HOVER};
    border-color: {ACCENT_HOVER};
}}
QPushButton[role="primary"]:disabled {{
    background: {ACCENT_DISABLED};
    border-color: {ACCENT_DISABLED};
    color: {TEXT_SECONDARY};
}}
QPushButton[role="nav"] {{
    min-height: 40px;
    text-align: left;
    padding: 0 10px;
    border-color: transparent;
    background: transparent;
    color: {TEXT};
}}
QPushButton[role="nav"]:hover {{
    background: {HOVER};
}}
QPushButton[role="nav"]:checked {{
    background: {ACCENT};
    border-color: {ACCENT};
    color: {ON_ACCENT};
    font-weight: 600;
}}
QPushButton[role="link"] {{
    min-height: {CONTROL_HEIGHT}px;
    padding: 0 12px;
    border: none;
    background: transparent;
    text-align: left;
    color: {ACCENT};
    font-size: {FONT_SIZE_MONO}px;
}}
QPushButton[role="link"]:hover {{
    background: transparent;
    color: {TEXT};
}}
QPushButton[role="remove"] {{
    min-height: {CONTROL_HEIGHT}px;
    max-height: {CONTROL_HEIGHT}px;
    min-width: {CONTROL_HEIGHT}px;
    max-width: {CONTROL_HEIGHT}px;
    padding: 0;
    border: none;
    border-radius: {RADIUS_SMALL}px;
    background: transparent;
    color: {TEXT_SECONDARY};
    font-size: 15px;
}}
QPushButton[role="remove"]:hover {{
    background: {BORDER};
    color: {TEXT};
}}

/* ---------- inputs ---------- */
QLineEdit {{
    min-height: {button_inner}px;
    padding: 0 10px;
    border: 1px solid {CONTROL_BORDER};
    border-radius: {RADIUS_SMALL}px;
    background: {WINDOW};
    color: {TEXT};
    font-family: {mono};
    selection-background-color: {ACCENT};
    selection-color: {ON_ACCENT};
}}
QLineEdit:focus {{
    border-color: {ACCENT};
}}
QRadioButton {{
    min-height: {CONTROL_HEIGHT}px;
    spacing: 8px;
    background: transparent;
}}
QRadioButton::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {CONTROL_BORDER};
    border-radius: 8px;
    background: {WINDOW};
}}
QRadioButton::indicator:checked {{
    border: 4px solid {ACCENT};
    width: 8px;
    height: 8px;
    background: {ON_ACCENT};
}}
QCheckBox {{
    min-height: {CONTROL_HEIGHT}px;
    spacing: 8px;
    background: transparent;
}}
QCheckBox:disabled {{
    color: {TEXT_DISABLED};
}}
QCheckBox::indicator {{
    width: 14px;
    height: 14px;
    border: 1px solid {CONTROL_BORDER};
    border-radius: 4px;
    background: {WINDOW};
}}
QCheckBox::indicator:hover {{
    border-color: {ACCENT};
}}
QCheckBox::indicator:checked {{
    border: 4px solid {ACCENT};
    width: 8px;
    height: 8px;
    border-radius: 4px;
    background: {ON_ACCENT};
}}
QCheckBox::indicator:disabled {{
    border-color: {BORDER};
    background: transparent;
}}
QCheckBox::indicator:checked:disabled {{
    border-color: {ACCENT_DISABLED};
    background: {WINDOW};
}}

/* ---------- containers ---------- */
#rail {{
    background: qlineargradient(x1: 0, y1: 0, x2: 0, y2: 1,
        stop: 0 {RAIL_TOP}, stop: 0.45 {RAIL}, stop: 1 {RAIL});
    border: none;
    border-right: 1px solid {BORDER_SOFT};
}}
#railRule {{
    background: {BORDER_SOFT};
    border: none;
}}
QLabel[role="brand"] {{
    color: {TEXT};
    font-size: 17px;
    font-weight: 700;
}}
QLabel[role="railVersion"] {{
    color: {ACCENT_SECOND};
    font-size: {FONT_SIZE_SMALL}px;
}}
#topBar {{
    background: {WINDOW};
    border: none;
    border-bottom: 1px solid {BORDER_SOFT};
}}
#queueColumn {{
    background: {WINDOW};
    border: none;
    border-right: 1px solid {BORDER_SOFT};
}}
QFrame[role="card"] {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
}}
#entryCard {{
    margin: 1px;
}}
#entryCard[selected="true"] {{
    margin: 0;
    border: 2px solid {ACCENT};
}}
QFrame[role="plain"] {{
    background: transparent;
    border: none;
}}
#dropArea {{
    background: {RAIL};
    border: 2px dashed {CONTROL_BORDER};
    border-radius: {RADIUS + 5}px;
}}
#dropArea[dragging="true"] {{
    border-color: {ACCENT};
    background: {SURFACE};
}}
#notice {{
    background: {WARNING_GROUND};
    border: none;
    border-radius: {RADIUS_SMALL}px;
}}
#notice QLabel {{
    color: {WARNING_TEXT};
}}
#banner {{
    border: 1px solid {BORDER};
    border-radius: {RADIUS}px;
    background: {SURFACE};
}}
#banner QLabel {{
    font-size: {FONT_SIZE_HEADING}px;
    font-weight: 600;
}}
#banner[status="resolved"] {{
    background: {SUCCESS_GROUND};
    border-color: {SUCCESS_GROUND};
}}
#banner[status="resolved"] QLabel {{
    color: {SUCCESS};
}}
#banner[status="unresolved"], #banner[status="failed"] {{
    background: {WARNING_GROUND};
    border-color: {WARNING_GROUND};
}}
#banner[status="unresolved"] QLabel, #banner[status="failed"] QLabel {{
    color: {WARNING_TEXT};
}}

/* ---------- progress ---------- */
QProgressBar {{
    min-height: 6px;
    max-height: 6px;
    border: none;
    border-radius: 3px;
    background: {BORDER_SOFT};
}}
QProgressBar::chunk {{
    border-radius: 3px;
    background: {ACCENT};
}}
QProgressBar[role="current"]::chunk {{
    background: {ACCENT_SECOND};
}}
QProgressBar[role="thin"] {{
    min-height: 4px;
    max-height: 4px;
    border-radius: 2px;
}}
QProgressBar[role="thin"]::chunk {{
    border-radius: 2px;
}}

/* ---------- scrolling ---------- */
QScrollArea {{
    border: none;
    background: transparent;
}}
QScrollArea > QWidget > QWidget {{
    background: transparent;
}}
QScrollBar:vertical {{
    width: 10px;
    margin: 2px;
    background: transparent;
}}
QScrollBar::handle:vertical {{
    min-height: 32px;
    border-radius: 3px;
    background: {BORDER};
}}
QScrollBar::handle:vertical:hover {{
    background: {CONTROL_BORDER};
}}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
    height: 0;
}}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {{
    background: transparent;
}}
QScrollBar:horizontal {{
    height: 0;
}}

/* ---------- password books ---------- */
#tabBar {{
    background: {WINDOW};
    border: none;
    border-bottom: 1px solid {BORDER_SOFT};
}}
QPushButton[role="tab"] {{
    min-height: {TAB_HEIGHT - 2}px;
    padding: 0;
    border: none;
    border-bottom: 2px solid transparent;
    border-radius: 0;
    background: transparent;
}}
QPushButton[role="tab"]:hover {{
    background: transparent;
    border-bottom-color: {CONTROL_BORDER};
}}
QPushButton[role="tab"]:checked {{
    border-bottom-color: {ACCENT};
}}
QLabel[role="tabTitle"] {{
    color: {TEXT_SECONDARY};
}}
QLabel[role="tabTitle"][selected="true"] {{
    color: {TEXT};
    font-weight: 600;
}}
QLabel[role="badge"] {{
    min-height: 18px;
    padding: 0 7px;
    border-radius: 9px;
    background: {BORDER};
    color: {TEXT};
    font-size: {FONT_SIZE_SMALL}px;
}}
QLabel[role="number"] {{
    color: {TEXT_SECONDARY};
    font-family: {mono};
    font-size: {FONT_SIZE_MONO}px;
}}

/* ---------- rule editor ---------- */
#ruleCard {{
    margin: 1px;
}}
#ruleCard[invalid="true"] {{
    border-color: {WARNING_TEXT};
}}
#ruleCard[selected="true"] {{
    margin: 0;
    border: 2px solid {ACCENT};
}}
#ruleForm QRadioButton {{
    min-height: 28px;
}}
#ruleForm QLineEdit[invalid="true"] {{
    border-color: {WARNING_TEXT};
}}
#ruleForm QLineEdit:disabled {{
    background: transparent;
    border-color: {BORDER};
    color: {TEXT_DISABLED};
}}
#ruleNote {{
    background: {SURFACE};
    border: 1px solid {BORDER};
    border-radius: {RADIUS_SMALL}px;
}}
#trialPanel {{
    background: {RAIL};
    border: none;
    border-top: 1px solid {BORDER_SOFT};
}}
"""
