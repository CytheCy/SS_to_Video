#!/usr/bin/env python3
"""
Generate one approved-character reference image per recurring character using Runware.
"""

import time
import uuid
from pathlib import Path

import requests

from character_pipeline import CHARACTER_MANIFEST_PATH, CHARACTER_REF_DIR, load_manifest

import os

RUNWARE_API_KEY = os.getenv("RUNWARE_API_KEY")
MODEL = "openai:1@1"
WIDTH = 1024
HEIGHT = 1024
QUALITY = "high"
API_URL = "https://api.runware.ai/v1"


def generate_image(prompt: str, headers: dict) -> str | None:
    payload = [
        {
            "taskType": "imageInference",
            "taskUUID": str(uuid.uuid4()),
            "model": MODEL,
            "positivePrompt": prompt,
            "width": WIDTH,
            "height": HEIGHT,
            "numberResults": 1,
            "outputType": "URL",
            "outputFormat": "PNG",
            "providerSettings": {
                "openai": {
                    "quality": QUALITY,
                }
            },
        }
    ]

    for attempt in range(3):
        try:
            response = requests.post(API_URL, headers=headers, json=payload, timeout=300)
            if response.status_code == 200:
                data = response.json()
                results = data.get("data", [])
                if results and results[0].get("imageURL"):
                    return results[0]["imageURL"]
                print(f"❌ Unexpected response structure: {data}")
                return None
            if response.status_code == 429:
                wait = 30 * (attempt + 1)
                print(f"⏳ Rate limited. Waiting {wait}s...")
                time.sleep(wait)
                continue
            if response.status_code == 504:
                wait = 45 * (attempt + 1)
                print(f"⏳ Gateway timeout. Waiting {wait}s...")
                time.sleep(wait)
                continue
            if response.status_code in (500, 503):
                print(f"⏳ Server error {response.status_code}. Waiting 15s...")
                time.sleep(15)
                continue
            if response.status_code == 401:
                print("❌ Authentication failed — check your RUNWARE_API_KEY.")
                return None
            print(f"❌ Failed [{response.status_code}]: {response.text}")
            return None
        except requests.exceptions.Timeout:
            print(f"⚠️  Request timed out (attempt {attempt + 1}/3). Retrying...")
            time.sleep(10)
        except Exception as exc:
            print(f"⚠️  Unexpected error: {exc}")
            return None

    print("❌ All 3 attempts failed.")
    return None


def download_image(url: str, dest: Path) -> bool:
    try:
        response = requests.get(url, timeout=60)
        if response.status_code != 200:
            print(f"❌ Failed to download image [{response.status_code}]: {url}")
            return False
        dest.write_bytes(response.content)
        return True
    except Exception as exc:
        print(f"⚠️  Download error: {exc}")
        return False


def main():
    if not RUNWARE_API_KEY:
        print("❌ ERROR: RUNWARE_API_KEY not found in environment.")
        return

    manifest = load_manifest()
    if not manifest:
        print(f"⚠️  No manifest found at {CHARACTER_MANIFEST_PATH}")
        return

    headers = {
        "Authorization": f"Bearer {RUNWARE_API_KEY.strip()}",
        "Content-Type": "application/json",
    }
    CHARACTER_REF_DIR.mkdir(parents=True, exist_ok=True)

    print(f"Character refs: {len(manifest)}")
    print(f"Output folder : {CHARACTER_REF_DIR}\n")

    saved = 0
    reused = 0

    for index, entry in enumerate(manifest, start=1):
        prompt_path = Path(entry["prompt_path"])
        image_path = Path(entry["image_path"])
        variant_label = entry.get("variant_label", "default")
        display_name = entry["name"] if variant_label == "default" else f"{entry['name']} [{variant_label}]"

        if not prompt_path.is_file():
            print(f"[{index}/{len(manifest)}] {display_name}")
            print(f"    ✗ Missing prompt file: {prompt_path}")
            continue

        if image_path.is_file():
            print(f"[{index}/{len(manifest)}] {display_name}")
            print(f"    ↺ Reusing existing ref → {image_path.name}")
            reused += 1
            continue

        prompt = prompt_path.read_text(encoding="utf-8").replace("```", "").strip()
        if not prompt:
            print(f"[{index}/{len(manifest)}] {display_name}")
            print("    ✗ Prompt file is empty.")
            continue

        print(f"[{index}/{len(manifest)}] {display_name}")
        image_url = generate_image(prompt, headers)
        if image_url and download_image(image_url, image_path):
            print(f"    ✓ Saved → {image_path.name}")
            saved += 1
        else:
            print("    ✗ Image generation failed.")

        time.sleep(1)

    if saved == 0 and reused == 0:
        raise SystemExit("No character reference images were generated.")

    print(f"\nCharacter reference images saved: {saved}")
    print(f"Character reference images reused: {reused}")
    print(f"Review character refs in: {CHARACTER_REF_DIR}")


if __name__ == "__main__":
    main()
