"""The pixel-art icon is written as SVG, PNG and a multi-size ICO."""

import re
import struct
import zlib

from scripts import generate_icon as icon


def _png_size(data):
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    return struct.unpack(">II", data[16:24])


def test_pixel_grid_is_16_by_16_with_known_colors():
    assert len(icon.PIXELS) == 16
    for row in icon.PIXELS:
        assert len(row) == 16
        assert set(row) <= set(icon.PALETTE) | {"."}


def test_png_scales_every_pixel_by_an_integer():
    assert _png_size(icon.png_bytes(16)) == (256, 256)
    assert _png_size(icon.png_bytes(1)) == (16, 16)


def test_ico_holds_one_png_per_size():
    data = icon.ico_bytes()
    reserved, kind, count = struct.unpack("<HHH", data[:6])
    assert (reserved, kind, count) == (0, 1, len(icon.ICO_SIZES))
    for index, size in enumerate(icon.ICO_SIZES):
        entry = data[6 + 16 * index : 22 + 16 * index]
        width, height, _, _, planes, bits, length, offset = struct.unpack(
            "<BBBBHHII", entry
        )
        assert (width or 256, height or 256, planes, bits) == (size, size, 1, 32)
        assert _png_size(data[offset : offset + length]) == (size, size)


def test_svg_draws_exactly_the_opaque_pixels():
    svg = icon.svg_text()
    assert 'viewBox="0 0 16 16"' in svg and 'shape-rendering="crispEdges"' in svg
    widths = [int(w) for w in re.findall(r'<rect x="\d+" y="\d+" width="(\d+)"', svg)]
    opaque = sum(char != "." for row in icon.PIXELS for char in row)
    assert sum(widths) == opaque


def _icns_chunks(data):
    magic, total = struct.unpack(">4sI", data[:8])
    assert (magic, total) == (b"icns", len(data))
    chunks = []
    offset = 8
    while offset < len(data):
        kind, length = struct.unpack(">4sI", data[offset : offset + 8])
        chunks.append((kind.decode("ascii"), data[offset + 8 : offset + length]))
        offset += length
    assert offset == len(data)
    return chunks


def _unpack_argb(body, pixels):
    """The four planes (alpha, red, green, blue) of an ICNS `ARGB` image."""
    assert body[:4] == b"ARGB"
    out = bytearray()
    position = 4
    while position < len(body):
        control = body[position]
        if control < 128:
            out += body[position + 1 : position + 2 + control]
            position += 2 + control
        else:
            out += body[position + 1 : position + 2] * (control - 125)
            position += 2
    assert len(out) == 4 * pixels
    return [bytes(out[plane * pixels : (plane + 1) * pixels]) for plane in range(4)]


def _expected_planes(scale):
    rows = [
        [icon._rgba(char) for char in line for _ in range(scale)]
        for line in icon.PIXELS
        for _ in range(scale)
    ]
    flat = [pixel for row in rows for pixel in row]
    red, green, blue, alpha = (bytes(pixel[i] for pixel in flat) for i in range(4))
    return [alpha, red, green, blue]


def test_icns_holds_every_size_of_a_macos_app_icon():
    chunks = _icns_chunks(icon.icns_bytes())
    assert [kind for kind, _ in chunks] == [kind for kind, _ in icon.ICNS_IMAGES]
    for (kind, body), (_, size) in zip(chunks, icon.ICNS_IMAGES):
        if kind in icon.ICNS_ARGB_KINDS:
            assert _unpack_argb(body, size * size) == _expected_planes(size // 16)
        else:
            assert _png_size(body) == (size, size)
    # 16 to 512 points, each also at twice the pixels.
    assert sorted({size for _, size in icon.ICNS_IMAGES}) == [
        16,
        32,
        64,
        128,
        256,
        512,
        1024,
    ]


def _png_pixels(data):
    """The unfiltered rows of a PNG written by `png_bytes` (one IDAT)."""
    length = struct.unpack(">I", data[33:37])[0]
    assert data[37:41] == b"IDAT"
    return zlib.decompress(data[41 : 41 + length])


def test_committed_icns_is_the_generated_one():
    committed = _icns_chunks((icon.ICONS / "app_icon.icns").read_bytes())
    generated = _icns_chunks(icon.icns_bytes())
    assert [kind for kind, _ in committed] == [kind for kind, _ in generated]
    for (kind, ours), (_, theirs) in zip(committed, generated):
        if kind in icon.ICNS_ARGB_KINDS:
            assert ours == theirs
        else:
            assert _png_pixels(ours) == _png_pixels(theirs)


def test_write_icons_writes_the_icns(tmp_path):
    written = icon.write_icons(tmp_path)
    assert tmp_path / "app_icon.icns" in written
    assert (tmp_path / "app_icon.icns").read_bytes() == icon.icns_bytes()
