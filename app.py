from typing import Dict, List, Optional
import pandas as pd
import plotly.express as px
import streamlit as st
import yfinance as yf

# ----------------------------------------------------
# 1. 페이지 설정 및 CSS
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
    }
    @media (max-width: 768px) {
        .block-container {
            padding-left: 0.6rem;
            padding-right: 0.6rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)


# ----------------------------------------------------
# 2. 데이터 처리 함수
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


@st.cache_data(ttl=300)
def load_trade_data(csv_url: str) -> pd.DataFrame:
    if not csv_url:
        return pd.DataFrame()

    try:
        df = pd.read_csv(csv_url)
        df = normalize_columns(df)

        required = ["매매일자", "종목명", "티커", "구분", "매매단가", "수량"]
        if not all(col in df.columns for col in required):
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


@st.cache_data(ttl=300)
def get_usd_krw_rate() -> float:
    try:
        t = yf.Ticker("USDKRW=X")
        hist = t.history(period="3d", interval="1d")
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
        fast_p = getattr(t.fast_info, "lastPrice", None)
        if fast_p and fast_p > 0:
            return float(fast_p)

        hist = t.history(period="3d", interval="1d")
        if not hist.empty:
            return float(hist["Close"].dropna().iloc[-1])
    except Exception:
        pass
    return fallback


@st.cache_data(ttl=300)
def get_popular_it_stocks() -> pd.DataFrame:
    fallback = [
        {"종목명": "삼성전자", "티커": "005930.KS", "현재가(원)": 78500.0, "등락률(%)": 0.64, "투자포인트": "반도체 / AI 메모리 대장주"},
        {"종목명": "SK하이닉스", "티커": "000660.KS", "현재가(원)": 189000.0, "등락률(%)": 1.72, "투자포인트": "HBM 고대역폭메모리 주도주"},
        {"종목명": "NAVER", "티커": "035420.KS", "현재가(원)": 172500.0, "등락률(%)": -0.69, "투자포인트": "국내 1위 포털 / 생성형 AI"},
        {"종목명": "카카오", "티커": "035720.KS", "현재가(원)": 41200.0, "등락률(%)": 0.36, "투자포인트": "모바일 플랫폼 / 메신저 생태계"},
        {"종목명": "삼성SDI", "티커": "006400.KS", "현재가(원)": 338000.0, "등락률(%)": 1.35, "투자포인트": "IT 배터리 / 전자재료"},