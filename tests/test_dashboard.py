import unittest
from pathlib import Path
from streamlit.testing.v1 import AppTest

class TestDashboard(unittest.TestCase):
    def test_filtered_metrics(self):
        app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=60).run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.metric[0].value,"173,726")
        app.sidebar.multiselect[1].set_value(["Night"]).run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.metric[0].value,"29,343")
        app.sidebar.multiselect[0].set_value(["Hyderabad"]).run()
        self.assertEqual(len(app.exception),0)
        self.assertEqual(app.metric[0].value,"5,061")
if __name__=="__main__":unittest.main()
