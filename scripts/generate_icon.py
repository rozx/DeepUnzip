"""
Generate the DeepUnzip icon: a cat peeking out of a cardboard box.
生成 DeepUnzip 图标：从纸箱里探出头的猫。

The icon is the 16x16 pixel art in PIXELS. It is written as:

- icons/app_icon.svg: one rect per run of same-colored pixels (READMEs);
- icons/app_icon.png: 256x256;
- icons/app_icon.ico: 16 to 256 px, the Windows executable's icon;
- icons/app_icon.icns: 16 to 1024 px, the icon of the macOS app bundle.

Every size is an integer multiple of 16, so the pixels stay sharp. Only the
standard library is needed.

Usage: poetry run python -m scripts.generate_icon
"""

import struct
import zlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ICONS = ROOT / "icons"
ICO_SIZES = (16, 32, 48, 64, 128, 256)
# The images of an .icns, as (type, pixels) in the order `iconutil` writes
# them: 16 to 512 points, each also at twice the pixels.
ICNS_IMAGES = (
    ("ic12", 64),
    ("ic07", 128),
    ("ic13", 256),
    ("ic08", 256),
    ("ic04", 16),
    ("ic14", 512),
    ("ic09", 512),
    ("ic05", 32),
    ("ic10", 1024),
    ("ic11", 32),
)
# These two hold run-length packed planes; every other type holds a PNG.
ICNS_ARGB_KINDS = ("ic04", "ic05")

PALETTE = {
    "o": "4A3B5C",  # outline
    "e": "3A2C4A",  # eyes and mouth
    "c": "FFF1D6",  # cat
    "p": "FF9EB5",  # blush
    "t": "F2C38B",  # cardboard
    "T": "D9985B",  # cardboard shade and tape
}
PIXELS = (
    "................",
    "...o........o...",
    "..oco......oco..",
    "..occoooooocco..",
    "..occcccccccco..",
    "..occeccccecco..",
    "..opceccccecpo..",
    "..occcceecccco..",
    ".oooccooooccooo.",
    ".otttttTTttttto.",
    ".otttttTTttttto.",
    ".otttttTTttttto.",
    ".otttttTTttttto.",
    ".oTTTTTTTTTTTTo.",
    "..oooooooooooo..",
    "................",
)


def _rgba(char: str) -> bytes:
    if char == ".":
        return b"\x00\x00\x00\x00"
    return bytes.fromhex(PALETTE[char]) + b"\xff"


def png_bytes(scale: int) -> bytes:
    """The icon as an RGBA PNG, each pixel drawn as scale x scale."""
    rows = []
    for line in PIXELS:
        row = b"".join(_rgba(char) * scale for char in line)
        rows.extend([b"\x00" + row] * scale)  # filter type 0 per row

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    size = 16 * scale
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + chunk(b"IEND", b"")
    )


def ico_bytes() -> bytes:
    """A Windows ICO with one PNG-compressed image per size in ICO_SIZES."""
    images = [png_bytes(size // 16) for size in ICO_SIZES]
    offset = 6 + 16 * len(images)
    entries = []
    for size, image in zip(ICO_SIZES, images):
        side = size % 256  # 0 means 256
        entries.append(
            struct.pack("<BBBBHHII", side, side, 0, 0, 1, 32, len(image), offset)
        )
        offset += len(image)
    return struct.pack("<HHH", 0, 1, len(images)) + b"".join(entries) + b"".join(images)


def _pack_plane(plane: bytes) -> bytes:
    """One color plane in the run-length packing of an .icns: a byte below
    128 is followed by that many plus one literal bytes, a byte from 128 by
    one byte to repeat (the byte minus 125) times."""
    out = bytearray()
    literal = bytearray()

    def flush() -> None:
        for start in range(0, len(literal), 128):
            piece = literal[start : start + 128]
            out.append(len(piece) - 1)
            out.extend(piece)
        literal.clear()

    index = 0
    while index < len(plane):
        run = 1
        while (
            run < 130
            and index + run < len(plane)
            and plane[index + run] == plane[index]
        ):
            run += 1
        if run >= 3:
            flush()
            out.append(run + 125)
            out.append(plane[index])
        else:
            literal.extend(plane[index : index + run])
        index += run
    flush()
    return bytes(out)


def argb_bytes(scale: int) -> bytes:
    """The icon as the packed `ARGB` image of an .icns: the alpha, red,
    green and blue planes, each packed on its own."""
    pixels = [
        _rgba(char)
        for line in PIXELS
        for _ in range(scale)
        for char in line
        for _ in range(scale)
    ]
    return b"ARGB" + b"".join(
        _pack_plane(bytes(pixel[channel] for pixel in pixels))
        for channel in (3, 0, 1, 2)
    )


def icns_bytes() -> bytes:
    """A macOS ICNS with the images in ICNS_IMAGES."""
    chunks = []
    for kind, size in ICNS_IMAGES:
        scale = size // 16
        image = argb_bytes(scale) if kind in ICNS_ARGB_KINDS else png_bytes(scale)
        chunks.append(kind.encode("ascii") + struct.pack(">I", 8 + len(image)) + image)
    body = b"".join(chunks)
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


def svg_text() -> str:
    """The icon as SVG: one rect per horizontal run of one color."""
    rects = []
    for y, line in enumerate(PIXELS):
        x = 0
        while x < len(line):
            char = line[x]
            run = 1
            while x + run < len(line) and line[x + run] == char:
                run += 1
            if char != ".":
                rects.append(
                    f'<rect x="{x}" y="{y}" width="{run}" height="1" '
                    f'fill="#{PALETTE[char]}"/>'
                )
            x += run
    return (
        '<svg xmlns="http://www.w3.org/2000/svg" width="256" height="256" '
        'viewBox="0 0 16 16" shape-rendering="crispEdges">\n'
        "<title>DeepUnzip</title>\n" + "\n".join(rects) + "\n</svg>\n"
    )


def write_icons(directory: Path = ICONS) -> list[Path]:
    directory.mkdir(exist_ok=True)
    outputs = {
        "app_icon.svg": svg_text().encode("utf-8"),
        "app_icon.png": png_bytes(16),
        "app_icon.ico": ico_bytes(),
        "app_icon.icns": icns_bytes(),
    }
    for name, data in outputs.items():
        (directory / name).write_bytes(data)
    return [directory / name for name in outputs]


def main() -> None:
    for path in write_icons():
        print(path.relative_to(ROOT))


if __name__ == "__main__":
    main()
