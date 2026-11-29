import re
import sys
from pathlib import Path

file_path = Path(__file__).resolve().parents[1] / 'components/voltway/lib/cities.ts'

with open(file_path, 'r') as f:
    content = f.read()

# Extract all { name: 'X', state: 'Y', lat: A, lng: B } blocks
# We'll use a simple regex to capture each object.
pattern = r"\{\s*name:\s*'([^']+)',\s*state:\s*'([^']+)',\s*lat:\s*([0-9.]+),\s*lng:\s*([0-9.]+)\s*\}"
matches = re.findall(pattern, content)

if not matches:
    print("No matches found")
    sys.exit(1)

errors = []
for name, state, lat_str, lng_str in matches:
    try:
        lat = float(lat_str)
        lng = float(lng_str)
    except ValueError:
        errors.append(f"{name}: lat/lng not numeric")
        continue
    if not (-90 <= lat <= 90):
        errors.append(f"{name}: latitude {lat} out of range")
    if not (-180 <= lng <= 180):
        errors.append(f"{name}: longitude {lng} out of range")

if errors:
    print("Validation errors:")
    for err in errors:
        print(err)
    sys.exit(1)
else:
    print(f"All {len(matches)} cities have valid numeric lat/lng within range.")
    # Check for duplicates
    names = [m[0] for m in matches]
    if len(names) != len(set(names)):
        dup = set([n for n in names if names.count(n) > 1])
        print(f"Duplicate city names: {dup}")
        sys.exit(1)
    else:
        print("No duplicate city names.")
