#!/usr/bin/env python3
"""한국어 상대 날짜 표현을 회의 날짜 기준의 YYYY-MM-DD로 바꾼다.

사용법: python scripts/resolve_date.py 2026-11-18 "다음 주 금요일까지"
출력: 2026-11-27  (해석 불가 시 UNKNOWN 출력, 종료코드 1)

LLM이 날짜 계산을 틀리는 문제를 막기 위한 결정적(deterministic) 도구.
주의 시작은 월요일 기준.
"""
import calendar
import datetime as dt
import re
import sys

WEEKDAYS = "월화수목금토일"


def last_day(d: dt.date) -> dt.date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def add_month(d: dt.date) -> dt.date:
    y, m = (d.year + 1, 1) if d.month == 12 else (d.year, d.month + 1)
    return dt.date(y, m, 1)


def resolve(base_str: str, expr: str):
    base = dt.date.fromisoformat(base_str)
    e = re.sub(r"\s+", "", expr)

    # 1) 당일
    if re.search(r"오늘|이따|퇴근전|금일|당일", e):
        return base
    if "모레" in e:
        return base + dt.timedelta(days=2)
    if "내일" in e:
        return base + dt.timedelta(days=1)

    # 2) 월 단위
    if re.search(r"(이번달|이달)(말|안|중|내|까지)", e):
        return last_day(base)
    if re.search(r"다음달(말|안|중|내)", e):
        return last_day(add_month(base))

    # 3) 기간
    if m := re.search(r"(일주일|1주일|한주)(뒤|후)", e):
        return base + dt.timedelta(days=7)
    if m := re.search(r"(\d+)주(일)?(뒤|후)", e):
        return base + dt.timedelta(weeks=int(m.group(1)))
    if m := re.search(r"(\d+)일(뒤|후)", e):
        return base + dt.timedelta(days=int(m.group(1)))

    # 4) 명시적 날짜 ("12월 3일", "20일") — 요일보다 먼저 확인 ("20일 금요일")
    if m := re.search(r"(\d{1,2})월(\d{1,2})일", e):
        mo, day = int(m.group(1)), int(m.group(2))
        year = base.year + (1 if mo < base.month else 0)
        return dt.date(year, mo, day)
    if m := re.search(r"(\d{1,2})일", e):
        day = int(m.group(1))
        cand = base.replace(day=day) if day >= base.day else add_month(base).replace(day=day)
        return cand

    # 5) 요일
    if m := re.search(r"(이번주|금주|다음주|차주|다다음주)?([월화수목금토일])요일", e):
        week_word, wd = m.group(1), WEEKDAYS.index(m.group(2))
        monday = base - dt.timedelta(days=base.weekday())
        if week_word in ("이번주", "금주"):
            offset = 0
        elif week_word in ("다음주", "차주"):
            offset = 1
        elif week_word == "다다음주":
            offset = 2
        else:  # 그냥 "금요일": 이번 주에 아직 안 지났으면 이번 주, 아니면 다음 주
            offset = 0 if wd > base.weekday() else 1
        return monday + dt.timedelta(weeks=offset, days=wd)

    return None


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(2)
    result = resolve(sys.argv[1], sys.argv[2])
    if result is None:
        print("UNKNOWN")
        sys.exit(1)
    print(result.isoformat())
