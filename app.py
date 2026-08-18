import os
from typing import Dict, List, Optional
import pandas as pd
import plotly.express as px
import streamlit as st
import yfinance as yf

# 1. 페이지 설정 및 디자인
st.set_page_config(page_title="원화 통합 주식 대시보드", page_icon="💰", layout="wide")

st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Pretendard:wght@400;600;700&display=swap');
    html, body, [class*="css"] {
        font-family: 'Pretendard', -apple-system, BlinkMacSystemFont, sans-serif;
    }
    .block-container {
        padding-top: 1.2rem;
        padding-bottom: 2rem;
    }
    div[data-testid="stMetric"] {
        background-color: #f8fafc;
        border: 1px solid #e2e8f0;
        padding: 12px 14px;
        border-radius: 10px;
        box-shadow: 0 1px 3px rgba(0,0,0,0.02);
    }
    div[data-testid="stMetricLabel"] {
        font-size: 0.82rem !important;
        font-weight: 600;
        color: #64748b;
    }
    div[data-testid="stMetricValue"] {
        font-size: 1.25rem !important;
        font-weight: 700;
        color: #0f172a;
    }
    @media (max-width: 768px) {
        .block-container {
            padding-left: 0.6rem;
            padding-right: 0.6rem;
        }
        div[data-testid="stMetricValue"] {
            font-size: 1.05rem !important;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# 2. 데이터 처리 & 시세 수집 함수
def clean_numeric(val) -> float:
    if pd.isna(val):
        return 0.0
    s = str(val).replace(",", "").replace("₩", "").replace("$", "").strip()
    try:
        return float(s)
    except Exception:
        return 0.0


def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]

    rename_map = {
        "거래일자": "거래일자",
        "매매일자": "거래일자",
        "종목명": "종목명",
        "티커": "티커",
        "티커(Ticker)": "티커",
        "구분": "구분",
        "구분(매수/매도)": "구분",
        "수량": "수량",
        "단가": "단가",
        "매매단가": "단가",
        "수수료": "수수료",
        "세금": "세금",
        "수수료/세금": "수수료_세금",
    }
    df.rename(columns=rename_map, inplace=True)
    return df


@st.cache_data(ttl=300)
def load_trade_data(csv_url: str) -> pd.DataFrame:
    if not csv_url:
        return pd.DataFrame()
    try:
        df = pd.read_csv(csv_url)
        df = normalize_columns(df)

        req = ["거래일자", "종목명", "티커", "구분", "수량", "단가"]
        if not all(col in df.columns for col in req):
            return pd.DataFrame()

        # 수수료/세금 합산 처리
        fee = df["수수료"].map(clean_numeric) if "수수료" in df.columns else 0.0
        tax = df["세금"].map(clean_numeric) if "세금" in df.columns else 0.0
        if "수수료_세금" in df.columns:
            fee_tax = df["수수료_세금"].map(clean_numeric)
        else:
            fee_tax = fee + tax

        df["거래일자"] = pd.to_datetime(df["거래일자"], errors="coerce")
        df["티커"] = df["티커"].fillna("").astype(str).str.strip().str.upper()
        df["종목명"] = df["종목명"].fillna(df["티커"]).astype(str).str.strip()
        df["구분"] = df["구분"].astype(str).str.strip()
        df["수량"] = df["수량"].map(clean_numeric)
        df["단가"] = df["단가"].map(clean_numeric)
        df["수수료_세금"] = fee_tax
        df["총금액"] = df["단가"] * df["수량"]

        return df.dropna(subset=["거래일자"]).reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=300)
def get_usd_krw_rate() -> float:
    try:
        hist = yf.Ticker("USDKRW=X").history(period="3d", interval="1d")
        if not hist.empty:
            val = float(hist["Close"].dropna().iloc[-1])
            if val > 0:
                return val
    except Exception:
        pass
    return 1380.0


@st.cache_data(ttl=300)
def get_latest_price(ticker: str, fallback: float = 0.0) -> float:
    ticker = ticker.strip().upper()
    if not ticker:
        return fallback
    try:
        t = yf.Ticker(ticker)
        p = getattr(t.fast_info, "lastPrice", None)
        if p and p > 0:
            return float(p)
        hist = t.history(period="3d", interval="1d")
        if not hist.empty:
            return float(hist["Close"].dropna().iloc[-1])
    except Exception:
        pass
    return fallback


@st.cache_data(ttl=300)
def get_popular_it_stocks() -> pd.DataFrame:
    items = [
        {"종목명": "삼성전자", "티커": "005930.KS", "현재가": 78500.0, "등락률": 0.64, "포인트": "반도체/AI 메모리"},
        {"종목명": "SK하이닉스", "티커": "000660.KS", "현재가": 189000.0, "등락률": 1.72, "포인트": "HBM 메모리 주도주"},
        {"종목명": "NAVER", "티커": "035420.KS", "현재가": 172500.0, "등락률": -0.69, "포인트": "국내 1위 포털/생성AI"},
        {"종목명": "카카오", "티커": "035720.KS", "현재가": 41200.0, "등락률": 0.36, "포인트": "모바일 메신저 생태계"},
        {"종목명": "삼성SDI", "티커": "006400.KS", "현재가": 338000.0, "등락률": 1.35, "포인트": "2차전지/전자재료"},
    ]
    records = []
    for item in items:
        try:
            h = yf.Ticker(item["티커"]).history(period="3d", interval="1d")
            if len(h) >= 2:
                c = float(h["Close"].iloc[-1])
                p = float(h["Close"].iloc[-2])
                chg = ((c - p) / p) * 100
                records.append({"종목명": item["종목명"], "티커": item["티커"], "현재가": c, "등락률": chg, "포인트": item["포인트"]})
                continue
        except Exception:
            pass
        records.append(item)
    return pd.DataFrame(records)


def compute_positions(df: pd.DataFrame, fx_rate: float) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()
    records = []
    for ticker, group in df.groupby("티커", dropna=False):
        if not ticker:
            continue
        buys = group[group["구분"].str.contains("매수", na=False)]
        sells = group[group["구분"].str.contains("매도", na=False)]
        b_qty = float(buys["수량"].sum())
        s_qty = float(sells["수량"].sum())
        net_qty = max(b_qty - s_qty, 0.0)
        if net_qty <= 0:
            continue

        # 평균 매수 단가 계산 (단가 * 수량)
        b_cost_raw = float((buys["단가"] * buys["수량"] + buys["수수료_세금"]).sum())
        avg_price_raw = (b_cost_raw / b_qty) if b_qty > 0 else 0.0
        cur_price_raw = get_latest_price(ticker, fallback=avg_price_raw)

        # 원화 변환 (.KS, .KQ는 원화, 해외주식 및 가상자산은 환율 적용)
        is_krw = ticker.endswith(".KS") or ticker.endswith(".KQ")
        multiplier = 1.0 if is_krw else fx_rate

        avg_price_krw = avg_price_raw * multiplier
        cur_price_krw = cur_price_raw * multiplier

        cost_krw = net_qty * avg_price_krw
        val_krw = net_qty * cur_price_krw
        unrealized_krw = val_krw - cost_krw
        gain_pct = ((cur_price_raw - avg_price_raw) / avg_price_raw * 100) if avg_price_raw > 0 else 0.0

        records.append({
            "종목명": str(group["종목명"].iloc[0]),
            "티커": str(ticker),
            "보유수량": net_qty,
            "평균매수가_원화": avg_price_krw,
            "현재가_원화": cur_price_krw,
            "매수원금_원화": cost_krw,
            "평가금액_원화": val_krw,
            "평가손익_원화": unrealized_krw,
            "수익률%": gain_pct
        })
    if not records:
        return pd.DataFrame()
    return pd.DataFrame(records).sort_values("평가금액_원화", ascending=False).reset_index(drop=True)


# 3. 메인 화면 구성
def main():
    st.markdown("## 💰 스마트 자산 포트폴리오 (원화 통합)")
    st.caption("해외/국내 주식 실시간 시세를 원화(₩)로 통일하여 보여주는 대시보드")

    with st.sidebar:
        st.header("⚙️ 데이터 설정")
        csv_url = st.text_input(
            "Google Sheets CSV URL",
            value="https://docs.google.com/spreadsheets/d/19o4f2UGCVc5qs83RbGg1k5jWIVVv5kSC7Z3LL-v1QvI/export?format=csv&gid=0",
        )

    # 1. 상단 대표 IT 종목 시세
    st.markdown("### 🔥 국내 대표 IT / 테크 시세")
    it_df = get_popular_it_stocks()
    if not it_df.empty:
        cols = st.columns(len(it_df))
        for idx, row in it_df.iterrows():
            with cols[idx]:
                st.metric(label=str(row["종목명"]), value=f"₩{int(row['현재가']):,}", delta=f"{float(row['등락률']):+.2f}%")

    st.markdown("---")

    # 2. 내 포트폴리오 (원화 통일)
    st.markdown("### 📊 내 포트폴리오 분석 (원화 기준)")
    fx_rate = get_usd_krw_rate()
    df = load_trade_data(csv_url)

    if df.empty:
        st.info("💡 구글 시트 데이터를 읽어오는 중이거나 데이터가 없습니다.")
        return

    pos = compute_positions(df, fx_rate)
    if pos.empty:
        st.warning("현재 보유 중인 매수 종목이 없습니다.")
        return

    # 지표 카드 (원화)
    total_cost_krw = float(pos["매수원금_원화"].sum())
    total_val_krw = float(pos["평가금액_원화"].sum())
    unrealized_krw = total_val_krw - total_cost_krw
    ret_pct = (unrealized_krw / total_cost_krw * 100) if total_cost_krw > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("총 매수 원금", f"₩{int(total_cost_krw):,}")
    k2.metric("현재 평가 금액", f"₩{int(total_val_krw):,}")
    k3.metric("평가 손익", f"₩{int(unrealized_krw):,}", delta=f"{ret_pct:+.2f}%")
    k4.metric("총 수익률", f"{ret_pct:+.2f}%")
    st.caption(f"적용 환율: 1 USD = ₩{fx_rate:,.0f} | 보유 종목 수: {len(pos)}개")

    # 차트 영역
    try:
        c1, c2 = st.columns(2)
        with c1:
            fig_pie = px.pie(pos, names="종목명", values="평가금액_원화", hole=0.4, title="종목별 보유 비중 (원화)")
            st.plotly_chart(fig_pie, use_container_width=True)
        with c2:
            fig_bar = px.bar(pos, x="종목명", y="평가손익_원화", color="평가손익_원화", title="종목별 평가 손익 (원화)")
            st.plotly_chart(fig_bar, use_container_width=True)
    except Exception:
        pass

    # 종목 리스트 테이블
    st.markdown("### 📋 보유 종목 상세")
    try:
        tbl = pos[["종목명", "보유수량", "평균매수가_원화", "현재가_원화", "평가금액_원화", "수익률%"]].copy()
        tbl.columns = ["종목명", "수량", "매수가(원화)", "현재가(원화)", "평가금액(원화)", "수익률"]
        tbl["수량"] = tbl["수량"].map(lambda x: f"{x:g}")
        tbl["매수가(원화)"] = tbl["매수가(원화)"].map(lambda x: f"₩{int(x):,}")
        tbl["현재가(원화)"] = tbl["현재가(원화)"].map(lambda x: f"₩{int(x):,}")
        tbl["평가금액(원화)"] = tbl["평가금액(원화)"].map(lambda x: f"₩{int(x):,}")
        tbl["수익률"] = tbl["수익률"].map(lambda x: f"{x:+.2f}%")
        st.dataframe(tbl, use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"테이블 출력 오류: {e}")


if __name__ == "__main__":
    main()