import re

def read_file(path):
    with open(path, 'r') as f:
        return f.readlines()

def write_file(path, lines):
    with open(path, 'w') as f:
        f.writelines(lines)

def main():
    path = "/Users/subhamrakshit/Desktop/coding/final-year-project/backend/services/ai/app/ml_models.py"
    lines = read_file(path)
    
    # Find the index of the line that ends the _load_model function.
    # Look for the line that contains "pass" and after that there is a blank line before the next def.
    # We'll insert after the blank line following the pass line.
    insert_idx = None
    for i, line in enumerate(lines):
        if line.strip() == "pass":
            # Look ahead for the next non-empty line that starts with "def"
            for j in range(i+1, len(lines)):
                if lines[j].strip() == "":
                    continue
                if lines[j].startswith("def "):
                    insert_idx = j  # insert before this line
                    break
            break
    if insert_idx is None:
        # Fallback: insert after the line that contains "def _load_model": plus its indentation? 
        # We'll just append at the end of the file for simplicity.
        insert_idx = len(lines)
    
    # Define the new traffic_multiplier function lines
    func_lines = [
        "def traffic_multiplier(hour: int) -> float:\n",
        "    \"\"\"Predict travel time multiplier based on hour of day using ML model.\"\"\"\n",
        "    Falls back to heuristic multiplier if model unavailable.\n",
        "    \"\"\"\n",
        "    _load_model()\n",
        "    if _model is None:\n",
        "        # Fallback to original heuristic\n",
        "        if 8 <= hour <= 10 or 17 <= hour <= 21:\n",
        "            return 1.35\n",
        "        if 11 <= hour <= 16:\n",
        "            return 1.12\n",
        "        if hour >= 22 or hour <= 5:\n",
        "            return 0.9\n",
        "        return 1.0\n",
        "    # Predict traffic volume\n",
        "    try:\n",
        "        volume = _model.predict([[hour]])[0]\n",
        "    except Exception:\n",
        "        # Fallback to heuristic on prediction error\n",
        "        if 8 <= hour <= 10 or 17 <= hour <= 21:\n",
        "            return 1.35\n",
        "        if 11 <= hour <= 16:\n",
        "            return 1.12\n",
        "        if hour >= 22 or hour <= 5:\n",
        "            return 0.9\n",
        "        return 1.0\n",
        "    # Normalize to [0,1] using training set min/max\n",
        "    min_vol = _metadata['normalization']['min_volume']\n",
        "    max_vol = _metadata['normalization']['max_volume']\n",
        "    if max_vol == min_vol:\n",
        "        congestion_index = 0.0\n",
        "    else:\n",
        "        congestion_index = (volume - min_vol) / (max_vol - min_vol)\n",
        "    # Map to travel time multiplier: 1.0 (free flow) to 1.4 (heavy congestion)\n",
        "    multiplier = 1.0 + congestion_index * 0.4\n",
        "    # Clamp to reasonable bounds\n",
        "    return clamp(multiplier, 1.0, 1.8)\n",
        "\n"  # blank line after function
    ]
    
    # Insert the function lines at insert_idx
    for i, line in enumerate(func_lines):
        lines.insert(insert_idx + i, line)
    
    write_file(path, lines)
    print("Updated ml_models.py with traffic_multiplier function.")

if __name__ == "__main__":
    main()
