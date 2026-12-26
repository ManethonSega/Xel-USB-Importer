import unittest
from run225_paired import order


class ComparisonTests(unittest.TestCase):
    def test_equal_cache_and_route_order(self):
        self.assertEqual({order(i) for i in range(4)},
                         {(cold,(route,not route)) for cold in (False,True) for route in (False,True)})
        for bad in (True,4,-1):
            with self.assertRaises(ValueError):order(bad)
