#!/usr/bin/env python3
"""
add_style04.py

For every .md file in In03:
  - removes the heading line (any line starting with #)
  - prepends the style descriptor at the top
  - writes the result to a clean In04 folder
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
IN03_DIR = str(BASE_DIR / "In03")
IN04_DIR = str(BASE_DIR / "In04")

STYLE_TEXT = (
    "Style: Screenprint and risograph illustration, misregistered layers, ink bleed, limited palette, rough halftones, paper grain, imperfect edges, clearly printed not photographed"
)


def clear_existing_styled_files(out_dir: str):
    if not os.path.isdir(out_dir):
        return 0
    removed = 0
    for fname in os.listdir(out_dir):
        if not fname.lower().endswith(".md"):
            continue
        os.remove(os.path.join(out_dir, fname))
        removed += 1
    return removed


def main():
    os.makedirs(IN04_DIR, exist_ok=True)
    removed = clear_existing_styled_files(IN04_DIR)
    if removed:
        print(f"cleared  {removed} stale In04 file(s)")

    files = sorted(f for f in os.listdir(IN03_DIR) if f.lower().endswith('.md'))

    if not files:
        print(f"No .md files found in {IN03_DIR}")
        return

    created = 0

    for fname in files:
        src_path = os.path.join(IN03_DIR, fname)
        text = open(src_path, encoding='utf-8').read()

        # Strip all leading heading lines (lines starting with #)
        lines = text.splitlines()
        while lines and lines[0].strip().startswith('#'):
            lines.pop(0)

        # Drop blank lines left at the top after heading removal
        while lines and not lines[0].strip():
            lines.pop(0)

        body     = '\n'.join(lines).strip()
        new_text = STYLE_TEXT + "\n\n" + body + "\n"

        out_path = os.path.join(IN04_DIR, fname)
        out_name = fname

        with open(out_path, 'w', encoding='utf-8') as fh:
            fh.write(new_text)

        print(f"  created  {out_name}")

        created += 1

    print(f"\nDone — {created} file(s) written to {IN04_DIR}")


if __name__ == '__main__':
    main()
