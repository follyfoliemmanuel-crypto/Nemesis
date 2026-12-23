from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Set, Tuple
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

# Parseur Cron 5 champs maison :
# minute heure jour-du-mois mois jour-semaine
# Supporte *, listes, plages a-b, pas */n et a-b/n. Dimanche = 0 ou 7.

RANGES: Tuple[Tuple[int, int], ...] = ((0, 59), (0, 23), (1, 31), (1, 12), (0, 7))


@dataclass(frozen=True)
class CronSpec:
    minutes: Set[int]
    hours: Set[int]
    days_of_month: Set[int]
    months: Set[int]
    days_of_week: Set[int]
    dom_restricted: bool
    dow_restricted: bool


def _parse_field(field: str, minimum: int, maximum: int) -> Set[int]:
    out: Set[int] = set()
    if not field:
        raise ValueError("Champ cron vide")
    for part in field.split(","):
        if not part:
            raise ValueError("Élément cron vide")
        if "/" in part:
            range_part, step_part = part.split("/", 1)
            try:
                step = int(step_part)
            except ValueError as exc:
                raise ValueError(f"Pas cron invalide : {part}") from exc
            if step < 1:
                raise ValueError(f"Pas cron invalide : {part}")
        else:
            range_part, step = part, 1
        if range_part == "*":
            start, end = minimum, maximum
        elif "-" in range_part:
            try:
                a, b = range_part.split("-", 1)
                start, end = int(a), int(b)
            except ValueError as exc:
                raise ValueError(f"Plage cron invalide : {part}") from exc
        else:
            try:
                start = int(range_part)
            except ValueError as exc:
                raise ValueError(f"Valeur cron invalide : {part}") from exc
            end = maximum if "/" in part else start
        if start < minimum or end > maximum or start > end:
            raise ValueError(f"Plage cron hors limites : {part}")
        for value in range(start, end + 1, step):
            out.add(0 if (maximum == 7 and value == 7) else value)
    if not out:
        raise ValueError("Champ cron vide")
    return out


def parse_cron(expr: str) -> CronSpec:
    fields = str(expr or "").strip().split()
    if len(fields) != 5:
        raise ValueError("Expression cron invalide : 5 champs attendus (min heure jour mois jour-semaine).")
    sets = [_parse_field(field, RANGES[i][0], RANGES[i][1]) for i, field in enumerate(fields)]
    return CronSpec(
        minutes=sets[0],
        hours=sets[1],
        days_of_month=sets[2],
        months=sets[3],
        days_of_week=sets[4],
        dom_restricted=fields[2] != "*",
        dow_restricted=fields[4] != "*",
    )


def is_valid_cron(expr: str) -> bool:
    try:
        parse_cron(expr)
        return True
    except ValueError:
        return False


def _day_matches(spec: CronSpec, day: datetime) -> bool:
    if day.month not in spec.months:
        return False
    dom_ok = day.day in spec.days_of_month
    # Python: lundi=0 ... dimanche=6 -> cron: dimanche=0 ... samedi=6
    dow = (day.weekday() + 1) % 7
    dow_ok = dow in spec.days_of_week
    if spec.dom_restricted and spec.dow_restricted:
        return dom_ok or dow_ok
    return dom_ok and dow_ok


def _resolve_tz(tz_name: str | None):
    if not tz_name or str(tz_name).upper() in ("UTC", "ETC/UTC", "GMT"):
        return timezone.utc
    if str(tz_name).lower() in ("local", "system"):
        return datetime.now().astimezone().tzinfo or timezone.utc
    try:
        return ZoneInfo(tz_name)
    except (ZoneInfoNotFoundError, ValueError) as exc:
        raise ValueError(
            f"Fuseau horaire inconnu : {tz_name} (installez le paquet 'tzdata' si nécessaire)."
        ) from exc


def next_cron_run(expr: str, from_dt: datetime | None = None, tz_name: str | None = None) -> datetime:
    """Retourne la prochaine occurrence (datetime aware dans le fuseau demandé)."""
    spec = parse_cron(expr)
    tz = _resolve_tz(tz_name)
    now = from_dt or datetime.now(timezone.utc)
    if now.tzinfo is None:
        now = now.replace(tzinfo=timezone.utc)
    local_now = now.astimezone(tz)
    start = local_now.replace(second=0, microsecond=0) + timedelta(minutes=1)
    sorted_minutes = sorted(spec.minutes)
    sorted_hours = sorted(spec.hours)
    cursor = start.replace(hour=0, minute=0)
    limit_days = 366 * 4
    for _ in range(limit_days + 1):
        naive_day = cursor.replace(tzinfo=None)
        if _day_matches(spec, naive_day):
            for hour in sorted_hours:
                for minute in sorted_minutes:
                    candidate = naive_day.replace(hour=hour, minute=minute).replace(tzinfo=tz)
                    if candidate >= start:
                        return candidate
        cursor = (naive_day + timedelta(days=1)).replace(tzinfo=tz)
    raise ValueError("Aucune occurrence cron trouvée dans les 4 prochaines années.")


def next_cron_run_iso(expr: str, from_dt: datetime | None = None, tz_name: str | None = None) -> str:
    """Calcule la prochaine occurrence et la retourne en UTC ISO (stockage SQLite)."""
    return next_cron_run(expr, from_dt, tz_name).astimezone(timezone.utc).isoformat()
