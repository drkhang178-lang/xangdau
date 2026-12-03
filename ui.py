"""Thành phần giao diện hướng C · "Bảng đồng hồ" (tinh thần Dieter Rams / Braun).

Nguyên tắc: ít nhưng tốt hơn. Vỏ máy xám ấm, chữ than chì, MỘT màu cam nhấn cho con số dự báo.
Chi tiết đặc trưng: màn số cột bơm xăng (con số chính) và dải 12 cột thứ Năm (nhịp điều hành hàng tuần).
"""
from __future__ import annotations

import html

import pandas as pd
import streamlit as st

BODY = "#E8E6E1"
PANEL = "#F4F3F0"
CHAR = "#2A2A28"
MUTE = "#77746D"
LINE = "#CFCCC4"
ORANGE = "#E2580F"
GREEN = "#3E8E5E"
GRID = "#E2DFD8"

CSS = f"""
<style>
html, body, [class*="css"], .stMarkdown, .stText {{ font-family: 'Times New Roman', Times, serif; }}
.block-container {{ padding-top: 2rem; padding-bottom: 3rem; max-width: 1400px; }}
header[data-testid="stHeader"] {{ background: transparent; }}
.mono {{ font-family: 'Times New Roman', Times, serif; font-variant-numeric: tabular-nums; }}

/* panel = container có key bắt đầu bằng "panel" */
[class*="st-key-panel"] {{
  background: {PANEL}; border-radius: 14px; padding: 22px 24px 18px;
  box-shadow: 0 1px 0 #fff inset, 0 1px 3px rgba(0,0,0,.08);
}}
.lab {{ font-size: 12px; letter-spacing: .12em; text-transform: uppercase; color: {MUTE};
        font-weight: 500; margin: 0 0 12px; }}
.page-title {{ font-size: 26px; font-weight: 600; letter-spacing: -.01em; color: {CHAR}; margin: 0 0 2px; }}
.page-sub {{ font-size: 14px; color: {MUTE}; margin-bottom: 18px; }}

/* sidebar = thanh điều khiển */
section[data-testid="stSidebar"] .brand {{ font-weight: 600; font-size: 16px; color: #fff; line-height: 1.3; }}
section[data-testid="stSidebar"] .brand span {{ display: block; font-weight: 300; color: #9C988F; font-size: 13px; }}
section[data-testid="stSidebar"] .rail-lab {{ font-size: 11px; letter-spacing: .12em; text-transform: uppercase;
        color: #8E8A82; margin: 18px 0 2px; }}
section[data-testid="stSidebar"] [data-testid="stWidgetLabel"] {{ display: none; }}
section[data-testid="stSidebar"] .stRadio label p {{ font-size: 14px; }}
section[data-testid="stSidebar"] .foot {{ font-size: 12px; color: #8E8A82; line-height: 1.6; }}
section[data-testid="stSidebar"] .foot b {{ color: #D9D6CF; font-weight: 500; }}

/* màn số cột bơm */
.pump {{ background: #1C1C1A; border-radius: 10px; padding: 18px 22px 16px; display: grid;
        grid-template-columns: 1fr 1fr; gap: 4px 18px; box-shadow: inset 0 2px 8px rgba(0,0,0,.6); }}
.pump .k {{ font-size: 10px; letter-spacing: .14em; color: #8A877F; text-transform: uppercase; }}
.pump > * {{ min-width: 0; }}
.pump .v {{ white-space: nowrap; font: 600 clamp(30px, 3.6vw, 54px)/1.05 'Times New Roman', Times, serif; color: #F2EFE6; letter-spacing: .01em; }}
.pump .v.f {{ color: #FF9A3C; text-shadow: 0 0 14px rgba(255,140,40,.45); }}
.pump .u {{ font-size: 12px; color: #8A877F; }}
.meta {{ display: flex; gap: 28px; margin-top: 16px; flex-wrap: wrap; }}
.meta div {{ font-size: 14px; color: {MUTE}; }}
.meta b {{ display: block; color: {CHAR}; font: 600 22px 'Times New Roman', Times, serif; }}

/* bảng tối giản */
table.rt {{ width: 100%; border-collapse: collapse; font-size: 15px; }}
table.rt th {{ font-size: 11px; letter-spacing: .08em; text-transform: uppercase; color: {MUTE};
              font-weight: 500; text-align: right; padding: 0 0 8px 14px; white-space: nowrap; border-bottom: 1px solid {LINE}; }}
table.rt th:first-child, table.rt td:first-child {{ text-align: left; padding-left: 0; }}
table.rt td {{ padding: 9px 0 9px 14px; border-bottom: 1px solid {LINE}; text-align: right; }}
table.rt td.n {{ white-space: nowrap; font-family: 'Times New Roman', Times, serif; font-variant-numeric: tabular-nums; }}
table.rt tr.sel td {{ font-weight: 600; }}
.up {{ color: {ORANGE}; }} .dn {{ color: {GREEN}; }} .mu {{ color: {MUTE}; }}

/* dải 12 thứ Năm */
.strip {{ display: grid; gap: 8px; height: 250px; position: relative; }}
.strip .col {{ position: relative; border-left: 1px solid {LINE}; }}
.strip .w {{ position: absolute; left: 50%; width: 2px; margin-left: -1px; background: #B9B5AC; }}
.strip .s {{ position: absolute; left: 50%; width: 14px; margin-left: -7px; background: {CHAR}; border-radius: 3px; }}
.strip .first .s {{ background: {ORANGE}; }}
.strip .m {{ position: absolute; left: 50%; width: 10px; height: 10px; margin: -5px 0 0 -5px; border-radius: 50%;
            background: {ORANGE}; border: 2px solid {PANEL}; }}
.strip .base {{ position: absolute; left: 0; right: 0; border-top: 1px dashed {ORANGE}; }}
.strip .base span {{ position: absolute; left: 4px; top: -18px; font-size: 11px; color: {ORANGE}; }}
.days {{ display: grid; gap: 8px; margin-top: 8px; font-size: 11px; color: {MUTE}; text-align: center; }}
.days b {{ display: block; color: {CHAR}; font: 600 12px 'Times New Roman', Times, serif; }}

.note {{ font-size: 13px; color: {MUTE}; line-height: 1.6; }}
.zone {{ display:inline-block; font-size: 11px; letter-spacing:.08em; text-transform: uppercase; color: {ORANGE};
        border: 1px solid {ORANGE}; border-radius: 4px; padding: 1px 6px; margin-left: 8px; vertical-align: 2px; }}
div[data-testid="stMetricValue"] {{ font-family: 'Times New Roman', Times, serif; }}
/* màn hình hẹp: cột tự xuống dòng thay vì bị bóp */
[data-testid="stHorizontalBlock"] {{ flex-wrap: wrap; row-gap: 1rem; }}
[data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{ min-width: 360px; flex: 1 1 360px; }}
.days div {{ line-height: 1.35; }}
@media (max-width: 1300px) {{ .days .p {{ display: none; }} .strip {{ gap: 4px; }} .days {{ gap: 4px; font-size: 10px; }} }}
@media (max-width: 760px) {{ [data-testid="stHorizontalBlock"] > [data-testid="stColumn"] {{ min-width: 100%; }}
  .pump {{ grid-template-columns: 1fr; }} .strip .s {{ width: 8px; margin-left: -4px; }} }}
</style>
"""


def inject():
    st.html(CSS)


def f(x: float) -> str:
    return f"{x:,.0f}".replace(",", ".")


def sg(x: float) -> str:
    return ("+" if x > 0 else "") + f(x)


def esc(s: str) -> str:
    return html.escape(str(s))


def lab(text: str):
    st.html(f'<div class="lab">{esc(text)}</div>')


def title(text: str, sub: str = ""):
    st.html(f'<div class="page-title">{esc(text)}</div>' + (f'<div class="page-sub">{sub}</div>' if sub else ""))


def pump(current: float, forecast: float, low: float, high: float, days: int, zone_label: str, est: bool):
    ch = forecast - current
    note = " · ước tính" if est else ""
    st.html(f"""
<div class="pump">
  <div class="k">Hiện hành · {esc(zone_label)}</div><div class="k">Kỳ tới · dự báo{note}</div>
  <div class="v mono">{f(current)}</div><div class="v f mono">{f(forecast)}</div>
  <div class="u">đồng / lít</div><div class="u" style="color:#FF9A3C">{sg(ch)} đ ({f"{ch / current * 100:+.1f}".replace(".", ",")}%)</div>
</div>
<div class="meta"><div>Thấp (80%)<b>{f(low)}</b></div><div>Cao (80%)<b>{f(high)}</b></div>
<div>Ngày dữ liệu kỳ này<b>{days} / 5</b></div></div>""")


def table(headers: list[str], rows: list[list], selected: int | None = None, numeric_from: int = 1) -> str:
    th = "".join(f"<th>{esc(h)}</th>" for h in headers)
    body = ""
    for i, r in enumerate(rows):
        tds = "".join(
            f'<td class="{"n " if j >= numeric_from else ""}">{c}</td>' for j, c in enumerate(r))
        body += f'<tr class="{"sel" if i == selected else ""}">{tds}</tr>'
    return f'<table class="rt"><tr>{th}</tr>{body}</table>'


def chg(x: float) -> str:
    cls = "up" if x > 0 else ("dn" if x < 0 else "mu")
    return f'<span class="{cls}">{sg(x)}</span>'


def thursday_strip(res: pd.DataFrame, current: float):
    """res: các cột p5, p25, p50, p75, p95, 'Xác suất cao hơn hiện tại (%)', index = ngày thứ Năm."""
    n = len(res)
    lo = min(res["p5"].min(), current) - 300
    hi = max(res["p95"].max(), current) + 300
    y = lambda v: (1 - (v - lo) / (hi - lo)) * 100
    cols = ""
    for i, (d, r) in enumerate(res.iterrows()):
        cols += (f'<div class="col {"first" if i == 0 else ""}">'
                 f'<div class="w" style="top:{y(r.p95):.2f}%;bottom:{100 - y(r.p5):.2f}%"></div>'
                 f'<div class="s" style="top:{y(r.p75):.2f}%;bottom:{100 - y(r.p25):.2f}%"></div>'
                 f'<div class="m" style="top:{y(r.p50):.2f}%"></div></div>')
    pup = res.columns[-1]
    days = "".join(f'<div><b>{f(r.p50)}</b>{d:%d/%m}<span class="p"><br>{r[pup]:.0f}%↑</span></div>' for d, r in res.iterrows())
    grid = f"grid-template-columns:repeat({n},1fr)"
    st.html(f'<div class="strip" style="{grid}">{cols}'
            f'<div class="base" style="top:{y(current):.2f}%"></div></div>'
            f'<div class="days" style="{grid}">{days}</div>')


def layout(height: int = 260, **kw) -> dict:
    base = dict(
        height=height, margin=dict(l=8, r=8, t=6, b=28), showlegend=False,
        paper_bgcolor=PANEL, plot_bgcolor=PANEL,
        font=dict(family="Times New Roman, Times, serif", size=11, color=MUTE),
        xaxis=dict(showgrid=False, linecolor=LINE, zeroline=False),
        yaxis=dict(gridcolor=GRID, zeroline=False, tickformat=",.0f", side="right"),
        legend=dict(orientation="h", y=1.12, x=0, font=dict(size=11)),
        hoverlabel=dict(font=dict(family="Times New Roman, Times, serif")),
        separators=",.",
    )
    for k, v in kw.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            base[k] = {**base[k], **v}
        else:
            base[k] = v
    return base


PLOT_CFG = {"displayModeBar": False, "responsive": True}


# ----------------------------------------------------------------- chân trang bản quyền
FOOTER = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Great+Vibes&display=swap');
.sign-bar {{ position: fixed; left: 0; right: 0; bottom: 0; height: 30px; z-index: 1000005; overflow: hidden;
            pointer-events: none; background: {BODY}; box-shadow: 0 -4px 10px rgba(232,230,225,.9);
            border-top: 1px solid {LINE}; }}
.sign-bar span {{ position: absolute; top: 1px; white-space: nowrap; left: 100%;
                 font: 24px/28px 'Great Vibes', 'Segoe Script', 'Brush Script MT', cursive; color: {CHAR};
                 letter-spacing: .02em; animation: sign-run 28s linear infinite; }}
.sign-bar span b {{ font-weight: 400; color: {ORANGE}; }}
@keyframes sign-run {{ from {{ transform: translateX(0); }} to {{ transform: translateX(calc(-100vw - 100%)); }} }}
@media (prefers-reduced-motion: reduce) {{ .sign-bar span {{ animation-duration: 45s; }} }}
.block-container {{ padding-bottom: 4.5rem !important; }}
</style>
<div class="sign-bar"><span>Design by <b>Dr Khang</b></span></div>
"""


def footer():
    st.html(FOOTER)
