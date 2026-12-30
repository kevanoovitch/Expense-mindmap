import shutil
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest

import app


class BudgetTest(unittest.TestCase):
    def test_exclude_and_restore(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for file in ("app.py", "bubbles.js"):
                shutil.copy(Path(__file__).with_name(file), root)
            path = root / "data/savings-and-bills.json"
            data = app.load_data(path)
            data["monthly_income"] = 10000
            data["savings"] = [dict(id="s", name="Reserve", balance=8000, contribution=500, account="Holdings")]
            data["bills"] = [dict(id="a", name="Phone", amount=100, frequency="Monthly"),
                             dict(id="b", name="Insurance", amount=6000, frequency="Annually")]
            app.save_data(data, path)
            t = AppTest.from_file(str(root / "app.py")).run()

            def last(widgets, label):
                return [widget for widget in widgets if widget.label == label][-1]

            self.assertEqual(t.metric[-1].value, "8 900 SEK")
            last(t.selectbox, "Account").select("Holdings")
            last(t.selectbox, "Billing frequency").select("Every 6 months")
            last(t.checkbox, "Exclude from monthly budget").check()
            last(t.button, "Save changes").click().run()
            self.assertFalse(t.exception)
            self.assertEqual(t.metric[-1].value, "9 400 SEK")
            self.assertEqual(list(t.table[0].value["Total needed"]), ["100 SEK", "500 SEK", "600 SEK"])
            self.assertEqual(t.table[-1].value.iloc[0]["Payment"], "6 000 SEK / 6 months")
            self.assertEqual(t.table[-1].value.iloc[0]["Account"], "Holdings")
            saved = app.load_data(path)
            nodes = app.make_map(saved["bills"], "bills", saved["groups"]["bills"], {})["nodes"]
            self.assertEqual(next(n for n in nodes if n["id"] == "item:b")["labels"][1], "1 000 SEK / month")
            last(t.checkbox, "Exclude from monthly budget").uncheck()
            last(t.button, "Save changes").click().run()
            self.assertFalse(t.exception)
            self.assertEqual(t.metric[-1].value, "8 400 SEK")
            totals = t.table[0].value.set_index("Account")["Total needed"]
            self.assertEqual(totals["Unassigned"], "100 SEK")
            self.assertEqual(totals["Holdings"], "1 500 SEK")
