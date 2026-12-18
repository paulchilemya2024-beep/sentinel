import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from sentinel.batch import run_step
from sentinel.storage import latest, read_json


class BatchTest(unittest.TestCase):
    def test_ingest_replay_keeps_same_output_and_rejects_different_inputs(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            run_step(root, "demo", "ingest", 500, 42)
            folder = root / "demo"
            initial = (folder / "events.jsonl").read_bytes()
            marker = folder / "ingest.done.json"
            marker.unlink()
            run_step(root, "demo", "ingest", 500, 42)
            self.assertEqual(read_json(marker)["input_events"], 500)
            self.assertEqual(initial, (folder / "events.jsonl").read_bytes())
            with self.assertRaisesRegex(ValueError, "different inputs"):
                run_step(root, "demo", "ingest", 500, 43)

    def test_failed_evaluation_cannot_publish_and_can_retry(self):
        with TemporaryDirectory() as temp:
            root = Path(temp)
            with patch("sentinel.batch.evaluate_batch", side_effect=[RuntimeError("interrupted"), {}]):
                with self.assertRaisesRegex(RuntimeError, "interrupted"):
                    run_step(root, "demo", "evaluate", 500, 42)
                with self.assertRaisesRegex(ValueError, "Evaluation must succeed"):
                    run_step(root, "demo", "publish", 500, 42)
                self.assertFalse((root / "latest.json").exists())
                run_step(root, "demo", "evaluate", 500, 42)
            run_step(root, "demo", "publish", 500, 42)
            self.assertEqual(latest(root), root / "demo")

    def test_batch_id_cannot_escape_run_directory(self):
        with TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "Invalid batch ID"):
                run_step(Path(temp), "../other", "ingest", 500, 42)

