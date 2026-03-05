"""
Embedded app icon — a simple envelope+arrow icon as base64 PNG.
Avoids needing a separate .ico file in the build.
"""

import base64
import io
import struct
import tempfile
import zlib

# --- Generate a simple 64x64 envelope icon programmatically ---
# We create a minimal PNG with an envelope shape drawn in code,
# so there are no external dependencies for the icon.


def _create_envelope_png() -> bytes:
    """Generate a 64x64 PNG with a dark-blue envelope icon."""
    width, height = 64, 64
    # RGBA pixels
    pixels = bytearray(width * height * 4)

    def set_pixel(x: int, y: int, r: int, g: int, b: int, a: int = 255):
        if 0 <= x < width and 0 <= y < height:
            idx = (y * width + x) * 4
            pixels[idx] = r
            pixels[idx + 1] = g
            pixels[idx + 2] = b
            pixels[idx + 3] = a

    def fill_rect(x1, y1, x2, y2, r, g, b, a=255):
        for yy in range(max(0, y1), min(height, y2)):
            for xx in range(max(0, x1), min(width, x2)):
                set_pixel(xx, yy, r, g, b, a)

    def draw_line(x1, y1, x2, y2, r, g, b, a=255, thickness=2):
        """Bresenham line with thickness."""
        dx = abs(x2 - x1)
        dy = abs(y2 - y1)
        sx = 1 if x1 < x2 else -1
        sy = 1 if y1 < y2 else -1
        err = dx - dy
        while True:
            for t in range(thickness):
                set_pixel(x1, y1 + t, r, g, b, a)
                set_pixel(x1 + t, y1, r, g, b, a)
            if x1 == x2 and y1 == y2:
                break
            e2 = 2 * err
            if e2 > -dy:
                err -= dy
                x1 += sx
            if e2 < dx:
                err += dx
                y1 += sy

    # Background: rounded-ish dark rectangle
    fill_rect(0, 0, 64, 64, 30, 30, 46)  # dark background

    # Envelope body: light blue rectangle
    fill_rect(8, 16, 56, 48, 70, 130, 230)  # #4682E6

    # Envelope flap: two diagonal lines forming a V
    draw_line(8, 16, 32, 34, 50, 100, 200, thickness=3)   # left flap
    draw_line(32, 34, 55, 16, 50, 100, 200, thickness=3)   # right flap

    # Bottom fold lines
    draw_line(8, 48, 26, 34, 55, 110, 210, thickness=2)
    draw_line(55, 48, 38, 34, 55, 110, 210, thickness=2)

    # Small green arrow (download indicator) at bottom-right
    fill_rect(44, 46, 48, 58, 80, 220, 120)  # arrow shaft
    draw_line(40, 54, 46, 60, 80, 220, 120, thickness=2)  # left arrow head
    draw_line(46, 60, 52, 54, 80, 220, 120, thickness=2)  # right arrow head

    # --- Encode as PNG ---
    def make_png(w, h, rgba_pixels):
        def chunk(ctype, data):
            c = ctype + data
            crc = struct.pack(">I", zlib.crc32(c) & 0xFFFFFFFF)
            return struct.pack(">I", len(data)) + c + crc

        raw_rows = b""
        for y in range(h):
            raw_rows += b"\x00"  # filter: None
            offset = y * w * 4
            raw_rows += bytes(rgba_pixels[offset:offset + w * 4])

        return (
            b"\x89PNG\r\n\x1a\n"
            + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(raw_rows, 9))
            + chunk(b"IEND", b"")
        )

    return make_png(width, height, pixels)


# Cache the generated PNG bytes
_ICON_PNG = _create_envelope_png()


def get_icon_image():
    """Returns a PIL.Image.Image of the app icon."""
    from PIL import Image
    return Image.open(io.BytesIO(_ICON_PNG))


def get_icon_path() -> str:
    """Write icon to a temp .ico file and return the path (for window icon)."""
    from PIL import Image
    img = Image.open(io.BytesIO(_ICON_PNG))

    tmp = tempfile.NamedTemporaryFile(suffix=".ico", delete=False)
    img.save(tmp, format="ICO", sizes=[(64, 64)])
    tmp.close()
    return tmp.name


def get_icon_bytes() -> bytes:
    """Returns raw PNG bytes of the icon."""
    return _ICON_PNG
