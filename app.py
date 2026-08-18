import os
from typing import Dict, List, Optional
import pandas as pd
import plotly.express as px
import streamlit as st
import yfinance as yf

# 1. 페이지 설정
st.set_page_config(page_title="스마트 주식 대시보드", page_icon="📈", layout="wide")

# 2. 데이터 처리 함수
def normalize_columns(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [str(c).strip() for c in df.columns]
    rename_map = {
        "매매일자": "매매일자", "종목명": "종목명",
        "티커(Ticker)": "티커", "티커": "티커",
        "구분(매수/매도)": "구분", "구분": "구분",
        "매매단가": "매매단가", "수량": "수량", "수수료/세금": "수수료_세금"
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
        req = ["매매일자", "종목명", "티커", "구분", "매매단가", "수량"]
        if not all(col in df.columns for col in req):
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
        b_cost = float((buys["매매단가"] * buys["수량"] + buys["수수료_세금"]).sum())
        avg_price = (b_cost / b_qty) if b_qty > 0 else 0.0
        cur_price = get_latest_price(ticker, fallback=avg_price)
        val_usd = net_qty * cur_price
        val_krw = val_usd * fx_rate
        cost_usd = net_qty * avg_price
        gain_pct = ((cur_price - avg_price) / avg_price * 100) if avg_price > 0 else 0.0
        records.append({
            "종목명": str(group["종목명"].iloc[0]),
            "티커": str(ticker),
            "보유수량": net_qty,
            "평균매수가": avg_price,
            "현재가_USD": cur_price,
            "평가금액_USD": val_usd,
            "평가손익_USD": val_usd - cost_usd,
            "수익률%": gain_pct
        })
    if not records:
        return pd.DataFrame()
    return pd.DataFrame(records).sort_values("평가금액_USD", ascending=False).reset_index(drop=True)

# 3. 메인 화면
def main():
    st.markdown("## 📈 스마트 주식 포트폴리오")
    st.caption("구글 시트 연동 실시간 자산 관리 대시보드")

    with st.sidebar:
        st.header("⚙️ 데이터 설정")
        csv_url = st.text_input(
            "Google Sheets CSV URL",
            value="https://docs.google.com/spreadsheets/d/19o4f2UGCVc5qs83RbGg1k5jWIVVv5kSC7Z3LL-v1QvI/export?format=csv&gid=0",
        )

    # IT 인기 종목 섹션
    st.markdown("### 🔥 국내 대표 IT / 테크 시세")
    it_df = get_popular_it_stocks()
    if not it_df.empty:
        cols = st.columns(len(it_df))
        for idx, row in it_df.iterrows():
            with cols[idx]:
                st.metric(label=str(row["종목명"]), value=f"₩{int(row['현재가']):,}", delta=f"{float(row['등락률']):+.2f}%")

    st.markdown("---")

    # 내 포트폴리오 분석
    st.markdown("### 📊 내 포트폴리오 분석")
    fx_rate = get_usd_krw_rate()
    df = load_trade_data(csv_url)

    if df.empty:
        st.info("💡 구글 시트 데이터를 읽어오는 중이거나 데이터가 없습니다.")
        return

    pos = compute_positions(df, fx_rate)
    if pos.empty:
        st.warning("현재 보유 중인 매수 종목이 없습니다.")
        return

    # 지표 카드
    total_cost = float((pos["보유수량"] * pos["평균매수가"]).sum())
    total_val = float(pos["평가금액_USD"].sum())
    unrealized = total_val - total_cost
    ret_pct = (unrealized / total_cost * 100) if total_cost > 0 else 0.0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("총 매수 원금", f"${total_cost:,.2f}")
    k2.metric("현재 평가 금액", f"${total_val:,.2f}")
    k3.metric("평가 손익", f"${unrealized:,.2f}", delta=f"{ret_pct:+.2f}%")
    k4.metric("총 수익률", f"{ret_pct:+.2f}%")
    st.caption(f"환율: 1 USD = ₩{fx_rate:,.0f} | 보유 종목: {len(pos)}개")

    # 차트
    try:
        c1, c2 = st.columns(2)
        with c1:
            fig_pie = px.pie(pos, names="종목명", values="평가금액_USD", hole=0.4, title="종목별 보유 비중")
            st.plotly_chart(fig_pie, use_container_width=True)
        with c2:
            fig_bar = px.bar(pos, x="종목명", y="평가손익_USD", color="평가손익_USD", title="종목별 평가 손익 (USD)")
            st.plotly_chart(fig_bar, use_container_width=True)
    except Exception:
        pass

    # 종목 리스트 테이블
    st.markdown("### 📋 보유 종목 상세")
    try:
        tbl = pos[["종목명", "보유수량", "평균매수가", "현재가_USD", "평가금액_USD", "수익률%"]].copy()
        tbl.columns = ["종목명", "수량", "매수가", "현재가", "평가금액", "수익률"]
        tbl["매수가"] = tbl["매수가"].map(lambda x: f"${x:,.2f}")
        tbl["현재가"] = tbl["현재가"].map(lambda x: f"${x:,.2f}")
        tbl["평가금액"] = tbl["평가금액"].map(lambda x: f"${x:,.2f}")
        tbl["수익률"] = tbl["수익률"].map(lambda x: f"{x:+.2f}%")
        st.dataframe(tbl, use_container_width=True, hide_index=True)
    except Exception as e:
        st.error(f"테이블 출력 오류: {e}")

if __name__ == "__main__":
    main()