"""Fleet tests: fuel totals, trip completion and summary."""

from decimal import Decimal

from django.test import TestCase

from apps.company.models import Company
from apps.core.exceptions import BusinessRuleError
from apps.fleet import services
from apps.fleet.models import Driver, FuelLog, Trip, Vehicle


class FleetTests(TestCase):
    """Fleet service behaviour."""

    def setUp(self):
        self.company = Company.objects.create(name="Fleet Co")
        self.vehicle = Vehicle.all_objects.create(company=self.company, name="Van 1", plate_number="ABC-123", odometer=Decimal("1000.00"))
        self.driver = Driver.all_objects.create(company=self.company, name="Sam Driver", license_number="DL-001")

    def test_fuel_log_total(self):
        log = FuelLog.all_objects.create(company=self.company, vehicle=self.vehicle, driver=self.driver, liters=Decimal("40.50"), unit_cost=Decimal("1.250"))
        self.assertEqual(log.total_cost, Decimal("50.63"))

    def test_complete_trip_updates_odometer(self):
        trip = Trip.all_objects.create(company=self.company, vehicle=self.vehicle, driver=self.driver, origin="HQ", destination="Depot", start_odometer=Decimal("1000.00"))
        services.complete_trip(trip, end_odometer=Decimal("1250.50"))
        trip.refresh_from_db()
        self.vehicle.refresh_from_db()
        self.assertEqual(trip.distance, Decimal("250.50"))
        self.assertEqual(trip.status, "completed")
        self.assertEqual(self.vehicle.odometer, Decimal("1250.50"))
        with self.assertRaises(BusinessRuleError):
            services.complete_trip(trip, end_odometer=Decimal("1300"))

    def test_end_odometer_less_than_start_rejected(self):
        trip = Trip.all_objects.create(company=self.company, vehicle=self.vehicle, driver=self.driver, origin="A", destination="B", start_odometer=Decimal("1000"))
        with self.assertRaises(BusinessRuleError):
            services.complete_trip(trip, end_odometer=Decimal("900"))

    def test_fleet_summary(self):
        FuelLog.all_objects.create(company=self.company, vehicle=self.vehicle, liters=Decimal("10"), unit_cost=Decimal("2.00"))
        summary = services.fleet_summary(self.company)
        self.assertEqual(summary["vehicles"], 1)
        self.assertEqual(summary["drivers"], 1)
        self.assertEqual(summary["fuel_spend"], Decimal("20.00"))
