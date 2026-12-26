import json
import os
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
DATA_FILE = "data.json"
INDEX_FILE = "data_index.json"

ENDPOINT_BASIC = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
ENDPOINT_DEV = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"

SEOUL_CODES = [
    ("11110", "종로구"), ("11140", "중구"), ("11170", "용산구"), ("11200", "성동구"), ("11215", "광진구"),
    ("11230", "동대문구"), ("11260", "중랑구"), ("11290", "성북구"), ("11305", "강북구"), ("11320", "도봉구"),
    ("11350", "노원구"), ("11380", "은평구"), ("11410", "서대문구"), ("11440", "마포구"), ("11470", "양천구"),
    ("11500", "강서구"), ("11530", "구로구"), ("11545", "금천구"), ("11560", "영등포구"), ("11590", "동작구"),
    ("11620", "관악구"), ("11650", "서초구"), ("11680", "강남구"), ("11710", "송파구"), ("11740", "강동구")
]

def log(msg):
    print(msg, flush=True)

def get_months(count=48):
    now = datetime.now(KST)
    y, m = now.year, now.month
    out = []
    for _ in range(count):
        out.append(f"{y:04d}{m:02d}")
        m -= 1
        if m == 0:
            y, m = y - 1, 12
    return sorted(out)

def load_existing():
    rows = []
    if os.path.exists(INDEX_FILE):
        try:
            with open(INDEX_FILE, "r", encoding="utf-8") as f:
                idx = json.load(f)
            for fname in idx.get("files", []):
                if os.path.exists(fname):
                    with open(fname, "r", encoding="utf-8") as df:
                        data = json.load(df)
                        part = data.get("rows", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
                        rows.extend(part)
        except Exception as e:
            log(f"기존 분할 파일 읽기 실패: {e}")
    if os.path.exists(DATA_FILE):
        try:
            with open(DATA_FILE, "r", encoding="utf-8") as f:
                data = json.load(f)
                part = data.get("rows", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
                rows.extend(part)
        except Exception as e:
            log(f"기존 {DATA_FILE} 읽기 실패 (무시): {e}")
    return rows

def save_split_by_year(rows):
    updated_at = datetime.now(KST).isoformat()
    by_year = {}
    for r in rows:
        ym = str(r.get("ym") or r.get("dateStr") or "")
        year = ym[:4] if len(ym) >= 4 and ym[:4].isdigit() else "etc"
        by_year.setdefault(year, []).append(r)

    files = []
    for year in sorted(by_year.keys()):
        fname = f"data_{year}.json"
        payload = {
            "source": "MOLIT_OPENAPI",
            "updatedAt": updated_at,
            "year": year,
            "rows": by_year[year]
        }
        with open(fname, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, separators=(",", ":"))
        size_mb = os.path.getsize(fname) / (1024 * 1024)
        log(f"저장됨: {fname} ({len(by_year[year])}건, {size_mb:.2f} MB)")
        files.append(fname)

    index_payload = {
        "source": "MOLIT_OPENAPI",
        "updatedAt": updated_at,
        "totalCount": len(rows),
        "files": files
    }
    with open(INDEX_FILE, "w", encoding="utf-8") as f:
        json.dump(index_payload, f, ensure_ascii=False, indent=2)
    log(f"인덱스 저장됨: {INDEX_FILE} (총 {len(rows)}건, {len(files)}개 파일)")

def dedupe_rows(rows):
    seen = {}
    for r in rows:
        key = (
            f"{r.get('dateStr')}|{r.get('district')}|{r.get('dong')}|"
            f"{r.get('apt')}|{round(float(r.get('area', 0)), 2)}|"
            f"{r.get('floor')}|{r.get('price')}|"
            f"{1 if r.get('direct') else 0}|{1 if r.get('cancelled') else 0}"
        )
        seen[key] = r
    return list(seen.values())

def fetch_month_district(service_key, code, gu, ym, max_retries=2):
    params = urllib.parse.urlencode({
        "serviceKey": service_key,
        "LAWD_CD": code,
        "DEAL_YMD": ym,
        "numOfRows": 1000,
        "pageNo": 1
    })
    last_err = None
    for attempt in range(max_retries + 1):
        for endpoint in (ENDPOINT_BASIC, ENDPOINT_DEV):
            url = f"{endpoint}?{params}"
            try:
                req = urllib.request.Request(url, headers={
                    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
                    "Accept": "application/xml,text/xml,*/*;q=0.8",
                    "Connection": "close"
                })
                with urllib.request.urlopen(req, timeout=12) as resp:
                    xml_bytes = resp.read()
                root = ET.fromstring(xml_bytes)

                err_code = root.findtext(".//returnReasonCode") or root.findtext(".//resultCode")
                if err_code and err_code not in ("00", "000", "0"):
                    err_msg = root.findtext(".//returnAuthMsg") or root.findtext(".//resultMsg") or ""
                    raise RuntimeError(f"API 오류({err_code}): {err_msg}")

                out = []
                for it in root.findall(".//item"):
                    txt = lambda *tags: next((it.findtext(t).strip() for t in tags if it.findtext(t)), "")
                    raw_price = txt("dealAmount", "거래금액").replace(",", "").strip()
                    price = int(raw_price) if raw_price.isdigit() else 0
                    raw_area = txt("excluUseAr", "전용면적").strip()
                    area = float(raw_area) if raw_area else 0.0
                    if price <= 0 or area <= 0:
                        continue
                    y = txt("dealYear", "년")
                    m = txt("dealMonth", "월").zfill(2)
                    d = (txt("dealDay", "일") or "01").zfill(2)
                    raw_floor = txt("floor", "층")
                    floor = int(raw_floor) if raw_floor.lstrip("-").isdigit() else 1
                    raw_by = txt("buildYear", "건축년도")
                    build_year = int(raw_by) if raw_by.isdigit() else 2000
                    cdeal = txt("cdealType", "해제여부")
                    out.append({
                        "ym": f"{y}-{m}",
                        "dateStr": f"{y}-{m}-{d}",
                        "district": gu,
                        "dong": txt("umdNm", "법정동"),
                        "apt": txt("aptNm", "아파트") or "미상",
                        "area": round(area, 2),
                        "floor": floor,
                        "buildYear": build_year,
                        "price": price,
                        "direct": "직거래" in txt("dealingGbn", "거래유형"),
                        "cancelled": bool(cdeal and cdeal != "-")
                    })
                return out
            except Exception as e:
                last_err = e
        if attempt < max_retries:
            wait = 1.5 * (attempt + 1)
            time.sleep(wait)
    raise last_err or RuntimeError("API 호출 실패")

def main():
    service_key = os.environ.get("MOLIT_API_KEY", "").strip()
    if not service_key:
        raise RuntimeError("MOLIT_API_KEY 환경변수가 비어 있습니다. GitHub Secrets에 등록해 주세요.")

    existing = load_existing()
    full_months = get_months(48)
    recent_months = set(get_months(2))

    # 기존 데이터에 존재하는 (월, 자치구) 조합 집계
    existing_pairs = set()
    for r in existing:
        ym = str(r.get("ym", "")).replace("-", "")
        gu = str(r.get("district", "")).strip()
        if ym and gu:
            existing_pairs.add((ym, gu))

    # 최근 2개월 전체 + 과거 48개월 중 누락된 (월, 자치구) 조합만 타겟으로 추출
    target_tasks = []
    for ym in full_months:
        for code, gu in SEOUL_CODES:
            if ym in recent_months or (ym, gu) not in existing_pairs:
                target_tasks.append((ym, code, gu))

    if not existing:
        log(f"초기 전체 수집 모드: 최근 4년 {len(target_tasks)}개 (월×자치구) 구간 수집 시작")
    else:
        missing_past = len(target_tasks) - (len(recent_months) * len(SEOUL_CODES))
        log(f"자동 누락 보충 + 증분 모드: 기존 {len(existing)}건 유지, 과거 누락 {max(0, missing_past)}구간 + 최근 2개월 = 총 {len(target_tasks)}구간 수집 시작")

    new_rows = []
    success = 0
    fail = 0
    total_tasks = len(target_tasks)
    for idx, (ym, code, gu) in enumerate(target_tasks, 1):
        try:
            rows = fetch_month_district(service_key, code, gu, ym)
            new_rows.extend(rows)
            success += 1
        except Exception as e:
            fail += 1
            log(f"  [실패] {ym} {gu}: {e}")
        time.sleep(0.25)

        if idx % 25 == 0 or idx == total_tasks:
            log(f"[{idx}/{total_tasks}] 진행 중 (신규응답 {len(new_rows)}건 / 누적성공 {success}, 누적실패 {fail})")
        if idx % 125 == 0 and new_rows:
            merged_mid = dedupe_rows(existing + new_rows)
            save_split_by_year(merged_mid)

    if success == 0:
        raise RuntimeError(f"모든 API 요청이 실패했습니다 (실패 {fail}건). 기존 데이터를 보호합니다.")

    merged = dedupe_rows(existing + new_rows)
    save_split_by_year(merged)
    log(f"전체 완료! 성공 {success} / 실패 {fail} / 신규응답 {len(new_rows)}건 / 최종 {len(merged)}건 분할 저장")

if __name__ == "__main__":
    main()