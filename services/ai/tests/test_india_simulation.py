import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from services.ai.simulation import dataset as sim
from services.ai.simulation import pipeline, training


class IndiaSimulationTest(TestCase):
    @classmethod
    def setUpClass(cls):
        cls.refs = sim.References()

    def test_public_inputs_and_pricing_envelope(self):
        stations = {station.station_id: station for station in self.refs.stations}
        disputed = stations["statiq-8800"]
        self.assertEqual((disputed.listed_kw, disputed.modeled_nameplate_kw), (120, 60))
        self.assertIn("bee-29277", disputed.listing_receipts)
        self.assertIn("bee-bpcl-balugaon", stations)
        self.assertNotIn("statiq-7130", stations)
        pack, billed, minutes = sim.charge_energy_and_minutes(40, 50, 80, 40, 0.8, 0.5, 0.9)
        self.assertAlmostEqual(pack, 12)
        self.assertAlmostEqual(billed, 12 / 0.9)
        self.assertAlmostEqual(minutes, 60 * (4 / 0.8 + 8 / 0.5) / 36)
        self.assertEqual(sim.bill_paise(12.5, 1400, 1000, 0.18), 21830)

    def test_fcfs_uses_remaining_time_and_earliest_available_port(self):
        self.assertEqual(sim.queue_wait([5, 10], [12, 7, 8]), 17)
        self.assertEqual(sim.queue_wait([0, 15], []), 0)

    def test_default_predictor_uses_the_recorded_comparator_when_model_loses(self):
        selection = training.select_predictor({"baseline_mae": 1.0, "model_mae": 2.0})
        self.assertEqual(selection["reason"], "baseline_has_lower_validation_mae")
        artifact = {
            "label_source": sim.LABEL_SOURCE, "schema_version": sim.SCHEMA, "simulation_only": True,
            "selection": selection, "baseline": {"normalized_value": 3.0},
            "target": "synthetic_wait_minutes", "features": ("unused_feature",),
            "nominal_wh_per_km": 150,
        }
        self.assertEqual(training.predict_selected(artifact, [{}, {}]).tolist(), [3.0, 3.0])
        self.assertEqual(training.select_predictor({"baseline_mae": 1.0, "model_mae": 1.0})["predictor"],
                         "baseline")
        self.assertEqual(training.select_predictor({"baseline_mae": 1.0, "model_mae": 0.5})["predictor"],
                         "model")
        with self.assertRaisesRegex(ValueError, "offline simulation artifact"):
            training.predict_selected(artifact | {"label_source": "measured"}, [{}])

    def test_final_scenarios_are_outside_the_exploratory_and_development_ranges(self):
        for config in (sim.Assumptions(), sim.Assumptions(scenarios=20, test_scenarios=2),
                       sim.Assumptions(scenarios=1030, test_scenarios=2)):
            with self.subTest(scenarios=config.scenarios):
                groups = sim.split_scenarios(config)
                test_ids = {index for index, split in groups.items() if split == "test"}
                self.assertEqual(len(test_ids), config.test_scenarios)
                self.assertTrue(test_ids.isdisjoint(range(1000)))
                self.assertTrue(test_ids.isdisjoint(range(config.scenarios)))
                self.assertEqual(groups, sim.split_scenarios(config))

    def test_validator_rejects_rehashed_split_or_label_drift(self):
        with TemporaryDirectory() as temp:
            output = Path(temp) / "sim"
            config = sim.Assumptions(scenarios=20, test_scenarios=4)
            pipeline.generate(output, config, self.refs)
            report = pipeline.validate(output, self.refs)
            self.assertEqual(report["scenarios"], {"train": 16, "validation": 4, "test": 4})
            path = output / "drive.jsonl"
            original = path.read_text().splitlines()
            for field, change in (
                ("split", lambda split: "train" if split == "test" else "test"),
                ("label_source", lambda _: "measured"),
                ("synthetic_required_pack_kwh", lambda energy: energy + 1),
            ):
                with self.subTest(field=field):
                    row = json.loads(original[0])
                    row[field] = change(row[field])
                    path.write_text("\n".join([json.dumps(row), *original[1:]]) + "\n")
                    manifest_path = output / "manifest.json"
                    manifest = sim.read_json(manifest_path)
                    manifest["datasets"]["drive"]["sha256"] = sim.sha256(path)
                    pipeline.write_json(manifest_path, manifest)
                    with self.assertRaisesRegex(ValueError, "row differs"):
                        pipeline.validate(output, self.refs)
