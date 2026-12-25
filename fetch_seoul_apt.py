import json
import os
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

KST = timezone(timedelta(hours=9))
DATA_FILE = "data.json"

ENDPOINT_BASIC = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
ENDPOINT_DEV = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"

SEOUL_CODES = [
    ("11110", "종로구"), ("11140", "중구"), ("11170", "용산구"), ("11200", "성동구"), ("11215", "광진구"),
    ("11230", "동대문구"), ("11260", "중랑구"), ("11290", "성북구"), ("11305", "강북구"), ("11320", "도봉구"),
    ("11350", "노원구"), ("11380", "은평구"), ("11410", "서대문구"), ("11440", "마포구"), ("11470", "양천구"),
    ("11500", "강서구"), ("11530", "구로구"), ("11545", "금천구"), ("11560", "영등포구"), ("11590", "동작구"),
    ("11620", "관악구"), ("11650", "서초구"), ("11680", "강남구"), ("11710", "송파구"), ("11740", "강동구")
]

def get_months(count=36):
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
    if not os.path.exists(DATA_FILE):
        return []
    try:
        with open(DATA_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
            return data.get("rows", []) if isinstance(data, dict) else []
    except Exception as e:
        print(f"기존 {DATA_FILE} 읽기 실패 (새로 생성): {e}")
        return []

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

def fetch_month_district(service_key, code, gu, ym):
    params = urllib.parse.urlencode({
        "serviceKey": service_key,
        "LAWD_CD": code,
        "DEAL_YMD": ym,
        "numOfRows": 1000,
        "pageNo": 1
    })
    last_err = None
    for endpoint in (ENDPOINT_BASIC, ENDPOINT_DEV):
        url = f"{endpoint}?{params}"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
            with urllib.request.urlopen(req, timeout=20) as resp:
                xml_bytes = resp.read()
            root = ET.fromstring(xml_bytes)

            # 오류 코드 확인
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
    raise last_err or RuntimeError("API 호출 실패")

def main():
    service_key = os.environ.get("MOLIT_API_KEY", "").strip()
    if not service_key:
        raise RuntimeError("MOLIT_API_KEY 환경변수가 비어 있습니다. GitHub Secrets에 등록해 주세요.")

    existing = load_existing()
    full_months = get_months(48)  # 최근 4년 (48개월)

    # 기존 data.json에 이미 포함된 연월 확인
    existing_yms = set(
        str(r.get("ym", "")).replace("-", "")
        for r in existing if r.get("ym")
    )
    missing_months = [ym for ym in full_months if ym not in existing_yms]

    if not existing:
        target_months = full_months
        print(f"초기 전체 수집 모드: 최근 4년 {len(target_months)}개월 ({target_months[0]} ~ {target_months[-1]}) 수집")
    elif missing_months:
        # 누락된 과거 월 + 최신 증분(최근 2개월) 합쳐서 한 번에 수집
        target_months = sorted(set(missing_months + get_months(2)))
        print(f"누락 기간 보충 + 증분 모드: 기존 {len(existing)}건 유지, {len(target_months)}개월 ({target_months[0]} ~ {target_months[-1]}) 수집")
    else:
        target_months = get_months(2)
        print(f"증분 업데이트 모드: 기존 {len(existing)}건 유지, 최근 {target_months} 수집")

    new_rows = []
    success = 0
    fail = 0
    for ym in target_months:
        for code, gu in SEOUL_CODES:
            try:
                rows = fetch_month_district(service_key, code, gu, ym)
                new_rows.extend(rows)
                success += 1
            except Exception as e:
                fail += 1
                print(f"[실패] {ym} {gu}: {e}")
            time.sleep(0.08)

    if success == 0:
        raise RuntimeError(f"모든 API 요청이 실패했습니다 (실패 {fail}건). 기존 data.json을 보호합니다.")

    merged = dedupe_rows(existing + new_rows)
    payload = {
        "source": "MOLIT_OPENAPI",
        "updatedAt": datetime.now(KST).isoformat(),
        "rows": merged
    }
    with open(DATA_FILE, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False)

    print(f"완료! 성공 {success} / 실패 {fail} / 신규응답 {len(new_rows)}건 / 최종 {len(merged)}건 저장")

if __name__ == "__main__":
    main()