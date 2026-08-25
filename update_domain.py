import re
import os

def read_file(path):
    with open(path, 'r') as f:
        return f.read()

def write_file(path, content):
    with open(path, 'w') as f:
        f.write(content)

def main():
    domain_path = "/Users/subhamrakshit/Desktop/coding/final-year-project/backend/services/platform/domain.py"
    content = read_file(domain_path)
    
    # Model loading code to insert after OSRM_TIMEOUT_SECONDS line and before the cache comment.
    model_code = '''
# Traffic prediction model (hour-only) for ML-based traffic adjustment
_MODEL_PATH = "services/ai/data/traffic/model_hour_only/traffic_model.joblib"
_METADATA_PATH = "services/ai/data/traffic/model_hour_only/metadata.json"
_model = None
_metadata = None

def _load_model():
    global _model, _metadata
    if _model is None:
        try:
            _model = joblib.load(_MODEL_PATH)
            with open(_METADATA_PATH, 'r') as f:
                _metadata = json.load(f)
        except Exception as e:
            # If loading fails, keep _model as None and fallback will be used
            pass

def traffic_multiplier(hour: int) -> float:
    """Predict travel time multiplier based on hour of day using ML model.
    Falls back to heuristic multiplier if model unavailable.
    """
    _load_model()
    if _model is None:
        # Fallback to original heuristic
        if 8 <= hour <= 10 or 17 <= hour <= 21:
            return 1.35
        if 11 <= hour <= 16:
            return 1.12
        if hour >= 22 or hour <= 5:
            return 0.9
        return 1.0
    # Predict traffic volume
    try:
        volume = _model.predict([[hour]])[0]
    except Exception:
        # Fallback to heuristic on prediction error
        if 8 <= hour <= 10 or 17 <= hour <= 21:
            return 1.35
        if 11 <= hour <= 16:
            return 1.12
        if hour >= 22 or hour <= 5:
            return 0.9
        return 1.0
    # Normalize to [0,1] using training set min/max
    min_vol = _metadata['normalization']['min_volume']
    max_vol = _metadata['normalization']['max_volume']
    if max_vol == min_vol:
        congestion_index = 0.0
    else:
        congestion_index = (volume - min_vol) / (max_vol - min_vol)
    # Map to travel time multiplier: 1.0 (free flow) to 1.4 (heavy congestion)
    multiplier = 1.0 + congestion_index * 0.4
    # Clamp to reasonable bounds
    return clamp(multiplier, 1.0, 1.8)
'''
    # Find the position after OSRM_TIMEOUT_SECONDS line.
    # We'll insert after the line that ends with OSRM_TIMEOUT_SECONDS = ...
    # Use regex to insert after that line.
    # We'll insert before the line "# Cache for route_waypoints to avoid duplicate OSRM requests"
    pattern = r'(OSRM_TIMEOUT_SECONDS = float\(os\.getenv\([^)]+\)\)\s*\n)'
    replacement = r'\1' + model_code + '\n# Cache for route_waypoints to avoid duplicate OSRM requests\n'
    content = re.sub(pattern, replacement, content, count=1)
    
    # Now replace the existing traffic_multiplier function (lines starting with def traffic_multiplier(hour: int) -> float:)
    # We'll replace from that line up to the next function definition (or end of file) but we know it's short.
    # We'll replace the specific lines we know (42-49) but safer to replace the function block.
    # We'll replace from "def traffic_multiplier(hour: int) -> float:" up to the line before "def average_speed(hour: int) -> float:"
    # We'll do a regex replacement.
    traffic_func_pattern = r'def traffic_multiplier\(hour: int\) -> float:\s*\n\s*if 8 <= hour <= 10 or 17 <= hour <= 21:\s*\n\s*return 1\.35\s*\n\s*if 11 <= hour <= 16:\s*\n\s*return 1\.12\s*\n\s*if hour >= 22 or hour <= 5:\s*\n\s*return 0\.9\s*\n\s*return 1\.0\s*\n'
    # Since we already inserted new traffic_multiplier in model_code, we need to remove the old one.
    # Actually we inserted a new traffic_multiplier function inside model_code, but we also need to remove the old one.
    # We'll remove the old one by replacing it with empty string.
    # Let's find the old function and replace with nothing.
    old_pattern = r'def traffic_multiplier\(hour: int\) -> float:\s*\n\s*if 8 <= hour <= 10 or 17 <= hour <= 21:\s*\n\s*return 1\.35\s*\n\s*if 11 <= hour <= 16:\s*\n\s*return 1\.12\s*\n\s*if hour >= 22 or hour <= 5:\s*\n\s*return 0\.9\s*\n\s*return 1\.0\s*\n'
    content = re.sub(old_pattern, '', content, count=1)
    
    # Now replace average_speed function similarly.
    # We'll keep average_speed but it will call the new traffic_multiplier.
    # The existing average_speed is fine; we don't need to change its body.
    # However, we need to ensure it uses the updated traffic_multiplier (which it will).
    # So we leave average_speed as is.
    
    # Write back
    write_file(domain_path, content)
    print("Updated domain.py")

if __name__ == "__main__":
    main()
