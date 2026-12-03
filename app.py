"""App phân tích & dự báo giá xăng dầu Việt Nam · giao diện hướng C "Bảng đồng hồ".
Chạy:  streamlit run app.py
"""
from __future__ import annotations

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

import data_sources as ds
import model as m
import ui
from ui import f

st.set_page_config(page_title="Giá xăng dầu Việt Nam · Dự báo", page_icon="⛽", layout="wide")
ui.inject()
ui.footer()

CANDIDATES = {
    "RBOB": [["Brent"], ["RBOB"], ["Brent", "RBOB"]],
    "Gasoil": [["Brent"], ["Gasoil"], ["Brent", "Gasoil"]],
}
PROXY_LABEL = {"Brent": "Dầu thô Brent", "RBOB": "Xăng RBOB", "Gasoil": "Gasoil (Heating oil)"}
PAGES = ["Tổng quan", "Dự báo", "Lịch sử", "Độ chính xác", "Chi phí nhiên liệu", "Phương pháp"]
QCOLS = ["p5", "p10", "p25", "p50", "p75", "p90", "p95"]


# ----------------------------------------------------------------- dữ liệu & mô hình
@st.cache_data(ttl=3 * 3600, show_spinner="Đang tải dữ liệu giá xăng dầu…")
def load_all(refresh_key: int):
    r = refresh_key > 0
    vn = ds.load_vn_prices(refresh=r)
    w = ds.load_world_prices(refresh=r)
    world = {p: ds.world_vnd_per_litre(w, p) for p in ["Brent", "RBOB", "Gasoil"]}
    zones = ds.load_zone_prices(refresh=r)
    return vn, w, world, zones


@st.cache_data(ttl=3 * 3600, show_spinner="Đang ước lượng mô hình…")
def run_model(product: str, proxy_mode: str, window: int, refresh_key: int):
    vn, _, world, _ = load_all(refresh_key)
    wk = m.build_weekly(vn[product], world)
    # mặt hàng có lịch sử ngắn (vd. E10 RON95 mức 5, từ 5/2026): thu nhỏ cửa sổ ước lượng
    win = int(min(window, max(10, len(wk) - 12)))
    n_test = int(max(0, min(156, len(wk) - win - 3)))
    scores = {}
    if proxy_mode == "Tự động":
        if n_test >= 12:
            proxies, scores = m.choose_proxies(wk, CANDIDATES[ds.PROXY_FOR[product]], win, min(52, n_test))
        else:
            proxies = ["Brent"] if ds.PROXY_FOR[product] == "RBOB" else ["Gasoil"]
    else:
        proxies = [proxy_mode]
    bt = m.backtest(wk, proxies, n_test=n_test, window=win) if n_test > 0 else pd.DataFrame()
    if len(bt) >= 8:
        resid_sd = float(np.sqrt((bt["Sai số mô hình"].tail(26) ** 2).mean()))
    else:
        resid_sd = m.fit(wk, proxies, win).sigma
    nxt = m.forecast_next(vn[product], world, wk, proxies, pd.Timestamp.today(), win, resid_sd)
    return wk, proxies, scores, bt, nxt, resid_sd, win


@st.cache_data(ttl=3 * 3600, show_spinner=False)
def run_sim(product: str, proxy_mode: str, window: int, weeks: int, refresh_key: int):
    _, _, world, _ = load_all(refresh_key)
    *_, nxt, resid_sd, _ = run_model(product, proxy_mode, window, refresh_key)
    res, _ = m.simulate(nxt, world, weeks=weeks, resid_sd=resid_sd)
    return res


if "refresh" not in st.session_state:
    st.session_state.refresh = 0
RK = st.session_state.refresh
vn, wraw, world, zones = load_all(RK)
products = [p for p in ds.PRODUCTS if vn[p].dropna().index.max() >= vn.index.max() - pd.Timedelta(days=30)]

# ----------------------------------------------------------------- thanh điều khiển
with st.sidebar:
    st.html('<div class="brand">Giá xăng dầu Việt Nam<span>Phân tích & dự báo</span></div>')
    st.html('<div class="rail-lab">Trang</div>')
    page = st.radio("Trang", PAGES, label_visibility="collapsed")
    st.html('<div class="rail-lab">Mặt hàng</div>')
    product = st.radio("Mặt hàng", products,
                       index=products.index("Xăng E5 RON92") if "Xăng E5 RON92" in products else 0,
                       label_visibility="collapsed")
    st.html('<div class="rail-lab">Vùng giá</div>')
    zone = st.radio("Vùng", ["Vùng 1", "Vùng 2"], horizontal=True, label_visibility="collapsed")
    st.html('<div class="rail-lab">Giá chuẩn thế giới</div>')
    proxy_mode = st.radio("Giá chuẩn", ["Tự động", "Brent", "RBOB", "Gasoil"], horizontal=True,
                          label_visibility="collapsed")
    with st.expander("Nâng cao"):
        window = st.select_slider("Cửa sổ ước lượng (tuần)", [26, 39, 52, 78, 104], value=52)
        horizon = st.slider("Số kỳ dự báo (tuần)", 4, 26, 12)
    if st.button("Cập nhật dữ liệu mới", width="stretch"):
        st.session_state.refresh += 1
        st.cache_data.clear()
        st.rerun()
    st.html(f'<div class="foot">Giá VN đến <b>{vn.index.max():%d/%m/%Y}</b> · giá TG đến <b>{wraw.index.max():%d/%m/%Y}</b><br>'
            'Vùng 2: địa bàn xa cảng, kho đầu mối, giá cao hơn vùng 1 tối đa 2%.<br>'
            'Nguồn: Petrolimex (qua giaxanghomnay.com, webgia.com), Yahoo Finance.</div>')

wk, proxies, scores, bt, nxt, resid_sd, win = run_model(product, proxy_mode, window, RK)
fr = nxt["fit"]
Z2 = zone == "Vùng 2"
ratio = ds.zone2_ratio(zones, product) if Z2 else 1.0


def zp(x):
    """Quy đổi giá vùng 1 -> vùng đang chọn (vùng 2 làm tròn 10đ như niêm yết)."""
    return np.round(np.asarray(x, dtype=float) * ratio, -1) if Z2 else np.asarray(x, dtype=float)


def current_price(p: str, z2: bool) -> float:
    if p in zones:
        return zones[p]["v2"] if z2 else zones[p]["v1"]
    base = float(vn[p].dropna().iloc[-1])
    return round(base * ds.DEFAULT_ZONE2_RATIO, -1) if z2 else base


def zone_res(res: pd.DataFrame) -> pd.DataFrame:
    out = res.copy()
    for c in QCOLS:
        out[c] = np.round(zp(res[c]), -1)
    return out


CUR = current_price(product, Z2)
FC = round(float(zp(nxt["forecast"])), -1)
LO, HI = round(float(zp(nxt["low"])), -1), round(float(zp(nxt["high"])), -1)
DATE_TXT = f"thứ Năm {nxt['date']:%d/%m/%Y}"
ZTAG = f'<span class="zone">{zone}</span>'
EST_NOTE = (f'<div class="note" style="margin-top:12px">Giá hiện hành vùng 2 lấy trực tiếp từ bảng niêm yết. '
            f'Lịch sử và dự báo vùng 2 là <b>ước tính</b> = vùng 1 × {ratio:.4f} (tỷ lệ vùng 2/vùng 1 hiện hành '
            f'của mặt hàng này), làm tròn 10 đ.</div>')


def panel(key: str):
    return st.container(key=f"panel_{key}")


def hover(name: str = "") -> str:
    return (name + "<br>" if name else "") + "%{x|%d/%m/%Y}: %{y:,.0f} đ<extra></extra>"


# ================================================================= TỔNG QUAN
if page == "Tổng quan":
    ui.title("Tổng quan", f"Dự báo kỳ điều hành {DATE_TXT} {ZTAG}")
    c1, c2 = st.columns([1.3, 1], gap="medium")
    with c1, panel("pump"):
        ui.lab(f"{product} · kỳ {DATE_TXT}")
        ui.pump(CUR, FC, LO, HI, nxt["world_days"], zone, Z2)
    with c2, panel("all"):
        ui.lab("Giá hiện hành vùng 1, vùng 2 và thay đổi dự báo kỳ tới")
        rows = []
        for p in products:
            nx = run_model(p, proxy_mode, window, RK)[4]
            d = nx["forecast"] - nx["current"]
            rows.append([ui.esc(p), f(current_price(p, False)), f(current_price(p, True)), ui.chg(round(d, -1))])
        st.html(ui.table(["Mặt hàng", "Vùng 1", "Vùng 2", "Kỳ tới"], rows, selected=products.index(product)))

    with panel("strip"):
        resz = zone_res(run_sim(product, proxy_mode, window, horizon, RK))
        ui.lab(f"{horizon} kỳ thứ Năm tới · {zone} · thanh đậm: khoảng 50% · thanh mảnh: khoảng 90% · "
               f"đường cam: giá hiện hành {f(CUR)} · %↑: xác suất cao hơn hiện tại")
        ui.thursday_strip(resz, CUR)

    c3, c4 = st.columns([1.3, 1], gap="medium")
    with c3, panel("year"):
        ui.lab(f"Một năm qua · {zone} · đ/lít")
        s = vn[product].dropna()
        s = s[s.index >= s.index.max() - pd.DateOffset(years=1)]
        yv = zp(s.values)
        fig = go.Figure(go.Scatter(x=s.index, y=yv, line=dict(color=ui.CHAR, width=1.8, shape="hv"),
                                   fill="tozeroy", fillcolor="rgba(42,42,40,.04)", hovertemplate=hover()))
        fig.update_layout(ui.layout(240, yaxis=dict(range=[float(yv.min()) * 0.95, float(yv.max()) * 1.03])))
        st.plotly_chart(fig, config=ui.PLOT_CFG)
    with c4, panel("acc"):
        ui.lab("Độ chính xác dự báo 1 kỳ")
        if len(bt) >= 8:
            mt = m.backtest_metrics(bt)
            st.html(f'<div class="meta" style="margin:0 0 6px"><div>Sai số TB<b>{f(mt["MAE mô hình (đ/lít)"])} đ</b></div>'
                    f'<div>Đúng chiều<b>{mt["Đúng chiều tăng/giảm (%)"]:.0f}%</b></div>'
                    f'<div>MAPE<b>{mt["MAPE (%)"]:.1f}%</b></div></div>')
            by = bt.groupby(bt.index.year)
            ys = [str(y) for y in by.groups]
            fig = go.Figure([
                go.Bar(x=ys, y=by["Sai số 'giữ nguyên'"].apply(lambda x: x.abs().mean()), marker_color=ui.LINE,
                       name="Đoán 'giữ nguyên'"),
                go.Bar(x=ys, y=by["Sai số mô hình"].apply(lambda x: x.abs().mean()), marker_color=ui.ORANGE, name="Mô hình")])
            fig.update_layout(ui.layout(190, barmode="group", showlegend=True))
            st.plotly_chart(fig, config=ui.PLOT_CFG)
        else:
            st.html('<div class="note">Mặt hàng này mới có dữ liệu từ giữa năm 2026, chưa đủ kỳ để kiểm định. '
                    'Khoảng tin cậy được tính từ sai số ước lượng nên có thể chưa ổn định.</div>')
    if Z2:
        st.html(EST_NOTE)

# ================================================================= DỰ BÁO
elif page == "Dự báo":
    ui.title("Dự báo", f"{product} · kỳ {DATE_TXT} {ZTAG}")
    c1, c2 = st.columns([1.3, 1], gap="medium")
    with c1, panel("pump2"):
        ui.lab("Kỳ điều hành kế tiếp")
        ui.pump(CUR, FC, LO, HI, nxt["world_days"], zone, Z2)
    with c2, panel("drivers"):
        ui.lab("Giá thế giới bình quân · quy đổi đ/lít, chưa thuế phí")
        rows = []
        for p, b in zip(proxies, fr.beta):
            a, n = nxt["w_prev"][p], nxt["w_new"][p]
            rows.append([PROXY_LABEL[p], f(a), f(n), ui.chg(n - a), f"{b:.2f}".replace(".", ","), ui.chg((n - a) * b * ratio)])
        st.html(ui.table(["Chuẩn giá", "Kỳ trước", "Kỳ này", "Chênh", "β", "Vào giá VN"], rows))
        sc = ("<br>Sai số kiểm định theo bộ giá chuẩn: " + "; ".join(f"{k} {f(v)} đ" for k, v in scores.items())) if scores else ""
        st.html(f'<div class="note" style="margin-top:12px">Cửa sổ ước lượng {win} tuần · R² {fr.r2:.2f} · '
                f'sai số chuẩn gần đây ±{f(resid_sd * ratio)} đ{sc}</div>')

    resz = zone_res(run_sim(product, proxy_mode, window, horizon, RK))
    with panel("fan"):
        ui.lab(f"{horizon} kỳ tới · mô phỏng 4.000 kịch bản giá thế giới · {zone}")
        hist = vn[product].dropna().tail(200)
        x = list(resz.index)
        fig = go.Figure()
        fig.add_scatter(x=hist.index, y=zp(hist.values), line=dict(color=ui.CHAR, width=1.8, shape="hv"),
                        name="Thực tế", hovertemplate=hover())
        fig.add_scatter(x=x + x[::-1], y=list(resz.p95) + list(resz.p5[::-1]), fill="toself",
                        fillcolor="rgba(42,42,40,.07)", line=dict(width=0), name="Khoảng 90%", hoverinfo="skip")
        fig.add_scatter(x=x + x[::-1], y=list(resz.p75) + list(resz.p25[::-1]), fill="toself",
                        fillcolor="rgba(226,88,15,.22)", line=dict(width=0), name="Khoảng 50%", hoverinfo="skip")
        fig.add_scatter(x=x, y=resz.p50, mode="lines+markers", line=dict(color=ui.ORANGE, width=1.6, dash="dot"),
                        marker=dict(size=7, color=ui.ORANGE, line=dict(color=ui.PANEL, width=2)), name="Trung vị",
                        hovertemplate=hover())
        fig.update_layout(ui.layout(400, showlegend=True))
        st.plotly_chart(fig, config=ui.PLOT_CFG)
    c3, c4 = st.columns([1.3, 1], gap="medium")
    with c3, panel("ftable"):
        ui.lab("Phân vị dự báo theo kỳ · đ/lít")
        rows = [[f"{d:%d/%m/%Y}", f(r.p10), f(r.p25), f"<b>{f(r.p50)}</b>", f(r.p75), f(r.p90), f"{r.iloc[-1]:.0f}%"]
                for d, r in resz.iterrows()]
        st.html(ui.table(["Kỳ", "10%", "25%", "Trung vị", "75%", "90%", "P(cao hơn)"], rows))
    with c4, panel("world"):
        ui.lab("Giá thế giới 60 ngày · đ/lít quy đổi")
        fig = go.Figure()
        for p, col in zip(proxies, [ui.CHAR, ui.MUTE]):
            s = world[p].tail(60)
            fig.add_scatter(x=s.index, y=s.values, name=PROXY_LABEL[p], line=dict(color=col, width=1.8), hovertemplate=hover())
        fig.add_vrect(x0=nxt["date"] - pd.Timedelta(days=7), x1=nxt["date"], fillcolor=ui.ORANGE, opacity=0.10, line_width=0)
        fig.update_layout(ui.layout(300, showlegend=True))
        st.plotly_chart(fig, config=ui.PLOT_CFG)
        st.html('<div class="note">Vùng cam: 7 ngày dùng để tính giá kỳ tới. Xa hơn 1–2 kỳ, dự báo phụ thuộc giá dầu thế giới '
                'vốn gần như không đoán trước được, nên hãy đọc theo xác suất.</div>')
    if Z2:
        st.html(EST_NOTE)

# ================================================================= LỊCH SỬ
elif page == "Lịch sử":
    ui.title("Lịch sử", f"Diễn biến giá bán lẻ từ 2018 {ZTAG}")
    with panel("hist"):
        c1, c2 = st.columns([3, 1])
        with c1:
            sel = st.multiselect("Mặt hàng", products, label_visibility="collapsed",
                                 default=[p for p in ["Xăng RON95 (mức 3)", "Xăng E5 RON92", "Dầu DO 0,05S"] if p in products])
        with c2:
            rng = st.segmented_control("Khoảng", ["1 năm", "3 năm", "Tất cả"], default="3 năm", label_visibility="collapsed")
        start = {"1 năm": vn.index.max() - pd.DateOffset(years=1),
                 "3 năm": vn.index.max() - pd.DateOffset(years=3)}.get(rng or "3 năm", vn.index.min())
        pal = [ui.CHAR, ui.ORANGE, "#8A877F", ui.GREEN, "#B9B5AC", "#5C4A3A"]
        fig = go.Figure()
        for i, p in enumerate(sel):
            s = vn.loc[start:, p].dropna()
            r = ds.zone2_ratio(zones, p) if Z2 else 1
            fig.add_scatter(x=s.index, y=s.values * r, name=p, line=dict(shape="hv", width=1.7, color=pal[i % len(pal)]),
                            hovertemplate=hover(p))
        fig.update_layout(ui.layout(400, showlegend=True))
        st.plotly_chart(fig, config=ui.PLOT_CFG)

    c1, c2 = st.columns([1.3, 1], gap="medium")
    with c1, panel("vsworld"):
        ui.lab(f"{product} (trục phải) so với giá thế giới quy đổi (trục trái)")
        s = vn.loc[start:, product].dropna()
        fig = go.Figure()
        fig.add_scatter(x=s.index, y=zp(s.values), name=product, line=dict(color=ui.CHAR, width=1.8, shape="hv"))
        for p in sorted(set(proxies) | {"Brent"}):
            ws = world[p].loc[start:]
            fig.add_scatter(x=ws.index, y=ws.values, name=PROXY_LABEL[p], yaxis="y2",
                            line=dict(color=ui.ORANGE if p == "Brent" else "#B9B5AC", width=1.2))
        fig.update_layout(ui.layout(320, showlegend=True,
                                    yaxis2=dict(overlaying="y", side="left", showgrid=False, tickformat=",.0f")))
        st.plotly_chart(fig, config=ui.PLOT_CFG)
    ev = ds.adjustment_events(vn, product)
    ev = ev[ev.index >= pd.Timestamp("2019-01-01")]
    with c2, panel("dist"):
        e = ev[ev.index >= "2023-01-01"]["Thay đổi"] * ratio
        ui.lab("Mức điều chỉnh mỗi kỳ · từ 2023 · đ/lít")
        fig = go.Figure(go.Histogram(x=e, nbinsx=40, marker_color=ui.CHAR))
        fig.add_vline(x=0, line_color=ui.ORANGE, line_width=1)
        fig.update_layout(ui.layout(250))
        st.plotly_chart(fig, config=ui.PLOT_CFG)
        st.html(f'<div class="note">Trung vị |thay đổi| {f(e.abs().median())} đ · 90% số kỳ dưới {f(e.abs().quantile(.9))} đ</div>')

    c3, c4 = st.columns([1.3, 1], gap="medium")
    with c3, panel("yearly"):
        ui.lab("Thống kê theo năm")
        g = ev.groupby(ev.index.year)["Thay đổi"]
        sp = vn[product].dropna()
        yr = sp.groupby(sp.index.year)
        rows = []
        for y in sorted(set(g.groups) & set(yr.groups)):
            x = g.get_group(y)
            v = yr.get_group(y) * ratio
            rows.append([str(y), str((x > 0).sum()), str((x < 0).sum()), f(v.mean()), f(v.max()), f(v.min()),
                         f"{v.std() / v.mean() * 100:.1f}%".replace(".", ",")])
        st.html(ui.table(["Năm", "Lần tăng", "Lần giảm", "Giá TB", "Cao nhất", "Thấp nhất", "Biến động"], rows))
    with c4, panel("season"):
        ui.lab("Thay đổi trung bình theo tháng · đ/lít/năm")
        mon = ev.groupby(ev.index.month)["Thay đổi"].sum() / ev.index.year.nunique() * ratio
        fig = go.Figure(go.Bar(x=[f"T{i}" for i in mon.index], y=mon.values,
                               marker_color=[ui.ORANGE if v > 0 else ui.GREEN for v in mon.values]))
        fig.update_layout(ui.layout(230))
        st.plotly_chart(fig, config=ui.PLOT_CFG)
        st.html('<div class="note">Tính mùa vụ yếu và không ổn định giữa các năm, không nên dựa vào để dự báo.</div>')

    with panel("events"):
        ui.lab("30 kỳ điều chỉnh gần nhất")
        t = ev.sort_index(ascending=False).head(30)
        rows = [[f"{d:%d/%m/%Y}", f(r["Giá mới"] * ratio), ui.chg(r["Thay đổi"] * ratio),
                 f"{r['% thay đổi']:+.2f}%".replace(".", ",")] for d, r in t.iterrows()]
        st.html(ui.table(["Ngày", f"Giá mới · {zone}", "Thay đổi", "%"], rows))

# ================================================================= ĐỘ CHÍNH XÁC
elif page == "Độ chính xác":
    ui.title("Độ chính xác", f"Kiểm định walk-forward · {product} · giá chuẩn {' + '.join(proxies)}")
    if len(bt) < 8:
        with panel("noacc"):
            st.html('<div class="note">Mặt hàng này chưa đủ lịch sử để kiểm định. '
                    'Hãy xem Xăng RON95 (mức 3) hoặc Xăng E5 RON92 để đánh giá mô hình.</div>')
    else:
        mt = m.backtest_metrics(bt)
        mt26 = m.backtest_metrics(bt.tail(26))
        mae_naive = mt["MAE 'giữ nguyên' (đ/lít)"]
        with panel("kpi"):
            ui.lab("Mỗi kỳ, mô hình chỉ dùng dữ liệu trước kỳ đó, rồi so với cách đoán 'giá giữ nguyên' · vùng 1")
            st.html(f'<div class="meta" style="margin:0">'
                    f'<div>Sai số TB mô hình<b>{f(mt["MAE mô hình (đ/lít)"])} đ</b></div>'
                    f'<div>Sai số TB "giữ nguyên"<b>{f(mae_naive)} đ</b></div>'
                    f'<div>26 kỳ gần nhất<b>{f(mt26["MAE mô hình (đ/lít)"])} đ</b></div>'
                    f'<div>Đúng chiều tăng/giảm<b>{mt["Đúng chiều tăng/giảm (%)"]:.0f}%</b></div>'
                    f'<div>Sai số trong ±300 đ<b>{mt["Sai số trong ±300đ (%)"]:.0f}%</b></div>'
                    f'<div>MAPE<b>{mt["MAPE (%)"]:.2f}%</b></div><div>Số kỳ<b>{mt["Số kỳ kiểm định"]}</b></div></div>')
        with panel("btchart"):
            ui.lab("Giá thực tế và giá dự báo trước 1 kỳ · vùng 1 · đ/lít")
            fig = go.Figure()
            fig.add_scatter(x=bt.index, y=bt["Thực tế"], name="Thực tế", line=dict(color=ui.CHAR, width=1.8, shape="hv"),
                            hovertemplate=hover())
            fig.add_scatter(x=bt.index, y=bt["Dự báo"], name="Dự báo", mode="markers", marker=dict(size=6, color=ui.ORANGE),
                            hovertemplate=hover())
            fig.update_layout(ui.layout(360, showlegend=True))
            st.plotly_chart(fig, config=ui.PLOT_CFG)
        c1, c2 = st.columns(2, gap="medium")
        with c1, panel("byyear"):
            ui.lab("Sai số trung bình theo năm · đ/lít")
            rows = []
            for y, g in bt.groupby(bt.index.year):
                a, n = g["Sai số mô hình"].abs().mean(), g["Sai số 'giữ nguyên'"].abs().mean()
                rows.append([str(y), f(a), f(n), f"{(1 - a / n) * 100:.0f}%", str(len(g))])
            st.html(ui.table(["Năm", "Mô hình", "Giữ nguyên", "Giảm sai số", "Số kỳ"], rows))
            st.html('<div class="note" style="margin-top:10px">Năm thị trường bình thường sai số khoảng 150–250 đ/lít. '
                    'Năm 2026 biến động mạnh, Nhà nước dùng Quỹ bình ổn, giảm thuế và điều hành bất thường, nên sai số lớn hơn nhiều.</div>')
        with c2, panel("errhist"):
            ui.lab("Phân bố sai số dự báo · đ/lít")
            fig = go.Figure(go.Histogram(x=bt["Sai số mô hình"], nbinsx=40, marker_color=ui.CHAR))
            fig.add_vline(x=0, line_color=ui.ORANGE)
            fig.update_layout(ui.layout(250))
            st.plotly_chart(fig, config=ui.PLOT_CFG)

# ================================================================= CHI PHÍ
elif page == "Chi phí nhiên liệu":
    ui.title("Chi phí nhiên liệu", f"Theo giá {product} {ZTAG}")
    with panel("cost"):
        c1, c2 = st.columns(2)
        km = c1.number_input("Quãng đường mỗi tháng (km)", 0, 100000, 1000, step=100)
        cons = c2.number_input("Mức tiêu hao (lít/100km)", 0.5, 60.0, 2.0 if "Xăng" in product else 8.0, step=0.5)
        litres = km * cons / 100
        res4 = zone_res(run_sim(product, proxy_mode, window, horizon, RK).head(4))
        p10, p50, p90 = (float(res4[c].mean()) for c in ["p10", "p50", "p90"])
        st.html(f'<div class="meta">'
                f'<div>Nhiên liệu/tháng<b>{litres:,.1f} lít</b></div>'.replace(",", "X").replace(".", ",").replace("X", ".") +
                f'<div>Theo giá hiện hành<b>{f(litres * CUR)} đ</b></div>'
                f'<div>Theo giá kỳ tới<b>{f(litres * FC)} đ</b></div>'
                f'<div>Tháng tới (trung vị)<b>{f(litres * p50)} đ</b></div>'
                f'<div>Khoảng 80%<b>{f(litres * p10)} – {f(litres * p90)}</b></div></div>')
        diff = litres * (current_price(product, True) - current_price(product, False))
        st.html(f'<div class="note" style="margin-top:14px">Đổ ở vùng 2 thay vì vùng 1 tốn thêm {f(diff)} đ/tháng.</div>')

# ================================================================= PHƯƠNG PHÁP
else:
    ui.title("Phương pháp", "Cách app tính dự báo và những giới hạn cần biết")
    with panel("method"):
        st.markdown(f"""
**Vì sao dự báo dựa vào giá thế giới?** Giá xăng dầu Việt Nam được liên Bộ Công Thương – Tài chính điều hành mỗi thứ Năm:

> Giá cơ sở = bình quân giá thế giới (Platts Singapore) trong kỳ × tỷ giá + premium + thuế nhập khẩu + thuế TTĐB
> + thuế BVMT + VAT + chi phí và lợi nhuận định mức ± Quỹ bình ổn

Các khoản ngoài giá thế giới gần như cố định trong ngắn hạn, nên **thay đổi giá kỳ tới ≈ β × thay đổi giá thế giới bình quân trong kỳ**.
Giá thế giới của kỳ hiện tại lộ ra dần trong tuần, vì vậy càng gần thứ Năm dự báo càng chắc.

**Mô hình**
1. *Truyền dẫn giá (1 kỳ):* ΔVN = Σ βₖ·ΔW̄ₖ, W̄ₖ là trung bình giá chuẩn k (Brent / xăng RBOB / gasoil, quy ra đ/lít) trong 7 ngày trước kỳ điều hành; β ước lượng OLS trên cửa sổ trượt {win} tuần. Chế độ *Tự động* chọn bộ giá chuẩn có sai số kiểm định thấp nhất.
2. *Nhiều kỳ:* mô phỏng 4.000 kịch bản giá thế giới bằng bootstrap khối 5 ngày lợi suất lịch sử, truyền qua β, cộng nhiễu điều hành.
3. *Kiểm định walk-forward* so với cách đoán "giữ nguyên" (trang Độ chính xác).

**Vùng 1 và vùng 2.** Vùng 2 là địa bàn xa cảng, kho đầu mối; giá cao hơn vùng 1 tối đa 2%. Giá hiện hành vùng 2 lấy từ bảng niêm yết.
Nguồn lịch sử chỉ có vùng 1, nên lịch sử và dự báo vùng 2 được ước tính bằng tỷ lệ vùng 2/vùng 1 hiện hành của từng mặt hàng (hiện khoảng 1,96–2,0%).

**Giới hạn**
- Dùng Brent, xăng RBOB, Heating oil (Mỹ) thay cho Platts Singapore (không miễn phí); chênh lệch giữa các thị trường là nguồn sai số chính.
- Không dự đoán được: trích lập/chi Quỹ bình ổn, thay đổi thuế, điều chỉnh ngoài thứ Năm, doanh nghiệp chủ động giảm giá.
- Dự báo xa chỉ nên hiểu theo xác suất. Đây là công cụ tham khảo, không phải khuyến nghị kinh doanh hay đầu tư.
""")
