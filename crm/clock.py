from datetime import datetime, timezone
from zoneinfo import ZoneInfo

SAST = ZoneInfo("Africa/Johannesburg")


def now_sast() -> datetime:
    return datetime.now(timezone.utc).astimezone(SAST)
