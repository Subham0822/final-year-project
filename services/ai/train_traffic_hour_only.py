#!/usr/bin/env python3
"""
Train a traffic volume prediction model using only hour of day.
"""
import pandas as pd
import numpy as np
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import joblib
import os
import json

if __package__:
    from .traffic_data import TRAFFIC_DATA_PROVENANCE, chronological_split, read_public_traffic_data
else:
    from traffic_data import TRAFFIC_DATA_PROVENANCE, chronological_split, read_public_traffic_data

MODEL_DIR = "services/ai/data/traffic/model_hour_only"
MODEL_PATH = os.path.join(MODEL_DIR, "traffic_model.joblib")
METADATA_PATH = os.path.join(MODEL_DIR, "metadata.json")

def load_and_preprocess():
    df = read_public_traffic_data()
    df['date_time'] = pd.to_datetime(df['date_time'])
    df = df.sort_values('date_time', kind='stable')
    df['hour'] = df['date_time'].dt.hour
    X = df[['hour']]
    y = df['traffic_volume'].astype(float)
    return X, y, chronological_split(df['date_time'])

def main():
    print("Loading data...")
    X, y, split = load_and_preprocess()
    X_train, X_test = X.iloc[:split], X.iloc[split:]
    y_train, y_test = y.iloc[:split], y.iloc[split:]
    print(f"Train size: {len(X_train)}, Test size: {len(X_test)}")
    
    print("Training Random Forest Regressor (hour only)...")
    rf = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)
    rf.fit(X_train, y_train)
    pred = rf.predict(X_test)
    mae = mean_absolute_error(y_test, pred)
    rmse = np.sqrt(mean_squared_error(y_test, pred))
    r2 = r2_score(y_test, pred)
    print(f"MAE: {mae:.2f}")
    print(f"RMSE: {rmse:.2f}")
    print(f"R2: {r2:.4f}")
    
    os.makedirs(MODEL_DIR, exist_ok=True)
    # Save model
    joblib.dump(rf, MODEL_PATH)
    # Compute normalization bounds from training set
    min_volume = y_train.min()
    max_volume = y_train.max()
    metadata = {
        'training_data': TRAFFIC_DATA_PROVENANCE,
        'model_type': 'random_forest_hour_only',
        'features': ['hour'],
        'target': 'traffic_volume',
        'train_size': len(X_train),
        'test_size': len(X_test),
        'metrics': {
            'mae': float(mae),
            'rmse': float(rmse),
            'r2': float(r2)
        },
        'normalization': {
            'min_volume': float(min_volume),
            'max_volume': float(max_volume),
            'formula': 'congestion_index = (predicted_volume - min_volume) / (max_volume - min_volume)',
            'travel_time_multiplier': '1.0 + congestion_index * 0.4'
        }
    }
    with open(METADATA_PATH, 'w') as f:
        json.dump(metadata, f, indent=2)
    print(f"Model saved to {MODEL_PATH}")
    print(f"Metadata saved to {METADATA_PATH}")

if __name__ == "__main__":
    main()
