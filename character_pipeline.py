#!/usr/bin/env python3

import json
import re
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
LEGACY_BASE_DIR = Path("/home/cport/MEGA/Zed/SS to Video")
IN02_DIR = BASE_DIR / "In02"
STYLE_DIR = BASE_DIR / "Style_Setting"
CHARACTER_PROMPT_DIR = BASE_DIR / "Character_Prompts"
CHARACTER_REF_DIR = BASE_DIR / "Character_Refs"
CHARACTER_MANIFEST_PATH = CHARACTER_REF_DIR / "manifest.json"
OBSIDIAN_CHARACTER_DIR = Path("/home/cport/MEGA/Obsidian20xx/Characters")


def project_path(path_value: str | Path) -> Path:
    path = Path(path_value)
    if path.is_absolute():
        try:
            return BASE_DIR / path.relative_to(LEGACY_BASE_DIR)
        except ValueError:
            return path
    return BASE_DIR / path

AGE_YOUNG_KEYWORDS = (
    "young",
    "late twenties",
    "early twenties",
    "twenties",
    "thirties",
    "youthful",
)
AGE_MIDDLE_KEYWORDS = (
    "middle-aged",
    "middle aged",
    "forties",
    "fifties",
)
AGE_OLD_KEYWORDS = (
    "older",
    "elderly",
    "senior",
    "old man",
    "old woman",
    "old face",
    "age spots",
    "weathered face",
    "thinning gray hair",
)
AGE_PATTERN_YEARS_OLD = re.compile(r"\b(\d{1,3})\s*years?\s*old\b", re.IGNORECASE)
AGE_PATTERN_YEAR_OLD = re.compile(
    r"\b(\d{1,3})-year-old\b(?!\s+(?:camry|car|truck|vehicle|dog|cat|house|building|bike))",
    re.IGNORECASE,
)
AGE_PATTERN_WORDS = re.compile(
    r"\bage\s+([a-z]+(?:[- ][a-z]+)?)\b|\b([a-z]+(?:[- ][a-z]+)?)\s*years?\s*old\b",
    re.IGNORECASE,
)
NUMBER_WORDS = {
    "zero": 0,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "eleven": 11,
    "twelve": 12,
    "thirteen": 13,
    "fourteen": 14,
    "fifteen": 15,
    "sixteen": 16,
    "seventeen": 17,
    "eighteen": 18,
    "nineteen": 19,
    "twenty": 20,
    "thirty": 30,
    "forty": 40,
    "fifty": 50,
    "sixty": 60,
    "seventy": 70,
    "eighty": 80,
    "ninety": 90,
}


def read_text(path: Path) -> str:
    return path.read_text(encoding="utf-8").strip()


def slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")
    return slug or "character"


def looks_like_named_character(name: str) -> bool:
    # Skip generic lowercase labels like "dusty lady" that can slip through extraction.
    return any(ch.isupper() for ch in name)


def name_pattern(name: str) -> re.Pattern[str]:
    return re.compile(r"(?<!\w)" + re.escape(name) + r"(?!\w)", re.IGNORECASE)


def normalize_character_name(value: str) -> str:
    name = value.strip()
    name = re.sub(r"^\(\d+\)\s*", "", name)  # "(1) Marvin" -> "Marvin"
    name = re.sub(r"\s*\([^)]*\)\s*$", "", name)  # "Leia (In army...)" -> "Leia"
    name = re.sub(r"\s+", " ", name).strip()
    return name.lower()


def external_character_file_texts(character_name: str) -> tuple[list[str], list[str]]:
    if not OBSIDIAN_CHARACTER_DIR.is_dir():
        return [], []

    target = normalize_character_name(character_name)
    matched_texts: list[str] = []
    matched_paths: list[str] = []

    for path in sorted(OBSIDIAN_CHARACTER_DIR.rglob("*.md")):
        stem = path.stem.strip()
        normalized = normalize_character_name(stem)
        if normalized != target:
            continue
        text = read_text(path)
        if not text:
            continue
        matched_texts.append(text)
        matched_paths.append(str(path))

    return matched_texts, matched_paths


def parse_character_sections(profile_text: str) -> dict[str, list[str]]:
    sections: dict[str, list[str]] = {}
    current: str | None = None
    for raw_line in profile_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        match = re.match(r"^##\s+Section\s+(\S+)", line)
        if match:
            current = match.group(1)
            sections.setdefault(current, [])
            continue
        if current is None:
            continue
        bullet = re.match(r"^[-*]\s+(.+)", line)
        if bullet:
            sections[current].append(bullet.group(1).strip())
    return sections


def unique_phrases(values: list[str]) -> list[str]:
    seen: set[str] = set()
    ordered: list[str] = []
    for value in values:
        key = value.lower()
        if key in seen:
            continue
        seen.add(key)
        ordered.append(value)
    return ordered


def scene_section_label(scene_filename: str) -> str | None:
    match = re.match(r"^(\d+)_\d+", scene_filename)
    if not match:
        return None
    return match.group(1).zfill(2)


def extract_numeric_ages(text: str) -> list[int]:
    ages = [int(m.group(1)) for m in AGE_PATTERN_YEARS_OLD.finditer(text)]
    ages.extend(int(m.group(1)) for m in AGE_PATTERN_YEAR_OLD.finditer(text))
    for match in AGE_PATTERN_WORDS.finditer(text):
        token = (match.group(1) or match.group(2) or "").lower().replace("-", " ").strip()
        if not token:
            continue
        parts = token.split()
        if len(parts) == 1 and parts[0] in NUMBER_WORDS:
            ages.append(NUMBER_WORDS[parts[0]])
            continue
        if len(parts) == 2 and parts[0] in NUMBER_WORDS and parts[1] in NUMBER_WORDS:
            value = NUMBER_WORDS[parts[0]] + NUMBER_WORDS[parts[1]]
            ages.append(value)
    return [age for age in ages if 0 < age < 120]


def classify_age_bucket(descriptions: list[str]) -> str:
    text = " ".join(descriptions).lower()
    ages = extract_numeric_ages(text)
    if ages:
        age = max(ages)
        if age < 40:
            return "young"
        if age < 60:
            return "middle"
        return "old"

    if any(keyword in text for keyword in AGE_OLD_KEYWORDS):
        return "old"
    if any(keyword in text for keyword in AGE_MIDDLE_KEYWORDS):
        return "middle"
    if any(keyword in text for keyword in AGE_YOUNG_KEYWORDS):
        return "young"
    return "unknown"


def section_distance(a: str, b: str) -> int:
    try:
        return abs(int(a) - int(b))
    except ValueError:
        return 10**6


def build_age_variants(sections: dict[str, list[str]]) -> dict[str, dict]:
    if not sections:
        return {"default": {"sections": [], "descriptions": []}}

    variant_sections: dict[str, list[str]] = {}
    section_bucket: dict[str, str] = {}
    unknown_sections: list[str] = []

    for section, descs in sections.items():
        bucket = classify_age_bucket(descs)
        if bucket == "unknown":
            unknown_sections.append(section)
            continue
        section_bucket[section] = bucket
        variant_sections.setdefault(bucket, []).append(section)

    for section in unknown_sections:
        if not section_bucket:
            section_bucket[section] = "default"
            variant_sections.setdefault("default", []).append(section)
            continue
        nearest = min(section_bucket, key=lambda known: section_distance(section, known))
        bucket = section_bucket[nearest]
        section_bucket[section] = bucket
        variant_sections.setdefault(bucket, []).append(section)

    variants: dict[str, dict] = {}
    for variant, sec_labels in variant_sections.items():
        merged: list[str] = []
        for sec in sorted(sec_labels):
            merged.extend(sections.get(sec, []))
        variants[variant] = {
            "sections": sorted(sec_labels),
            "descriptions": unique_phrases(merged),
        }
    return variants


def render_variant_profile_text(
    variant_label: str,
    sections: list[str],
    descriptions: list[str],
    external_notes: list[str] | None = None,
) -> str:
    lines = [f"Age variant focus: {variant_label}"]
    if sections:
        lines.append(f"Sections: {', '.join(sections)}")
    lines.append("")
    lines.append("Visual traits:")
    for phrase in descriptions:
        lines.append(f"- {phrase}")
    if external_notes:
        lines.append("")
        lines.append("External character notes (merge with above traits):")
        for note in external_notes:
            lines.append(f"- {note}")
    return "\n".join(lines).strip()


def load_character_profiles(scene_dir: Path = IN02_DIR) -> dict[str, str]:
    profiles: dict[str, str] = {}
    for path in sorted(scene_dir.glob("Character *.md")):
        name = path.stem[len("Character "):].strip()
        if looks_like_named_character(name):
            profiles[name] = read_text(path)
    return profiles


def load_scene_files(scene_dir: Path = IN02_DIR) -> list[tuple[str, str]]:
    scenes: list[tuple[str, str]] = []
    for path in sorted(scene_dir.glob("*.md")):
        if path.name.startswith("Character "):
            continue
        scenes.append((path.name, read_text(path)))
    return scenes


def extract_characters_from_text(text: str, names: list[str]) -> list[str]:
    found = [name for name in names if name_pattern(name).search(text)]
    return sorted(found)


def collect_recurring_characters(
    scene_dir: Path = IN02_DIR,
    min_scene_count: int = 1,
) -> list[dict]:
    profiles = load_character_profiles(scene_dir)
    names = sorted(profiles)
    scene_files = load_scene_files(scene_dir)

    recurring: list[dict] = []
    for name in names:
        appearing_in = [
            fname for fname, text in scene_files
            if name_pattern(name).search(text)
        ]
        if len(appearing_in) < min_scene_count:
            continue

        base_slug = slugify(name)
        profile_text = profiles[name]
        external_texts, external_paths = external_character_file_texts(name)
        profile_sections = parse_character_sections(profile_text)
        variants = build_age_variants(profile_sections)

        multi_variant = len(variants) > 1
        for variant_label, variant_data in variants.items():
            variant_slug = (
                f"{base_slug}_{variant_label}" if multi_variant and variant_label != "default" else base_slug
            )
            variant_sections = set(variant_data["sections"])
            variant_scene_files = [
                fname for fname in appearing_in
                if not variant_sections or scene_section_label(fname) in variant_sections
            ]
            if not variant_scene_files:
                variant_scene_files = appearing_in

            recurring.append({
                "name": name,
                "slug": variant_slug,
                "base_slug": base_slug,
                "variant_label": variant_label,
                "variant_name": variant_slug,
                "scene_count": len(variant_scene_files),
                "scene_files": variant_scene_files,
                "sections": sorted(variant_sections),
                "profile_path": str(scene_dir / f"Character {name}.md"),
                "external_profile_paths": external_paths,
                "prompt_path": str(CHARACTER_PROMPT_DIR / f"{variant_slug}.md"),
                "image_path": str(CHARACTER_REF_DIR / f"{variant_slug}.png"),
                "profile_text": render_variant_profile_text(
                    variant_label=variant_label,
                    sections=sorted(variant_sections),
                    descriptions=variant_data["descriptions"],
                    external_notes=external_texts,
                ),
            })

    return recurring


def save_manifest(entries: list[dict], manifest_path: Path = CHARACTER_MANIFEST_PATH) -> None:
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    payload = []
    for entry in entries:
        payload.append({
            "name": entry["name"],
            "slug": entry["slug"],
            "base_slug": entry.get("base_slug", entry["slug"]),
            "variant_label": entry.get("variant_label", "default"),
            "variant_name": entry.get("variant_name", entry["slug"]),
            "scene_count": entry["scene_count"],
            "scene_files": entry["scene_files"],
            "sections": entry.get("sections", []),
            "profile_path": entry["profile_path"],
            "external_profile_paths": entry.get("external_profile_paths", []),
            "prompt_path": entry["prompt_path"],
            "image_path": entry["image_path"],
        })
    manifest_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def load_manifest(manifest_path: Path = CHARACTER_MANIFEST_PATH) -> list[dict]:
    if not manifest_path.is_file():
        return []
    entries = json.loads(manifest_path.read_text(encoding="utf-8"))
    for entry in entries:
        for key in ("profile_path", "prompt_path", "image_path"):
            if key in entry:
                entry[key] = str(project_path(entry[key]))
    return entries
