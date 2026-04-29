#!/bin/bash
set -euo pipefail

start_time=$(date +%s)

BASE_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

mkdir -p "$BASE_DIR/In01" "$BASE_DIR/In02" "$BASE_DIR/In03" "$BASE_DIR/In04" \
         "$BASE_DIR/Stills" "$BASE_DIR/Character_Prompts" "$BASE_DIR/Character_Refs"

echo "Deleting files in IN directory..."
rm -f "$BASE_DIR"/In01/*
rm -f "$BASE_DIR"/In02/*
rm -f "$BASE_DIR"/In03/*
rm -f "$BASE_DIR"/In04/*
rm -f "$BASE_DIR"/Stills/*
rm -f "$BASE_DIR"/Character_Prompts/*

# Split SS parts
echo "Splitting story into parts..."
python "$BASE_DIR"/split_In.py

echo "Generating scenes..."
chmod +x "$BASE_DIR"/make_scenes.py
python "$BASE_DIR"/make_scenes.py

echo "Building recurring character prompts..."
chmod +x "$BASE_DIR"/make_character_refs.py
python "$BASE_DIR"/make_character_refs.py

if ! compgen -G "$BASE_DIR/Character_Prompts/*.md" > /dev/null; then
  echo "No character prompt files were created in $BASE_DIR/Character_Prompts"
  exit 1
fi

echo "Generating recurring character reference images..."
chmod +x "$BASE_DIR"/Runware_Character_Refs.py
python "$BASE_DIR"/Runware_Character_Refs.py

if ! compgen -G "$BASE_DIR/Character_Refs/*.png" > /dev/null; then
  echo "No character reference PNGs were created in $BASE_DIR/Character_Refs"
  exit 1
fi

if [ "${AUTO_APPROVE_CHARACTER_REFS:-0}" != "1" ]; then
  echo
  echo "Review the generated character refs in $BASE_DIR/Character_Refs"
  echo "Replace any weak images before continuing. Press Enter when the refs are approved."
  if [ -t 0 ]; then
    read -r
  elif [ -r /dev/tty ]; then
    read -r < /dev/tty
  else
    echo "Interactive approval required, but no TTY is available."
    echo "Re-run from a terminal, or use AUTO_APPROVE_CHARACTER_REFS=1 if you want no pause."
    exit 1
  fi
fi

echo "Generating prompts..."
chmod +x "$BASE_DIR"/make_tti.py
python "$BASE_DIR"/make_tti.py

echo "Adding style..."
python "$BASE_DIR"/add_style04.py

echo "Generating storyboards..."
chmod +x "$BASE_DIR"/Runware_GPT1.py
python "$BASE_DIR"/Runware_GPT1.py

# Sound 3 second buzzer
echo "Done! Sounding buzzer..."
speaker-test -t sine -f 1000 &
PID=$!
sleep 3
kill -9 $PID

end_time=$(date +%s)
duration=$((end_time - start_time))
printf "Total elapsed time: %02d:%02d:%02d (HH:MM:SS)\n" $((duration/3600)) $((duration%3600/60)) $((duration%60))
