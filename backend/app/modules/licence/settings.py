"""Licence policy flags. Override with FG_LICENCE_* environment variables."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class LicenceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="FG_LICENCE_", env_file=".env", extra="ignore")

    # On-road lessons need a learner's licence valid on the lesson date (or a passed test for that
    # vehicle class). Theory and simulator lessons are exempt, and so are prospect trial drives.
    require_ll_for_on_road: bool = True
    # How long the practised vehicle is blocked for the RTO test (travel + test + return).
    test_slot_minutes: int = 120


settings = LicenceSettings()
