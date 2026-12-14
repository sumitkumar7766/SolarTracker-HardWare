"""
ML Model Inference Engine
Loads pre-trained solar_tracker_model.pkl and features.pkl without retraining.
Validates every input feature strictly; never invents missing values.
Advisory predictions are kept separate from 4-LDR motor control.
"""
import os
import math
import joblib
import numpy as np
import pandas as pd
from .config import settings


class MLInferenceEngine:
    def __init__(self):
        self.model = None
        self.feature_names = None
        self.is_loaded = False
        self.load_model()

    def load_model(self):
        """Loads the pre-trained Gradient Boosting multi-output model and feature sequence."""
        try:
            if not os.path.exists(settings.MODEL_PATH):
                raise FileNotFoundError(f"Model not found at {settings.MODEL_PATH}")
            if not os.path.exists(settings.FEATURES_PATH):
                raise FileNotFoundError(f"Features not found at {settings.FEATURES_PATH}")

            self.model = joblib.load(settings.MODEL_PATH)
            self.feature_names = joblib.load(settings.FEATURES_PATH)
            self.is_loaded = True
            print(f"[ML] Successfully loaded model from {settings.MODEL_PATH}")
            print(f"[ML] Verified {len(self.feature_names)} features in exact order: {self.feature_names}")
        except Exception as e:
            self.is_loaded = False
            print(f"[ML ERROR] Failed to load model assets: {e}")

    def validate_features(self, feature_dict: dict) -> list[str]:
        """Returns list of missing or invalid feature names without fabricating values."""
        if not self.feature_names:
            return ["features.pkl not loaded"]
        invalid = []
        for col in self.feature_names:
            val = feature_dict.get(col)
            if val is None or not isinstance(val, (int, float, np.number)) or not math.isfinite(float(val)):
                invalid.append(col)
        return invalid

    def predict(self, feature_dict: dict) -> tuple[float, float]:
        """
        Validates all 20 features in exact features.pkl order and runs inference.
        Returns:
            (predicted_azimuth_residual_deg, predicted_elevation_residual_deg)
        """
        if not self.is_loaded or self.model is None:
            raise RuntimeError("ML model is not loaded.")

        invalid = self.validate_features(feature_dict)
        if invalid:
            raise ValueError(f"Missing or invalid model inputs: {', '.join(invalid)}")

        # Construct single-row DataFrame preserving exact feature order from features.pkl
        ordered_row = [float(feature_dict[col]) for col in self.feature_names]
        X = pd.DataFrame([ordered_row], columns=self.feature_names)

        if X.isnull().values.any() or np.isinf(X.values).any():
            raise ValueError("Input feature vector contains NaN or infinite values.")

        preds = self.model.predict(X)
        az_residual = float(preds[0, 0])
        el_residual = float(preds[0, 1])

        if not (math.isfinite(az_residual) and math.isfinite(el_residual)):
            raise ValueError("Model returned non-finite predictions.")

        return round(az_residual, 3), round(el_residual, 3)


ml_engine = MLInferenceEngine()
