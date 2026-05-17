"""Dump a single slide's HTML so we can inspect for URL-quoting patterns."""
import json
from pathlib import Path

OUT = Path(__file__).parent
data = json.loads((OUT / "slide_data.json").read_text(encoding="utf-8"))
slides = data["data"]["file_contents"]

# Find the slide that references gr6Re6Jb (33a245ae71dd.png)
target_id = "gr6Re6Jb"
for i, s in enumerate(slides):
    if target_id in (s.get("content") or ""):
        print(f"Found in slide {i+1}: {s.get('temp_name')}")
        (OUT / f"slide_{i+1}.html").write_text(s["content"], encoding="utf-8")
        break

# Also dump slide 1
(OUT / "slide_1.html").write_text(slides[0]["content"], encoding="utf-8")
print(f"Dumped {(OUT / 'slide_1.html').stat().st_size} bytes for slide 1")
