#!/usr/bin/env python3
"""
add_style02.py

For every .md file in In03:
  - removes the heading line (any line starting with #)
  - prepends the style descriptor at the top
  - writes the result as a NEW file in In04 (never touches In03)

Collision handling for In04:
  If 01_01.md already exists in In04, the new file is named 01_01_01.md.
  If 01_01_01.md already exists too, it becomes 01_01_02.md, and so on.
"""

import os
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[1]
IN03_DIR = str(BASE_DIR / "In03")
IN04_DIR = str(BASE_DIR / "In04")

STYLE_TEXT = (
    "Style: Abstract expressionist illustration, ink wash and watercolor bleed, colors bleeding beyond edges, heavy pigment pooling, distorted anatomy, rough brush strokes, paper texture visible, non-photorealistic, anti-realism"
)


def resolve_output_path(out_dir: str, base_name: str) -> str:
    """
    Return a path in out_dir for base_name that doesn't collide with existing files.

    Collision sequence:
        base_name.md          (original)
        base_stem_01.md
        base_stem_02.md
        ...
    where base_stem is base_name without its .md extension.
    """
    candidate = os.path.join(out_dir, base_name)
    if not os.path.exists(candidate):
        return candidate

    stem = base_name[:-3]   # strip ".md"
    counter = 1
    while True:
        new_name = f"{stem}_{counter:02d}.md"
        candidate = os.path.join(out_dir, new_name)
        if not os.path.exists(candidate):
            return candidate
        counter += 1


def main():
    os.makedirs(IN04_DIR, exist_ok=True)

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

        out_path = resolve_output_path(IN04_DIR, fname)
        out_name = os.path.basename(out_path)

        with open(out_path, 'w', encoding='utf-8') as fh:
            fh.write(new_text)

        if out_name == fname:
            print(f"  created  {out_name}")
        else:
            print(f"  created  {out_name}  (collision — source was {fname})")

        created += 1

    print(f"\nDone — {created} file(s) written to {IN04_DIR}")


if __name__ == '__main__':
    main()
