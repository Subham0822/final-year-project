import re
import os

def read_file(path):
    with open(path, 'r') as f:
        return f.read()

def write_file(path, content):
    with open(path, 'w') as f:
        f.write(content)

def main():
    engine_path = "/Users/subhamrakshit/Desktop/coding/final-year-project/backend/services/ai/app/engine.py"
    content = read_file(engine_path)
    
    # Add import joblib if not present
    if "import joblib" not in content:
        # Insert after the existing imports block. We'll find the line after the last import from .ml_models or .models.
        # Simpler: add after the line "from .models import TripRequest"
        content = content.replace(
            "from .models import TripRequest",
            "from .models import TripRequest\nimport joblib"
        )
    
    # Model loading code to insert after the constants and before the @dataclass Station.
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
    # Find the position after the constants block. We'll insert after the line:
    # OPEN_CHARGE_MAP_COUNTRY_CODE = os.getenv("OPEN_CHARGE_MAP_COUNTRY_CODE", "IN")
    # and before the line "@dataclass"
    pattern = r'(OPEN_CHARGE_MAP_COUNTRY_CODE = os\.getenv\([^)]+\)\s*\n)'
    replacement = r'\1' + model_code + '\n'
    content = re.sub(pattern, replacement, content, count=1)
    
    # Now replace the existing traffic_multiplier function in engine.py.
    # We'll replace from "def traffic_multiplier(hour: int) -> float:" up to the line before "def average_speed(hour: int) -> float:"
    old_pattern = r'def traffic_multiplier\(hour: int\) -> float:\s*\n\s*if 8 <= hour <= 10 or 17 <= hour <= 21:\s*\n\s*return 1\.35\s*\n\s*if 11 <= hour <= 16:\s*\n\s*return 1\.12\s*\n\s*if hour >= 22 or hour <= 5:\s*\n\s*return 0\.9\s*\n\s*return 1\.0\s*\n'
    content = re.sub(old_pattern, '', content, count=1)
    
    # Replace average_speed function? We'll keep it as is because it calls traffic_multiplier, which we've updated.
    # However, we need to ensure the average_speed function is present; it is.
    # We'll leave it unchanged.
    
    write_file(engine_path, content)
    print("Updated engine.py")

if __name__ == "__main__":
    main()
