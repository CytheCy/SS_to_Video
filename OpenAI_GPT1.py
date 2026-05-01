import base64
import json
import os
import time
from pathlib import Path

import requests

from character_pipeline import (
    BASE_DIR,
    IN02_DIR,
    extract_characters_from_text,
    load_manifest,
    read_text,
    scene_section_label,
)

# --- CONFIGURATION ---
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")

# OpenAI image model.
MODEL = "gpt-image-1-mini"
IMAGE_SIZE = "1536x1024"
QUALITY = "high"
OUTPUT_FORMAT = "png"
BACKGROUND = "auto"

GENERATIONS_API_URL = "https://api.openai.com/v1/images/generations"
EDITS_API_URL = "https://api.openai.com/v1/images/edits"

SOURCE_DIR = BASE_DIR / "In04"
OUTPUT_DIR = BASE_DIR / "Stills"
# ---------------------


def build_data_uri(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    suffix = path.suffix.lower()
    mime_type = {
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
        ".webp": "image/webp",
    }.get(suffix, "image/png")
    return f"data:{mime_type};base64,{encoded}"


def scene_source_path(md_file: Path) -> Path:
    return IN02_DIR / md_file.name


def load_character_refs() -> dict[str, list[dict]]:
    refs: dict[str, list[dict]] = {}
    for entry in load_manifest():
        image_path = Path(entry["image_path"])
        if image_path.is_file():
            refs.setdefault(entry["name"], []).append(entry)
    return refs


def pick_variant_for_section(entries: list[dict], section: str | None) -> dict | None:
    if not entries:
        return None
    if section:
        exact = [
            entry for entry in entries if section in set(entry.get("sections", []))
        ]
        if exact:
            return max(exact, key=lambda item: int(item.get("scene_count", 0)))
    defaults = [
        entry for entry in entries if entry.get("variant_label", "default") == "default"
    ]
    if defaults:
        return max(defaults, key=lambda item: int(item.get("scene_count", 0)))
    return max(entries, key=lambda item: int(item.get("scene_count", 0)))


def character_refs_for_scene(
    md_file: Path, available_refs: dict[str, list[dict]]
) -> list[dict]:
    scene_path = scene_source_path(md_file)
    if not scene_path.is_file():
        return []
    scene_text = read_text(scene_path)
    names = extract_characters_from_text(scene_text, list(available_refs))
    section = scene_section_label(md_file.name)
    selected: list[dict] = []
    for name in names:
        pick = pick_variant_for_section(available_refs.get(name, []), section)
        if pick:
            selected.append(pick)
    return selected


def extract_image_bytes(data: dict) -> bytes | None:
    results = data.get("data", [])
    if results and results[0].get("b64_json"):
        return base64.b64decode(results[0]["b64_json"])
    return None


def base_payload(prompt: str) -> dict:
    return {
        "model": MODEL,
        "prompt": prompt,
        "size": IMAGE_SIZE,
        "quality": QUALITY,
        "output_format": OUTPUT_FORMAT,
        "background": BACKGROUND,
        "n": 1,
    }


def generate_image(
    prompt: str, headers: dict, reference_images: list[str] | None = None
) -> bytes | None:
    payload = base_payload(prompt)
    api_url = GENERATIONS_API_URL
    if reference_images:
        api_url = EDITS_API_URL
        payload["images"] = [{"image_url": image_url} for image_url in reference_images]

    for attempt in range(3):
        try:
            response = requests.post(
                api_url, headers=headers, json=payload, timeout=300
            )

            if response.status_code == 200:
                data = response.json()
                image_bytes = extract_image_bytes(data)
                if image_bytes:
                    return image_bytes
                print(f"❌ Unexpected response structure: {json.dumps(data, indent=2)}")
                return None

            if response.status_code == 429:
                wait = 30 * (attempt + 1)
                print(f"⏳ Rate limited. Waiting {wait}s (Attempt {attempt + 1}/3)...")
                time.sleep(wait)
                continue

            if response.status_code == 504:
                wait = 45 * (attempt + 1)
                print(
                    f"⏳ Gateway timeout (504). Waiting {wait}s before retry "
                    f"(Attempt {attempt + 1}/3)..."
                )
                time.sleep(wait)
                continue

            if response.status_code in (500, 502, 503):
                print(
                    f"⏳ Server error {response.status_code}. Waiting 15s "
                    f"(Attempt {attempt + 1}/3)..."
                )
                time.sleep(15)
                continue

            if response.status_code == 401:
                print("❌ Authentication failed — check your OPENAI_API_KEY.")
                return None

            print(f"❌ Failed [{response.status_code}]: {response.text}")
            return None

        except requests.exceptions.Timeout:
            print(f"⚠️  Request timed out (Attempt {attempt + 1}/3). Retrying...")
            time.sleep(10)
        except Exception as e:
            print(f"⚠️  Unexpected error: {e}")
            return None

    print("❌ All 3 attempts failed.")
    return None


def save_image(image_bytes: bytes, dest: Path) -> bool:
    try:
        dest.write_bytes(image_bytes)
        return True
    except Exception as e:
        print(f"⚠️  Save error: {e}")
        return False


def process_images():
    if not OPENAI_API_KEY:
        print("❌ ERROR: OPENAI_API_KEY not found in environment.")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY.strip()}",
        "Content-Type": "application/json",
    }

    files = list(SOURCE_DIR.glob("*.md"))
    if not files:
        print(f"⚠️  No .md files found in {SOURCE_DIR}")
        return

    available_refs = load_character_refs()

    print(f"🔍 Found {len(files)} file(s) to process.\n")
    print(f"🧑 Character refs available: {len(available_refs)}\n")

    for md_file in files:
        print(f"📖 Processing: {md_file.name}")

        prompt = md_file.read_text(encoding="utf-8").replace("```", "").strip()

        if not prompt:
            print(f"⚠️  Skipping {md_file.name} — file is empty.\n")
            continue

        if len(prompt) > 32000:
            print(f"⚠️  Prompt exceeds 32000 characters — truncating for {md_file.name}")
            prompt = prompt[:32000]

        base_dest = OUTPUT_DIR / f"{md_file.stem}.png"
        if base_dest.exists():
            counter = 1
            while True:
                dest = OUTPUT_DIR / f"{md_file.stem}_{counter:02d}.png"
                if not dest.exists():
                    break
                counter += 1
            print(f"📄 '{md_file.stem}.png' exists — saving as '{dest.name}'")
        else:
            dest = base_dest

        refs_for_scene = character_refs_for_scene(md_file, available_refs)
        if refs_for_scene:
            mapping = ", ".join(
                f"Image {i+1} is {entry['name']}"
                for i, entry in enumerate(refs_for_scene)
            )
            ref_names = ", ".join(
                entry["name"]
                if entry.get("variant_label", "default") == "default"
                else f"{entry['name']} [{entry['variant_label']}]"
                for entry in refs_for_scene
            )
            ref_payload = [
                build_data_uri(Path(entry["image_path"])) for entry in refs_for_scene
            ]
            prompt = (
                f"Match the attached approved character reference images for identity only ({mapping}): "
                "facial structure, skin tone, hair, age, and overall likeness must map correctly to the respective characters. "
                "Do not copy the reference images' rendering medium or photographic realism. "
                "Follow the scene prompt's style exactly and keep the final result non-photographic "
                "unless the scene prompt explicitly calls for photography. "
                "While following this scene: "
                f"{prompt}"
            )
            print(f"🧑 Using refs: {ref_names}")
        else:
            ref_payload = None
            print("🧑 Using refs: none")

        print(f"🎨 Generating image for: {md_file.stem}...")
        image_bytes = generate_image(prompt, headers, ref_payload)

        if image_bytes:
            if save_image(image_bytes, dest):
                print(f"✅ Saved: {dest.name}\n")
            else:
                print(f"❌ Could not save: {dest.name}\n")
        else:
            print(f"❌ Image generation failed for: {md_file.name}\n")

        time.sleep(1)

    print("🏁 Done!")


def debug_test():
    """Fire a single minimal request and print the full response body."""
    if not OPENAI_API_KEY:
        print("❌ OPENAI_API_KEY not set.")
        return

    headers = {
        "Authorization": f"Bearer {OPENAI_API_KEY.strip()}",
        "Content-Type": "application/json",
    }
    payload = base_payload("Generate an image of a red apple on a white table.")

    print("📤 Sending debug test request...")
    print(f"   Model:   {MODEL}")
    print(f"   Size:    {IMAGE_SIZE}")
    print(f"   Quality: {QUALITY}\n")
    try:
        response = requests.post(
            GENERATIONS_API_URL, headers=headers, json=payload, timeout=300
        )
        print(f"📥 HTTP {response.status_code}")
        print(json.dumps(response.json(), indent=2))
    except Exception as e:
        print(f"⚠️  {e}")


if __name__ == "__main__":
    import sys

    if "--debug" in sys.argv:
        debug_test()
    else:
        process_images()
