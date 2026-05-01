#!/usr/bin/env python3
"""
make_scenes.py

Reads every .md file in In01, sends the prose to OpenRouter, and:
  1. Generates one storyboard scene per paragraph and writes a detailed
     TTI visual description for each paragraph → In02/<section>_<paragraph>.md
     including render directives for tech-exposition paragraphs.
  2. Extracts visual character descriptions for every named character and
     writes / updates → In02/Character <name>.md
     (new details from later sections are appended; existing entries are
     never overwritten or duplicated.)
"""

import os
import re
import json
import time
import requests
from pathlib import Path

# ─────────────────────────────────────────────
#  CONFIGURATION  ← edit these lines
#  The API key is read from the OPENROUTER_API_KEY environment variable
#  first (set with: export OPENROUTER_API_KEY="sk-or-v1-...").
#  If that variable isn't set, the hardcoded value below is used instead.
# ─────────────────────────────────────────────
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "sk-or-v1-PASTE-YOUR-KEY-HERE")
MODEL              = "openai/gpt-4o-mini"            # any OpenRouter model slug
YOUR_SITE_URL      = "https://yoursite.example.com"  # optional – shows in OR dashboard
YOUR_SITE_NAME     = "SS-to-Video"                   # optional – shows in OR dashboard
# ─────────────────────────────────────────────

BASE_DIR = Path(__file__).resolve().parent
SOURCE_DIR = str(BASE_DIR / "In01")
DEST_DIR   = str(BASE_DIR / "In02")

API_URL    = "https://openrouter.ai/api/v1/chat/completions"

# Seconds to wait between API calls to avoid rate limits
PAUSE_BETWEEN_FILES = 2


# ── Prompts ───────────────────────────────────────────────────────────────────

SYSTEM_PROMPT = """\
You are a professional storyboard director and visual development artist.
You read exactly one prose paragraph and do two jobs at once:

════════════════════════════════════════
JOB 1 — ONE STORYBOARD SCENE
════════════════════════════════════════
Write exactly one rich visual scene description suitable as a text-to-image
(TTI) storyboard prompt for this paragraph.

First classify the paragraph's visual treatment type:
- "cinematic" for standard narrative/action moments.
- "concept_map" for idea-dense speculative tech explanation where a diagrammatic
  map of systems/flows/connections would communicate better than a normal scene.
- "blueprint" for technical drafting style with engineering callouts, measured
  components, sectional views, and construction details.
- "cad_visualization" for 3D industrial design or virtual prototype views.
- "product_showcase" for hero product framing of a speculative device/system.

If the paragraph heavily explains speculative technology, standards, networks,
infrastructure, devices, or system behavior, prefer one of:
concept_map / blueprint / cad_visualization / product_showcase (not cinematic).

The scene description must cover ALL of these layers:
  • CHARACTERS  – Name every character present. Describe their appearance:
                   age, build, skin tone, hair colour/style, clothing
                   (colour, style, condition), expression, posture, gesture.
  • FOREGROUND  – What is closest to the camera? Key actions, objects,
                   textures, details the eye lands on first.
  • MIDGROUND   – Characters or objects between foreground and background.
  • BACKGROUND  – Full environment: architecture, landscape, sky, horizon.
  • ATMOSPHERE  – Time of day, season, weather, mood, colour palette,
                   quality and direction of light, any smoke/haze/rain etc.
  • CAMERA/FRAMING – e.g. wide establishing shot, over-the-shoulder medium
                   shot, extreme close-up, bird's-eye view, etc.

Rules for scenes:
- Generate exactly one scene output for this paragraph.
- Write in present tense, as if describing a freeze-frame still image.
- Describe only what is VISIBLE — do not summarise plot or inner thoughts.
- Do not contradict the prose; you may add reasonable visual detail where
  the prose is silent.
- Use character names exactly as they appear in the prose.
- CRITICAL PRONOUN RULE: NEVER use pronouns ("He", "She", "They", "It") as character names.
  If a character is referred to by a pronoun in the paragraph, use the provided
  PREVIOUS CONTEXT to resolve the pronoun to their actual name.

════════════════════════════════════════
JOB 2 — CHARACTER VISUAL PROFILES
════════════════════════════════════════
From the same prose, extract every visual or physical description of every
NAMED character. Include:
  - Physical traits: height, build, age, skin tone, hair, eyes, face shape,
    distinguishing features, gait, posture.
  - Clothing and accessories mentioned in this passage.
  - Expressions or mannerisms described as habitual or characteristic.

Rules for characters:
- Only include details explicitly stated or strongly implied by the prose.
- Do not invent details.
- Unnamed background figures (e.g. "a dusty lady", "a man in a cap") do NOT
  get a character entry — named characters only.
- CRITICAL PRONOUN RULE: Do NOT create character entries for pronouns ("he", "she", "him", "her", etc.).
  Resolve pronouns to the named character using the PREVIOUS CONTEXT.
- Each description item should be a concise, self-contained phrase
  (not a full sentence) so it can be appended as a bullet point.
  Example good phrase: "salt-and-pepper Afro with a bald spot at the back"
  Example bad phrase:  "Marvin has a salt-and-pepper Afro"

════════════════════════════════════════
OUTPUT FORMAT
════════════════════════════════════════
Return a single JSON object — nothing outside it, no markdown fences,
no preamble, no trailing commentary:

{
  "scene": {
    "title": "Short evocative title (4-7 words)",
    "description": "Full layered visual description ...",
    "render_type": "cinematic | concept_map | blueprint | cad_visualization | product_showcase",
    "tech_focus": "Short phrase describing the central speculative technology topic, empty string if not tech-focused",
    "characters_present": ["Exact Name 1", "Exact Name 2"]
  },
  "characters": [
    {
      "name": "Exact name as written in the prose",
      "descriptions": [
        "concise visual trait phrase",
        "another visual trait phrase"
      ]
    }
  ]
}

If no named characters appear, return "characters": [].
"""

USER_TEMPLATE = """\
Paragraph {para_num} from section {sec_num}. Apply both jobs and return the JSON.

--- PREVIOUS CONTEXT (For pronoun resolution ONLY. Do NOT generate scenes or characters for this text) ---
{previous_context}

--- BEGIN PARAGRAPH (Generate your scene and character descriptions from THIS text ONLY) ---
{paragraph}
--- END PARAGRAPH ---
"""


# ── API ───────────────────────────────────────────────────────────────────────

def call_openrouter(paragraph: str, sec_num: str, para_num: int, previous_context: str) -> dict:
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
                paragraph=paragraph, sec_num=sec_num, para_num=para_num, previous_context=previous_context)},
        ],
        "temperature": 0.4,
    }

    response = requests.post(API_URL, headers=headers, json=payload, timeout=120)
    response.raise_for_status()

    content = response.json()["choices"][0]["message"]["content"].strip()

    # Strip any accidental markdown fences the model wraps around the JSON
    content = re.sub(r'^```(?:json)?\s*', '', content, flags=re.MULTILINE)
    content = re.sub(r'```\s*$',          '', content, flags=re.MULTILINE)
    content = content.strip()

    return json.loads(content)


# ── Section file helpers ──────────────────────────────────────────────────────

def extract_section_number(heading: str) -> str:
    """'# 02 MC 31 in 2000 sodo'  →  '02'"""
    m = re.match(r'^#+\s*(\d+)', heading.strip())
    return m.group(1).zfill(2) if m else "00"


def read_md_files(source_dir: str):
    """Yield (filepath, section_number, full_text) for every .md in source_dir."""
    paths = sorted(p for p in os.listdir(source_dir) if p.lower().endswith('.md'))
    for fname in paths:
        fpath = os.path.join(source_dir, fname)
        with open(fpath, encoding='utf-8') as fh:
            text = fh.read()
        first_line = text.splitlines()[0] if text.strip() else ''
        sec_num = extract_section_number(first_line)
        yield fpath, sec_num, text


def clear_existing_scene_files(dest_dir: str):
    """Remove stale derived scene files while preserving character assets elsewhere."""
    if not os.path.isdir(dest_dir):
        return 0
    removed = 0
    for fname in os.listdir(dest_dir):
        if not fname.lower().endswith(".md"):
            continue
        if fname.startswith("Character "):
            continue
        os.remove(os.path.join(dest_dir, fname))
        removed += 1
    return removed


def split_paragraphs(section_text: str) -> list[str]:
    lines = section_text.splitlines()
    if lines and lines[0].strip().startswith("#"):
        lines = lines[1:]
    body = "\n".join(lines).strip()
    if not body:
        return []
    paragraphs = [p.strip() for p in re.split(r"\n\s*\n+", body) if p.strip()]
    if len(paragraphs) > 1:
        return paragraphs

    # Some story files use single returns between paragraphs instead of blank lines.
    line_paragraphs = [line.strip() for line in lines if line.strip()]
    return line_paragraphs


TECH_KEYWORDS = (
    "network", "wireless", "protocol", "infrastructure", "bandwidth", "latency",
    "radio", "broadcast", "frequency", "tera", "peta", "hertz", "standards",
    "internet", "device", "system", "sensor", "relay", "signal", "hardware",
    "software", "firmware", "architecture", "automation", "ai", "asi", "model",
    "compute", "datacenter", "satellite", "telemetry", "cad", "blueprint",
)
TECH_RENDER_TYPES = ("concept_map", "blueprint", "cad_visualization", "product_showcase")
VALID_RENDER_TYPES = ("cinematic",) + TECH_RENDER_TYPES


def is_speculative_tech_paragraph(paragraph: str) -> bool:
    text = paragraph.lower()
    hits = sum(1 for token in TECH_KEYWORDS if token in text)
    return hits >= 3


def render_type_for_tech_paragraph(sec_num: str, para_num: int) -> str:
    try:
        section_index = int(sec_num)
    except ValueError:
        section_index = 0
    idx = (section_index * 101 + para_num) % len(TECH_RENDER_TYPES)
    return TECH_RENDER_TYPES[idx]


def normalize_render_type(value: str) -> str:
    cleaned = (value or "").strip().lower().replace(" ", "_")
    return cleaned if cleaned in VALID_RENDER_TYPES else "cinematic"


def derive_tech_focus(paragraph: str) -> str:
    cleaned = " ".join(paragraph.split())
    if not cleaned:
        return ""
    return cleaned[:120].rstrip(" .,;:")


# ── Scene file helpers ────────────────────────────────────────────────────────

def write_scene_file(
    sec_num: str,
    para_num: int,
    title: str,
    description: str,
    render_type: str,
    tech_focus: str,
    characters_present: list,
    dest_dir: str,
):
    os.makedirs(dest_dir, exist_ok=True)
    scene_label = f"{sec_num}_{str(para_num).zfill(2)}"
    filepath    = os.path.join(dest_dir, f"{scene_label}.md")
    with open(filepath, 'w', encoding='utf-8') as fh:
        fh.write(f"# {scene_label} {title}\n\n")
        fh.write(f"Render Type: {render_type}\n")
        if tech_focus:
            fh.write(f"Tech Focus: {tech_focus}\n")
        if characters_present:
            fh.write(f"Characters Present: {', '.join(characters_present)}\n")
        fh.write(f"\n{description}\n")
    print(f"      scene → {scene_label}.md  ({title}, {render_type})")


# ── Character file helpers ────────────────────────────────────────────────────

def char_filepath(name: str, dest_dir: str) -> str:
    return os.path.join(dest_dir, f"Character {name}.md")


def load_existing_character(name: str, dest_dir: str) -> dict:
    """
    Parse an existing 'Character <name>.md' into:
        { "02": ["phrase", "phrase", ...], "06": [...], ... }
    Returns an empty dict if the file does not exist.
    """
    fpath = char_filepath(name, dest_dir)
    if not os.path.isfile(fpath):
        return {}

    data            = {}
    current_section = None

    with open(fpath, encoding='utf-8') as fh:
        for raw in fh:
            line = raw.rstrip('\n')
            # Section header:  ## Section 02
            m = re.match(r'^##\s+Section\s+(\S+)', line)
            if m:
                current_section = m.group(1)
                data.setdefault(current_section, [])
                continue
            # Bullet point
            m2 = re.match(r'^\s*[-*]\s+(.+)', line)
            if m2 and current_section is not None:
                data[current_section].append(m2.group(1).strip())

    return data


def save_character_file(name: str, all_sections: dict, dest_dir: str):
    """
    (Re)write the character file from the merged all_sections dict.
    Format:

        # Character Marvin

        ## Section 02
        - hollow cheeks with a hint of dimples
        - hair blends curls and waves
        ...

        ## Section 06
        - bald spot on the back of his salt-and-pepper Afro
        ...
    """
    fpath = char_filepath(name, dest_dir)
    lines = [f"# Character {name}", ""]

    for sec_label in sorted(all_sections.keys()):
        descs = all_sections[sec_label]
        if not descs:
            continue
        lines.append(f"## Section {sec_label}")
        lines.append("")
        for d in descs:
            lines.append(f"- {d}")
        lines.append("")

    with open(fpath, 'w', encoding='utf-8') as fh:
        fh.write('\n'.join(lines).rstrip() + '\n')


def update_character_files(characters: list, sec_num: str, dest_dir: str):
    """
    For each named character, merge new descriptions into their file.
    Phrases already recorded (case-insensitive) are not duplicated.
    """
    os.makedirs(dest_dir, exist_ok=True)

    for char in characters:
        name  = char.get("name", "").strip()
        descs = [d.strip() for d in char.get("descriptions", []) if d.strip()]
        if not name or not descs:
            continue

        existing     = load_existing_character(name, dest_dir)
        already_have = {d.lower() for d in existing.get(sec_num, [])}
        new_descs    = [d for d in descs if d.lower() not in already_have]

        is_new_file  = not os.path.isfile(char_filepath(name, dest_dir))

        if new_descs:
            existing.setdefault(sec_num, []).extend(new_descs)
            save_character_file(name, existing, dest_dir)
            tag = "created" if is_new_file else "updated"
            print(f"      char  → Character {name}.md  [{tag}, "
                  f"+{len(new_descs)} detail(s) from section {sec_num}]")
        else:
            print(f"      char  → Character {name}.md  "
                  f"[no new details in section {sec_num}]")


# ── Main ──────────────────────────────────────────────────────────────────────

def main():
    print(f"Source : {SOURCE_DIR}")
    print(f"Dest   : {DEST_DIR}")
    print(f"Model  : {MODEL}\n")

    os.makedirs(DEST_DIR, exist_ok=True)
    removed = clear_existing_scene_files(DEST_DIR)
    if removed:
        print(f"Cleared stale scene files: {removed}\n")

    md_files = list(read_md_files(SOURCE_DIR))
    if not md_files:
        print("No .md files found in source directory. Exiting.")
        return

    print(f"Found {len(md_files)} section file(s).\n")

    total_scenes = 0

    for idx, (fpath, sec_num, prose) in enumerate(md_files):
        fname = os.path.basename(fpath)
        print(f"[{idx+1}/{len(md_files)}] {fname}  (section {sec_num})")

        paragraphs = split_paragraphs(prose)
        if not paragraphs:
            print("    ⚠  No prose paragraphs found — skipping.")
            continue
        print(f"    Paragraphs: {len(paragraphs)}")

        section_named_characters: dict[str, list[str]] = {}

        for para_idx, paragraph in enumerate(paragraphs, start=1):
            prev_paras = paragraphs[:para_idx - 1]
            previous_context = "\n\n".join(prev_paras) if prev_paras else "(No previous context for this paragraph)"

            try:
                result = call_openrouter(paragraph, sec_num, para_idx, previous_context)
                scene = result.get("scene", {})
                title = scene.get("title", "").strip()
                description = scene.get("description", "").strip()
                model_render_type = normalize_render_type(scene.get("render_type", ""))
                tech_focus = scene.get("tech_focus", "").strip()
                characters_present = scene.get("characters_present", [])
                characters = result.get("characters", [])

                tech_like = is_speculative_tech_paragraph(paragraph)
                if tech_like and model_render_type == "cinematic":
                    render_type = render_type_for_tech_paragraph(sec_num, para_idx)
                elif tech_like and model_render_type in TECH_RENDER_TYPES:
                    render_type = model_render_type
                elif not tech_like and model_render_type in TECH_RENDER_TYPES:
                    render_type = "cinematic"
                else:
                    render_type = model_render_type

                if not tech_focus and tech_like:
                    tech_focus = derive_tech_focus(paragraph)

                if description:
                    if not title:
                        title = f"Paragraph {para_idx}"
                    write_scene_file(
                        sec_num=sec_num,
                        para_num=para_idx,
                        title=title,
                        description=description,
                        render_type=render_type,
                        tech_focus=tech_focus,
                        characters_present=characters_present,
                        dest_dir=DEST_DIR,
                    )
                    total_scenes += 1
                else:
                    print(f"      ⚠  Paragraph {para_idx}: no scene description returned.")

                for char in characters:
                    name = char.get("name", "").strip()
                    descs = [d.strip() for d in char.get("descriptions", []) if d.strip()]
                    if not name or not descs:
                        continue
                    section_named_characters.setdefault(name, []).extend(descs)

            except requests.HTTPError as e:
                print(f"      ✗ Paragraph {para_idx} HTTP error: {e}")
            except json.JSONDecodeError as e:
                print(f"      ✗ Paragraph {para_idx} JSON parse error: {e}")
                print("        Model returned non-JSON. Try a different model slug.")
            except Exception as e:
                print(f"      ✗ Paragraph {para_idx} unexpected error: {e}")

            if para_idx < len(paragraphs):
                time.sleep(PAUSE_BETWEEN_FILES)

        named = [
            {"name": name, "descriptions": descs}
            for name, descs in sorted(section_named_characters.items())
            if name and descs
        ]
        if named:
            print(f"    {len(named)} named character(s):")
            update_character_files(named, sec_num, DEST_DIR)
        else:
            print("    (no named characters found)")

        if idx < len(md_files) - 1:
            time.sleep(PAUSE_BETWEEN_FILES)

    # ── Summary ──────────────────────────────────────────────────────────────
    char_files = (
        len([f for f in os.listdir(DEST_DIR) if f.startswith("Character ")])
        if os.path.isdir(DEST_DIR) else 0
    )
    print(f"\n{'─'*52}")
    print(f"  Scene files written : {total_scenes}")
    print(f"  Character files     : {char_files}")
    print(f"  Output directory    : {DEST_DIR}")
    print(f"{'─'*52}")


if __name__ == '__main__':
    main()
