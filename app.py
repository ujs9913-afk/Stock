import os
from typing import Dict, List, Optional
import pandas as pd
import plotly.express as px
import streamlit as st
import yfinance as yf

# ----------------------------------------------------
# 1. 페이지 기본 설정 및 모던 스타일링
# ----------------------------------------------------
st.set_page_config(
    page_title="스마트 주식 포트폴리오",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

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


# ----------------------------------------------------
# 2. 데이터 처리 & 시세 수집 함수
# ----------------------------------------------------
def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(col).strip() for col in df.columns]
    rename_map = {
        "매매일자": "매매일자",
        "종목명": "종목명",
        "티커(Ticker)": "티커",
        "티커": "티커",
        "구분(매수/매도)": "구분",
        "구분": "구분",
        "매매단가": "매매단가",
        "수량": "수량",
        "수수료/세금": "수수료_세금",
    }
    df.rename(columns=rename_map, inplace=True)
    return df


@st.cache_data(ttl=600)
def load_trade_data(csv_url: str) -> pd.DataFrame:
    if not csv_url:
        return pd.DataFrame()

    try:
        df = pd.read_csv(csv_url)
        df = normalize_columns(df)

        required_cols = ["매매일자", "종목명", "티커", "구분", "매매단가", "수량"]
        if not all(col in df.columns for col in required_cols):
            return pd.DataFrame()

        if "수수료_세금" not in df.columns:
            df["수수료_세금"] = 0

        df["매매일자"] = pd.to_datetime(df["매매일자"], errors="coerce")
        df["티커"] = df["티커"].fillna("").astype(str).str.strip().str.upper()
        df["종목명"] = df["종목명"].fillna(df["티커"]).astype(str).str.strip()
        df["구분"] = df["구분"].astype(str).str.strip()
        df["매매단가"] = pd.to_numeric(df["매매단가"], errors="coerce").fillna(0)
        df["수량"] = pd.to_numeric(df["수량"], errors="coerce").fillna(0)
        df["수수료_세금"] = pd.to_numeric(df["수수료_세금"], errors="coerce").fillna(0)
        df["총금액"] = df["매매단가"] * df["수량"]
        return df.dropna(subset=["매매일자"]).reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=600)
def get_usd_krw_rate() -> float:
    try:
        t = yf.Ticker("USDKRW=X")
        hist = t.history(period="3d", interval="1d")
        if not hist.empty:
            rate = float(hist["Close"].dropna().iloc[-1])
            if rate > 0:
                return rate
    except Exception:
        pass
    return 1380.0


@st.cache_data(ttl=600)
def get_latest_price(ticker: str, default_price: float = 0.0) -> float:
    ticker = ticker.strip().upper()
    if not ticker:
        return default_price

    try:
        t = yf.Ticker(ticker)
        fast_p = getattr(t.fast_info, "lastPrice", None)
        if fast_p and fast_p > 0:
            return float(fast_p)

        hist = t.history(period="3d", interval="1d")
        if not hist.empty:
            return float(hist["Close"].dropna().iloc[-1])
    except Exception:
        pass
    return default_price


@st.cache_data(ttl=600)
def get_popular_it_stocks() -> pd.DataFrame:
    base_items = [
        {"종목명": "삼성전자", "티커": "005930.KS", "현재가(원)": 78500.0, "전일대비(원)": 500.0, "등락률(%)": 0.64, "투자포인트": "반도체 / AI 메모리 대장주"},
        {"종목명": "SK하이닉스", "티커": "000660.KS", "현재가(원)": 189000.0, "전일대비(원)": 3200.0, "등락률(%)": 1.72, "투자포인트": "HBM 고대역폭메모리 주도주"},
        {"종목명": "NAVER", "티커": "035420.KS", "현재가(원)": 172500.0, "전일대비(원)": -1200.0, "등락률(%)": -0.69, "투자포인트": "국내 1위 포털 / 생성형 AI"},
        {"종목명": "카카오", "티커": "035720.KS", "현재가(원)": 41200.0, "전일대비(원)": 150.0, "등락률(%)": 0.36, "투자포인트": "모바일 플랫폼 / 메신저 생태계"},
        {"종목명": "삼성SDI", "티커": "006400.KS", "현재가(원)": 338000.0, "전일대비(원)": 4500.0, "등락률(%)": 1.35, "투자포인트": "IT 배터리 / 전자재료"},
    ]

    records = []
    for item in base_items:
        try:
            stock = yf.Ticker(item["티커"])
            hist = stock.history(period="3d", interval="1d")
            if len(hist) >= 2:
                curr = float(hist["Close"].iloc[-1])
                prev = float(hist["Close"].iloc[-2])
                chg = ((curr - prev) / prev) * 100
                diff = curr - prev
                records.append({
                    "종목명": item["종목명"],
                    "티커": item["티커"],
                    "현재가(원)": curr,
                    "전일대비(원)": diff,
                    "등락률(%)": chg,
                    "투자포인트": item["투자포인트"],
                })
                continue
        except Exception:
            pass
        records.append(item)

    return pd.DataFrame(records)


def compute_positions(df: pd.DataFrame, fx_rate: float) -> pd.DataFrame:
    if df.empty:
        return pd.DataFrame()

    records: List[dict] = []
    for ticker, group in df.groupby("티커", dropna=False):
        if not ticker:
            continue

        buy_rows = group[group["구분"].str.contains("매수", na=False)]
        sell_rows = group[group["구분"].str.contains("매도", na=False)]

        buy_qty = float(buy_rows["수량"].sum())
        sell_qty = float(sell_rows["수량"].sum())
        net_qty = max(buy_qty - sell_qty, 0.0)

        if net_qty <= 0:
            continue

        buy_cost = float((buy_rows["매매단가"] * buy_rows["수량"] + buy_rows["수수료_세금"]).sum())
        avg_buy_price = (buy_cost / buy_qty) if buy_qty > 0 else 0.0

        current_price = get_latest_price(ticker, default_price=avg_buy_price)

        val_usd = net_qty * current_price
        val_krw = val_usd * fx_rate
        cost_usd = net_qty * avg_buy_price
        unrealized_usd = val_usd - cost_usd
        gain_pct = ((current_price - avg_buy_price) / avg_buy_price * 100) if avg_buy_price > 0 else 0.0

        records.append({
            "종목명": str(group["종목명"].iloc[0]),
            "티커": str(ticker),
            "보유수량": net_qty,
            "평균매수가": avg_buy_price,
            "현재가_USD": current_price,
            "평가금액_USD": val_usd,
            "평가금액_KRW": val_krw,
            "평가손익_USD": unrealized_usd,
            "수익률%": gain_pct,
        })

    if not records:
        return pd.DataFrame()

    return pd.DataFrame(records).sort_values("평가금액_USD", ascending=False).reset_index(drop=True)


# ----------------------------------------------------
# 3. 메인 앱 화면
# ----------------------------------------------------
def main() -> None:
    st.markdown("## 📈 스마트 주식 포트폴리오")
    st.caption("실시간 시세 연동 및 구글 시트 기반 자산 관리 대시보드")

    with st.sidebar:
        st.header("⚙️ 데이터 설정")
        csv_url = st.text_input(
            "Google Sheets CSV URL",
            value="https://docs.google.com/spreadsheets/d/19o4f2UGCVc5qs83RbGg1k5jWIVVv5kSC7Z3LL-v1QvI/export?format=csv&gid=0",
        )

    # 1. 상단 인기 IT 시세 카드 영역 (상시 노출)
    st.markdown("### 🔥 국내 대표 IT / 테크 시세")
    it_df = get_popular_it_stocks()

    if not it_df.empty:
        cols = st.columns(len(it_df))
        for idx, row in it_df.iterrows():
            with cols[idx]:
                st.metric(
                    label=str(row["종목명"]),
                    value=f"₩{int(row['현재가(원)']):,}",
                    delta=f"{float(row['등락률(%)']):+.2f}%",
                )

        with st.expander("📋 IT 인기 종목 투자 포인트 보기", expanded=False):
            show_df = it_df.copy()
            show_df["현재가(원)"] = show_df["현재가(원)"].map(lambda x: f"₩{int(x):,}")
            show_df["등락률(%)"] = show_df["등락률(%)"].map(lambda x: f"{x:+.2f}%")
            st.dataframe(
                show_df[["종목명", "티커", "현재가(원)", "등락률(%)", "투자포인트"]],
                use_container_width=True,
                hide_index=True,
            )

    st.markdown("---")

    # 2. 내 포트폴리오 분석 영역
    st.markdown("### 📊 내 포트폴리오 분석")

    fx_rate = get_usd_krw_rate()
    df = load_trade_data(csv_url)

    if df.empty:
        st.info("💡 사이드바의 구글 시트 링크에서 매매 내역을 불러오는 중이거나 데이터가 없습니다.")
        return

    positions = compute_positions(df, fx_rate)
    if positions.empty:
        st.warning("현재 보유 중인 매수 종목이 없습니다.")
        return

    # 지표 계산
    total_cost_usd = float((positions["보유수량"] * positions["평균매수가"]).sum())
    total_val_usd = float(positions["평가금액_USD"].sum())
    unrealized_usd = total_val_usd - total_cost_usd
    total_return_pct = (unrealized_usd / total_cost_usd * 100) if total_cost_usd > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("총 매수 원금", f"${total_cost_usd:,.2f}")
    k2.metric("현재 평가 금액", f"${total_val_usd:,.2f}")
    k3.metric("평가 손익", f"${unrealized_usd:,.2f}", delta=f"{total_return_pct:+.2f}%")
    k4.metric("총 수익률", f"{total_return_pct:+.2f}%")

    st.caption(f"적용 환율: 1 USD = ₩{fx_rate:,.0f} | 보유 종목: {len(positions)}개")

    # 시각화 차트
    try:
        c1, c2 = st.columns(2)
        with c1:
            fig_pie = px.pie(
                positions,
                names="종목명",
                values="평가금액_USD",
                hole=0.45,
                title="종목별 보유 비중",
                color_discrete_sequence=px.colors.qualitative.Pastel,
            )
            fig_pie.update_traces(textinfo="percent+label", textposition="inside")
            fig_pie.update_layout(margin=dict(l=10, r=10, t=35, b=10), height=320)
            st.plotly_chart(fig_pie, use_container_width=True)

        with c2:
            fig_bar = px.bar(
                positions,
                x="종목명",
                y="평가손익_USD",
                color="평가손익_USD",
                color_continuous_scale="Temps",
                title="종목별 평가 손익 (USD)",
            )
            fig_bar.update_layout(margin=dict(l=10, r=10, t=35, b=10), height=320)
            st.plotly_chart(fig_bar, use_container_