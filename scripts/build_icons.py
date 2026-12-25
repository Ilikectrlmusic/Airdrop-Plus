"""Builds the Windows and iPhone icon files from static/icon.svg.

Run it after changing the drawing:  .venv\\Scripts\\python scripts\\build_icons.py
Edge, which comes with Windows, does the drawing.
"""
import os
import subprocess
import tempfile
from pathlib import Path

from PIL import Image

STATIC = Path(__file__).resolve().parent.parent / 'static'
EDGE = Path(os.environ['ProgramFiles(x86)'], 'Microsoft', 'Edge', 'Application', 'msedge.exe')
WINDOWS_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
DRAWN_SIZE = 1024
TILE_SIZE = 512
DRAWING_SIZE_ON_TILE = 380


def draw(svg: Path) -> Image.Image:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        page, shot = Path(folder, 'icon.html'), Path(folder, 'icon.png')
        page.write_text(
            f'<body style="margin:0"><img src="{svg.as_uri()}" width="{DRAWN_SIZE}" style="display:block">',
            encoding='utf-8',
        )
        subprocess.run([
            EDGE, '--headless=new', '--disable-gpu', '--no-first-run', '--hide-scrollbars',
            '--default-background-color=00000000', f'--user-data-dir={Path(folder, "profile")}',
            f'--window-size={DRAWN_SIZE},{DRAWN_SIZE}', f'--screenshot={shot}', page.as_uri(),
        ], check=True, timeout=60, capture_output=True)
        with Image.open(shot) as image:
            return image.convert('RGBA')


def on_tile(drawing: Image.Image, ground: str) -> Image.Image:
    """The drawing in the middle of a square. The iPhone rounds the corners itself."""
    tile = Image.new('RGBA', (TILE_SIZE, TILE_SIZE), ground)
    small = drawing.resize((DRAWING_SIZE_ON_TILE, DRAWING_SIZE_ON_TILE), Image.Resampling.LANCZOS)
    tile.alpha_composite(small, ((TILE_SIZE - DRAWING_SIZE_ON_TILE) // 2,) * 2)
    return tile


def main() -> None:
    drawing = draw(STATIC / 'icon.svg')
    drawing.save(STATIC / 'icon.ico', sizes=[(size, size) for size in WINDOWS_SIZES])
    # iOS turns a plain white ground black for its dark home screen.
    on_tile(drawing, '#ffffff').convert('RGB').save(STATIC / 'touch-icon.png', optimize=True)
    # Newer iOS versions put a see-through icon on a light, dark or glass tile of their own.
    on_tile(drawing, '#ffffff00').save(STATIC / 'touch-icon-clear.png', optimize=True)


if __name__ == '__main__':
    main()
