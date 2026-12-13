from pathlib import Path

import joblib
import pandas as pd

ARTIFACTS_DIR = Path(__file__).resolve().parent / "artifacts"
YOUNG_AGE_CUTOFF = 25

EXPECTED_COLUMNS = [
    "age",
    "number_of_dependants",
    "income_lakhs",
    "genetical_risk",
    "normalized_risk_score",
    "insurance_plan_score",
    "gender_Male",
    "region_Northwest",
    "region_Southeast",
    "region_Southwest",
    "marital_status_Unmarried",
    "bmi_category_Obesity",
    "bmi_category_Overweight",
    "bmi_category_Underweight",
    "smoking_status_Occasional",
    "smoking_status_Regular",
    "employment_status_Salaried",
    "employment_status_Self-Employed",
]

NUMERIC_FIELD_MAP = {
    "Age": "age",
    "Number of Dependants": "number_of_dependants",
    "Income in Lakhs": "income_lakhs",
    "Genetical Risk": "genetical_risk",
}

ONE_HOT_FIELD_MAP = {
    "Gender": {"Male": "gender_Male"},
    "Region": {
        "Northwest": "region_Northwest",
        "Southeast": "region_Southeast",
        "Southwest": "region_Southwest",
    },
    "Marital Status": {"Unmarried": "marital_status_Unmarried"},
    "BMI Category": {
        "Obesity": "bmi_category_Obesity",
        "Overweight": "bmi_category_Overweight",
        "Underweight": "bmi_category_Underweight",
    },
    "Smoking Status": {
        "Occasional": "smoking_status_Occasional",
        "Regular": "smoking_status_Regular",
    },
    "Employment Status": {
        "Salaried": "employment_status_Salaried",
        "Self-Employed": "employment_status_Self-Employed",
    },
}

INSURANCE_PLAN_ENCODING = {"Bronze": 1, "Silver": 2, "Gold": 3}

RISK_SCORES = {
    "diabetes": 6,
    "heart disease": 8,
    "high blood pressure": 6,
    "thyroid": 5,
    "no disease": 0,
    "none": 0,
}
MAX_RISK_SCORE = 14


_ARTIFACT_CACHE = {}


def _get_age_segment(age: float) -> str:
    """Return the model segment name ('young' or 'old') for the given age."""
    return "young" if age <= YOUNG_AGE_CUTOFF else "old"


def _load_artifact(kind: str, segment: str):
    """Load an artifact ('scaler' or 'model') for an age segment on first use."""
    key = (kind, segment)
    if key not in _ARTIFACT_CACHE:
        _ARTIFACT_CACHE[key] = joblib.load(ARTIFACTS_DIR / f"{kind}_{segment}.joblib")
    return _ARTIFACT_CACHE[key]


def _load_scaler(segment: str) -> dict:
    """Return the scaler bundle for an age segment."""
    return _load_artifact("scaler", segment)


def _load_model(segment: str):
    """Return the trained model for an age segment."""
    return _load_artifact("model", segment)


def calculate_normalized_risk(medical_history: str) -> float:
    """Compute a normalized [0, 1] medical risk score from up to two conditions."""
    diseases = [part.strip() for part in medical_history.lower().split(" & ")]
    total_risk_score = sum(RISK_SCORES.get(disease, 0) for disease in diseases)
    return total_risk_score / MAX_RISK_SCORE


def preprocess_input(input_dict: dict) -> pd.DataFrame:
    """Encode and scale raw user inputs into the 18-column model feature DataFrame."""
    df = pd.DataFrame(0.0, columns=EXPECTED_COLUMNS, index=[0])

    for key, value in input_dict.items():
        if key in NUMERIC_FIELD_MAP:
            df[NUMERIC_FIELD_MAP[key]] = value
        elif key == "Insurance Plan":
            df["insurance_plan_score"] = INSURANCE_PLAN_ENCODING.get(value, 1)
        elif key in ONE_HOT_FIELD_MAP:
            target_col = ONE_HOT_FIELD_MAP[key].get(value)
            if target_col:
                df[target_col] = 1.0

    df["normalized_risk_score"] = calculate_normalized_risk(input_dict["Medical History"])
    return handle_scaling(input_dict["Age"], df)


def handle_scaling(age: float, df: pd.DataFrame) -> pd.DataFrame:
    """Scale numeric features using the segment-specific MinMaxScaler."""
    scaler_object = _load_scaler(_get_age_segment(age))
    cols_to_scale = scaler_object["cols_to_scale"]
    scaler = scaler_object["scaler"]

    # Saved scaler expects 'income_level_score'; supply a placeholder and drop it afterward.
    df["income_level_score"] = None
    df[cols_to_scale] = scaler.transform(df[cols_to_scale])
    df.drop("income_level_score", axis="columns", inplace=True)

    return df


def predict(input_dict: dict) -> int:
    """Predict the annual health insurance cost for a single user input dictionary."""
    input_df = preprocess_input(input_dict)
    model = _load_model(_get_age_segment(input_dict["Age"]))
    if getattr(type(model), "__module__", "").startswith("xgboost."):
        # pandas 3.x changed DataFrame.__module__ to 'pandas', bypassing xgboost 3.1's
        # DataFrame check; pass explicit feature_names via DMatrix so validation still runs.
        import xgboost as xgb

        dmatrix = xgb.DMatrix(input_df.to_numpy(), feature_names=list(input_df.columns))
        prediction = model.get_booster().predict(dmatrix)
    else:
        prediction = model.predict(input_df)
    return int(prediction[0])
