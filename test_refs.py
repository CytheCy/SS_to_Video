from pathlib import Path
from Runware_GPT1 import character_refs_for_scene, load_character_refs

available_refs = load_character_refs()
print("Available refs keys:", list(available_refs.keys()))

md_file = Path("In04/06_06.md")
refs = character_refs_for_scene(md_file, available_refs)
print("Refs for scene 06_06:")
for r in refs:
    print(r['name'], r['image_path'])
