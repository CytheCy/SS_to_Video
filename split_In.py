#!/usr/bin/env python3
"""
split_In.py
Reads /home/cport/MEGA/Obsidian20xx/In.md and writes one .md file per
section into this project's In01 folder.

Each section begins with a heading line like:
    # 02 MC 31 in 2000 sodo
The output filename is derived from that heading, e.g.:
    02_MC_31_in_2000_sodo.md
"""

import re
import os
from pathlib import Path

SOURCE = "/home/cport/MEGA/Obsidian20xx/In.md"
BASE_DIR = Path(__file__).resolve().parent
DEST_DIR = str(BASE_DIR / "In01")

# Matches lines that start a new section: "# " followed by a number then text.
SECTION_RE = re.compile(r'^(#\s+\d+\s+.+)$')


def heading_to_filename(heading: str) -> str:
    """Turn '# 02 MC 31 in 2000 sodo' into '02_MC_31_in_2000_sodo.md'."""
    # Strip the leading "# " marker
    text = re.sub(r'^#+\s*', '', heading).strip()
    # Replace runs of whitespace / non-alphanumeric chars with underscores
    text = re.sub(r'[^\w]+', '_', text)
    text = text.strip('_')
    return text + '.md'


def split_sections(source_path: str):
    """Return a list of (heading_line, body_lines) tuples."""
    with open(source_path, encoding='utf-8') as fh:
        raw_lines = fh.readlines()

    sections = []
    current_heading = None
    current_body = []

    for line in raw_lines:
        stripped = line.rstrip('\n')
        if SECTION_RE.match(stripped):
            if current_heading is not None:
                sections.append((current_heading, current_body))
            current_heading = stripped
            current_body = []
        else:
            if current_heading is not None:
                current_body.append(stripped)

    # Don't forget the last section
    if current_heading is not None:
        sections.append((current_heading, current_body))

    return sections


def write_sections(sections, dest_dir: str):
    os.makedirs(dest_dir, exist_ok=True)

    for heading, body in sections:
        filename = heading_to_filename(heading)
        filepath = os.path.join(dest_dir, filename)

        # Trim trailing blank lines from body
        while body and not body[-1].strip():
            body.pop()

        content = heading + '\n'
        if body:
            content += '\n'.join(body) + '\n'

        with open(filepath, 'w', encoding='utf-8') as fh:
            fh.write(content)

        print(f"  Wrote: {filename}  ({len(body)} lines)")


def main():
    print(f"Source : {SOURCE}")
    print(f"Dest   : {DEST_DIR}\n")

    if not os.path.isfile(SOURCE):
        raise FileNotFoundError(f"Source file not found: {SOURCE}")

    sections = split_sections(SOURCE)
    print(f"Found {len(sections)} sections.\n")

    write_sections(sections, DEST_DIR)
    print(f"\nDone — {len(sections)} files written to:\n  {DEST_DIR}")


if __name__ == '__main__':
    main()
