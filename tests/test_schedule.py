import unittest

from _pkg import const, schedule


def hm(h, m=0, s=0):
    return h * 3600 + m * 60 + s


class ScheduleTest(unittest.TestCase):
    def setUp(self):
        self.t = schedule.parse(const.DEFAULT_SCHEDULE)

    def test_default_matches_app_0_4_3(self):
        # x4-display app/src/lock.lua SCHEDULE: { 0, 3600 }, { 300, 600 }, { 330, 180 }, { 540, 600 }
        self.assertEqual(self.t, [(0, 3600), (300, 600), (330, 180), (540, 600)])

    def test_raw_matches_lua_rule(self):
        self.assertEqual(schedule.raw_next(hm(2), self.t), 3600)
        self.assertEqual(schedule.raw_next(hm(4, 30), self.t), 1800)    # never past 5:00
        self.assertEqual(schedule.raw_next(hm(5, 22), self.t), 480)     # aims at 5:30
        self.assertEqual(schedule.raw_next(hm(6), self.t), 180)
        self.assertEqual(schedule.raw_next(hm(8, 59, 50), self.t), 30)  # clamp to 30
        self.assertEqual(schedule.raw_next(hm(12), self.t), 600)
        self.assertEqual(schedule.raw_next(hm(23, 55), self.t), 300)    # midnight is a switch

    def test_next_wake_divides_the_hour(self):
        for s in range(0, 86400, 37):
            n = schedule.next_wake(s, self.t)
            self.assertIn(n, schedule.DIVISORS)
            self.assertEqual(3600 % n, 0)
            self.assertLessEqual(n, max(30, schedule.raw_next(s, self.t)))
        self.assertEqual(schedule.next_wake(hm(5, 22), self.t), 300)   # 480 -> 300
        self.assertEqual(schedule.next_wake(hm(6), self.t), 180)

    def test_parse_forms(self):
        self.assertEqual(schedule.parse("00:00=60m\n06:00 3m"), [(0, 3600), (360, 180)])
        self.assertEqual(schedule.format_schedule(self.t), const.DEFAULT_SCHEDULE)

    def test_parse_errors(self):
        for bad in ("", "05:00 600", "00:00 700", "00:00 600, 00:00 300", "00:00 600, 09:00 600, 08:00 600",
                    "25:00 600", "00:00 ten"):
            with self.assertRaises(schedule.ScheduleError, msg=bad):
                schedule.parse(bad)


if __name__ == "__main__":
    unittest.main()
