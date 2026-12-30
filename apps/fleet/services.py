"""Fleet services: trip completion with odometer updates and fleet summary."""

from decimal import Decimal

from django.db import transaction
from django.db.models import Sum
from django.utils import timezone

from apps.core.exceptions import BusinessRuleError

from .models import Driver, FuelLog, Trip, Vehicle, VehicleMaintenance


@transaction.atomic
def complete_trip(trip: Trip, end_odometer=None, end_time=None, user=None) -> Trip:
    """Complete a trip, compute distance and update the vehicle odometer."""
    if trip.status == "completed":
        raise BusinessRuleError("This trip is already completed.")
    if trip.status == "cancelled":
        raise BusinessRuleError("A cancelled trip cannot be completed.")
    start = trip.start_odometer if trip.start_odometer is not None else trip.vehicle.odometer
    end = Decimal(str(end_odometer)) if end_odometer is not None else (trip.end_odometer if trip.end_odometer is not None else None)
    if end is None:
        raise BusinessRuleError("Enter the end odometer reading to complete the trip.")
    if start is not None and end < start:
        raise BusinessRuleError("End odometer cannot be less than the start odometer.")
    trip.start_odometer = start
    trip.end_odometer = end
    trip.distance = (end - start) if start is not None else Decimal("0.00")
    trip.end_time = end_time or timezone.now()
    if trip.start_time is None:
        trip.start_time = trip.end_time
    trip.status = "completed"
    trip.save(update_fields=["start_odometer", "end_odometer", "distance", "end_time", "start_time", "status", "updated_at"])
    vehicle = trip.vehicle
    vehicle.odometer = max(Decimal(vehicle.odometer or 0), end)
    vehicle.save(update_fields=["odometer", "updated_at"])
    return trip


def fleet_summary(company) -> dict:
    """Fleet counts and fuel/maintenance spend totals."""
    return {
        "vehicles": Vehicle.all_objects.filter(company=company).count(),
        "active_vehicles": Vehicle.all_objects.filter(company=company, status="active").count(),
        "drivers": Driver.all_objects.filter(company=company, is_active=True).count(),
        "fuel_spend": FuelLog.all_objects.filter(company=company).aggregate(total=Sum("total_cost"))["total"] or Decimal("0.00"),
        "maintenance_spend": VehicleMaintenance.all_objects.filter(company=company).aggregate(total=Sum("cost"))["total"] or Decimal("0.00"),
    }
