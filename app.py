import os
from typing import Dict, List, Optional

import pandas as pd
import plotly.express as px
import streamlit as st
import yfinance as yf

# ----------------------------------------------------
# 1. 페이지 기본 설정 및 모던 스타일 적용
# ----------------------------------------------------
st.set_page_config(
    page_title="스마트 주식 포트폴리오",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)


def inject_custom_design() -> None:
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

        /* 공통 카드 스타일 */
        .stock-card {
            background-color: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 12px;
            padding: 14px 16px;
            margin-bottom: 10px;
            box-shadow: 0 2px 4px rgba(0, 0, 0, 0.03);
            transition: all 0.2s ease-in-out;
        }
        .stock-card:hover {
            box-shadow: 0 4px 10px rgba(0, 0, 0, 0.07);
        }

        /* Streamlit 기본 Metric 카드 커스텀 */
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

        /* 모바일 최적화 */
        @media (max-width: 768px) {
            .block-container {
                padding-left: 0.6rem;
                padding-right: 0.6rem;
            }
            div[data-testid="stMetricValue"] {
                font-size: 1.05rem !important;
            }
            .stDataFrame {
                font-size: 0.8rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


inject_custom_design()


# ----------------------------------------------------
# 2. 데이터 처리 및 유틸리티 함수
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

        required_columns = ["매매일자", "종목명", "티커", "구분", "매매단가", "수량", "수수료_세금"]
        missing = [col for col in required_columns if col not in df.columns]
        if missing:
            return pd.DataFrame()

        df["매매일자"] = pd.to_datetime(df["매매일자"], errors="coerce")
        df["티커"] = df["티커"].fillna("").astype(str).str.strip().str.upper()
        df["종목명"] = df["종목명"].fillna(df["티커"]).astype(str).str.strip()
        df["구분"] = df["구분"].astype(str).str.strip()
        df["매매단가"] = pd.to_numeric(df["매매단가"], errors="coerce").fillna(0)
        df["수량"] = pd.to_numeric(df["수량"], errors="coerce").fillna(0)
        df["수수료_세금"] = pd.to_numeric(df["수수료_세금"], errors="coerce").fillna(0)
        df["총금액"] = df["매매단가"] * df["수량"]
        df["거래유형"] = df["구분"].map({"매수": "BUY", "매도": "SELL"})
        return df.dropna(subset=["매매일자"]).reset_index(drop=True)
    except Exception:
        return pd.DataFrame()


@st.cache_data(ttl=300)
def get_usd_krw_rate() -> float:
    try:
        rate = yf.Ticker("USDKRW=X").history(period="5d", interval="1d")
        if not rate.empty:
            last = float(rate["Close"].dropna().iloc[-1])
            if last > 0:
                return last
    except Exception:
        pass
    return 1350.0


@st.cache_data(ttl=300)
def get_latest_price(ticker: str) -> Optional[float]:
    ticker = ticker.strip().upper()
    if not ticker:
        return None

    try:
        stock = yf.Ticker(ticker)
        price = getattr(stock.fast_info, "lastPrice", None)
        if price is None:
            hist = stock.history(period="5d", interval="1d")
            if not hist.empty:
                price = float(hist["Close"].dropna().iloc[-1])
        return float(price) if price is not None else None
    except Exception:
        return None


@st.cache_data(ttl=300)
def get_popular_it_stocks() -> pd.DataFrame:
    it_stocks = [
        {"종목명": "삼성전자", "티커": "005930.KS", "특징": "반도체 / AI 메모리 대장주"},
        {"종목명": "SK하이닉스", "티커": "000660.KS", "특징": "HBM 고대역폭메모리 주도주"},
        {"종목명": "NAVER", "티커": "035420.KS", "특징": "국내 1위 포털 / 생성형 AI"},
        {"종목명": "카카오", "티커": "035720.KS", "특징": "모바일 플랫폼 / 메신저 생태계"},
        {"종목명": "삼성SDI", "티커": "006400.KS", "특징": "IT 배터리 / 전자재료"},
    ]

    records = []
    for item in it_stocks:
        try:
            stock = yf.Ticker(item["티커"])
            hist = stock.history(period="5d", interval="1d")
            if len(hist) >= 2:
                current_price = float(hist["Close"].iloc[-1])
                prev_price = float(hist["Close"].iloc[-2])
                change_pct = ((current_price - prev_price) / prev_price) * 100
                diff_val = current_price - prev_price
            else:
                current_price = getattr(stock.fast_info, "lastPrice", 0.0) or 0.0
                change_pct = 0.0
                diff_val = 0.0

            records.append(
                {
                    "종목명": item["종목명"],
                    "티커": item["티커"],
                    "현재가(원)": current_price,
                    "전일대비(원)": diff_val,
                    "등락률(%)": change_pct,
                    "투자포인트": item["특징"],
                }
            )
        except Exception:
            continue

    return pd.DataFrame(records)


def compute_positions(df: pd.DataFrame, price_map: Dict[str, float], fx_rate: float) -> pd.DataFrame:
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