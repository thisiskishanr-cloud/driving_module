"""Fleet policy. Override with FG_FLEET_* environment variables."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class FleetSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FG_FLEET_", env_file=".env", extra="ignore")

    # Office alerts before papers / service fall due (days before the date), most distant first.
    alert_days: list[int] = [30, 7, 1]
    # Badge turns amber this many days before a due date.
    due_soon_days: int = 30
    # Service alert / badge this many km before the service odometer reading.
    service_warn_km: int = 500
    # Mileage band (km per litre) per vehicle type; a fill outside it is flagged as an anomaly.
    car_kmpl_min: float = 8.0
    car_kmpl_max: float = 22.0
    two_wheeler_kmpl_min: float = 25.0
    two_wheeler_kmpl_max: float = 75.0
    # How long a waitlisted learner has to claim a freed slot (capped at the slot's start).
    waitlist_offer_minutes: int = 30

    def kmpl_band(self, vehicle_type: str) -> tuple[float, float]:
        if vehicle_type == "car":
            return self.car_kmpl_min, self.car_kmpl_max
        return self.two_wheeler_kmpl_min, self.two_wheeler_kmpl_max


settings = FleetSettings()
