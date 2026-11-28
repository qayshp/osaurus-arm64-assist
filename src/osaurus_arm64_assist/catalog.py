"""Display preferences for Osaurus model discovery and the tray menu."""
import json
from pathlib import Path

from .config import atomic_json


def _preference_path(config_path):
    return Path(config_path).parent / "state" / "model-picker.json"


def show_experimental_models(config_path):
    if config_path is None:
        return False
    try:
        with _preference_path(config_path).open("rb") as source:
            data = source.read(257)
        if len(data) > 256:
            return False
        value = json.loads(data)
        return isinstance(value, dict) and value.get("show_experimental_models") is True
    except (OSError, ValueError, RecursionError):
        return False


def set_show_experimental_models(config_path, enabled):
    atomic_json(_preference_path(config_path), {"show_experimental_models": enabled})


def picker_profiles(config, *, advanced):
    """Select visible entries without changing the profiles accepted for requests."""
    enabled = [profile for profile in config["models"] if profile.get("enabled", True)]
    if config.get("models_source") == "fixed":
        return enabled

    candidates = sorted((profile for profile in enabled if profile.get("_catalog_primary")),
                        key=lambda profile: (profile["id"] != "raptor-hybrid", profile["_requested_mode"] != "auto"))
    primary = {}
    for profile in candidates:
        primary.setdefault(profile["_osaurus"]["model_id"], profile)
    recommended = list(primary.values())
    if advanced:
        recommended_ids = {profile["id"] for profile in recommended}
        return recommended + [profile for profile in enabled if profile["id"] not in recommended_ids]
    return recommended
