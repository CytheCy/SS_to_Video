import base64
import os
import time
import uuid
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
RUNWARE_API_KEY = os.getenv("RUNWARE_API_KEY")

# GPT Image 1 on Runware (AIR model ID)
MODEL = "openai:1@1"

# Supported 16:9 sizes: 2560x1440 (2K), 3840x2160 (4K)
# Other supported sizes: 1024x1024, 1536x1024, 1024x1536
WIDTH = 1536
HEIGHT = 1024

# Quality: "auto" | "high" | "medium" | "low"
QUALITY = "high"

API_URL = "https://api.runware.ai/v1"

SOURCE_DIR = BASE_DIR / "In04"
OUTPUT_DIR = BASE_DIR / "Stills"
# ---------------------


def build_data_uri(path: Path) -> str:
    encoded = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{encoded}"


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


def provider_settings_for_model() -> dict:
    if MODEL.startswith("openai:"):
        return {
            "openai": {
                "quality": QUALITY,
            }
        }
    if MODEL.startswith("bytedance:"):
        return {
            "bytedance": {
                "maxSequentialImages": 1,
            }
        }
    return {}


def generate_image(
    prompt: str, headers: dict, reference_images: list[str] | None = None
) -> str | None:
    """Send one imageInference task to Runware and return the image URL, or None on failure."""
    task = {
        "taskType": "imageInference",
        "taskUUID": str(uuid.uuid4()),
        "model": MODEL,
        "positivePrompt": prompt,
        "width": WIDTH,
        "height": HEIGHT,
        "numberResults": 1,
        "outputType": "URL",
        "outputFormat": "PNG",
        "providerSettings": provider_settings_for_model(),
    }
    if reference_images:
        task["inputs"] = {"referenceImages": reference_images}

    payload = [task]

    for attempt in range(3):
        try:
            response = requests.post(
                API_URL, headers=headers, json=payload, timeout=300
            )

            if response.status_code == 200:
                data = response.json()
                results = data.get("data", [])
                if results and results[0].get("imageURL"):
                    return results[0]["imageURL"]
                else:
                    print(f"❌ Unexpected response structure: {data}")
                    return None

            elif response.status_code == 429:
                wait = 30 * (attempt + 1)
                print(f"⏳ Rate limited. Waiting {wait}s (Attempt {attempt + 1}/3)...")
                time.sleep(wait)

            elif response.status_code == 504:
                wait = 45 * (attempt + 1)
                print(
                    f"⏳ Gateway timeout (504). Waiting {wait}s before retry (Attempt {attempt + 1}/3)..."
                )
                time.sleep(wait)

            elif response.status_code in (500, 503):
                print(
                    f"⏳ Server error {response.status_code}. Waiting 15s (Attempt {attempt + 1}/3)..."
                )
                time.sleep(15)

            elif response.status_code == 401:
                print("❌ Authentication failed — check your RUNWARE_API_KEY.")
                return None

            else:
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


def download_image(url: str, dest: Path) -> bool:
    """Download an image from a URL and save it to dest."""
    try:
        r = requests.get(url, timeout=60)
        if r.status_code == 200:
            with open(dest, "wb") as f:
                f.write(r.content)
            return True
        else:
            print(f"❌ Failed to download image [{r.status_code}]: {url}")
            return False
    except Exception as e:
        print(f"⚠️  Download error: {e}")
        return False


def process_images():
    if not RUNWARE_API_KEY:
        print("❌ ERROR: RUNWARE_API_KEY not found in environment.")
        return

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    headers = {
        "Authorization": f"Bearer {RUNWARE_API_KEY.strip()}",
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

        with open(md_file, "r", encoding="utf-8") as f:
            prompt = f.read().replace("```", "").strip()

        if not prompt:
            print(f"⚠️  Skipping {md_file.name} — file is empty.\n")
            continue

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
                "Match the attached approved character reference images for identity only: "
                "facial structure, skin tone, hair, age, and overall likeness. "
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
        image_url = generate_image(prompt, headers, ref_payload)

        if image_url:
            print(f"⬇️  Downloading...")
            if download_image(image_url, dest):
                print(f"✅ Saved: {dest.name}\n")
            else:
                print(f"❌ Could not save: {dest.name}\n")
        else:
            print(f"❌ Image generation failed for: {md_file.name}\n")

        time.sleep(1)  # Brief pause between requests

    print("🏁 Done!")


def debug_test():
    """Fire a single minimal request and print the full response — use to diagnose 504s."""
    if not RUNWARE_API_KEY:
        print("❌ RUNWARE_API_KEY not set.")
        return

    import json

    headers = {
        "Authorization": f"Bearer {RUNWARE_API_KEY.strip()}",
        "Content-Type": "application/json",
    }
    payload = [
        {
            "taskType": "imageInference",
            "taskUUID": str(uuid.uuid4()),
            "model": MODEL,
            "positivePrompt": "a red apple on a white table",
            "width": WIDTH,
            "height": HEIGHT,
            "numberResults": 1,
            "outputType": "URL",
            "outputFormat": "PNG",
            "providerSettings": provider_settings_for_model(),
        }
    ]

    print("📤 Sending debug test request...")
    print(f"   Model:   {MODEL}")
    print(f"   Size:    {WIDTH}x{HEIGHT}")
    print(f"   Quality: {QUALITY}\n")
    try:
        response = requests.post(API_URL, headers=headers, json=payload, timeout=300)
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
