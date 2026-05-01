import sys
from pathlib import Path
from Runware_GPT1 import character_refs_for_scene, load_character_refs, build_data_uri

available_refs = load_character_refs()
md_file = Path("In04/06_06.md")

refs_for_scene = character_refs_for_scene(md_file, available_refs)
if refs_for_scene:
    mapping = ", ".join(
        f"Image {i+1} is {entry['name']}"
        for i, entry in enumerate(refs_for_scene)
    )
    prompt = md_file.read_text().replace("```", "").strip()
    
    final_prompt = (
        f"Match the attached approved character reference images for identity only ({mapping}): "
        "facial structure, skin tone, hair, age, and overall likeness must map correctly to the respective characters. "
        "Do not copy the reference images' rendering medium or photographic realism. "
        "Follow the scene prompt's style exactly and keep the final result non-photographic "
        "unless the scene prompt explicitly calls for photography. "
        "While following this scene: "
        f"{prompt}"
    )
    print("PROMPT PREVIEW:")
    print(final_prompt[:400] + "...")
else:
    print("No refs found.")
