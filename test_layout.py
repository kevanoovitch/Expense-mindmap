import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import app


class LayoutTest(unittest.TestCase):
    def test_move_reload_and_reset(self):
        items = [dict(id="1", name="Rent", amount=1200, frequency="Annually", group="Home")]
        groups = {"Home": "#123456"}
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)/"savings-and-bills.json"
            data.write_text("unchanged")
            with patch.object(app, "DATA_FILE", data), patch.object(app, "st") as st, \
                    patch.object(app, "bubble_map") as widget:
                st.button.return_value = False
                widget.return_value = SimpleNamespace(move={"id":"item:1","point":[0.3,0.7]})
                app.render_map(items, "bills", groups)
                widget.return_value = SimpleNamespace(move=None)
                app.render_map(items, "bills", groups)
                root, group, item = widget.call_args.kwargs["data"]["nodes"]
                self.assertEqual(root["labels"][1], "100 SEK")
                self.assertEqual(item["parent"], group["id"])
                self.assertEqual((item["x"],item["y"]), (0.3,0.7))
                st.button.return_value = True
                app.render_map(items, "bills", groups)
                self.assertFalse((data.parent/"bills-layout.json").exists())
                self.assertEqual(data.read_text(), "unchanged")

    def test_position_validation(self):
        for bad in ([True,0], [1,2], [-1,0], [0,float("nan")], None, ["x",1]):
            self.assertFalse(app.valid_position(bad))

    def test_connector_amounts(self):
        saving = dict(id="1", name="Trip", balance=5000, contribution=100, group="Goals")
        root, group, item = app.make_map([saving], "savings", {"Goals":"#123456"})["nodes"]
        self.assertEqual(item["labels"], ["Trip", "5 000 SEK"])
        self.assertEqual(item["edge"], "+100 SEK / month")
        self.assertEqual(group["edge"], item["edge"])
        self.assertEqual(root["labels"][-1], item["edge"])
        for frequency, period in (("Monthly","month"), ("Quarterly","quarter"), ("Annually","year")):
            bill = dict(id="2", name="Insurance", amount=1200, frequency=frequency)
            item = app.make_map([bill], "bills", {})["nodes"][-1]
            self.assertEqual(item["edge"], f"1 200 SEK / {period}")
            self.assertEqual(len(item["labels"]), 1 if frequency == "Monthly" else 2)
