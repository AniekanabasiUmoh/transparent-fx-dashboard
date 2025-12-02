import streamlit as st
import pandas as pd
import requests
import datetime

# --- 1. PAGE CONFIGURATION ---
st.set_page_config(
    page_title="Transparent FX",
    page_icon="💧",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# --- 2. CUSTOM CSS (The "Transparent FX" UI) ---
st.markdown("""
<style>
    /* Dark Theme Background */
    .stApp { background-color: #121212; color: white; }
    
    /* Center the Asset Selector */
    div[data-testid="stVerticalBlock"] > div:first-child {
        align-items: center;
    }
    
    /* Metrics Styling */
    div[data-testid="stMetricValue"] { font-size: 26px; color: #3498db; font-weight: bold; }
    div[data-testid="stMetricLabel"] { color: #888; }
    [data-testid="stMetric"] {
        background-color: #1e1e1e;
        border: 1px solid #333;
        border-radius: 8px;
        padding: 10px;
    }
    
    /* Table Styling */
    thead tr th {
        background-color: #3498db !important; /* Blue Header */
        color: white !important;
        font-size: 16px !important;
        text-align: center !important;
    }
    tbody tr td {
        text-align: center !important;
        vertical-align: middle !important;
    }
</style>
""", unsafe_allow_html=True)

# --- 3. THE LIGHTWEIGHT ENGINE (API) ---
# NOTE: show_spinner=False fixes the "App Error" you saw in the screenshot
@st.cache_data(ttl=3600, show_spinner=False)
def get_api_data(asset_name):
    # API Endpoint (Legacy Futures Only)
    url = "https://publicreporting.cftc.gov/resource/6dca-aqww.json"
    
    # We filter BEFORE downloading to save memory
    params = {
        "$limit": 5000,
        "$order": "report_date_as_yyyy_mm_dd DESC",
        "$where": f"market_and_exchange_names like '%{asset_name}%'"
    }
    
    # HEADERS: This fixes the "Expecting Value" error by looking like a real browser
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
        "Accept": "application/json"
    }
    
    try:
        r = requests.get(url, params=params, headers=headers, timeout=10)
        
        # Check if blocked
        if r.status_code != 200:
            return pd.DataFrame()
        
        df = pd.DataFrame(r.json())
        if df.empty: return pd.DataFrame()

        # Clean Data
        cols = ['noncomm_positions_long_all', 'noncomm_positions_short_all', 'open_interest_all']
        for c in cols:
            df[c] = pd.to_numeric(df[c], errors='coerce')
            
        df['date'] = pd.to_datetime(df['report_date_as_yyyy_mm_dd'])
        
        # MICRO KILLER: Keep largest contract per date
        df = df.loc[df.groupby('date')['open_interest_all'].idxmax()]
        
        # Calculate Metrics
        df = df.sort_values('date', ascending=True)
        df['NET POSITIONS'] = df['noncomm_positions_long_all'] - df['noncomm_positions_short_all']
        df['CHANGE LONG'] = df['noncomm_positions_long_all'].diff()
        df['CHANGE SHORT'] = df['noncomm_positions_short_all'].diff()
        df['% LONG'] = (df['noncomm_positions_long_all'] / df['open_interest_all']) * 100
        df['% SHORT'] = (df['noncomm_positions_short_all'] / df['open_interest_all']) * 100
        
        # Signal (Percentile Rank)
        df['Signal'] = df['NET POSITIONS'].rolling(52, min_periods=20).rank(pct=True) * 100
        
        # Rename for Display
        df = df.rename(columns={
            'noncomm_positions_long_all': 'LONG',
            'noncomm_positions_short_all': 'SHORT',
            'date': 'DATE'
        })
        
        return df.sort_values('DATE', ascending=False)
        
    except Exception as e:
        return pd.DataFrame()

# --- 4. THE UI ---
c1, c2, c3 = st.columns([1, 2, 1])
with c2:
    st.title("💧 Transparent FX")
    
    asset_map = {
        "GBP (British Pound)": "BRITISH POUND",
        "EUR (Euro FX)": "EURO FX",
        "CAD (Canadian Dollar)": "CANADIAN DOLLAR",
        "JPY (Japanese Yen)": "JAPANESE YEN",
        "AUD (Australian Dollar)": "AUSTRALIAN DOLLAR",
        "XAU (Gold)": "GOLD",
        "DXY (USD Index)": "USD INDEX",
        "CHF (Swiss Franc)": "SWISS FRANC",
    }
    selected_label = st.selectbox("Select Asset", list(asset_map.keys()))
    asset_search = asset_map[selected_label]

st.markdown("---")

# Main Loading Logic
# Note: The spinner is OUTSIDE the cached function to prevent errors
with st.spinner("Fetching live data..."):
    df = get_api_data(asset_search)

if not df.empty:
    latest = df.iloc[0]
    prev = df.iloc[1] if len(df) > 1 else latest
    
    # METRICS
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Net Positions", f"{latest['NET POSITIONS']:,.0f}")
    m2.metric("Weekly Change", f"{latest['NET POSITIONS'] - prev['NET POSITIONS']:,.0f}")
    
    sig = latest['Signal']
    if sig <= 10:
        m3.error(f"OVERSOLD ({sig:.0f}%)")
    elif sig >= 90:
        m3.success(f"OVERBOUGHT ({sig:.0f}%)")
    else:
        m3.info(f"NEUTRAL ({sig:.0f}%)")
        
    m4.metric("Open Interest", f"{latest['open_interest_all']:,.0f}")

    st.markdown("<br>", unsafe_allow_html=True)

    # TABLE
    view_df = df.head(15).copy()
    view_df['DATE'] = view_df['DATE'].dt.strftime('%m/%d/%Y')
    
    # Columns to show
    show_cols = ['DATE', 'LONG', 'SHORT', 'CHANGE LONG', 'CHANGE SHORT', '% LONG', '% SHORT', 'NET POSITIONS']

    styler = view_df[show_cols].style
    styler.format("{:,.0f}", subset=['LONG', 'SHORT', 'CHANGE LONG', 'CHANGE SHORT', 'NET POSITIONS'])
    styler.format("{:.1f}%", subset=['% LONG', '% SHORT'])
    
    styler.background_gradient(subset=['NET POSITIONS'], cmap='RdYlGn', vmin=-50000, vmax=50000)
    styler.background_gradient(subset=['LONG'], cmap='Greens')
    styler.background_gradient(subset=['SHORT'], cmap='Reds')
    styler.set_properties(**{'text-align': 'center'})

    st.dataframe(
        styler,
        use_container_width=True,
        height=600,
        column_config={"DATE": st.column_config.TextColumn("Date")}
    )

else:
    st.error("No data found. The CFTC API might be busy or blocking requests.")
