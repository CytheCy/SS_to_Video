#!/usr/bin/env python3
"""
make_tti.py

Reads scene files from In02, enriches each one with:
  - character physical profiles (from Character *.md files in In02)
  - world setting  (from Style_Setting/setting.md)
  - visual style   (from Style_Setting/style.md)

Sends everything to OpenRouter and writes a self-contained, optimised
TTI storyboard prompt for each scene into In03.

Output filenames mirror In02:  02_01.md → In03/02_01.md
"""

import os
import re
import time
import requests
from pathlib import Path

# ─────────────────────────────────────────────
#  CONFIGURATION  ← edit these lines
#  API key is read from the OPENROUTER_API_KEY env var first.
#  Set it with:  export OPENROUTER_API_KEY="sk-or-v1-..."
# ─────────────────────────────────────────────
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "sk-or-v1-PASTE-YOUR-KEY-HERE")
MODEL              = "openai/gpt-4o-mini"            # any OpenRouter model slug
YOUR_SITE_URL      = "https://yoursite.example.com"
YOUR_SITE_NAME     = "SS-to-Video"
# ─────────────────────────────────────────────

BASE_DIR       = Path(__file__).resolve().parent
SCENE_DIR      = str(BASE_DIR / "In02")
STYLE_SET_DIR  = str(BASE_DIR / "Style_Setting")
DEST_DIR       = str(BASE_DIR / "In03")

API_URL        = "https://openrouter.ai/api/v1/chat/completions"
PAUSE_BETWEEN  = 2          # seconds between API calls


# ── System prompt ─────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are a world-class TTI (text-to-image) prompt engineer and storyboard
supervisor. Your sole job is to transform scene briefs into the most
effective possible single-file TTI prompt for a storyboard illustrator.

You will receive:
  [SCENE]       – a scene description including characters, framing, action.
  [RENDER_TYPE] – visual treatment directive for the scene.
  [CHARACTERS]  – physical profiles for every named character in the scene.
  [SETTING]     – the world's visual environment rules.
  [STYLE]       – the overarching visual style to apply to every image.

Your output must be a single block of rich, concrete, comma-separated visual
descriptors — NO headings, NO bullet points, NO labels, NO explanation.
Write it as one flowing TTI prompt that a diffusion model can ingest directly.

Rules:
1. SELF-CONTAINED. The output must work completely on its own. Anyone reading
   only the output file must know exactly what is in the frame.
2. CHARACTERS. Weave in every relevant physical detail from [CHARACTERS]
   (skin tone, hair, clothing, build, expression, posture) so the image model
   can reproduce them accurately. Use their names in the prompt.
3. SCENE. Describe the exact moment: what is happening, where everyone stands,
   what objects are prominent, what the light source is, shadows, reflections.
4. SETTING. Ground the scene in the world's visual environment. Pull specific
   details from [SETTING] that fit this scene's location — don't list them all,
   choose the ones that belong here.
5. STYLE. End the prompt with the style tags from [STYLE]. Apply the style
   to every descriptor — colour, focus, line quality, texture, etc.
5b. RENDER TYPE DIRECTIVE. Follow [RENDER_TYPE] as a hard constraint:
   - cinematic: normal storyboard still with camera/framing language.
   - concept_map: infographic-like systems diagram, nodes, connections,
     labeled pathways, architecture relationships, technical legibility.
   - blueprint: technical drafting sheet, orthographic views, callouts,
     measurement annotations, engineering layout.
   - cad_visualization: 3D industrial design render, exploded/isometric views,
     material and geometry emphasis, virtual prototype realism.
   - product_showcase: hero product presentation, clean studio composition,
     multiple product-angle hints, premium commercial reveal.
5c. MEDIUM DISCIPLINE. Do not make the final image photorealistic or
    photographic unless [STYLE] explicitly asks for that. Character identity
    details must transfer without changing the intended illustration medium.
6. CAMERA. State the framing clearly: e.g.
   "medium shot, slightly low angle, shallow depth of field".
7. ATMOSPHERE. Include lighting quality, time of day, weather, mood, and
   colour palette as specific descriptors.
8. LENGTH & FORMAT. Aim for 120–220 words. Write one continuous paragraph,
   no line breaks inside it. Dense, specific, visual.
9. DO NOT include any character details from [CHARACTERS] that belong to a
   character NOT present in this scene.
10. DO NOT repeat the same descriptor twice.
"""

USER_TEMPLATE = """\
[SCENE]
{scene}

[RENDER_TYPE]
{render_type}

[CHARACTERS]
{characters}

[SETTING]
{setting}

[STYLE]
{style}

Write the TTI prompt now.
"""


# ── Load helpers ──────────────────────────────────────────────────────────────

def read_file(path: str) -> str:
    with open(path, encoding='utf-8') as fh:
        return fh.read().strip()


def load_style_setting(style_set_dir: str) -> tuple[str, str]:
    """Return (setting_text, style_text). Exits with message if missing."""
    setting_path = os.path.join(style_set_dir, "setting.md")
    style_path   = os.path.join(style_set_dir, "style.md")
    missing = [p for p in (setting_path, style_path) if not os.path.isfile(p)]
    if missing:
        for p in missing:
            print(f"  ✗ Missing: {p}")
        raise SystemExit("Place setting.md and style.md in the Style_Setting folder.")
    return read_file(setting_path), read_file(style_path)


def load_character_files(scene_dir: str) -> dict[str, str]:
    """
    Read every 'Character <name>.md' in scene_dir.
    Returns { "Marvin": "<full file text>", ... }
    """
    chars = {}
    for fname in os.listdir(scene_dir):
        m = re.match(r'^Character\s+(.+)\.md$', fname, re.IGNORECASE)
        if m:
            name = m.group(1).strip()
            chars[name] = read_file(os.path.join(scene_dir, fname))
    return chars


def load_scene_files(scene_dir: str) -> list[tuple[str, str]]:
    """
    Return sorted list of (filename, text) for every scene file in scene_dir.
    Scene files are named like 02_01.md — exclude Character files.
    """
    results = []
    for fname in sorted(os.listdir(scene_dir)):
        if not fname.lower().endswith('.md'):
            continue
        if fname.lower().startswith('character '):
            continue
        fpath = os.path.join(scene_dir, fname)
        results.append((fname, read_file(fpath)))
    return results


def clear_existing_tti_files(dest_dir: str):
    if not os.path.isdir(dest_dir):
        return 0
    removed = 0
    for fname in os.listdir(dest_dir):
        if not fname.lower().endswith(".md"):
            continue
        os.remove(os.path.join(dest_dir, fname))
        removed += 1
    return removed


def characters_in_scene(scene_text: str, all_chars: dict[str, str]) -> dict[str, str]:
    """
    Return the subset of all_chars whose names appear in scene_text.
    Case-insensitive whole-word search.
    """
    found = {}
    for name, profile in all_chars.items():
        pattern = r'\b' + re.escape(name) + r'\b'
        if re.search(pattern, scene_text, re.IGNORECASE):
            found[name] = profile
    return found


# ── API call ──────────────────────────────────────────────────────────────────

def call_openrouter(
    scene: str,
    render_type: str,
    characters: str,
    setting: str,
    style: str,
) -> str:
    headers = {
        "Authorization": f"Bearer {OPENROUTER_API_KEY}",
        "HTTP-Referer": YOUR_SITE_URL,
        "X-Title": YOUR_SITE_NAME,
        "Content-Type": "application/json",
    }
    payload = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": USER_TEMPLATE.format(
                scene=scene,
                render_type=render_type,
                characters=characters if characters else "(no named characters in this scene)",
                setting=setting,
                style=style,
            )},
        ],
        "temperature": 0.5,
    }

    response = requests.post(API_URL, headers=headers, json=payload, timeout=120)
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip()


# ── Output writer ─────────────────────────────────────────────────────────────

def write_tti_file(fname: str, original_heading: str, tti_prompt: str, dest_dir: str):
    """
    Write the TTI prompt to In03/<fname>.
    Preserves the original heading so files are traceable.
    """
    os.makedirs(dest_dir, exist_ok=True)
    fpath = os.path.join(dest_dir, fname)

    content = f"{original_heading}\n\n{tti_prompt}\n"
    with open(fpath, 'w', encoding='utf-8') as fh:
        fh.write(content)


def extract_heading(text: str) -> str:
    """Return the first line if it looks like a heading, else empty string."""
    first = text.splitlines()[0].strip() if text else ''
    return first if first.startswith('#') else ''


def extract_render_type(scene_text: str) -> str:
    match = re.search(r'(?im)^render\s*type\s*:\s*([a-z_ ]+)\s*$', scene_text)
    if not match:
        return "cinematic"
    cleaned = match.group(1).strip().lower().replace(" ", "_")
    valid = {"cinematic", "concept_map", "blueprint", "cad_visualization", "product_showcase"}
    return cleaned if cleaned in valid else "cinematic"


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print(f"Scenes  : {SCENE_DIR}")
    print(f"Style   : {STYLE_SET_DIR}")
    print(f"Dest    : {DEST_DIR}")
    print(f"Model   : {MODEL}\n")

    os.makedirs(DEST_DIR, exist_ok=True)
    removed = clear_existing_tti_files(DEST_DIR)
    if removed:
        print(f"Cleared stale TTI files : {removed}")

    # Load shared context
    setting_text, style_text = load_style_setting(STYLE_SET_DIR)
    all_chars                = load_character_files(SCENE_DIR)
    scene_files              = load_scene_files(SCENE_DIR)

    print(f"Character profiles loaded : {len(all_chars)}")
    if all_chars:
        print(f"  ({', '.join(sorted(all_chars))})")
    print(f"Scene files to process   : {len(scene_files)}\n")

    if not scene_files:
        print("No scene files found in In02. Exiting.")
        return

    success = 0
    for idx, (fname, scene_text) in enumerate(scene_files):
        heading = extract_heading(scene_text)
        label   = heading if heading else fname
        render_type = extract_render_type(scene_text)

        print(f"[{idx+1}/{len(scene_files)}] {fname}")
        print(f"    Render type: {render_type}")

        # Find which characters appear in this scene
        relevant_chars = characters_in_scene(scene_text, all_chars)
        if relevant_chars:
            char_block = "\n\n---\n\n".join(
                f"### {name}\n{profile}"
                for name, profile in sorted(relevant_chars.items())
            )
            print(f"    Characters : {', '.join(sorted(relevant_chars))}")
        else:
            char_block = ""
            print(f"    Characters : (none named)")

        try:
            tti_prompt = call_openrouter(
                scene    = scene_text,
                render_type=render_type,
                characters = char_block,
                setting  = setting_text,
                style    = style_text,
            )

            write_tti_file(fname, heading, tti_prompt, DEST_DIR)
            # Preview: first 120 chars of prompt
            preview = tti_prompt[:120].replace('\n', ' ')
            print(f"    ✓ Written  → {preview}…")
            success += 1

        except requests.HTTPError as e:
            print(f"    ✗ HTTP error: {e}")
        except Exception as e:
            print(f"    ✗ Error: {e}")

        if idx < len(scene_files) - 1:
            time.sleep(PAUSE_BETWEEN)

    print(f"\n{'─'*52}")
    print(f"  Completed : {success} / {len(scene_files)} scene files")
    print(f"  Output    : {DEST_DIR}")
    print(f"{'─'*52}")


if __name__ == '__main__':
    main()
