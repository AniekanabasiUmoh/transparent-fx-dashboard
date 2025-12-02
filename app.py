import streamlit as st
import pandas as pd
import requests
import zipfile
import io
import time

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

# --- 3. THE ENGINE (Pure Data Logic) ---
@st.cache_data(ttl=3600, show_spinner=False)
def load_all_cftc_data():
    """Downloads and processes the raw CFTC files. No UI elements inside."""
    years = [2024, 2025]
    all_data = []
    headers = {"User-Agent": "Mozilla/5.0"}
    
    for year in years:
        url = f"https://www.cftc.gov/files/dea/history/dea_fut_xls_{year}.zip"
        try:
            r = requests.get(url, headers=headers, timeout=60)
            if r.status_code == 200:
                z = zipfile.ZipFile(io.BytesIO(r.content))
                file_name = z.namelist()[0]
                df = pd.read_excel(z.open(file_name))
                all_data.append(df)
        except:
            continue # Skip if fail, try next year

    if not all_data: return pd.DataFrame()
    return pd.concat(all_data)

def normalize_columns(df):
    df.columns = df.columns.str.strip()
    
    # Smart Search for Columns
    date_col = next((c for c in df.columns if "Date" in c and "YYYY" in c), None)
    if not date_col: date_col = next((c for c in df.columns if "Date" in c), None)
    
    long_col = next((c for c in df.columns if "NonComm" in c and "Long" in c), None)
    short_col = next((c for c in df.columns if "NonComm" in c and "Short" in c), None)
    oi_col = next((c for c in df.columns if "Open" in c and "Interest" in c), None)
    market_col = next((c for c in df.columns if "Market" in c and "Exchange" in c), None)

    rename_map = {}
    if date_col: rename_map[date_col] = 'date'
    if market_col: rename_map[market_col] = 'market'
    if long_col: rename_map[long_col] = 'long'
    if short_col: rename_map[short_col] = 'short'
    if oi_col: rename_map[oi_col] = 'oi'
    
    return df.rename(columns=rename_map)

def process_asset(df, asset_name):
    if df.empty: return pd.DataFrame()
    df = normalize_columns(df)
    
    # Filter
    df = df[df['market'].str.contains(asset_name, case=False, na=False)].copy()
    if df.empty: return pd.DataFrame()

    # Clean & Sort
    df['date'] = pd.to_datetime(df['date'])
    df = df.sort_values('date', ascending=True)

    # Clean Numbers
    for c in ['long', 'short', 'oi']:
        df[c] = pd.to_numeric(df[c], errors='coerce')

    # Micro Killer
    df = df.loc[df.groupby('date')['oi'].idxmax()]

    # Calculate Metrics
    df['NET POSITIONS'] = df['long'] - df['short']
    df['CHANGE LONG'] = df['long'].diff()
    df['CHANGE SHORT'] = df['short'].diff()
    df['% LONG'] = (df['long'] / df['oi']) * 100
    df['% SHORT'] = (df['short'] / df['oi']) * 100
    df['Signal'] = df['NET POSITIONS'].rolling(52, min_periods=20).rank(pct=True) * 100
    
    # Rename
    df = df.rename(columns={'long': 'LONG', 'short': 'SHORT', 'date': 'DATE'})
    
    return df.sort_values('DATE', ascending=False)

# --- 4. THE UI ---

# Header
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
try:
    # We use st.spinner OUTSIDE the cached function
    with st.spinner("Downloading latest COT data from CFTC... (This takes 10s)"):
        full_data = load_all_cftc_data()
        
    df = process_asset(full_data, asset_search)

    if not df.empty:
        latest = df.iloc[0]
        
        # A. METRICS
        m1, m2, m3, m4 = st.columns(4)
        m1.metric("Net Positions", f"{latest['NET POSITIONS']:,.0f}")
        m2.metric("Weekly Change", f"{latest['NET POSITIONS'] - df.iloc[1]['NET POSITIONS']:,.0f}")
        
        sig = latest['Signal']
        if sig <= 10:
            m3.error(f"OVERSOLD ({sig:.0f}%)")
        elif sig >= 90:
            m3.success(f"OVERBOUGHT ({sig:.0f}%)")
        else:
            m3.info(f"NEUTRAL ({sig:.0f}%)")
            
        m4.metric("Open Interest", f"{latest['oi']:,.0f}")

        st.markdown("<br>", unsafe_allow_html=True)

        # B. THE TABLE
        display_cols = ['DATE', 'LONG', 'SHORT', 'CHANGE LONG', 'CHANGE SHORT', '% LONG', '% SHORT', 'NET POSITIONS']
        table_df = df.head(15)[display_cols].copy()
        table_df['DATE'] = table_df['DATE'].dt.strftime('%m/%d/%Y')

        # Styles
        styler = table_df.style
        styler.format("{:,.0f}", subset=['LONG', 'SHORT', 'CHANGE LONG', 'CHANGE SHORT', 'NET POSITIONS'])
        styler.format("{:.1f}%", subset=['% LONG', '% SHORT'])
        
        # Heatmap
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
        st.info("Waiting for data... If this takes too long, refresh.")

except Exception as e:
    st.error(f"App Error: {e}")
