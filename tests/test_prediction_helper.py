import unittest
from unittest.mock import MagicMock, patch

import numpy as np

import prediction_helper as ph


def _base_input(age: int = 24) -> dict:
    return {
        "Age": age,
        "Number of Dependants": 2,
        "Income in Lakhs": 12,
        "Genetical Risk": 3,
        "Insurance Plan": "Silver",
        "Employment Status": "Freelancer",
        "Gender": "Female",
        "Marital Status": "Married",
        "BMI Category": "Normal",
        "Smoking Status": "No Smoking",
        "Region": "Northeast",
        "Medical History": "No Disease",
    }


class IdentityScaler:
    """Minimal pass-through scaler for deterministic preprocessing assertions."""

    def transform(self, df):
        return df.to_numpy(dtype=float)


class TestPredictionHelper(unittest.TestCase):
    def test_calculate_normalized_risk(self):
        self.assertEqual(ph.calculate_normalized_risk("No Disease"), 0.0)
        self.assertAlmostEqual(ph.calculate_normalized_risk("Diabetes"), 6 / 14)
        self.assertAlmostEqual(ph.calculate_normalized_risk("High blood pressure & Heart disease"), 1.0)
        self.assertAlmostEqual(ph.calculate_normalized_risk("  diabetes & thyroid "), 11 / 14)
        self.assertEqual(ph.calculate_normalized_risk("Unknown Condition"), 0.0)

    def test_preprocess_input_baseline_and_ordinal_encoding(self):
        ph._ARTIFACT_CACHE.clear()
        fake_scaler = {
            "scaler": IdentityScaler(),
            "cols_to_scale": [
                "age",
                "number_of_dependants",
                "income_level_score",
                "income_lakhs",
                "insurance_plan_score",
                "genetical_risk",
            ],
        }
        sample = _base_input(age=25)
        sample["Medical History"] = "Diabetes & Thyroid"

        with patch.object(ph, "_load_scaler", return_value=fake_scaler) as mock_scaler:
            df = ph.preprocess_input(sample)

        mock_scaler.assert_called_once_with("young")
        self.assertEqual(list(df.columns), ph.EXPECTED_COLUMNS)
        self.assertEqual(df.shape, (1, 18))
        self.assertNotIn("income_level_score", df.columns)
        self.assertEqual(df.loc[0, "age"], 25.0)
        self.assertEqual(df.loc[0, "insurance_plan_score"], 2.0)
        self.assertAlmostEqual(df.loc[0, "normalized_risk_score"], 11 / 14)
        for dummy_col in ph.EXPECTED_COLUMNS[6:]:
            self.assertEqual(df.loc[0, dummy_col], 0.0)

    def test_preprocess_input_one_hot_categories(self):
        ph._ARTIFACT_CACHE.clear()
        fake_scaler = {
            "scaler": IdentityScaler(),
            "cols_to_scale": ["age"],
        }
        sample = {
            **_base_input(age=35),
            "Gender": "Male",
            "Region": "Southwest",
            "Marital Status": "Unmarried",
            "BMI Category": "Obesity",
            "Smoking Status": "Regular",
            "Employment Status": "Self-Employed",
            "Insurance Plan": "Gold",
        }

        with patch.object(ph, "_load_scaler", return_value=fake_scaler) as mock_scaler:
            df = ph.preprocess_input(sample)

        mock_scaler.assert_called_once_with("old")
        self.assertEqual(df.loc[0, "insurance_plan_score"], 3.0)
        expected_ones = {
            "gender_Male",
            "region_Southwest",
            "marital_status_Unmarried",
            "bmi_category_Obesity",
            "smoking_status_Regular",
            "employment_status_Self-Employed",
        }
        for col in expected_ones:
            self.assertEqual(df.loc[0, col], 1.0)

    def test_predict_routes_by_age_cutoff(self):
        ph._ARTIFACT_CACHE.clear()
        fake_scaler = {"scaler": IdentityScaler(), "cols_to_scale": ["age"]}
        fake_model = MagicMock(spec=["predict"])
        fake_model.predict.return_value = np.array([15432.8])

        with (
            patch.object(ph, "_load_scaler", return_value=fake_scaler),
            patch.object(ph, "_load_model", return_value=fake_model) as mock_model,
        ):
            young_pred = ph.predict(_base_input(age=25))
            old_pred = ph.predict(_base_input(age=26))

        self.assertEqual(young_pred, 15432)
        self.assertEqual(old_pred, 15432)
        self.assertEqual([c.args[0] for c in mock_model.call_args_list], ["young", "old"])

    def test_real_scalers_and_models_smoke(self):
        ph._ARTIFACT_CACHE.clear()
        young_df = ph.preprocess_input(_base_input(age=22))
        old_df = ph.preprocess_input(_base_input(age=40))
        self.assertEqual(list(young_df.columns), ph.EXPECTED_COLUMNS)
        self.assertEqual(list(old_df.columns), ph.EXPECTED_COLUMNS)

        young_pred = ph.predict(_base_input(age=22))
        old_pred = ph.predict(_base_input(age=40))
        self.assertIsInstance(young_pred, int)
        self.assertIsInstance(old_pred, int)


if __name__ == "__main__":
    unittest.main()
