import json
from datetime import datetime
import os

OUTPUT_DIR = "output"

def save_json(data, filename):
    """
    Saves data (list of dicts) into JSON file in ./output directory.
    Automatically creates directory if needed.
    """
    os.makedirs(OUTPUT_DIR, exist_ok=True)

    path = os.path.join(OUTPUT_DIR, filename)

    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

    print(f"Saved: {path}")
