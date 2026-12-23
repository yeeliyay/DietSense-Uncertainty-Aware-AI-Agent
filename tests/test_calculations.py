import unittest
from core.calculations import bmr,tdee,net_exercise_kcal,goal_adjustment
class TestCalculations(unittest.TestCase):
    def test_bmr(self): self.assertAlmostEqual(bmr(70,170,23,'male'),1652.5)
    def test_tdee(self): self.assertAlmostEqual(tdee(70,170,23,'male',1.2),1983)
    def test_exercise(self): self.assertAlmostEqual(net_exercise_kcal(3.5,70,30),91.875)
    def test_goal(self): self.assertEqual(goal_adjustment('維持體重'),0)
if __name__=='__main__': unittest.main()
