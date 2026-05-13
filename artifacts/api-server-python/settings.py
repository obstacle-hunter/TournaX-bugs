import os
import json

SETTINGS_FILE = os.path.join(os.getcwd(), "platform-settings.json")

DEFAULT_SETTINGS = {
    "platformFeePercent": 5,
    "storePriceOverrides": {},
    "featuredPlayerIds": [],
}


def get_settings() -> dict:
    try:
        if os.path.exists(SETTINGS_FILE):
            with open(SETTINGS_FILE, "r") as f:
                data = json.load(f)
                return {**DEFAULT_SETTINGS, **data}
    except Exception:
        pass
    return dict(DEFAULT_SETTINGS)


def save_settings(settings: dict):
    with open(SETTINGS_FILE, "w") as f:
        json.dump(settings, f, indent=2)
