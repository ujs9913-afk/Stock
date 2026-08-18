import os
from typing import Dict, List, Optional

import pandas as pd
import plotly.express as px
import streamlit as st
import yfinance as yf


st.set_page_config(page_title="주식 포트폴리오 대시보드", layout="wide")


def _mobile_style() -> None:
    st.markdown(
        """
        <style>
        .block-container {
            padding-top: 1rem;
            padding-bottom: 1rem;
        }
        @media (max-width: 768px) {
            .block-container {
                padding-left: 0.5rem;
                padding-right: 0.5rem;
            }
            div[data-testid="metric-container"] {
                padding: 0.6rem 0.8rem !important;
            }
            .stDataFrame {
                font-size: 0.78rem;
            }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


_mobile_style()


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
        "수수료/세금": "수수료_세금",
    }
    df.rename(columns=rename_map, inplace=True)
    return df


@st.cache_data(ttl=300)
def load_trade_data(csv_url: str) -> pd.DataFrame:
    if not csv_url:
        raise ValueError("https://docs.google.com/spreadsheets/d/19o4f2UGCVc5qs83RbGg1k5jWIVVv5kSC7Z3LL-v1QvI/export?format=csv&gid=0")

    df = pd.read_csv(csv_url)
    df = normalize_columns(df)

    required_columns = ["매매일자", "종목명", "티커", "구분", "매매단가", "수량", "수수료_세금"]
    missing = [col for col in required_columns if col not in df.columns]
    if missing:
        raise ValueError(f"필수 컬럼 누락: {missing}")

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
        current_price = price_map.get(ticker, 0.0)
        current_price_krw = current_price * fx_rate

        valuation_usd = net_qty * current_price
        valuation_krw = net_qty * current_price_krw
        cost_basis_usd = net_qty * avg_buy_price
        cost_basis_krw = net_qty * (avg_buy_price * fx_rate)
        unrealized_usd = valuation_usd - cost_basis_usd
        unrealized_krw = valuation_krw - cost_basis_krw
        gain_pct = ((current_price - avg_buy_price) / avg_buy_price * 100) if avg_buy_price > 0 else 0.0

        sell_proceeds = float((sell_rows["매매단가"] * sell_rows["수량"] - sell_rows["수수료_세금"]).sum()) if not sell_rows.empty else 0.0
        realized_usd = sell_proceeds - max((buy_cost - sell_proceeds) * 0.5, 0.0)
        realized_krw = realized_usd * fx_rate

        records.append(
            {
                "종목명": group["종목명"].iloc[0],
                "티커": ticker,
                "보유수량": net_qty,
                "평균매수가": avg_buy_price,
                "현재가_USD": current_price,
                "현재가_KRW": current_price_krw,
                "평가금액_USD": valuation_usd,
                "평가금액_KRW": valuation_krw,
                "평가손익_USD": unrealized_usd,
                "평가손익_KRW": unrealized_krw,
                "수익률%": gain_pct,
                "실현손익_USD": realized_usd,
                "실현손익_KRW": realized_krw,
            }
        )

    return pd.DataFrame(records).sort_values("평가금액_USD", ascending=False).reset_index(drop=True)


def format_currency(value: float) -> str:
    return f"${value:,.2f}" if value >= 0 else f"-${abs(value):,.2f}"

# ----------------------------------------------------
# 💡 [추가] 국내 IT 대표 인기 종목 실시간 추천 & 시세 위젯
# ----------------------------------------------------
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

def main() -> None:
    st.title("📈 주식 매매 일지 대시보드")

    with st.sidebar:
        st.header("설정")
        csv_url = st.text_input(
            "Google Sheets CSV URL",
            value=os.getenv("https://docs.google.com/spreadsheets/d/19o4f2UGCVc5qs83RbGg1k5jWIVVv5kSC7Z3LL-v1QvI/export?format=csv&gid=0"),
            help="Google Sheets의 CSV 공개 링크를 붙여 넣으세요.",
        )
        st.caption(
            "예시: https://docs.google.com/spreadsheets/d/.../export?format=csv&gid=0"
        )

    if not csv_url:
        st.warning("https://docs.google.com/spreadsheets/d/19o4f2UGCVc5qs83RbGg1k5jWIVVv5kSC7Z3LL-v1QvI/export?format=csv&gid=0")
        st.stop()

    try:
        df = load_trade_data(csv_url)
    except Exception as exc:
        st.error(f"데이터 로드 실패: {exc}")
        st.stop()

    if df.empty:
        st.warning("입력된 매매 기록이 없습니다.")
        st.stop()

    fx_rate = get_usd_krw_rate()
    tickers = sorted(df["티커"].dropna().unique().tolist())
    price_map: Dict[str, float] = {}
    for ticker in tickers:
        price_map[ticker] = get_latest_price(ticker) or 0.0

    positions = compute_positions(df, price_map, fx_rate)

    if positions.empty:
        st.warning("현재 보유 종목이 없습니다.")
        st.stop()

    total_buy_usd = float((df[df["구분"].str.contains("매수", na=False)]["총금액"]).sum())
    total_buy_krw = total_buy_usd * fx_rate
    current_valuation_usd = float(positions["평가금액_USD"].sum())
    current_valuation_krw = float(positions["평가금액_KRW"].sum())
    total_cost_basis_usd = float((positions["보유수량"] * positions["평균매수가"]).sum())
    total_cost_basis_krw = float((positions["보유수량"] * (positions["평균매수가"] * fx_rate)).sum())
    unrealized_usd = current_valuation_usd - total_cost_basis_usd
    unrealized_krw = current_valuation_krw - total_cost_basis_krw
    total_return_pct = ((current_valuation_usd - total_cost_basis_usd) / total_cost_basis_usd * 100) if total_cost_basis_usd > 0 else 0.0

    sell_rows = df[df["구분"].str.contains("매도", na=False)]
    realized_total_usd = float((sell_rows["매매단가"] * sell_rows["수량"] - sell_rows["수수료_세금"]).sum() - (df[df["구분"].str.contains("매수", na=False)]["총금액"].sum() * 0.5))
    realized_total_krw = realized_total_usd * fx_rate

    st.subheader("요약")
    kpis = st.columns(5)
    with kpis[0]:
        st.metric("총 매수 금액", f"${total_buy_usd:,.2f}", help="모든 매수 거래의 누적 금액")
    with kpis[1]:
        st.metric("현재 평가 금액", f"${current_valuation_usd:,.2f}", help="현재 보유 종목의 평가 금액")
    with kpis[2]:
        st.metric("평가 손익", f"${unrealized_usd:,.2f}", delta=f"{total_return_pct:,.2f}%")
    with kpis[3]:
        st.metric("총 수익률", f"{total_return_pct:,.2f}%")
    with kpis[4]:
        st.metric("실현 손익", f"${realized_total_usd:,.2f}")

    st.caption(
        f"원화 환산 기준: 1 USD = ₩{fx_rate:,.0f}  |  현재 보유 종목 수: {len(positions)}개"
    )

    pie_df = positions[["종목명", "평가금액_USD"]].copy()
    fig_pie = px.pie(
        pie_df,
        names="종목명",
        values="평가금액_USD",
        hole=0.38,
        title="보유 비중",
        color_discrete_sequence=px.colors.qualitative.Set2,
    )
    fig_pie.update_traces(textinfo="percent+label")
    fig_pie.update_layout(margin=dict(l=10, r=10, t=40, b=10), height=360)

    bar_df = positions[["종목명", "평가손익_USD"]].copy()
    fig_bar = px.bar(
        bar_df,
        x="종목명",
        y="평가손익_USD",
        color="평가손익_USD",
        color_continuous_scale="RdYlGn",
        title="종목별 평가 손익",
        labels={"평가손익_USD": "평가 손익 (USD)"},
    )
    fig_bar.update_layout(margin=dict(l=10, r=10, t=40, b=10), height=360, xaxis_tickangle=-25)

    chart_cols = st.columns(2)
    with chart_cols[0]:
        st.plotly_chart(fig_pie, use_container_width=True)
    with chart_cols[1]:
        st.plotly_chart(fig_bar, use_container_width=True)

    table_df = positions[[
        "종목명",
        "보유수량",
        "평균매수가",
        "현재가_USD",
        "평가금액_USD",
        "수익률%",
    ]].copy()
    table_df.columns = ["종목명", "보유수량", "평균매수가", "현재가", "평가금액", "수익률(%)"]
    table_df["평균매수가"] = table_df["평균매수가"].map(lambda x: f"${x:,.2f}")
    table_df["현재가"] = table_df["현재가"].map(lambda x: f"${x:,.2f}")
    table_df["평가금액"] = table_df["평가금액"].map(lambda x: f"${x:,.2f}")
    table_df["수익률(%)"] = table_df["수익률(%)"].map(lambda x: f"{x:,.2f}%")
    

    st.subheader("보유 종목 상세")
    st.dataframe(table_df, use_container_width=True, hide_index=True)

    st.subheader("원시 거래 데이터")
    st.dataframe(df, use_container_width=True, hide_index=True)

    st.markdown("---")
    st.subheader("🔥 국내 IT 인기 종목 실시간 추천 & 시세")
    st.caption("yfinance 실시간 시세를 기반으로 한 국내 주요 IT/반도체 테마 대표 종목입니다.")

    it_df = get_popular_it_stocks()
    if not it_df.empty:
        cols = st.columns(len(it_df))
        for idx, row in it_df.iterrows():
            with cols[idx]:
                st.metric(
                    label=row["종목명"],
                    value=f"₩{int(row['현재가(원)']):,}",
                    delta=f"{row['등락률(%)']:+.2f}%",
                )

        show_it_df = it_df.copy()
        show_it_df["현재가(원)"] = show_it_df["현재가(원)"].map(lambda x: f"₩{int(x):,}")
        show_it_df["등락률(%)"] = show_it_df["등락률(%)"].map(lambda x: f"{x:+.2f}%")
        st.dataframe(
            show_it_df[["종목명", "티커", "현재가(원)", "등락률(%)", "투자포인트"]],
            use_container_width=True,
            hide_index=True,
        )


if __name__ == "__main__":
    main()