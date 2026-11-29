"""
서울교통공사 '노선별 지연시간 정보' CSV → data/delay_risk.json

사용법:
    python scripts/build_delay_risk.py <지연시간정보.csv> [data/delay_risk.json]

CSV 컬럼: 번호, 노선, 지연시간대, 최대지연시간, 지연일자
  - 노선 예: "4호선 (하행선)", "2호선 (내선)", "5호선 (마천행)", "2호선 ()" (방향 미기재)
  - 지연시간대: 첫차~09시 / 09시~18시 / 18시~막차
  - 최대지연시간: 5분, 10분, ..., "30분 이상"
  - 지연이 기록된 날만 행이 있다 → 기록 없는 날은 '5분 이상 지연 기록 없음'으로 간주

출력 키: "노선|방향|시간대|weekday|weekend"
  값: { days: 지연 기록일 수, total: 해당 유형 전체 일수, rate: days/total,
        median_min, p90_min: 기록된 날의 최대지연(분) 분포 }
공휴일 정보는 CSV에 없으므로 토·일만 weekend 로 분류한다.
"""
import csv
import json
import re
import sys
from collections import defaultdict
from datetime import date, timedelta
from statistics import median

BANDS = {"첫차~09시": "am", "09시~18시": "day", "18시~막차": "pm"}

# 방향 표기 → 앱 내부 방향 키
# 1·3·4·9호선: up/down (상행/하행), 2호선: inner/outer, 그 외: 행선지 그대로
DIR_MAP = {
    "상행선": "up", "하행선": "down",
    "내선": "inner", "외선": "outer",
}


def parse_minutes(s: str) -> int:
    m = re.search(r"(\d+)", s)
    return int(m.group(1)) if m else 0


def daytype(d: date) -> str:
    return "weekend" if d.weekday() >= 5 else "weekday"


def main():
    src = sys.argv[1]
    dst = sys.argv[2] if len(sys.argv) > 2 else "data/delay_risk.json"

    rows = []
    with open(src, encoding="utf-8-sig") as f:
        for r in csv.DictReader(f):
            m = re.match(r"\s*(\S+)\s*\((.*)\)\s*", r["노선"])
            if not m:
                continue
            line, raw_dir = m.group(1), m.group(2).strip()
            d = date.fromisoformat(r["지연일자"].strip())
            band = BANDS.get(r["지연시간대"].strip())
            if not band:
                continue
            rows.append((line, raw_dir, band, d, parse_minutes(r["최대지연시간"])))

    if not rows:
        sys.exit("읽은 행이 없습니다.")

    start = min(r[3] for r in rows)
    end = max(r[3] for r in rows)
    totals = defaultdict(int)
    cur = start
    while cur <= end:
        totals[daytype(cur)] += 1
        cur += timedelta(days=1)

    # 노선별로 등장한 방향 목록 (방향 미기재 행은 모든 방향에 반영)
    dirs_by_line = defaultdict(set)
    for line, raw_dir, *_ in rows:
        if raw_dir:
            dirs_by_line[line].add(DIR_MAP.get(raw_dir, raw_dir))

    # (key) → {날짜: 그날 최대지연}
    per_day = defaultdict(dict)
    for line, raw_dir, band, d, mins in rows:
        targets = [DIR_MAP.get(raw_dir, raw_dir)] if raw_dir else sorted(dirs_by_line[line]) or ["all"]
        for dk in targets:
            key = f"{line}|{dk}|{band}|{daytype(d)}"
            per_day[key][d] = max(per_day[key].get(d, 0), mins)

    out = {}
    for key, days in sorted(per_day.items()):
        vals = sorted(days.values())
        total = totals[key.rsplit("|", 1)[1]]
        out[key] = {
            "days": len(vals),
            "total": total,
            "rate": round(len(vals) / total, 3),
            "median_min": median(vals),
            "p90_min": vals[min(len(vals) - 1, int(round(0.9 * (len(vals) - 1))))],
        }

    meta = {
        "source": "서울교통공사 노선별 지연시간 정보",
        "period": [start.isoformat(), end.isoformat()],
        "days": dict(totals),
        "note": "지연이 기록된 날의 비율. 공휴일은 평일로 집계됨. 최대지연은 5분 단위.",
    }
    with open(dst, "w", encoding="utf-8") as f:
        json.dump({"meta": meta, "risk": out}, f, ensure_ascii=False, indent=1)
    print(f"{len(out)}개 항목 → {dst}")


if __name__ == "__main__":
    main()
