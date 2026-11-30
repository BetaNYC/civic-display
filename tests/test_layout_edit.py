"""The layout editor's save check (layout.apply_edit): it may move things, never rewire them."""
import copy
import unittest

from _pkg import layout


class ApplyEditTest(unittest.TestCase):
    def setUp(self):
        self.saved = layout.example()

    def test_a_move_is_kept(self):
        new = copy.deepcopy(self.saved)
        new["texts"]["now"]["x"] += 7
        out = layout.apply_edit(new, self.saved)
        self.assertEqual(out["texts"]["now"]["x"], self.saved["texts"]["now"]["x"] + 7)

    def test_sources_and_clock_always_come_from_the_saved_layout(self):
        new = copy.deepcopy(self.saved)
        new["sources"] = {}
        new["clock"] = {"show": "never"}
        out = layout.apply_edit(new, self.saved)
        self.assertEqual(out["sources"], self.saved["sources"])
        self.assertEqual(out.get("clock"), self.saved.get("clock"))

    def test_adding_or_removing_items_is_refused(self):
        new = copy.deepcopy(self.saved)
        del new["texts"]["now"]
        with self.assertRaises(layout.LayoutError):
            layout.apply_edit(new, self.saved)
        new = copy.deepcopy(self.saved)
        new["boxes"]["extra"] = {"x0": 0, "y0": 0, "x1": 1, "y1": 1}
        with self.assertRaises(layout.LayoutError):
            layout.apply_edit(new, self.saved)

    def test_bad_values_are_refused(self):
        new = copy.deepcopy(self.saved)
        new["texts"]["now"]["size"] = 9999
        with self.assertRaises(layout.LayoutError):
            layout.apply_edit(new, self.saved)
        new = copy.deepcopy(self.saved)
        new["texts"]["now"]["style"] = "comic"
        with self.assertRaises(layout.LayoutError):
            layout.apply_edit(new, self.saved)
        with self.assertRaises(layout.LayoutError):
            layout.apply_edit("not a layout", self.saved)

    def test_result_shares_nothing_with_the_input(self):
        new = copy.deepcopy(self.saved)
        out = layout.apply_edit(new, self.saved)
        out["texts"]["now"]["x"] = -1
        self.assertNotEqual(self.saved["texts"]["now"]["x"], -1)
        self.assertNotEqual(new["texts"]["now"]["x"], -1)


if __name__ == "__main__":
    unittest.main()
