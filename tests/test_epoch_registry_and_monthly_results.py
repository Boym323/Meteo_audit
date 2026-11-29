import json
import unittest
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

class EpochRegistryAndMonthlyResultsTest(unittest.TestCase):
    def test_local_station_metadata_search_is_explicit_and_non_inferential(self):
        search = json.loads((ROOT / "LOCAL_STATION_METADATA_SEARCH.json").read_text())
        registry = json.loads((ROOT / "STATION_SENSOR_EPOCH_REGISTRY.json").read_text())
        self.assertEqual(search["standard_named_configuration_or_backup_matches"], 0)
        self.assertFalse(search["local_application_metadata"]["station_fixture"]["location"]["verified"])
        self.assertEqual(search["local_application_metadata"]["sensor_fixture"]["sensor_records"], 1)
        self.assertEqual(search["local_application_metadata"]["sensor_fixture"]["records"][0]["confidence"], "unknown")
        self.assertEqual(len(registry["sensor_epochs"]), 1)
        self.assertEqual(registry["sensor_epochs"][0]["epoch_type"], "archive_coverage_envelope_not_sensor_epoch")
        self.assertIn("LOCAL_STATION_METADATA_SEARCH.json", registry["sensor_epochs"][0]["evidence_sources"])

    def test_registry_does_not_equate_archive_cohorts_to_sensor_epochs(self):
        doc = json.loads((ROOT / "STATION_SENSOR_EPOCH_REGISTRY.json").read_text())
        self.assertEqual(doc["schema"], "loucka-station-sensor-epoch-registry-v1")
        self.assertEqual(len(doc["sensor_epochs"]), 1)
        epoch = doc["sensor_epochs"][0]
        self.assertEqual(epoch["epoch_type"], "archive_coverage_envelope_not_sensor_epoch")
        self.assertIsNone(epoch["sensor_model"])
        self.assertIsNone(epoch["location"]["latitude"])
        self.assertGreaterEqual(len(doc["archive_source_availability_cohorts"]), 1)
        reported = doc["reported_station_configuration_periods"]
        self.assertEqual(len(reported), 2)
        self.assertEqual(reported[0]["reported_station_model"], "Watson W-8681")
        self.assertEqual(reported[1]["gateway_model"], "GW1000 (reported replacement device; does not identify the outdoor sensor suite)")
        self.assertTrue(all("does not" in " ".join(row["limitations"]) or "not" in " ".join(row["limitations"]) for row in reported))
        self.assertIsNone(doc["reported_station_location_metadata"]["canonical_sensor_location_or_elevation"])
        self.assertEqual(doc["reported_station_location_metadata"]["agreement_status"], "NEARBY_BUT_NOT_IDENTICAL; elevation differs by 11 m")
        observation = doc["current_gateway_observation"]
        self.assertEqual(observation["observation_type"], "point_in_time_current_gateway_configuration_not_a_sensor_epoch")
        self.assertIn("GW3000A_V1.2.5", observation["gateway_model_and_firmware"])
        self.assertFalse(observation["physical_sensor_epoch_proven"])
        self.assertTrue(any(s["img"] == "wh40" for s in observation["rain_capable_sensor_inventory"]))

    def test_all_candidates_have_individual_evidence_and_no_fake_sensor_epoch(self):
        doc = json.loads((ROOT / "MONTHLY_VALIDATION_RESULTS.json").read_text())
        self.assertEqual(doc["candidate_count"], 248)
        self.assertEqual(len(doc["records"]), 248)
        self.assertTrue(all(r["period"] and r["variable"] and r["evidence_status"] for r in doc["records"]))
        unavailable=[r for r in doc["records"] if r["candidate_status"]=="BLOCKED_NO_SAME_VARIANT_POSITIVE_WIND_SPEED"]
        self.assertEqual({(r["period"],r["variable"]) for r in unavailable},{("2022-11","windDir")})
        self.assertEqual(unavailable[0]["candidate_review_status"],"BLOCKED_NO_SAME_VARIANT_POSITIVE_WIND_SPEED")
        self.assertEqual(unavailable[0]["within_month_archive_series_diagnostics"]["target_nonnull_rows"],8569)
        self.assertTrue(all(r["within_month_archive_series_diagnostics"]["target_nonnull_rows"] > 0 for r in doc["records"]))
        self.assertEqual(len({(r["period"], r["variable"]) for r in doc["records"]}), 248)
        self.assertTrue(all(r["sensor_epoch_id"] == "loucka-physical-epoch-unresolved" for r in doc["records"]))
        self.assertEqual(doc["summary"]["physical_sensor_epochs_proven"], 0)

    def test_humidity_review_covers_all_selected_candidates(self):
        report = (ROOT / "HUMIDITY_MONTHLY_SERIES_REVIEW.md").read_text()
        self.assertIn("45 of 45 priority monthly outHumidity candidates", report)
        self.assertIn("2011-01", report)
        self.assertIn("79.67 h", report)

    def test_daily_temperature_context_is_joined_without_becoming_validation(self):
        doc = json.loads((ROOT / "MONTHLY_VALIDATION_RESULTS.json").read_text())
        rows = [r for r in doc["records"] if r["variable"] == "outTemp" and r.get("daily_regional_context_summary")]
        self.assertEqual(len(rows), 23)
        self.assertEqual(doc["summary"]["daily_temperature_context_records"], 23)
        self.assertTrue(all(not r["external_validation"] for r in rows))
        self.assertTrue(all(r["candidate_review_status"] == "CANDIDATE_SPECIFIC_EXPERT_REVIEW_COMPLETE_PHYSICAL_VALIDATION_MISSING" for r in rows))
        self.assertTrue(all(r["evidence_reference"]["external"] == "CHMI_DAILY_TEMPERATURE_CONTEXT_REVIEW.json" for r in rows))

    def test_temperature_expert_review_covers_all_candidates_without_correction_authority(self):
        review = json.loads((ROOT / "TEMPERATURE_CANDIDATE_EXPERT_REVIEW.json").read_text())
        self.assertEqual(review["candidate_count"], 54)
        self.assertEqual(review["subdaily_two_station_months"], 31)
        self.assertEqual(review["daily_context_only_months"], 23)
        self.assertTrue(all(not r["correction_authorized"] and not r["publication_authorized"] for r in review["results"]))
        self.assertEqual(Counter(r["expert_disposition"] for r in review["results"]), Counter({
            "NO_NUMERIC_CORRECTION_SUPPORTED_BY_REGIONAL_COMPARISON": 30,
            "NO_NUMERIC_CORRECTION_SUPPORTED_BY_DAILY_CONTEXT": 23,
            "EXISTING_JANUARY_PILOT_RETAINED; NO_OVERRIDE": 1,
        }))
        paired = [r for r in review["results"] if r["interstation_exact_pair_metrics"]]
        self.assertEqual(len(paired), 31)
        self.assertTrue(all(r["interstation_exact_pair_metrics"]["paired_slots"] > 0 for r in paired))
        self.assertAlmostEqual(review["subdaily_interstation_summary"]["correlation"]["median"], 0.974766, places=5)
        self.assertGreater(review["reference_station_distance_km"], 10)
        self.assertFalse(review["loucka_coordinates_available"])
        self.assertTrue(all(r.get("temperature_expert_review") for r in json.loads((ROOT / "MONTHLY_VALIDATION_RESULTS.json").read_text())["records"] if r["variable"] == "outTemp"))

    def test_pressure_offsets_cover_all_barometer_candidates(self):
        report = (ROOT / "PRESSURE_CANDIDATE_SEMANTICS_REVIEW.md").read_text()
        self.assertIn("68 of 68", report)
        series = json.loads((ROOT / "MONTHLY_CANDIDATE_SERIES_DIAGNOSTICS.json").read_text())
        jan = next(r for r in series["records"] if r["period"] == "2026-01" and r["variable"] == "barometer")
        offsets = jan["concurrent_pressure_field_offsets_hpa"]
        self.assertAlmostEqual(offsets["barometer_minus_pressure"]["median"], 52.620, places=3)
        self.assertAlmostEqual(offsets["altimeter_minus_barometer"]["median"], -2.399, places=3)

if __name__ == "__main__":
    unittest.main()


# These evidence-validation tests need separately archived local audit outputs.
from audit_evidence_gate import load_tests_with_local_evidence as _load_with_evidence

def load_tests(loader, tests, pattern):
    return _load_with_evidence(__name__, tests, ['HUMIDITY_MONTHLY_SERIES_REVIEW.md', 'LOCAL_STATION_METADATA_SEARCH.json', 'MONTHLY_VALIDATION_RESULTS.json', 'PRESSURE_CANDIDATE_SEMANTICS_REVIEW.md', 'STATION_SENSOR_EPOCH_REGISTRY.json', 'TEMPERATURE_CANDIDATE_EXPERT_REVIEW.json'])
