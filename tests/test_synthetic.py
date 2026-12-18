import unittest
from datetime import datetime

from sentinel.synthetic import synthetic_events


class SyntheticEventsTest(unittest.TestCase):
    def test_is_reproducible_chronological_and_labeled(self):
        events = list(synthetic_events(500))
        self.assertEqual(events, list(synthetic_events(500)))
        ids = {event["event_id"] for event in events}
        self.assertEqual(len(ids), 500)
        timestamps = [datetime.fromisoformat(event["timestamp"]) for event in events]
        self.assertEqual(timestamps, sorted(set(timestamps)))
        self.assertEqual({event["label"] for event in events}, {0, 1})
        self.assertEqual({event["kind"] for event in events}, {"auth", "network"})
