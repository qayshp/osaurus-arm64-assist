"""Small tray artwork for the Windows notification area.

The shapes are original. They use the Osaurus palette so the helper looks at
home beside the app, but they are not the Osaurus logo.
"""

import struct


# Outlined silhouettes carry the status even when viewed without color.
ARTWORK = {
    "egg": (
        "................",
        "......####......",
        ".....##wwww##...",
        "....#wwwwwwww#..",
        "...#wwwwwwwwww#.",
        "...#wwwwwwwwww#.",
        "..#wwwwttwwwwww#",
        "..#wwwwttwwwwww#",
        "..#wwwwwwwwwwww#",
        "..#wwwwwwwwttww#",
        "..#wwwwwwwwttww#",
        "...#wwwwwwwwww#.",
        "....#wwwwwwww#..",
        ".....########...",
        "................",
        "................",
    ),
    "hatchling": (
        "................",
        ".......####.....",
        "......#m#mm#....",
        ".....#mmmmm##...",
        ".....#mmmmmm#...",
        "....#mmmmmmmm#..",
        "....#mmmmmmmm#..",
        "...#m#m#m#m#m#..",
        "...#wwwwwwwwww#.",
        "..#wwwwwwwwwwww#",
        "..#wwwwwwwwwwww#",
        "...#wwwwwwwwww#.",
        "....#wwwwwwww#..",
        ".....########...",
        "................",
        "................",
    ),
    "attention": (
        "................",
        "......####......",
        "....##aaaa##....",
        "...#aaaaaaaa#...",
        "..#aaaaaaaaaa#..",
        "..#aaa##aaaaa#..",
        "..#aaa##aaaaa#..",
        "..#aaa##aaaaa#..",
        "..#aaaaaaaaaa#..",
        "..#aaaa##aaaa#..",
        "..#aaaa##aaaa#..",
        "...#aaaaaaaa#...",
        "....##aaaa##....",
        "......####......",
        "................",
        "................",
    ),
}

PALETTE = {
    ".": 0x00000000,
    "#": 0xFF004243,  # Deep teal outline.
    "w": 0xFFF1F0E9,  # Cream shell.
    "m": 0xFFC0EC51,  # Lime hatchling.
    "t": 0xFF098386,  # Teal speckles.
    "a": 0xFFF2A93B,  # Amber attention badge.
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
