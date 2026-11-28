"""Small tray artwork for the Windows notification area."""

import struct


# Outlined silhouettes carry the status even when viewed without color.
ARTWORK = {
    "egg": (
        "................",
        "......####......",
        ".....#ssss#.....",
        "....#swwwws#....",
        "...#swwwwwws#...",
        "...#swwmmwws#...",
        "..#swwwmwwwws#..",
        "..#swwwwwwwws#..",
        "..#swwwwwwmws#..",
        "..#swwmwwmmws#..",
        "..#swwwwwwwws#..",
        "...#swwwwwws#...",
        "...##ssssss##...",
        ".....######.....",
        "................",
        "................",
    ),
    "hatchling": (
        "................",
        "......####......",
        ".....#mmmm#.....",
        "....#mmmmmm#....",
        "....#mm#mmmm##..",
        "....#mmmmmmmmm#.",
        "....#mmmmm#####.",
        "..#.#mmmm#..#...",
        ".#w##mmmm#.#w#..",
        ".#ww##mm#.#ww#..",
        "..#www##w#ww#...",
        "..#wwwwwwwww#...",
        "...#sssssss#....",
        "....#######.....",
        "................",
        "................",
    ),
    "attention": (
        "................",
        ".......##.......",
        "......#aa#......",
        "......#aa#......",
        ".....#aaaa#.....",
        ".....#a##a#.....",
        "....#aa##aa#....",
        "....#aa##aa#....",
        "...#aaa##aaa#...",
        "...#aaaaaaaa#...",
        "..#aaaa##aaaa#..",
        "..#aaaa##aaaa#..",
        ".#aaaaaaaaaaaa#.",
        ".##############.",
        "................",
        "................",
    ),
}

PALETTE = {
    ".": 0x00000000,
    "#": 0xFF1E2B28,
    "w": 0xFFFFF2D5,
    "s": 0xFFD9C69E,
    "m": 0xFF75D9A0,
    "a": 0xFFFFCA68,
}


def icon_resource(shape: str) -> bytes:
    """Encode the artwork as a 32-bit RT_ICON resource with an AND mask."""
    rows = ARTWORK[shape]
    width, height = len(rows[0]), len(rows)
    colors = {pixel: argb.to_bytes(4, "little") for pixel, argb in PALETTE.items()}
    # The DIB stores the color bitmap and transparency mask from bottom to top.
    bitmap = b"".join(colors[pixel] for row in reversed(rows) for pixel in row)
    stride = (width + 31) // 32 * 4
    mask = bytearray()
    for row in reversed(rows):
        transparent_pixels = sum(1 << (stride * 8 - 1 - x) for x, pixel in enumerate(row) if pixel == ".")
        mask.extend(transparent_pixels.to_bytes(stride, "big"))
    header = struct.pack("<IiiHHIIiiII", 40, width, height * 2, 1, 32, 0, 0, 0, 0, 0, 0)
    return header + bitmap + mask
