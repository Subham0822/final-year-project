import csv
import json
import math
import unittest
from datetime import date
from pathlib import Path
from urllib.parse import urlparse


DATA = Path(__file__).resolve().parents[1] / "data"


class ReferenceTripDataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        release = json.loads((DATA / "vehicle-profiles.india.json").read_text(encoding="utf-8"))
        cls.review_date = date.fromisoformat(release["reviewedOn"])
        cls.sources = release["sources"]
        cls.profiles = {profile["id"]: profile for profile in release["profiles"]}
        cls.profile_count = len(release["profiles"])
        with (DATA / "reference_trips.csv").open(encoding="utf-8", newline="") as stream:
            cls.trips = list(csv.DictReader(stream))

    def test_awds_keep_variant_specific_mass_and_charging_evidence(self):
        expected = {
            "tata-harrier-ev-75-qwd-india": (74.61, [2317, 2335], 622, 25),
            "tata-sierra-ev-75-qwd-india": (75, [2100, 2130], 624, 26),
        }
        self.assertEqual(self.profile_count, len(expected))
        self.assertEqual(set(self.profiles), set(expected))
        for profile_id, (manual_pack, mass, midc_range, minutes) in expected.items():
            with self.subTest(profile=profile_id):
                specs = self.profiles[profile_id]["specifications"]
                self.assertEqual(specs["advertisedBatteryPackKwh"]["value"], 75)
                self.assertEqual(specs["manualBatteryPackKwh"]["value"], manual_pack)
                self.assertEqual(specs["kerbMassKg"]["value"], mass)
                self.assertEqual(specs["certifiedRangeKm"]["value"], midc_range)
                self.assertEqual(specs["dcConnector"]["value"], "CCS2")
                charge = specs["dcChargingReference"]["value"]
                self.assertEqual((charge["startSocPercent"], charge["endSocPercent"]), (20, 80))
                self.assertEqual(charge["estimatedMinutes"], minutes)
                if profile_id.startswith("tata-sierra"):
                    self.assertEqual(charge["chargerNameplateKwAbove"], 120)
                    self.assertEqual(charge["chargerInputA"], 330)
                else:
                    self.assertEqual(charge["chargerNameplateKw"], 120)
                for field in ("grossBatteryCapacityKwh", "manufacturerUsableBatteryKwh",
                              "vehicleMaximumDcAcceptanceKw", "batteryAcceptanceCurve"):
                    self.assertIsNone(specs[field]["value"])

    def test_profile_sources_and_efficiency_proxy(self):
        manufacturer_domains = {"ev.tata.cars", "static-assets.tatamotors.com"}
        for profile in self.profiles.values():
            with self.subTest(profile=profile["id"]):
                specs = profile["specifications"]
                assumption = profile["planningAssumptions"]["netConsumptionWhPerKm"]
                pack_wh = specs["advertisedBatteryPackKwh"]["value"] * 1000
                c75_range = specs["manufacturerC75RangeKm"]["value"]
                expected = [round(pack_wh / km) for km in reversed(c75_range)]
                self.assertEqual(assumption["sensitivityRange"], expected)
                self.assertEqual(assumption["value"], expected[-1])
                for name in ("advertisedBatteryPackKwh", "manufacturerC75RangeKm"):
                    self.assertIn(specs[name]["source"], assumption["sources"])
                source_ids = {field["source"] for field in specs.values()}
                for source_id in source_ids.union(assumption["sources"]):
                    source = self.sources[source_id]
                    url = urlparse(source["url"])
                    self.assertEqual(source["publisher"], "Tata Motors")
                    self.assertEqual(url.scheme, "https")
                    self.assertIn(url.hostname, manufacturer_domains)
                    if "editionMonth" in source:
                        edition_date = date.fromisoformat(source["editionMonth"] + "-01")
                        self.assertLessEqual(edition_date, self.review_date)

    def test_reference_rows_have_actual_distance_and_battery_use_or_energy(self):
        self.assertTrue(self.trips)
        trip_ids = set()
        for trip in self.trips:
            with self.subTest(trip=trip["trip_id"]):
                self.assertNotIn(None, trip)
                self.assertNotIn(None, trip.values())
                self.assertNotIn(trip["trip_id"], trip_ids)
                trip_ids.add(trip["trip_id"])
                self.assertIn(trip["vehicle_profile_id"], self.profiles)
                self.assertEqual(trip["country"], "IN")
                self.assertLessEqual(date.fromisoformat(trip["published_date"]), self.review_date)
                self.assertEqual(urlparse(trip["source_url"]).scheme, "https")
                distance = float(trip["distance_km"])
                self.assertTrue(math.isfinite(distance) and distance > 0)
                self.assertIn(trip["distance_is_approximate"], {"0", "1"})
                self.assertTrue(trip["battery_used_percent"] or trip["energy_kwh"])
                if trip["battery_used_percent"]:
                    self.assertTrue(0 < float(trip["battery_used_percent"]) <= 100)
                if trip["energy_kwh"]:
                    energy = float(trip["energy_kwh"])
                    self.assertTrue(math.isfinite(energy) and energy > 0)

    def test_harrier_loop_preserves_reported_figures_and_keeps_kwh_blank(self):
        trip = next(trip for trip in self.trips if trip["trip_id"] == "harrier-mumbai-pune-mumbai-2025")
        self.assertEqual(trip["published_date"], "2025-10-04")
        self.assertTrue(trip["source_url"].endswith("-437585"))
        self.assertEqual(trip["distance_km"], "409")
        self.assertEqual(trip["distance_is_approximate"], "0")
        self.assertEqual(trip["battery_used_percent"], "93")
        self.assertEqual(trip["energy_kwh"], "")
        self.assertEqual(trip["reported_wh_per_km"], "167")
        self.assertEqual(trip["reported_km_per_kwh"], "5.89")
        self.assertEqual(trip["start_soc_percent"], "100")
        self.assertEqual(trip["ac_setpoint_c"], "24")
        self.assertEqual(trip["midtrip_charges"], "0")

    def test_sierra_reference_only_uses_a_drive_with_published_distance_and_charge_use(self):
        trip = next(trip for trip in self.trips if trip["trip_id"] == "sierra-teambhp-first-drive-2026")
        self.assertEqual(trip["published_date"], "2026-07-12")
        self.assertEqual(urlparse(trip["source_url"]).hostname, "www.team-bhp.com")
        self.assertEqual(trip["distance_km"], "175")
        self.assertEqual(trip["distance_is_approximate"], "1")
        self.assertEqual(trip["battery_used_percent"], "43")
        for field in ("route", "energy_kwh", "start_soc_percent", "reported_wh_per_km"):
            self.assertEqual(trip[field], "")
        self.assertFalse(any(trip["source_url"].endswith("-441222") for trip in self.trips))
