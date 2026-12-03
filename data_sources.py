"""Nguồn dữ liệu: giá bán lẻ xăng dầu Việt Nam + giá dầu thế giới + tỷ giá.

- Giá Việt Nam: API công khai của giaxanghomnay.com (giá Petrolimex vùng 1, từ 2018),
  có bản lưu dự phòng trong data/ để app vẫn chạy khi mất mạng.
- Giá thế giới: Yahoo Finance (qua yfinance): Brent, RBOB gasoline, Heating oil (gasoil), USD/VND.
"""
from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd
import requests

DATA_DIR = Path(__file__).parent / "data"
DATA_DIR.mkdir(exist_ok=True)
VN_CACHE = DATA_DIR / "vn_history.json"
VN_SEED = DATA_DIR / "vn_history_seed.json"
WORLD_CACHE = DATA_DIR / "world_prices.csv"

VN_API = "https://giaxanghomnay.com/api/chart?range=all"
HEADERS = {"User-Agent": "Mozilla/5.0 (fuel-price-research app)", "Accept": "application/json"}

LITRES_PER_BARREL = 158.987

# Sản phẩm Việt Nam (tên hiển thị -> cột trong dữ liệu gốc)
PRODUCTS = {
    "Xăng RON95 (mức 3)": None,          # ghép: RON95-III đến 6/2026, sau đó E10 RON95 mức 3
    "Xăng E5 RON92": "b",
    "Dầu DO 0,05S": "c",
    "Dầu DO 0,001S (mức 5)": "f",
    "Dầu hỏa": "d",
    "Xăng E10 RON95 (mức 5)": "g",
}

# Mỗi sản phẩm VN được so với một chuẩn giá thế giới gần nhất
PROXY_FOR = {
    "Xăng RON95 (mức 3)": "RBOB",
    "Xăng E5 RON92": "RBOB",
    "Xăng E10 RON95 (mức 5)": "RBOB",
    "Dầu DO 0,05S": "Gasoil",
    "Dầu DO 0,001S (mức 5)": "Gasoil",
    "Dầu hỏa": "Gasoil",
}

WORLD_TICKERS = {"Brent": "BZ=F", "WTI": "CL=F", "RBOB": "RB=F", "Gasoil": "HO=F", "USDVND": "USDVND=X"}


# ----------------------------------------------------------------- Việt Nam
def _load_raw_vn(refresh: bool) -> list[dict]:
    if refresh or not VN_CACHE.exists() or time.time() - VN_CACHE.stat().st_mtime > 6 * 3600:
        try:
            r = requests.get(VN_API, headers=HEADERS, timeout=20)
            r.raise_for_status()
            raw = r.json()
            if isinstance(raw, list) and len(raw) > 100:
                VN_CACHE.write_text(json.dumps(raw), encoding="utf-8")
                return raw
        except Exception:
            pass
    for f in (VN_CACHE, VN_SEED):
        if f.exists():
            return json.loads(f.read_text(encoding="utf-8"))
    raise RuntimeError("Không tải được dữ liệu giá xăng Việt Nam và không có bản lưu.")


def load_vn_prices(refresh: bool = False) -> pd.DataFrame:
    """Bảng giá ngày (đồng/lít), index = ngày, cột = sản phẩm."""
    df = pd.DataFrame(_load_raw_vn(refresh))
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values("date").drop_duplicates("date", keep="last").set_index("date")
    out = pd.DataFrame(index=df.index)
    for name, col in PRODUCTS.items():
        if col is None:
            s = df["a"].combine_first(df["e"])
        else:
            s = df[col]
        out[name] = pd.to_numeric(s, errors="coerce") * 1000.0
    # lấp ngày thiếu: giá giữ nguyên tới kỳ điều chỉnh sau
    full = pd.date_range(out.index.min(), out.index.max(), freq="D")
    out = out.reindex(full).ffill(limit=20)
    out.index.name = "date"
    return out


# ----------------------------------------------------------------- Vùng 1 / Vùng 2
ZONE_CACHE = DATA_DIR / "zone_prices.json"
ZONE_SOURCES = [
    ("https://giaxanghomnay.com/gia-xang-hom-nay", ("vùng 1", "vùng 2")),
    ("https://webgia.com/gia-xang-dau/petrolimex/", ("vùng 1", "vùng 2")),
]
DEFAULT_ZONE2_RATIO = 1.02  # quy định: vùng 2 cao hơn vùng 1 tối đa 2%

# từ khóa nhận diện tên mặt hàng trên trang nguồn -> tên trong app
_ZONE_KEYS = [
    ("E10 RON 95 MỨC 5", "Xăng E10 RON95 (mức 5)"),
    ("E10 RON 95 MỨC 3", "Xăng RON95 (mức 3)"),
    ("E5 RON 92", "Xăng E5 RON92"),
    ("0,001S", "Dầu DO 0,001S (mức 5)"),
    ("0,05S", "Dầu DO 0,05S"),
    ("HỎA", "Dầu hỏa"),
]


def _parse_zone_table(html: str) -> dict:
    import io

    for t in pd.read_html(io.StringIO(html)):
        cols = [str(c).lower() for c in t.columns]
        i1 = next((i for i, c in enumerate(cols) if "vùng 1" in c), None)
        i2 = next((i for i, c in enumerate(cols) if "vùng 2" in c), None)
        if i1 is None or i2 is None:
            continue
        out = {}
        for _, row in t.iterrows():
            name = str(row.iloc[0]).upper()
            for key, prod in _ZONE_KEYS:
                if key in name and prod not in out:
                    try:
                        v1 = float(str(row.iloc[i1]).replace(".", "").replace(",", ""))
                        v2 = float(str(row.iloc[i2]).replace(".", "").replace(",", ""))
                    except ValueError:
                        continue
                    if v1 > 1000 and v2 > 1000:
                        out[prod] = {"v1": v1, "v2": v2}
                    break
        if out:
            return out
    return {}


def load_zone_prices(refresh: bool = False) -> dict:
    """Giá hiện hành vùng 1 & vùng 2 theo mặt hàng: {product: {"v1", "v2", "ratio"}}."""
    data = {}
    if refresh or not ZONE_CACHE.exists() or time.time() - ZONE_CACHE.stat().st_mtime > 6 * 3600:
        for url, _ in ZONE_SOURCES:
            try:
                r = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=20)
                r.raise_for_status()
                data = _parse_zone_table(r.text)
                if data:
                    ZONE_CACHE.write_text(json.dumps({"fetched": time.time(), "data": data}, ensure_ascii=False),
                                          encoding="utf-8")
                    break
            except Exception:
                continue
    if not data and ZONE_CACHE.exists():
        data = json.loads(ZONE_CACHE.read_text(encoding="utf-8"))["data"]
    for v in data.values():
        v["ratio"] = v["v2"] / v["v1"]
    return data


def zone2_ratio(zones: dict, product: str) -> float:
    z = zones.get(product)
    return z["ratio"] if z else DEFAULT_ZONE2_RATIO


def adjustment_events(vn: pd.DataFrame, product: str) -> pd.DataFrame:
    s = vn[product].dropna()
    d = s.diff()
    ev = pd.DataFrame({"Giá mới": s[d.ne(0) & d.notna()], "Thay đổi": d[d.ne(0) & d.notna()]})
    ev["% thay đổi"] = ev["Thay đổi"] / (ev["Giá mới"] - ev["Thay đổi"]) * 100
    return ev


# ----------------------------------------------------------------- Thế giới
def load_world_prices(refresh: bool = False) -> pd.DataFrame:
    """Giá thế giới theo ngày giao dịch: USD/thùng cho dầu & sản phẩm, VND cho tỷ giá."""
    if not refresh and WORLD_CACHE.exists() and time.time() - WORLD_CACHE.stat().st_mtime < 3 * 3600:
        return pd.read_csv(WORLD_CACHE, index_col=0, parse_dates=True)
    try:
        import yfinance as yf

        raw = yf.download(list(WORLD_TICKERS.values()), start="2018-01-01",
                          progress=False, auto_adjust=False)["Close"]
        inv = {v: k for k, v in WORLD_TICKERS.items()}
        w = raw.rename(columns=inv)[list(WORLD_TICKERS)]
        # RBOB và Heating oil niêm yết USD/gallon -> USD/thùng
        w["RBOB"] = w["RBOB"] * 42
        w["Gasoil"] = w["Gasoil"] * 42
        w["USDVND"] = w["USDVND"].where(w["USDVND"] > 15000).ffill()
        w = w.dropna(how="all")
        w.to_csv(WORLD_CACHE)
        return w
    except Exception:
        if WORLD_CACHE.exists():
            return pd.read_csv(WORLD_CACHE, index_col=0, parse_dates=True)
        raise


def world_vnd_per_litre(world: pd.DataFrame, proxy: str) -> pd.Series:
    """Quy đổi chuẩn giá thế giới sang đồng/lít (chưa thuế, phí)."""
    fx = world["USDVND"].ffill()
    s = world[proxy] * fx / LITRES_PER_BARREL
    return s.dropna()
