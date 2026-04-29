#!/usr/bin/env python3
"""
Build one OpenRouter-generated portrait prompt for each named character.
The prompt files become inputs for Runware character reference generation.
"""

import json
import os
import re
import time
from pathlib import Path

import requests

from character_pipeline import (
    CHARACTER_PROMPT_DIR,
    STYLE_DIR,
    collect_recurring_characters,
    save_manifest,
)

# OpenRouter configuration
OPENROUTER_API_KEY = os.environ.get("OPENROUTER_API_KEY", "sk-or-v1-PASTE-YOUR-KEY-HERE")
MODEL = "openai/gpt-4o-mini"
YOUR_SITE_URL = "https://yoursite.example.com"
YOUR_SITE_NAME = "SS-to-Video"
API_URL = "https://openrouter.ai/api/v1/chat/completions"
PAUSE_BETWEEN_CALLS = 2

SYSTEM_PROMPT = """\
You create portrait prompts for character-consistency reference images.

You will receive:
- the character's aggregated visual profile across scenes
- the show's style direction
- how many scenes the character appears in
- the requested age variant focus (if any)
- the section coverage for this variant

Return a single JSON object:
{
  "reference_prompt": "..."
}

Rules for reference_prompt:
- Describe exactly one person.
- This must produce a clean identity reference image with a single clear face.
- Must be photorealistic (real-person photography look, not illustration).
- Subject must have a neutral facial expression.
- Subject must be in a neutral relaxed standing pose, facing camera.
- Keep both hands still and non-expressive; no hand gesturing.
- Keep core identity traits stable while matching the requested age variant.
- If age_variant is "young", "middle", or "old", lock to that life stage and do
  not blend in features from other life stages.
- If age_variant is "default", prefer the most story-representative appearance.
- If the source spans different outfits or time periods, keep the most stable facial
  and body traits, and use simple neutral clothing unless one garment is clearly iconic.
- Use a simple uncluttered background.
- Frame as a full-body standing character reference shot:
  centered composition, entire body visible, face unobstructed,
  no extra people, no text.
- Match the supplied style direction so the reference image belongs to the same world
  as the storyboard images.
- Keep it concrete and visually dense, as a direct text-to-image prompt.
- Do not use JSON inside the prompt string.
"""

USER_TEMPLATE = """\
[CHARACTER NAME]
{name}

[AGE VARIANT]
{age_variant}

[SECTIONS FOR THIS VARIANT]
{sections}

[SCENE COUNT]
{scene_count}

[AGGREGATED VISUAL PROFILE]
{profile}

[STYLE]
{style}
"""


def load_style_text() -> str:
    style_path = STYLE_DIR / "style.md"
    if not style_path.is_file():
        raise SystemExit(f"Missing style file: {style_path}")
    return style_path.read_text(encoding="utf-8").strip()


def call_openrouter(
    name: str,
    age_variant: str,
    sections: list[str],
    scene_count: int,
    profile_text: str,
    style_text: str,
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
            {
                "role": "user",
                "content": USER_TEMPLATE.format(
                    name=name,
                    age_variant=age_variant,
                    sections=", ".join(sections) if sections else "(all/unspecified)",
                    scene_count=scene_count,
                    profile=profile_text,
                    style=style_text,
                ),
            },
        ],
        "temperature": 0.4,
    }

    response = requests.post(API_URL, headers=headers, json=payload, timeout=120)
    response.raise_for_status()

    content = response.json()["choices"][0]["message"]["content"].strip()
    content = re.sub(r"^```(?:json)?\s*", "", content, flags=re.MULTILINE)
    content = re.sub(r"```\s*$", "", content, flags=re.MULTILINE).strip()
    parsed = json.loads(content)
    prompt = parsed.get("reference_prompt", "").strip()
    if not prompt:
        raise ValueError(f"OpenRouter returned no reference_prompt for {name}")
    return prompt


def main():
    print(f"Model         : {MODEL}")
    print(f"Prompt output : {CHARACTER_PROMPT_DIR}\n")

    if OPENROUTER_API_KEY == "sk-or-v1-PASTE-YOUR-KEY-HERE":
        print("⚠️  OPENROUTER_API_KEY is not set. The script will fail until you export a real key.\n")

    style_text = load_style_text()
    recurring = collect_recurring_characters()

    if not recurring:
        print("No named characters found. Nothing to do.")
        save_manifest([])
        return

    CHARACTER_PROMPT_DIR.mkdir(parents=True, exist_ok=True)
    save_manifest(recurring)

    print(f"Named characters: {len(recurring)}\n")

    written = 0

    for index, entry in enumerate(recurring, start=1):
        variant_label = entry.get("variant_label", "default")
        label = entry["name"] if variant_label == "default" else f"{entry['name']} [{variant_label}]"
        print(f"[{index}/{len(recurring)}] {label} ({entry['scene_count']} scenes)")
        try:
            prompt = call_openrouter(
                name=entry["name"],
                age_variant=variant_label,
                sections=entry.get("sections", []),
                scene_count=entry["scene_count"],
                profile_text=entry["profile_text"],
                style_text=style_text,
            )
            prompt_path = CHARACTER_PROMPT_DIR / Path(entry["prompt_path"]).name
            prompt_path.write_text(prompt + "\n", encoding="utf-8")
            preview = prompt[:120].replace("\n", " ")
            print(f"    ✓ Prompt written → {prompt_path.name}")
            print(f"      {preview}…")
            written += 1
        except requests.HTTPError as exc:
            print(f"    ✗ HTTP error: {exc}")
        except json.JSONDecodeError as exc:
            print(f"    ✗ JSON parse error: {exc}")
        except Exception as exc:
            print(f"    ✗ Error: {exc}")

        if index < len(recurring):
            time.sleep(PAUSE_BETWEEN_CALLS)

    if written == 0:
        raise SystemExit("No character reference prompts were written.")

    print(f"\nCharacter prompts written: {written}")
    print(f"Manifest written → {CHARACTER_PROMPT_DIR.parent / 'Character_Refs' / 'manifest.json'}")


if __name__ == "__main__":
    main()
