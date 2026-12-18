# Streamlit AppTest simulates the actual UI without a separate browser.
from pathlib import Path
import unittest
from streamlit.testing.v1 import AppTest

# End-to-end interaction smoke test on the synthetic baseline.
class AppTests(unittest.TestCase):
    def test_dashboard_and_interactions(self):
        # Run the dashboard and assert initial rendering has no exceptions.
        app=AppTest.from_file(str(Path(__file__).resolve().parents[1]/"app.py"),default_timeout=30).run()
        self.assertFalse(app.exception)
        values={m.label:m.value for m in app.metric}
        # Verify initial baseline revenue and recommendation KPI values.
        self.assertEqual(values["Выручка"],"43 564 016 ₽")
        self.assertEqual(values["Рекомендуемый заказ, шт."],"4 002")
        # Increase safety days and check the recalculated recommendation.
        app.slider[1].set_value(20).run()
        self.assertFalse(app.exception)
        values={m.label:m.value for m in app.metric}
        self.assertEqual(values["Рекомендуемый заказ, шт."],"6 920")
        # Filter to one category and verify that revenue updates.
        app.multiselect[0].set_value(["Футболки"]).run()
        self.assertFalse(app.exception)
        values={m.label:m.value for m in app.metric}
        self.assertEqual(values["Выручка"],"5 855 166 ₽")

# Allow direct execution or discovery by unittest.
if __name__=="__main__":
    unittest.main()
