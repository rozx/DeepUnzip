"""
Small pixel-art icons, in the style of the program's logo (a pixel cat in a
box). Each icon is a 10 x 10 grid; it is drawn by repeating pixels, never by
smoothing, so it stays sharp at every size and screen.
小型像素图标，与程序标志（盒子里的像素猫）风格一致。
"""

from typing import Optional

from PySide6.QtCore import QRect, QSize, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QPainter, QPixmap

# "#" is drawn, "." is left empty.
GRIDS: dict[str, tuple[str, ...]] = {
    # Tasks: the queue, a list of entries.
    "tasks": (
        "..........",
        ".##.#####.",
        ".##.#####.",
        "..........",
        ".##.#####.",
        ".##.#####.",
        "..........",
        ".##.#####.",
        ".##.#####.",
        "..........",
    ),
    # Global passwords: a key.
    "passwords": (
        "..........",
        "..........",
        ".###......",
        "#...#.....",
        "#.#.######",
        "#...#..#.#",
        ".###...#.#",
        "..........",
        "..........",
        "..........",
    ),
    # Rename rules: a pencil.
    "rules": (
        "........#.",
        ".......###",
        "......###.",
        ".....###..",
        "....###...",
        "...###....",
        "..###.....",
        ".###......",
        ".##.......",
        "#.........",
    ),
    # Settings: a gear.
    "settings": (
        "....##....",
        ".#.####.#.",
        "..######..",
        ".###..###.",
        "####..####",
        "####..####",
        ".###..###.",
        "..######..",
        ".#.####.#.",
        "....##....",
    ),
    # The project page on GitHub: the GitHub mark (a cat on a disc).
    "github": (
        "..######..",
        ".########.",
        "##.####.##",
        "#........#",
        "#........#",
        "#........#",
        "##......##",
        "#.##..####",
        ".#.#..###.",
        "..##..##..",
    ),
    # Report a problem: a speech bubble with "!".
    "report": (
        ".########.",
        "#........#",
        "#...##...#",
        "#...##...#",
        "#...##...#",
        "#........#",
        "#...##...#",
        ".###.####.",
        "...##.....",
        "...#......",
    ),
}

# The scales a pixmap is made for: ordinary and high-density screens.
_RATIOS = (1, 2)


def _pixmap(grid: tuple[str, ...], colour: str, size: int, ratio: int) -> QPixmap:
    """`grid` in `colour`, `size` logical pixels wide, for a screen of
    `ratio` device pixels per logical pixel. Cells take whole device pixels;
    what is left over is a transparent margin around the icon."""
    device = size * ratio
    cell = max(1, device // len(grid))
    offset = (device - cell * len(grid)) // 2
    image = QImage(device, device, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    for y, row in enumerate(grid):
        for x, mark in enumerate(row):
            if mark == "#":
                painter.fillRect(
                    QRect(offset + x * cell, offset + y * cell, cell, cell),
                    QColor(colour),
                )
    painter.end()
    pixmap = QPixmap.fromImage(image)
    pixmap.setDevicePixelRatio(ratio)
    return pixmap


def icon(name: str, colour: str, checked_colour: Optional[str], size: int) -> QIcon:
    """The icon `name`: in `colour`, and in `checked_colour` while its button
    is checked (the open page)."""
    grid = GRIDS[name]
    result = QIcon()
    for ratio in _RATIOS:
        result.addPixmap(_pixmap(grid, colour, size, ratio), QIcon.Mode.Normal)
        if checked_colour is not None:
            result.addPixmap(
                _pixmap(grid, checked_colour, size, ratio),
                QIcon.Mode.Normal,
                QIcon.State.On,
            )
    return result


def sharp_scaled(source: QPixmap, size: int, ratio: float) -> QPixmap:
    """`source` (pixel art) at `size` logical pixels, by repeating pixels."""
    device = max(1, round(size * ratio))
    scaled = source.scaled(
        QSize(device, device),
        Qt.AspectRatioMode.KeepAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )
    scaled.setDevicePixelRatio(ratio)
    return scaled
