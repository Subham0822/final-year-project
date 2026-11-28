#!/usr/bin/env python3
"""
Train a traffic volume prediction model using the UCI Metro Interstate Traffic Volume dataset.
The model predicts traffic volume from temporal features (hour, day of week, month, year).
The example multiplier illustrates a transformation of US traffic volume.
"""

import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.linear_model import LinearRegression
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
import joblib
import os

# Paths
if __package__:
    from .traffic_data import TRAFFIC_DATA_PROVENANCE, chronological_split, read_public_traffic_data
else:
    from traffic_data import TRAFFIC_DATA_PROVENANCE, chronological_split, read_public_traffic_data

MODEL_DIR = "services/ai/data/traffic/model"
MODEL_PATH = os.path.join(MODEL_DIR, "traffic_model.joblib")
SCALER_PATH = os.path.join(MODEL_DIR, "feature_scaler.joblib")
METADATA_PATH = os.path.join(MODEL_DIR, "metadata.json")

def load_and_preprocess():
    df = read_public_traffic_data()
    # Parse date_time
    df['date_time'] = pd.to_datetime(df['date_time'])
    df = df.sort_values('date_time', kind='stable')
    split = chronological_split(df['date_time'])
    # Extract features
    df['hour'] = df['date_time'].dt.hour
    df['day_of_week'] = df['date_time'].dt.dayofweek  # Monday=0
    df['month'] = df['date_time'].dt.month
    df['year'] = df['date_time'].dt.year
    # Drop unnecessary columns
    df = df.drop(columns=['holiday', 'temp', 'rain_1h', 'snow_1h', 'clouds_all',
                          'weather_main', 'weather_description', 'date_time'])
    # Define features and target
    feature_cols = ['hour', 'day_of_week', 'month', 'year']
    X = df[feature_cols]
    y = df['traffic_volume'].astype(float)
    return X, y, feature_cols, split

def train_models(X_train, y_train, X_test, y_test, scaler_needed=True):
    models = {}
    if scaler_needed:
        scaler = StandardScaler()
        X_train_scaled = scaler.fit_transform(X_train)
        X_test_scaled = scaler.transform(X_test)
    else:
        scaler = None
        X_train_scaled = X_train
        X_test_scaled = X_test
    
    # Linear Regression
    lr = LinearRegression()
    lr.fit(X_train_scaled, y_train)
    y_pred_lr = lr.predict(X_test_scaled)
    mae_lr = mean_absolute_error(y_test, y_pred_lr)
    rmse_lr = np.sqrt(mean_squared_error(y_test, y_pred_lr))
    r2_lr = r2_score(y_test, y_pred_lr)
    models['linear_regression'] = {
        'model': lr,
        'mae': mae_lr,
        'rmse': rmse_lr,
        'r2': r2_lr,
        'prediction': y_pred_lr
    }
    
    # Random Forest Regressor
    rf = RandomForestRegressor(n_estimators=100, random_state=42, n_jobs=-1)
    rf.fit(X_train, y_train)  # RF does not require scaling
    y_pred_rf = rf.predict(X_test)
    mae_rf = mean_absolute_error(y_test, y_pred_rf)
    rmse_rf = np.sqrt(mean_squared_error(y_test, y_pred_rf))
    r2_rf = r2_score(y_test, y_pred_rf)
    models['random_forest'] = {
        'model': rf,
        'mae': mae_rf,
        'rmse': rmse_rf,
        'r2': r2_rf,
        'prediction': y_pred_rf
    }
    
    return models, scaler

def select_best_model(models):
    # Choose based on test R2 (higher is better) and simplicity (linear preferred if close)
    best_name = None
    best_score = -np.inf
    for name, info in models.items():
        # Use R2 as primary metric
        if info['r2'] > best_score:
            best_score = info['r2']
            best_name = name
        # If R2 within 0.01, prefer simpler model (linear)
        elif abs(info['r2'] - best_score) < 0.01 and name == 'linear_regression':
            best_name = name
    return best_name

def save_artifacts(best_name, models, scaler, feature_cols, y_train, test_size):
    best_info = models[best_name]
    model = best_info['model']
    os.makedirs(MODEL_DIR, exist_ok=True)
    # Save model
    joblib.dump(model, MODEL_PATH)
    # Save scaler if used (for linear regression)
    if scaler is not None:
        joblib.dump(scaler, SCALER_PATH)
    # Compute normalization bounds from training target
    min_volume = y_train.min()
    max_volume = y_train.max()
    # Save metadata
    import json
    metadata = {
        'training_data': TRAFFIC_DATA_PROVENANCE,
        'model_type': best_name,
        'features': feature_cols,
        'target': 'traffic_volume',
        'train_size': len(y_train),
        'model_selection_size': test_size,
        'metrics': {
            'mae': float(best_info['mae']),
            'rmse': float(best_info['rmse']),
            'r2': float(best_info['r2'])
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
    return metadata

def main():
    print("Loading and preprocessing data...")
    X, y, feature_cols, split_idx = load_and_preprocess()
    print(f"Data shape: {X.shape}")
    # Split chronologically, keeping identical timestamps together.
    X_train = X.iloc[:split_idx]
    y_train = y.iloc[:split_idx]
    X_test = X.iloc[split_idx:]
    y_test = y.iloc[split_idx:]
    print(f"Train size: {len(X_train)}, Test size: {len(X_test)}")
    
    print("Training models...")
    models, scaler = train_models(X_train, y_train, X_test, y_test, scaler_needed=True)
    
    print("Evaluating candidates on the model selection window:")
    for name, info in models.items():
        print(f"{name}: MAE={info['mae']:.2f}, RMSE={info['rmse']:.2f}, R2={info['r2']:.4f}")
    
    best_name = select_best_model(models)
    print(f"Best model: {best_name}")
    
    metadata = save_artifacts(best_name, models, scaler, feature_cols, y_train, len(X_test))
    print(f"Model saved to {MODEL_PATH}")
    if scaler is not None:
        print(f"Scaler saved to {SCALER_PATH}")
    print(f"Metadata saved to {METADATA_PATH}")
    
    # Example inference
    print("\nExample inference:")
    # Create a sample feature vector for a peak hour (e.g., 8 AM, weekday, month 1, year 2020)
    sample = np.array([[8, 0, 1, 2020]])  # hour, day_of_week, month, year
    if best_name == 'linear_regression' and scaler is not None:
        sample_scaled = scaler.transform(sample)
        pred_volume = models[best_name]['model'].predict(sample_scaled)[0]
    else:
        pred_volume = models[best_name]['model'].predict(sample)[0]
    min_v = metadata['normalization']['min_volume']
    max_v = metadata['normalization']['max_volume']
    congestion_index = (pred_volume - min_v) / (max_v - min_v)
    multiplier = 1.0 + congestion_index * 0.4
    print(f"Predicted traffic volume: {pred_volume:.0f} veh/h")
    print(f"Congestion index: {congestion_index:.3f}")
    print(f"Travel time multiplier: {multiplier:.3f}")

if __name__ == "__main__":
    main()
