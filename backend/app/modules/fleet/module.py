from app.core.principal import Role
from app.core.registry import ConstraintMessage, Module
from app.modules.fleet import models  # noqa: F401
from app.modules.fleet.api import router
from app.modules.fleet.handlers import HANDLERS
from app.modules.fleet.service import block_provider
from app.modules.lessons.policies import register_resource_block_provider

# Vehicles with expired papers / service due / broken down, and absent instructors, are taken out of
# planning (booking, availability, test slots, reassignment). See lessons/policies.py.
register_resource_block_provider("fleet.vehicle_and_instructor_availability", block_provider)

module = Module(
    name="fleet",
    label="Fleet & Disruptions",
    depends_on=("learners", "courses", "lessons"),
    router=router,
    permissions={
        "fleet.read": {Role.owner, Role.office, Role.instructor},
        "fleet.manage": {Role.owner, Role.office},       # papers, service, restore, absences, reassign
        "fleet.breakdown": {Role.owner, Role.office, Role.instructor},
        "fleet.leave_request": {Role.instructor},
        "fleet.fuel": {Role.owner, Role.office, Role.instructor},
        "fleet.fines": {Role.owner, Role.office},
        "fleet.queue": {Role.owner, Role.office},
        "fleet.waitlist": {Role.owner, Role.office, Role.learner},
        "fleet.waitlist.read_all": {Role.owner, Role.office},
        "fleet.run_jobs": {Role.owner, Role.office},
    },
    handlers=HANDLERS,
    constraint_errors={
        # Raised by trg_fleet_lessons_resource_guard on the lessons table.
        "ck_lessons_vehicle_insurance_valid": ConstraintMessage(
            "VEHICLE_INSURANCE_EXPIRED", "The vehicle's insurance is not valid on the lesson date.", 422),
        "ck_lessons_vehicle_fitness_valid": ConstraintMessage(
            "VEHICLE_FITNESS_EXPIRED", "The vehicle's fitness certificate is not valid on the lesson date.", 422),
        "ck_lessons_vehicle_puc_valid": ConstraintMessage(
            "VEHICLE_PUC_EXPIRED", "The vehicle's PUC certificate is not valid on the lesson date.", 422),
        "ck_lessons_vehicle_service_not_due": ConstraintMessage(
            "VEHICLE_SERVICE_DUE", "The vehicle is due for service.", 422),
        "ck_lessons_vehicle_available": ConstraintMessage(
            "VEHICLE_UNAVAILABLE", "The vehicle is reported broken down.", 422),
        "ck_lessons_instructor_present": ConstraintMessage(
            "INSTRUCTOR_UNAVAILABLE", "The instructor is unavailable at that time.", 422),
        "uq_vehicle_fleet_profiles_vehicle_id": ConstraintMessage(
            "FLEET_RECORD_EXISTS", "This vehicle already has a fleet record."),
        "ck_fuel_logs_odometer_monotonic": ConstraintMessage(
            "ODOMETER_WENT_BACKWARDS", "The odometer reading is below an earlier fuel entry.", 422),
        "ck_fines_lesson_matches_vehicle_time": ConstraintMessage(
            "FINE_ATTRIBUTION_INVALID", "That lesson did not have this vehicle at that time.", 422),
        "uq_fines_challan_number": ConstraintMessage(
            "FINE_ALREADY_RECORDED", "A fine with this challan number is already recorded."),
        "ex_instructor_absences_overlap": ConstraintMessage(
            "ABSENCE_OVERLAPS", "This instructor already has an absence recorded in that period."),
        "uq_waitlist_entries_live": ConstraintMessage(
            "ALREADY_WAITLISTED", "You are already on the waitlist for this slot."),
        "uq_waitlist_offers_one_live_per_slot": ConstraintMessage(
            "OFFER_ALREADY_MADE", "This freed slot has already been offered."),
        "uq_waitlist_offers_lesson_id": ConstraintMessage(
            "OFFER_NOT_OPEN", "This offer has already been claimed."),
        "uq_office_queue_items_dedupe_key": ConstraintMessage(
            "QUEUE_ITEM_EXISTS", "This item is already in the office queue."),
    },
)
