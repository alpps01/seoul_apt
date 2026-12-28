import json
import math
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
STATION_CACHE_FILE = "apt_station_cache.json"

ENDPOINT_BASIC = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTrade/getRTMSDataSvcAptTrade"
ENDPOINT_DEV = "https://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"

SEOUL_CODES = [
    ("11110", "종로구"), ("11140", "중구"), ("11170", "용산구"), ("11200", "성동구"), ("11215", "광진구"),
    ("11230", "동대문구"), ("11260", "중랑구"), ("11290", "성북구"), ("11305", "강북구"), ("11320", "도봉구"),
    ("11350", "노원구"), ("11380", "은평구"), ("11410", "서대문구"), ("11440", "마포구"), ("11470", "양천구"),
    ("11500", "강서구"), ("11530", "구로구"), ("11545", "금천구"), ("11560", "영등포구"), ("11590", "동작구"),
    ("11620", "관악구"), ("11650", "서초구"), ("11680", "강남구"), ("11710", "송파구"), ("11740", "강동구"),
]

# 서울 주요 지하철역 좌표 (API 키 없이 거리/도보 계산용)
SEOUL_SUBWAY_STATIONS = [
    ("광화문역", "5호선", 37.5716, 126.9765), ("경복궁역", "3호선", 37.5758, 126.9736),
    ("안국역", "3호선", 37.5765, 126.9854), ("종로3가역", "1·3·5호선", 37.5716, 126.9918),
    ("동대문역", "1·4호선", 37.5714, 127.0097), ("서울역", "1·4호선·공항철도", 37.5547, 126.9707),
    ("충정로역", "2·5호선", 37.5599, 126.9637), ("서대문역", "5호선", 37.5657, 126.9666),
    ("독립문역", "3호선", 37.5745, 126.9577), ("무악재역", "3호선", 37.5823, 126.9503),
    ("약수역", "3·6호선", 37.5543, 127.0109), ("신당역", "2·6호선", 37.5659, 127.0178),
    ("청구역", "5·6호선", 37.5602, 127.0138), ("동묘앞역", "1·6호선", 37.5732, 127.0164),
    ("신설동역", "1·2호선·우이신설", 37.5753, 127.0251), ("이촌역", "4호선·경의중앙", 37.5222, 126.9741),
    ("한남역", "경의중앙", 37.5294, 127.0090), ("신용산역", "4호선", 37.5291, 126.9679),
    ("삼각지역", "4·6호선", 37.5348, 126.9731), ("효창공원앞역", "6호선·경의중앙", 37.5392, 126.9614),
    ("옥수역", "3호선·경의중앙", 37.5407, 127.0180), ("금호역", "3호선", 37.5480, 127.0158),
    ("신금호역", "5호선", 37.5545, 127.0203), ("행당역", "5호선", 37.5573, 127.0295),
    ("왕십리역", "2·5호선·수인분당", 37.5612, 127.0371), ("상왕십리역", "2호선", 37.5644, 127.0294),
    ("서울숲역", "수인분당", 37.5436, 127.0447), ("뚝섬역", "2호선", 37.5472, 127.0474),
    ("건대입구역", "2·7호선", 37.5404, 127.0692), ("구의역", "2호선", 37.5371, 127.0860),
    ("강변역", "2호선", 37.5351, 127.0947), ("광나루역", "5호선", 37.5453, 127.1036),
    ("아차산역", "5호선", 37.5517, 127.0897), ("군자역", "5·7호선", 37.5571, 127.0795),
    ("청량리역", "1호선·경의중앙·수인분당", 37.5802, 127.0468), ("제기동역", "1호선", 37.5781, 127.0349),
    ("회기역", "1호선·경의중앙", 37.5895, 127.0576), ("외대앞역", "1호선", 37.5961, 127.0635),
    ("신이문역", "1호선", 37.6018, 127.0673), ("답십리역", "5호선", 37.5667, 127.0527),
    ("장한평역", "5호선", 37.5614, 127.0646), ("상봉역", "7호선·경의중앙", 37.5964, 127.0856),
    ("면목역", "7호선", 37.5886, 127.0875), ("중화역", "7호선", 37.6025, 127.0792),
    ("먹골역", "7호선", 37.6106, 127.0777), ("신내역", "6호선·경춘선", 37.6129, 127.1032),
    ("길음역", "4호선", 37.6034, 127.0250), ("성신여대입구역", "4호선·우이신설", 37.5926, 127.0164),
    ("한성대입구역", "4호선", 37.5885, 127.0062), ("보문역", "6호선·우이신설", 37.5853, 127.0194),
    ("안암역", "6호선", 37.5863, 127.0291), ("고려대역", "6호선", 37.5905, 127.0363),
    ("월곡역", "6호선", 37.6019, 127.0415), ("상월곡역", "6호선", 37.6064, 127.0485),
    ("돌곶이역", "6호선", 37.6105, 127.0564), ("석계역", "1·6호선", 37.6148, 127.0659),
    ("미아사거리역", "4호선", 37.6132, 127.0301), ("미아역", "4호선", 37.6267, 127.0263),
    ("수유역", "4호선", 37.6380, 127.0257), ("쌍문역", "4호선", 37.6486, 127.0347),
    ("창동역", "1·4호선", 37.6532, 127.0477), ("방학역", "1호선", 37.6675, 127.0443),
    ("도봉역", "1호선", 37.6796, 127.0456), ("도봉산역", "1·7호선", 37.6894, 127.0462),
    ("수락산역", "7호선", 37.6779, 127.0553), ("마들역", "7호선", 37.6649, 127.0577),
    ("노원역", "4·7호선", 37.6551, 127.0614), ("상계역", "4호선", 37.6609, 127.0736),
    ("중계역", "7호선", 37.6446, 127.0643), ("하계역", "7호선", 37.6364, 127.0680),
    ("공릉역", "7호선", 37.6258, 127.0729), ("태릉입구역", "6·7호선", 37.6179, 127.0751),
    ("광운대역", "1호선", 37.6236, 127.0619), ("월계역", "1호선", 37.6332, 127.0588),
    ("녹천역", "1호선", 37.6448, 127.0513), ("녹번역", "3호선", 37.6009, 126.9358),
    ("불광역", "3·6호선", 37.6105, 126.9299), ("연신내역", "3·6호선", 37.6190, 126.9210),
    ("구파발역", "3호선", 37.6368, 126.9188), ("응암역", "6호선", 37.5986, 126.9156),
    ("새절역", "6호선", 37.5911, 126.9136), ("디지털미디어시티역", "6호선·공항철도", 37.5766, 126.9009),
    ("가좌역", "경의중앙", 37.5685, 126.9154), ("홍제역", "3호선", 37.5889, 126.9442),
    ("홍대입구역", "2호선·공항철도", 37.5572, 126.9245), ("합정역", "2·6호선", 37.5495, 126.9138),
    ("마포역", "5호선", 37.5396, 126.9460), ("아현역", "2호선", 37.5573, 126.9561),
    ("애오개역", "5호선", 37.5537, 126.9568), ("공덕역", "5·6호선·공항철도", 37.5440, 126.9516),
    ("대흥역", "6호선", 37.5477, 126.9424), ("이대역", "2호선", 37.5567, 126.9460),
    ("목동역", "5호선", 37.5261, 126.8644), ("오목교역", "5호선", 37.5244, 126.8752),
    ("신목동역", "9호선", 37.5443, 126.8831), ("마곡나루역", "9호선·공항철도", 37.5673, 126.8295),
    ("마곡역", "5호선", 37.5602, 126.8254), ("발산역", "5호선", 37.5586, 126.8377),
    ("우장산역", "5호선", 37.5488, 126.8363), ("화곡역", "5호선", 37.5416, 126.8405),
    ("염창역", "9호선", 37.5469, 126.8749), ("가양역", "9호선", 37.5614, 126.8544),
    ("신도림역", "1·2호선", 37.5089, 126.8913), ("구로역", "1호선", 37.5030, 126.8820),
    ("개봉역", "1호선", 37.4946, 126.8587), ("대림역", "2·7호선", 37.4932, 126.8950),
    ("가산디지털단지역", "1·7호선", 37.4811, 126.8827), ("독산역", "1호선", 37.4666, 126.8892),
    ("금천구청역", "1호선", 37.4557, 126.8941), ("여의도역", "5·9호선", 37.5216, 126.9242),
    ("여의나루역", "5호선", 37.5271, 126.9328), ("신길역", "1·5호선", 37.5171, 126.9172),
    ("영등포역", "1호선", 37.5156, 126.9076), ("문래역", "2호선", 37.5179, 126.8948),
    ("당산역", "2·9호선", 37.5344, 126.9024), ("신풍역", "7호선", 37.5000, 126.9099),
    ("보라매역", "7호선·신림선", 37.5000, 126.9205), ("노량진역", "1·9호선", 37.5133, 126.9425),
    ("흑석역", "9호선", 37.5088, 126.9637), ("상도역", "7호선", 37.5029, 126.9479),
    ("숭실대입구역", "7호선", 37.4960, 126.9536), ("이수역", "4·7호선", 37.4863, 126.9820),
    ("사당역", "2·4호선", 37.4765, 126.9816), ("낙성대역", "2호선", 37.4770, 126.9635),
    ("서울대입구역", "2호선", 37.4812, 126.9527), ("봉천역", "2호선", 37.4824, 126.9419),
    ("신림역", "2호선·신림선", 37.4842, 126.9297), ("신반포역", "9호선", 37.5035, 126.9960),
    ("고속터미널역", "3·7·9호선", 37.5049, 127.0049), ("반포역", "7호선", 37.5082, 127.0117),
    ("잠원역", "3호선", 37.5128, 127.0112), ("교대역", "2·3호선", 37.4934, 127.0141),
    ("방배역", "2호선", 37.4814, 126.9976), ("양재역", "3호선·신분당", 37.4842, 127.0341),
    ("강남역", "2호선·신분당", 37.4979, 127.0276), ("선릉역", "2호선·수인분당", 37.5045, 127.0490),
    ("삼성역", "2호선", 37.5089, 127.0632), ("역삼역", "2호선", 37.5006, 127.0365),
    ("대치역", "3호선", 37.4946, 127.0636), ("도곡역", "3호선·수인분당", 37.4909, 127.0554),
    ("압구정역", "3호선", 37.5270, 127.0285), ("압구정로데오역", "수인분당", 37.5274, 127.0405),
    ("개포동역", "수인분당", 37.4891, 127.0661), ("대모산입구역", "수인분당", 37.4914, 127.0727),
    ("잠실역", "2·8호선", 37.5133, 127.1001), ("잠실새내역", "2호선", 37.5117, 127.0861),
    ("종합운동장역", "2·9호선", 37.5109, 127.0736), ("석촌역", "8·9호선", 37.5054, 127.1069),
    ("송파역", "8호선", 37.4998, 127.1122), ("가락시장역", "3·8호선", 37.4925, 127.1182),
    ("문정역", "8호선", 37.4859, 127.1225), ("장지역", "8호선", 37.4787, 127.1262),
    ("천호역", "5·8호선", 37.5384, 127.1236), ("암사역", "8호선", 37.5502, 127.1275),
    ("명일역", "5호선", 37.5513, 127.1440), ("굽은다리역", "5호선", 37.5455, 127.1429),
    ("둔촌동역", "5호선", 37.5278, 127.1362), ("올림픽공원역", "5·9호선", 37.5161, 127.1308),
    ("고덕역", "5호선", 37.5550, 127.1541), ("상일동역", "5호선", 37.5567, 127.1664)
]

def log(msg):
    print(msg, flush=True)

def load_station_cache():
    if os.path.exists(STATION_CACHE_FILE):
        try:
            with open(STATION_CACHE_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            log(f"역 정보 캐시 읽기 실패 (무시): {e}")
    return {}

def save_station_cache(cache):
    try:
        with open(STATION_CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(cache, f, ensure_ascii=False, separators=(",", ":"))
    except Exception as e:
        log(f"역 정보 캐시 저장 실패 (무시): {e}")

def calc_haversine_meters(lat1, lng1, lat2, lng2):
    R = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return R * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))

def find_nearest_station_from_coords(lat, lng):
    best = None
    min_dist = float("inf")
    for name, line, st_lat, st_lng in SEOUL_SUBWAY_STATIONS:
        d = calc_haversine_meters(lat, lng, st_lat, st_lng)
        if d < min_dist:
            min_dist = d
            best = (name, line, d)
    if not best:
        return None
    name, line, dist_m = best
    # 직선거리 기반 보행 보정(1.15배) / 분당 75m
    walk_min = max(1, round((dist_m * 1.15) / 75))
    return {
        "nearestStation": name,
        "nearestLine": line,
        "walkMin": walk_min
    }

def lookup_nearest_station_nominatim(district, dong, apt):
    """OpenStreetMap Nominatim 무료 지오코딩 (API 키 불필요)으로 좌표 → 인근 지하철역 계산"""
    queries = [
        f"서울특별시 {district} {dong} {apt}",
        f"서울특별시 {district} {apt}"
    ]
    headers = {"User-Agent": "SeoulAptDashboard/1.0 (github-actions geocoder)"}
    for q in queries:
        url = f"https://nominatim.openstreetmap.org/search?format=json&limit=1&countrycodes=kr&q={urllib.parse.quote(q)}"
        try:
            req = urllib.request.Request(url, headers=headers)
            with urllib.request.urlopen(req, timeout=10) as resp:
                data = json.loads(resp.read().decode("utf-8"))
            if data:
                lat = float(data[0]["lat"])
                lng = float(data[0]["lon"])
                return find_nearest_station_from_coords(lat, lng)
        except Exception:
            pass
    return None

def enrich_rows_with_stations(rows, max_new_lookups=1000):
    """데이터 행에 nearestStation, nearestLine, walkMin을 캐시 기반으로 채움 (무료 Nominatim 지오코딩)"""
    cache = load_station_cache()
    new_lookups = 0

    unique_keys = []
    seen = set()
    for r in rows:
        k = f"{r.get('district','')}|{r.get('dong','')}|{r.get('apt','')}"
        if k not in seen and k not in cache:
            seen.add(k)
            unique_keys.append((k, r.get("district", ""), r.get("dong", ""), r.get("apt", "")))

    if unique_keys:
        targets = unique_keys[:max_new_lookups]
        log(f"무료 지오코딩(Nominatim) 시작: 신규 {len(targets)}개 단지 (남은 미매핑 {max(0, len(unique_keys)-len(targets))}개)")
        for idx, (k, gu, dong, apt) in enumerate(targets, 1):
            try:
                info = lookup_nearest_station_nominatim(gu, dong, apt)
                cache[k] = info if info else {}
                new_lookups += 1
            except Exception as e:
                log(f"  [지오코딩 실패] {gu} {dong} {apt}: {e}")
            # Nominatim 무료 정책 준수 (초당 1요청)
            time.sleep(1.1)
            if idx % 20 == 0 or idx == len(targets):
                save_station_cache(cache)
                log(f"  지오코딩 진행 중: {idx}/{len(targets)} 완료")
        save_station_cache(cache)

    attached = 0
    for r in rows:
        k = f"{r.get('district','')}|{r.get('dong','')}|{r.get('apt','')}"
        info = cache.get(k)
        if info and info.get("nearestStation"):
            r["nearestStation"] = info["nearestStation"]
            r["nearestLine"] = info.get("nearestLine", "지하철")
            r["walkMin"] = info.get("walkMin")
            attached += 1
    log(f"역 정보 부착 완료: {attached}/{len(rows)}건 (캐시 총 {len(cache)}단지, 신규조회 {new_lookups}건)")
    return rows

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
    merged = enrich_rows_with_stations(merged)
    save_split_by_year(merged)
    log(f"전체 완료! 성공 {success} / 실패 {fail} / 신규응답 {len(new_rows)}건 / 최종 {len(merged)}건 분할 저장")

if __name__ == "__main__":
    main()
