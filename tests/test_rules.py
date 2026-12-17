"""The rules must reproduce what was checked by hand for two councils."""
import unittest

from screen import rules


class KnownCouncils(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.r = rules.load_readings()

    def cp(self, ref, zone):
        return rules.caravan_parks(self.r[ref][zone])

    def sh(self, ref, zone):
        return rules.seniors_housing(self.r[ref][zone])

    def test_wingecarribee_caravan_parks(self):
        # Hand check: only the tourist and recreation zones.
        for zone in ("SP3", "RE1", "RE2"):
            self.assertEqual(self.cp("2010-245", zone), rules.YES, zone)
        for zone in ("RU1", "RU2", "R2", "R3", "R5", "C3"):
            self.assertEqual(self.cp("2010-245", zone), rules.NO, zone)

    def test_wingecarribee_seniors_housing(self):
        # Hand check: permitted in R2 and R3, prohibited in R5, C3 and RE1.
        for zone in ("R2", "R3"):
            self.assertEqual(self.sh("2010-245", zone), rules.YES, zone)
        for zone in ("R5", "C3", "RE1"):
            self.assertEqual(self.sh("2010-245", zone), rules.NO, zone)

    def test_shoalhaven(self):
        for zone in ("RU2", "RU5", "SP3", "RE1", "RE2"):
            self.assertEqual(self.cp("2014-179", zone), rules.YES, zone)
        # RU1 allows camping grounds but not caravan parks (second reading).
        for zone in ("RU1", "R1", "R2", "R3"):
            self.assertEqual(self.cp("2014-179", zone), rules.NO, zone)
        for zone in ("R1", "R3"):
            self.assertEqual(self.sh("2014-179", zone), rules.YES, zone)

    def test_every_entry_is_well_formed(self):
        for ref, table in self.r.items():
            for zone, flags in table.items():
                self.assertRegex(flags, r"^[234-][234-][234-][YN][YN]$", f"{ref} {zone}")
                self.assertFalse(flags[3] == "Y" and flags[4] == "Y", f"{ref} {zone}")


if __name__ == "__main__":
    unittest.main()
