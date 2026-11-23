from datetime import datetime, time
from typing import Dict, Any, Optional, Tuple
try:
    from zoneinfo import ZoneInfo
except ImportError:
    from backports.zoneinfo import ZoneInfo
from app.models.organisation import Organisation
from app.core.config import settings


def parse_time_str(t_str: str) -> Optional[time]:
    try:
        parts = t_str.strip().split(":")
        return time(int(parts[0]), int(parts[1]))
    except Exception:
        return None


def is_within_business_hours(
    organisation: Organisation,
    check_dt: Optional[datetime] = None
) -> Tuple[bool, str]:
    """
    Checks whether check_dt (or current time) is within the organisation's business hours
    evaluated in the organisation's configured timezone and respects configured holidays.
    Returns (is_open: bool, formatted_hours_string: str).
    """
    tz_str = getattr(organisation, "timezone", None) or settings.DEFAULT_TIMEZONE
    try:
        tz = ZoneInfo(tz_str)
    except Exception:
        tz = ZoneInfo("Asia/Kolkata")

    now = check_dt.astimezone(tz) if (check_dt and check_dt.tzinfo) else (
        check_dt.replace(tzinfo=tz) if check_dt else datetime.now(tz)
    )

    # ── 1. Holiday Check ───────────────────────────────────────────────────────
    holidays = getattr(organisation, "holidays", None) or []
    current_date_str = now.strftime("%Y-%m-%d")
    for h in holidays:
        if isinstance(h, dict) and h.get("date") == current_date_str:
            h_name = h.get("name", "Holiday")
            is_closed = h.get("closed", True)
            if is_closed:
                return False, f"Holiday: {h_name} (Closed)"
            special_hours = h.get("hours")
            if special_hours:
                try:
                    s_str, e_str = str(special_hours).split("-")
                    s_t = parse_time_str(s_str)
                    e_t = parse_time_str(e_str)
                    if s_t and e_t:
                        is_h_open = (s_t <= now.time() <= e_t)
                        return is_h_open, f"Holiday Special Hours: {h_name} ({special_hours})"
                except Exception:
                    pass

    # ── 2. Standard Business Hours Check ──────────────────────────────────────
    hours_data = organisation.business_hours or {}
    weekday = now.weekday()  # 0=Monday, 4=Friday, 5=Saturday, 6=Sunday

    hours_spec = hours_data.get("mon_fri") or hours_data.get("hours") or hours_data.get("mon_sat") or "09:00-18:00"
    if isinstance(hours_spec, dict):
        hours_spec = f"{hours_spec.get('start', '09:00')}-{hours_spec.get('end', '18:00')}"

    desc = f"Mon-Fri {hours_spec}"

    if "mon_sat" in hours_data:
        allowed_weekdays = range(0, 6)
        desc = f"Mon-Sat {hours_spec}"
    else:
        allowed_weekdays = range(0, 5)

    if weekday not in allowed_weekdays:
        return False, desc

    try:
        start_str, end_str = str(hours_spec).split("-")
        start_time = parse_time_str(start_str)
        end_time = parse_time_str(end_str)
    except Exception:
        start_time = time(9, 0)
        end_time = time(18, 0)

    if not start_time or not end_time:
        start_time = time(9, 0)
        end_time = time(18, 0)

    current_t = now.time()
    is_open = (start_time <= current_t <= end_time)
    return is_open, desc
