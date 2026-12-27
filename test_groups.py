import shutil
import tempfile
import unittest
from pathlib import Path

from streamlit.testing.v1 import AppTest
import app


class BillGroups(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.path = self.root / "data/savings-and-bills.json"
        self.data = app.load_data(self.path)
        self.data["bills"] = [
            dict(id="1", name="Glasses", group="Essential", amount=200, frequency="Monthly"),
            dict(id="2", name="Contacts", group="Essential", amount=1200, frequency="Annually"),
            dict(id="3", name="Phone", group="Essential", amount=50, frequency="Monthly"),
        ]
        app.save_data(self.data, self.path)

    def test_map_and_totals(self):
        groups = self.data["groups"]["bills"]
        groups["Synsam"] = "#123456"
        parents = {"Synsam": "Essential"}
        bills = self.data["bills"]
        for item in bills[:2]:
            item["group"] = "Synsam"
        nodes = {n["id"]:n for n in app.make_map(bills, "bills", groups, parents)["nodes"]}
        self.assertEqual(nodes["group:Synsam"]["parent"], "group:Essential")
        self.assertEqual(nodes["group:Synsam"]["labels"][1], "300 SEK")
        for key in ("root", "group:Essential"):
            self.assertEqual(nodes[key]["labels"][1], "350 SEK")
        self.assertEqual(nodes["item:1"]["parent"], "group:Synsam")
        self.assertEqual(nodes["item:2"]["parent"], "group:Synsam")
        self.assertEqual(nodes["item:3"]["parent"], "group:Essential")
        for selected, count in [(["Essential"],3), (["Synsam"],2), (["Essential","Synsam"],3)]:
            self.assertEqual(sum(app.belongs(i,selected,parents) for i in bills), count)

    def test_group_form(self):
        for file in ("app.py", "bubbles.js"):
            shutil.copy(Path(__file__).with_name(file), self.root)
        t = AppTest.from_file(str(self.root/"app.py")).run()
        def field(widgets, label, index=-1):
            return [w for w in widgets if w.label == label][index]
        field(t.text_input,"Group name").input("Synsam")
        field(t.selectbox,"Parent group").select("Essential")
        field(t.button,"Add group").click().run()
        self.assertFalse(t.exception)
        self.assertEqual(app.load_data(self.path)["bill_parents"], {"Synsam":"Essential"})
        for index in (-3,-2):
            field(t.selectbox,"Group",index).select("Synsam")
            field(t.button,"Save changes",index).click().run()
            self.assertFalse(t.exception)
        self.assertEqual([b["group"] for b in app.load_data(self.path)["bills"]],
                         ["Synsam","Synsam","Essential"])
        t.selectbox(key="edit-bills").select("Synsam").run()
        t.checkbox(key="confirm-bills-Synsam").check().run()
        t.button(key="remove-bills-Synsam").click().run()
        self.assertFalse(t.exception)
        self.assertEqual([b["group"] for b in app.load_data(self.path)["bills"]], ["Essential"]*3)
