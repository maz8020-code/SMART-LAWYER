from __future__ import annotations

from datetime import date, timedelta

HIJRI_MONTHS_AR = (
    "",
    "محرم",
    "صفر",
    "ربيع الأول",
    "ربيع الآخر",
    "جمادى الأولى",
    "جمادى الآخرة",
    "رجب",
    "شعبان",
    "رمضان",
    "شوال",
    "ذو القعدة",
    "ذو الحجة",
)


def gregorian_to_hijri(d: date) -> tuple[int, int, int]:
    """Pure-Python offline tabular Islamic (Kuwaiti) calendar conversion."""
    jd = (
        int((1461 * (d.year + 4800 + int((d.month - 14) / 12))) / 4)
        + int((367 * (d.month - 2 - 12 * int((d.month - 14) / 12))) / 12)
        - int((3 * int((d.year + 4900 + int((d.month - 14) / 12)) / 100)) / 4)
        + d.day
        - 32075
    )
    l_val = jd - 1948440 + 10632
    n_val = int((l_val - 1) / 10631)
    l_val = l_val - 10631 * n_val + 354
    j_val = (
        int((10985 - l_val) / 5316) * int((50 * l_val) / 17719)
        + int(l_val / 5670) * int((43 * l_val) / 15238)
    )
    l_val = (
        l_val
        - int((30 - j_val) / 15) * int((17719 * j_val) / 50)
        - int(j_val / 16) * int((15238 * j_val) / 43)
        + 29
    )
    month = int((24 * l_val) / 709)
    day = l_val - int((709 * month) / 24)
    year = 30 * n_val + j_val - 30
    return year, month, day


def format_hijri_ar(d: date) -> str:
    hy, hm, hd = gregorian_to_hijri(d)
    month_name = HIJRI_MONTHS_AR[hm] if 1 <= hm <= 12 else str(hm)
    return f"{hd} {month_name} {hy}هـ"


def format_hijri_numeric(d: date) -> str:
    hy, hm, hd = gregorian_to_hijri(d)
    return f"{hy:04d}/{hm:02d}/{hd:02d}هـ"


# Yemen statutory baseline presets (editable by lawyer per ruling/statute updates)
DEADLINE_PRESETS = {
    "civil_appeal": {
        "label_ar": "استئناف مدني",
        "days": 60,
        "note_ar": "مدة مرجعية شائعة — يُرجى التحقق من تاريخ إعلان الحكم والنص القانوني الساري.",
    },
    "civil_cassation": {
        "label_ar": "طعن بالنقض (مدني)",
        "days": 60,
        "note_ar": "مدة مرجعية شائعة — يُرجى التحقق من منطوق الحكم وقانون المرافعات.",
    },
    "commercial_appeal": {
        "label_ar": "استئناف تجاري",
        "days": 30,
        "note_ar": "مدة مرجعية للدعاوى التجارية — تحقّق من التبليغ الرسمي قبل الإيداع.",
    },
    "personal_status_appeal": {
        "label_ar": "استئناف أحوال شخصية",
        "days": 30,
        "note_ar": "مدة مرجعية للأحوال الشخصية — تحقّق من تاريخ تسليم نسخة الحكم.",
    },
    "criminal_appeal": {
        "label_ar": "استئناف جزائي",
        "days": 15,
        "note_ar": "مدة مرجعية في القضايا الجزائية — تحقّق من قانون الإجراءات الجزائية الساري.",
    },
    "criminal_cassation": {
        "label_ar": "طعن بالنقض (جزائي)",
        "days": 40,
        "note_ar": "مدة مرجعية للطعن بالنقض الجزائي.",
    },
    "custom": {
        "label_ar": "مدة مخصّصة يحددها المحامي",
        "days": 30,
        "note_ar": "محسوبة وفق عدد الأيام الذي حددته يدوياً.",
    },
}


def calculate_legal_deadline(
    notification_date: date,
    case_type: str,
    custom_days: int | None = None,
    skip_weekend: bool = True,
) -> dict:
    preset = DEADLINE_PRESETS.get(case_type, DEADLINE_PRESETS["custom"])
    days = int(custom_days) if (case_type == "custom" and custom_days is not None) else int(preset["days"])
    if days < 1 or days > 730:
        raise ValueError("عدد الأيام يجب أن يكون بين 1 و730 يوماً.")

    raw_due = notification_date + timedelta(days=days)
    adjusted_due = raw_due
    weekend_shifted = False

    # Yemen official weekend: Friday (4) and Saturday (5) in Python weekday()
    if skip_weekend:
        while adjusted_due.weekday() in (4, 5):
            adjusted_due += timedelta(days=1)
            weekend_shifted = True

    return {
        "case_type": case_type,
        "label_ar": preset["label_ar"],
        "days_counted": days,
        "notification_date": notification_date.isoformat(),
        "notification_hijri": format_hijri_ar(notification_date),
        "raw_due_date": raw_due.isoformat(),
        "final_due_date": adjusted_due.isoformat(),
        "final_due_hijri": format_hijri_ar(adjusted_due),
        "final_due_hijri_numeric": format_hijri_numeric(adjusted_due),
        "weekend_shifted": weekend_shifted,
        "note_ar": preset["note_ar"],
    }
