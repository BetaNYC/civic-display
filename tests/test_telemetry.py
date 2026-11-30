import unittest
from datetime import datetime, timedelta, timezone

from _pkg import telemetry

FULL = {"percent": 87, "charging": False, "voltage_mv": 3990, "temperature_c": 21.5, "reason": "timer",
        "seq": 12, "version": "0.5.0", "next_s": 180, "fetch_status": 200, "fetch_ms": 6400,
        "saved_bytes": 18651, "device_time": "07:42:03"}
T0 = datetime(2026, 11, 29, 7, 42, tzinfo=timezone.utc)


class ParseTest(unittest.TestCase):
    def test_full_body(self):
        r = telemetry.parse_report(FULL)
        self.assertEqual((r.percent, r.charging, r.voltage_mv, r.temperature_c), (87, False, 3990, 21.5))
        self.assertEqual((r.reason, r.seq, r.version, r.next_s), ("timer", 12, "0.5.0", 180))
        self.assertEqual((r.fetch_status, r.fetch_ms, r.saved_bytes, r.device_time), (200, 6400, 18651, "07:42:03"))

    def test_minimal_fallback_body(self):
        r = telemetry.parse_report({"percent": 15, "charging": True})
        self.assertEqual((r.percent, r.charging, r.seq, r.next_s), (15, True, None, None))

    def test_garbage_fields(self):
        r = telemetry.parse_report({"percent": "lots", "charging": "maybe", "seq": "7", "fetch_status": -1,
                                    "temperature_c": float("nan"), "version": {"x": 1}})
        self.assertEqual((r.percent, r.charging, r.seq, r.fetch_status, r.temperature_c, r.version),
                         (None, None, 7, -1, None, None))
        self.assertIsNone(telemetry.parse_report({"percent": 140}).percent)

    def test_not_an_object(self):
        for bad in (None, [], "x", 3):
            with self.assertRaises(ValueError):
                telemetry.parse_report(bad)


class StateTest(unittest.TestCase):
    def test_seq_gaps(self):
        s = telemetry.TelemetryState()
        self.assertEqual(s.apply(telemetry.parse_report({"seq": 5}), T0), 0)
        self.assertEqual(s.apply(telemetry.parse_report({"seq": 6}), T0), 0)
        self.assertEqual(s.apply(telemetry.parse_report({"seq": 9}), T0), 2)
        self.assertEqual(s.lost, 2)
        self.assertEqual(s.apply(telemetry.parse_report({"seq": 1}), T0), 0)   # app reinstalled
        self.assertEqual(s.apply(telemetry.parse_report({}), T0), 0)          # no seq at all
        self.assertEqual((s.lost, s.reports, s.last_seq), (2, 5, 1))

    def test_round_trip(self):
        s = telemetry.TelemetryState()
        s.apply(telemetry.parse_report(FULL), T0)
        back = telemetry.TelemetryState.from_dict(s.to_dict())
        self.assertEqual(back, s)
        self.assertEqual(telemetry.TelemetryState.from_dict(None), telemetry.TelemetryState())
        self.assertEqual(telemetry.TelemetryState.from_dict({"received": "nope", "last": 3}).received, None)


class OverdueTest(unittest.TestCase):
    def test_overdue(self):
        f = telemetry.is_overdue
        self.assertIsNone(f(None, 180, T0, 120))
        self.assertFalse(f(T0, 180, T0 + timedelta(seconds=300), 120))
        self.assertTrue(f(T0, 180, T0 + timedelta(seconds=301), 120))
        self.assertFalse(f(T0, None, T0 + timedelta(seconds=3700), 120))   # no next_s: assume an hour
        self.assertTrue(f(T0, None, T0 + timedelta(seconds=3721), 120))
        at = telemetry.overdue_at(T0, 180, 120)
        self.assertFalse(f(T0, 180, at - timedelta(milliseconds=2), 120))
        self.assertTrue(f(T0, 180, at, 120))


if __name__ == "__main__":
    unittest.main()
