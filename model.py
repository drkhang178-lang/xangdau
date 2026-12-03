"""Mô hình dự báo giá xăng dầu Việt Nam.

Cơ sở: giá bán lẻ VN do liên Bộ Công Thương - Tài chính điều hành theo công thức
    giá cơ sở = bình quân giá thế giới (Platts Singapore) trong kỳ × tỷ giá + premium
              + thuế NK + thuế TTĐB + thuế BVMT + VAT + chi phí định mức + lợi nhuận
nên MỨC THAY ĐỔI giá kỳ tới gần như được quyết định bởi thay đổi giá thế giới bình quân trong kỳ.

Mô hình "truyền dẫn giá" (pass-through), theo kỳ điều hành thứ Năm hàng tuần:
    ΔVN_t = Σ_k β_k · ΔW̄_k,t + ε_t
    W̄_k,t  = trung bình giá chuẩn k (Brent / RBOB / Gasoil, quy ra đ/lít) các ngày giao dịch trong
             [T-7, T-1] trước kỳ điều hành T.
β ước lượng bằng OLS trên cửa sổ trượt 52 tuần. Thử nghiệm trên dữ liệu 2018-2026 cho thấy
mô hình này tốt hơn mô hình hiệu chỉnh sai số (ECM) vì mức thuế/quỹ BOG thay đổi làm gãy quan hệ mức giá.

Kiểm định walk-forward: mỗi tuần chỉ dùng dữ liệu quá khứ để ước lượng rồi dự báo, so với "giữ nguyên".
Dự báo nhiều tuần: Monte Carlo bootstrap khối lợi suất giá thế giới (giữ tương quan giữa các chuẩn)
rồi truyền qua β, cộng nhiễu điều hành lấy từ sai số kiểm định.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
import pandas as pd

ADJ_WEEKDAY = 3  # thứ Năm


def _window_mean(s: pd.Series, T: pd.Timestamp) -> float:
    win = s[(s.index >= T - pd.Timedelta(days=7)) & (s.index < T)]
    return float(win.mean()) if len(win) else np.nan


def build_weekly(vn_price: pd.Series, world: dict[str, pd.Series]) -> pd.DataFrame:
    """Mỗi dòng = một kỳ điều hành thứ Năm T.
    VN = giá áp dụng sau kỳ T (giá ngày thứ Sáu); W_k = TB giá chuẩn k trong [T-7, T-1]."""
    vn_price = vn_price.dropna()
    start = max([vn_price.index.min()] + [s.index.min() for s in world.values()]) + pd.Timedelta(days=8)
    rows = []
    for T in pd.date_range(start, vn_price.index.max(), freq="W-THU"):
        fri = T + pd.Timedelta(days=1)
        if fri > vn_price.index.max():
            continue
        rows.append([T, vn_price.asof(fri)] + [_window_mean(s, T) for s in world.values()])
    wk = pd.DataFrame(rows, columns=["T", "VN"] + [f"W_{k}" for k in world]).set_index("T")
    return wk.dropna()


@dataclass
class Fit:
    proxies: list[str]
    beta: np.ndarray
    sigma: float
    n: int
    r2: float = field(default=float("nan"))


def _design(wk: pd.DataFrame, proxies: list[str]) -> tuple[pd.DataFrame, pd.Series]:
    X = wk[[f"W_{p}" for p in proxies]].diff()
    y = wk["VN"].diff()
    ok = X.notna().all(axis=1) & y.notna()
    return X[ok], y[ok]


def fit(wk: pd.DataFrame, proxies: list[str], window: int = 52) -> Fit:
    X, y = _design(wk.tail(window + 1), proxies)
    beta, *_ = np.linalg.lstsq(X.values, y.values, rcond=None)
    res = y.values - X.values @ beta
    sigma = float(np.sqrt((res ** 2).sum() / max(len(y) - len(proxies), 1)))
    ss = ((y - y.mean()) ** 2).sum()
    r2 = float(1 - (res ** 2).sum() / ss) if ss > 0 else float("nan")
    return Fit(proxies, beta, sigma, len(y), r2)


def predict_change(fr: Fit, dW: np.ndarray) -> float:
    return float(np.asarray(dW) @ fr.beta)


# ------------------------------------------------------------ kiểm định walk-forward
def backtest(wk: pd.DataFrame, proxies: list[str], n_test: int = 104, window: int = 52) -> pd.DataFrame:
    cols = [f"W_{p}" for p in proxies]
    rows = []
    for i in range(max(window + 2, len(wk) - n_test), len(wk)):
        hist = wk.iloc[:i]
        fr = fit(hist, proxies, window)
        prev = hist["VN"].iloc[-1]
        dW = wk[cols].iloc[i].values - hist[cols].iloc[-1].values
        rows.append((wk.index[i], wk["VN"].iloc[i], prev + predict_change(fr, dW), prev))
    bt = pd.DataFrame(rows, columns=["T", "Thực tế", "Dự báo", "Kỳ trước"]).set_index("T")
    bt["Sai số mô hình"] = bt["Dự báo"] - bt["Thực tế"]
    bt["Sai số 'giữ nguyên'"] = bt["Kỳ trước"] - bt["Thực tế"]
    return bt


def backtest_metrics(bt: pd.DataFrame, threshold: float = 100.0) -> dict:
    act = bt["Thực tế"] - bt["Kỳ trước"]
    pred = bt["Dự báo"] - bt["Kỳ trước"]
    big = act.abs() >= threshold
    mae_m = float(bt["Sai số mô hình"].abs().mean())
    mae_n = float(bt["Sai số 'giữ nguyên'"].abs().mean())
    return {
        "MAE mô hình (đ/lít)": mae_m,
        "MAE 'giữ nguyên' (đ/lít)": mae_n,
        "Giảm sai số so với 'giữ nguyên' (%)": (1 - mae_m / mae_n) * 100 if mae_n else float("nan"),
        "MAPE (%)": float((bt["Sai số mô hình"].abs() / bt["Thực tế"]).mean() * 100),
        "Đúng chiều tăng/giảm (%)": float((np.sign(act[big]) == np.sign(pred[big])).mean() * 100) if big.any() else float("nan"),
        "Sai số trong ±300đ (%)": float((bt["Sai số mô hình"].abs() <= 300).mean() * 100),
        "Số kỳ kiểm định": int(len(bt)),
    }


def choose_proxies(wk: pd.DataFrame, candidates: list[list[str]], window: int = 52, n_test: int = 52):
    """Chọn bộ giá chuẩn có MAE kiểm định thấp nhất trong n_test kỳ gần nhất."""
    scores = {}
    for c in candidates:
        bt = backtest(wk, c, n_test, window)
        scores[" + ".join(c)] = float(bt["Sai số mô hình"].abs().mean())
    best = min(scores, key=scores.get)
    return best.split(" + "), scores


# ------------------------------------------------------------ dự báo kỳ tới
def next_adjustment_date(today: pd.Timestamp) -> pd.Timestamp:
    today = today.normalize()
    return today + pd.Timedelta(days=(ADJ_WEEKDAY - today.weekday()) % 7)


def forecast_next(vn_price: pd.Series, world: dict[str, pd.Series], wk: pd.DataFrame,
                  proxies: list[str], today: pd.Timestamp, window: int = 52,
                  sigma_override: float | None = None) -> dict:
    T = next_adjustment_date(today)
    s = vn_price.dropna()
    last = s.index.max()
    # kỳ T đã được điều chỉnh xong (dữ liệu đã có giá mới) -> dự báo kỳ tuần sau
    if last >= T + pd.Timedelta(days=1) or (
            last >= T and s.asof(T) != s.asof(T - pd.Timedelta(days=1))):
        T = T + pd.Timedelta(days=7)
    hist = wk[wk.index < T]
    fr = fit(hist, proxies, window)
    vn_now = float(s.iloc[-1])
    w_prev = np.array([_window_mean(world[p], T - pd.Timedelta(days=7)) for p in proxies])
    w_new = np.array([_window_mean(world[p], T) for p in proxies])
    days = int(((world[proxies[0]].index >= T - pd.Timedelta(days=7)) & (world[proxies[0]].index < T)).sum())
    w_new = np.where(np.isnan(w_new), w_prev, w_new)
    # nếu giá hiện hành đã đổi sau kỳ cuối trong mẫu (điều chỉnh bất thường), lấy giá hiện hành làm gốc
    base = vn_now
    p = base + predict_change(fr, w_new - w_prev)
    sd = (sigma_override or fr.sigma) * (1 + 0.15 * max(0, 5 - days))  # kỳ chưa đủ ngày -> bất định hơn
    return {"date": T, "current": vn_now, "forecast": p, "change": p - vn_now,
            "low": p - 1.28 * sd, "high": p + 1.28 * sd, "sd": sd,
            "w_prev": dict(zip(proxies, w_prev)), "w_new": dict(zip(proxies, w_new)),
            "world_days": days, "fit": fr}


# ------------------------------------------------------------ dự báo nhiều tuần
def simulate(nxt: dict, world: dict[str, pd.Series], weeks: int = 12,
             n_sims: int = 4000, lookback_days: int = 500, resid_sd: float | None = None,
             seed: int = 7) -> tuple[pd.DataFrame, np.ndarray]:
    """nxt = kết quả forecast_next (kỳ 1 dùng giá TG đã biết; các kỳ sau mô phỏng)."""
    rng = np.random.default_rng(seed)
    fr: Fit = nxt["fit"]
    vn_now = nxt["current"]
    proxies = fr.proxies
    W = pd.concat([world[p] for p in proxies], axis=1, keys=proxies).dropna()
    r = np.log(W).diff().dropna().tail(lookback_days).values  # (n, k)
    days = weeks * 5
    nblk = int(np.ceil(days / 5))
    starts = rng.integers(0, len(r) - 5, size=(n_sims, nblk))
    blocks = np.stack([r[starts + j] for j in range(5)], axis=2)  # (sims, nblk, k, 5)
    paths = blocks.transpose(0, 1, 3, 2).reshape(n_sims, nblk * 5, len(proxies))[:, :days]
    sd = resid_sd or fr.sigma
    w_start = np.array([nxt["w_new"][p] for p in proxies])
    lvl = W.iloc[-1].values * np.exp(np.cumsum(paths, axis=1))
    weekly = lvl.reshape(n_sims, weeks, 5, len(proxies)).mean(axis=2)  # (sims, weeks, k)
    # kỳ 1: giá TG trong kỳ đã biết -> dùng dự báo kỳ tới; kỳ h>=2: giá TG mô phỏng tuần h-1
    sim_w = weekly[:, : weeks - 1]
    prev = np.concatenate([np.tile(w_start, (n_sims, 1))[:, None, :], sim_w[:, :-1]], axis=1)
    d_later = ((sim_w - prev) @ fr.beta) + rng.normal(0, sd * 0.7, (n_sims, weeks - 1))
    e1 = rng.normal(0, nxt["sd"], (n_sims, 1))
    d_first = (nxt["forecast"] - vn_now) + (e1 - np.median(e1))  # trung vị kỳ 1 = dự báo điểm
    out = vn_now + np.cumsum(np.concatenate([d_first, d_later], axis=1), axis=1)
    dates = [nxt["date"] + pd.Timedelta(weeks=h) for h in range(weeks)]
    q = np.percentile(out, [5, 10, 25, 50, 75, 90, 95], axis=0)
    res = pd.DataFrame(q.T, index=dates, columns=["p5", "p10", "p25", "p50", "p75", "p90", "p95"])
    res["Xác suất cao hơn hiện tại (%)"] = (out > vn_now).mean(axis=0) * 100
    return res, out
