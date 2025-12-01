import streamlit as st
import pandas as pd
import folium
from folium.plugins import HeatMap
from streamlit_folium import st_folium
from datetime import datetime
import numpy as np

# --- (기존 헬퍼 함수 및 설정, 세션 상태 초기화, 페이지 전환 함수는 생략) ---

# --- 헬퍼 함수 정의 (색상/크기 계산) ---
def get_color(v: float, min_v: float, max_v: float) -> str:
    """측정값 v에 따라 마커 색상을 반환합니다 (녹색→빨강)."""
    if pd.isna(v): return "#a0a0a0"
    if max_v == min_v: ratio = 0.5
    else: ratio = (v - min_v) / (max_v - min_v)

    if ratio < 0.25: return "#1a9850"
    elif ratio < 0.5: return "#a6d96a"
    elif ratio < 0.75: return "#fdae61"
    else: return "#d73027"

def get_radius(v: float, min_v: float, max_v: float) -> float:
    """측정값 v에 따라 마커 크기(반지름)를 반환합니다."""
    min_r = 4
    max_r = 15
    if max_v == min_v or pd.isna(v): return (min_r + max_r) / 2
    ratio = (v - min_v) / (max_v - min_v)
    return min_r + ratio * (max_r - min_r)
    
# --- 임시 데이터 생성 함수 ---
def create_dummy_data():
    np.random.seed(42)
    N = 100
    data = {
        "lat": 36.45 + (np.random.rand(N) - 0.5) * 0.05,
        "lon": 127.25 + (np.random.rand(N) - 0.5) * 0.05,
        "date": pd.to_datetime(pd.date_range(start='2024-01-01', end='2024-12-31', periods=N)),
        "value_RSRQ": np.random.uniform(0.1, 5.0, N),
        "value_RSRP": np.random.uniform(0.5, 3.5, N),
        "value_RSSI": np.random.uniform(0.01, 0.5, N), 
        "location_name": [f"측정소_{i+1}" for i in range(N)]
    }
    return pd.DataFrame(data)

# --- 2. 지도 페이지 함수 (데이터 입력 및 시각화 통합) ---
def map_page():
    st.title("📡 LTE-R 정보 지도 시각화")
    
    # 상단 네비게이션 (메인으로 돌아가기)
    if st.button("⬅️ 메인으로 돌아가기"):
        st.session_state.map_data = None # 데이터 초기화
        go_to_page('home')
        st.rerun()
        
    st.markdown("---")

    # [CASE 1] 데이터가 없는 경우: 업로드 화면 표시
    if st.session_state.map_data is None:
        # (기존 데이터 업로드/샘플 데이터 로직 생략 없이 유지)
        st.header("📂 데이터 불러오기")
        st.info("지도에 표시할 엑셀 데이터를 업로드하거나 샘플 데이터를 사용하세요.")
        
        col_upload, col_dummy = st.columns(2)
        
        with col_upload:
            st.markdown("##### 1. 엑셀 파일 업로드")
            uploaded_file = st.file_uploader(
                "측정값이 포함된 엑셀 파일 (.xlsx, .xls)", 
                type=["xlsx", "xls"]
            )
            
            if uploaded_file:
                try:
                    df_uploaded = pd.read_excel(uploaded_file)
                    
                    # 컬럼 이름 유연하게 처리 (한글/영어)
                    rename_dict = {}
                    if '위도' in df_uploaded.columns: rename_dict['위도'] = 'lat'
                    if '경도' in df_uploaded.columns: rename_dict['경도'] = 'lon'
                    if rename_dict: df_uploaded.rename(columns=rename_dict, inplace=True)
                    
                    # 날짜 변환 시도
                    for col in ['date', 'Date', '측정일', 'Time', 'Timestamp']:
                        if col in df_uploaded.columns:
                            df_uploaded['date'] = pd.to_datetime(df_uploaded[col], errors='coerce')
                            break
                        
                    # 필수 컬럼 확인
                    if 'lat' in df_uploaded.columns and 'lon' in df_uploaded.columns:
                        if st.button("지도 보러 가기 🚀", type="primary"):
                            st.session_state.map_data = df_uploaded
                            st.rerun()
                    else:
                        st.error("필수 컬럼('lat', 'lon' 또는 '위도', '경도')이 없습니다.")
                        
                except Exception as e:
                    st.error(f"파일 읽기 오류: {e}")

        with col_dummy:
            st.markdown("##### 2. 샘플 데이터 사용")
            st.write("데이터가 없다면 테스트용 샘플 데이터를 사용해보세요.")
            if st.button("샘플 데이터로 실행 💻"):
                st.session_state.map_data = create_dummy_data()
                st.rerun()
        
        return 

    # [CASE 2] 데이터가 있는 경우: 지도 및 필터 표시

    # 데이터 초기화 버튼 (새 파일 업로드 용)
    if st.button("🔄 다른 파일 업로드하기"):
        st.session_state.map_data = None
        st.rerun()

    df_data = st.session_state.map_data
    
    # --- 사이드바 필터링 ---
    with st.sidebar:
        st.header("🔍 검색 및 필터링")
        lat_col, lon_col, date_col = "lat", "lon", "date"
        location_name_col = "location_name" if "location_name" in df_data.columns else None
        date_col_exists = date_col in df_data.columns

        st.subheader("측정값 컬럼")
        value_cols_map = {
            "RSRQ (품질 지수)": "value_RSRQ",
            "RSRP (dBm)": "value_RSRP",
            "RSSI (dBm)": "value_RSSI",
        }
        # 데이터에 존재하는 컬럼만 필터링
        available_values = {k: v for k, v in value_cols_map.items() if v in df_data.columns}
        
        if available_values:
            selected_value_key = st.selectbox("표시할 데이터", list(available_values.keys()))
            current_value_col = available_values[selected_value_key]
        else:
            st.error("표시할 측정값 컬럼(RSRQ, RSRP, RSSI)이 없습니다.")
            return

        # 날짜 필터
        start_date, end_date = None, None
        if date_col_exists:
            st.subheader("📅 기간")
            valid_dates = df_data.dropna(subset=[date_col])[date_col].dt.date.unique()
            if len(valid_dates) > 0:
                min_d, max_d = valid_dates.min(), valid_dates.max()
                start_date = st.date_input("시작", min_d, min_value=min_d, max_value=max_d)
                end_date = st.date_input("종료", max_d, min_value=min_d, max_value=max_d)

        # 필터 적용
        filtered_df = df_data.copy()
        if date_col_exists and start_date and end_date:
            filtered_df = filtered_df[
                (filtered_df[date_col].dt.date >= start_date) & 
                (filtered_df[date_col].dt.date <= end_date)
            ]
        filtered_df.dropna(subset=[lat_col, lon_col, current_value_col], inplace=True)
        
        st.metric("검색 결과", f"{len(filtered_df):,} 건")

    # --- 지도 시각화 ---
    if filtered_df.empty:
        st.warning("조건에 맞는 데이터가 없습니다.")
        return

    center_lat = filtered_df[lat_col].mean()
    center_lon = filtered_df[lon_col].mean()
    
    col_vis, col_map_opt = st.columns([1, 2])
    with col_vis:
        vis_mode = st.radio("시각화 모드", ("히트맵", "마커"), horizontal=True)
    with col_map_opt:
        zoom = st.slider("확대 레벨", 5, 17, 13) # 최대 17로 제한

    m = folium.Map(location=[center_lat, center_lon], zoom_start=zoom, tiles="CartoDB Positron", control_scale=True)
    
    min_v = filtered_df[current_value_col].min()
    max_v = filtered_df[current_value_col].max()

    # 값의 25%, 75% 경계값을 계산 (범례를 위해 미리 계산)
    v_25 = min_v + (max_v - min_v) * 0.25
    v_75 = min_v + (max_v - min_v) * 0.75
    unit_label = "dBm" if "dBm" in selected_value_key else "지수"
    
    if vis_mode == "히트맵":
        heat_data = filtered_df[[lat_col, lon_col, current_value_col]].values.tolist()
        HeatMap(heat_data, radius=25, blur=20, max_val=max_v, 
                gradient={0.0: '#1a9850', 0.5: '#fdae61', 1.0: '#d73027'}).add_to(m)
    else:
        for _, row in filtered_df.iterrows():
            date_str = row[date_col].strftime('%Y-%m-%d') if date_col_exists and pd.notna(row[date_col]) else "-"
            popup_html = f"""
            <div style='font-size:12px'>
                <b>값:</b> {row[current_value_col]:.2f} {unit_label}<br>
                <b>날짜:</b> {date_str}
            </div>
            """
            folium.CircleMarker(
                location=[row[lat_col], row[lon_col]],
                radius=get_radius(row[current_value_col], min_v, max_v),
                color=get_color(row[current_value_col], min_v, max_v),
                fill=True, fill_opacity=0.7, popup=folium.Popup(popup_html, max_width=200)
            ).add_to(m)

    st_folium(m, width=None, height=500)
    
    # -----------------------------------------------------------
    ## 📥 데이터 다운로드 기능 추가
    
    # 1. DataFrame을 CSV 문자열로 변환하는 함수
    @st.cache_data
    def convert_df_to_csv(df):
        # 인덱스를 제외하고, 인코딩을 'utf-8-sig'로 설정해 한글 깨짐 방지
        return df.to_csv(index=False, encoding='utf-8-sig')

    csv_data = convert_df_to_csv(filtered_df)
    file_name = f"LTE-R_Data_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv"
    
    st.download_button(
        label="⬇️ 현재 필터링된 데이터 다운로드 (CSV)",
        data=csv_data,
        file_name=file_name,
        mime="text/csv",
        help="날짜와 측정값 필터가 적용된 데이터를 CSV 파일로 다운로드합니다."
    )
    # -----------------------------------------------------------
    
    # ====================================================================
    # 🌟 Python 및 Streamlit Markdown만을 사용하여 범례 출력 🌟
    # ====================================================================
    st.markdown("---")
    st.subheader("📈 시각화 범례")
    
    # 측정값 범위 정보
    st.markdown(f"**측정값 범위 ({selected_value_key.split('(')[0].strip()}):**")
    st.write(f"최소: **{min_v:.4f} {unit_label}** / 최대: **{max_v:.4f} {unit_label}**")
    st.markdown("---")
    
    # 색상 및 크기 기준
    st.markdown("**색상 및 크기 기준 (낮은 값 → 높은 값)**")
    
    # 범례 항목 리스트 (Markdown에서 LaTeX를 직접 렌더링하기 어려워 일반 기호 사용)
    st.markdown(f"""
- <span style='color: #1a9850; font-size: 1.2em;'>●</span> **낮음 (0~25%)**: 양호 (≤ **{v_25:.4f}** {unit_label})
- <span style='color: #a6d96a; font-size: 1.2em;'>●</span> **중간-낮음 (25~50%)**
- <span style='color: #fdae61; font-size: 1.2em;'>●</span> **중간-높음 (50~75%)**
- <span style='color: #d73027; font-size: 1.2em;'>●</span> **매우 높음 (75~100%)**: 주의 (≥ **{v_75:.4f}** {unit_label})
    """, unsafe_allow_html=True)
    
    st.subheader("상세 데이터")
    st.dataframe(filtered_df.head(50), use_container_width=True)


# --- 1. 메인 페이지 함수 (생략 없이 유지) ---
def home_page():
    # 기존 HTML 스타일링 대신 Python으로 간소화하거나, 그대로 유지하여 시각적 일관성을 유지합니다.
    # (여기서는 시각적 일관성을 위해 HTML 스타일 블록은 유지했습니다.)
    st.markdown("""
    <style>
    .kca-title { color: #004c99; font-weight: 800; font-size: 3rem; }
    .kca-subtitle { color: #333; font-weight: 300; font-size: 3rem; }
    .main-header { text-align: center; margin-top: 80px; margin-bottom: 60px; }
    .menu-btn button { 
        height: 150px; 
        font-size: 24px !important; 
        border-radius: 15px; 
        border: 1px solid #ddd; 
        box-shadow: 0 4px 6px rgba(0,0,0,0.1); 
        transition: all 0.3s ease;
    }
    .menu-btn button:hover {
        border-color: #004c99;
        color: #004c99;
        background-color: #f0f7ff;
        transform: translateY(-5px);
    }
    .menu-btn p { font-size: 20px; font-weight: bold; }
    </style>
    """, unsafe_allow_html=True)
    
    # 헤더 및 슬로건
    st.markdown("<div class='main-header'>", unsafe_allow_html=True)
    st.image("https://placehold.co/120x50/004c99/ffffff?text=KCA", width=100)
    st.markdown("<br><span class='kca-title'>KCA </span> <span class='kca-subtitle'> LTE-R 안전 정보</span>", unsafe_allow_html=True)
    st.markdown("<h3 style='color:#666; margin-top:20px;'>국민이 안심하고 생활할 수 있는 환경을 조성합니다.</h3>", unsafe_allow_html=True)
    st.markdown("</div>", unsafe_allow_html=True)

    # 주요 서비스 메뉴 3개 (데이터 입력창 없음)
    col1, col2, col3 = st.columns([1, 1, 1])
    
    with col1:
        st.markdown("<div class='menu-btn'>", unsafe_allow_html=True)
        if st.button("🛰️ LTE-R 정보지도\n\n(바로가기)", use_container_width=True):
            go_to_page('map')
            st.rerun()
        st.markdown("</div>", unsafe_allow_html=True)
        
    with col2:
        st.markdown("<div class='menu-btn'>", unsafe_allow_html=True)
        st.button("📈 데이터 요약\n\n(준비중)", use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)
        
    with col3:
        st.markdown("<div class='menu-btn'>", unsafe_allow_html=True)
        st.button("📢 공지사항\n\n(준비중)", use_container_width=True)
        st.markdown("</div>", unsafe_allow_html=True)

    st.markdown("---")

# --- 앱 실행 로직 ---
if 'page' not in st.session_state:
    st.session_state.page = 'home'
if 'map_data' not in st.session_state:
    st.session_state.map_data = None
    
# 페이지 전환 함수
def go_to_page(page_name):
    st.session_state.page = page_name
    
if st.session_state.page == 'home':
    home_page()
elif st.session_state.page == 'map':
    map_page()