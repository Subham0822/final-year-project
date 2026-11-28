from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase

from services.ai.traffic_data import TRAFFIC_DATA_PATH, read_public_traffic_data
from services.ai.train_traffic_hour_only import load_and_preprocess as load_hour_only
from services.ai.train_traffic_model import load_and_preprocess as load_multifeature


class TrafficDataProvenanceTests(TestCase):
    def test_both_trainers_preprocess_verified_public_data_without_fitting(self):
        _, hour_labels, hour_split = load_hour_only()
        _, multifeature_labels, _, multifeature_split = load_multifeature()
        self.assertEqual(len(hour_labels), 48204)
        self.assertEqual((hour_split, multifeature_split), (38562, 38562))
        self.assertTrue(hour_labels.equals(multifeature_labels))

    def test_altered_label_rejected_even_when_schema_and_row_count_match(self):
        lines = TRAFFIC_DATA_PATH.read_bytes().splitlines(keepends=True)
        label_start = lines[-1].rindex(b",") + 1
        lines[-1] = lines[-1][:label_start] + b"0\n"
        with TemporaryDirectory() as folder:
            path = Path(folder) / TRAFFIC_DATA_PATH.name
            path.write_bytes(b"".join(lines))
            with self.assertRaisesRegex(ValueError, "differs from the verified UCI"):
                read_public_traffic_data(path)
