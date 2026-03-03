import streamlit as st
import pandas as pd
import folium
import streamlit.components.v1 as components
import geopandas as gpd
import random

# --- SİSTEM HAFIZASI ---
if 'node_levels' not in st.session_state:
    st.session_state.node_levels = {}

def get_region_name(lat, lon):
    if lat > 55.345 and lon > 10.330: return "Sanderum Şebekesi"
    elif lat > 55.350 and lon < 10.280: return "Ravnebjerg Ana Hattı"
    elif 55.330 < lat < 55.350 and lon < 10.280: return "Brændekilde Hattı"
    elif lat < 55.315: return "Borreby Güney Hattı"
    else: return "Bellinge Merkez"

# --- DİNAMİK ALTYAPI VERİSİ SİMÜLATÖRÜ ---
def get_node_metadata(node_id):
    random.seed(node_id) 
    diameter = random.choice([200, 250, 300, 400, 500, 600, 800])
    material = random.choice(["Beton", "PVC", "HDPE", "O-Şekilli Beton", "Kil"])
    depth = round(random.uniform(1.5, 6.5), 1)
    flow_rate = round(random.uniform(0.3, 2.5), 2)
    return diameter, material, depth, flow_rate

# --- SAYFA AYARLARI VE CSS ---
st.set_page_config(layout="wide", page_title="Akıllı Şebeke Dijital İkiz Paneli")

# GELİŞTİRİLMİŞ, OKUNAKLI VE TEMAYA DUYARLI CSS
st.markdown("""
    <style>
    /* Metrik Kartları (Açık ve Koyu Temaya Otomatik Uyum Sağlar) */
    div[data-testid="metric-container"] {
        background-color: rgba(128, 128, 128, 0.05);
        border: 1px solid rgba(128, 128, 128, 0.2);
        padding: 15px;
        border-radius: 8px;
        box-shadow: 0 2px 4px rgba(0,0,0,0.05);
        transition: transform 0.2s ease, box-shadow 0.2s ease;
    }
    div[data-testid="metric-container"]:hover {
        transform: translateY(-2px);
        box-shadow: 0 4px 8px rgba(0,0,0,0.1);
    }
    
    /* Risk ve Uyarı Kutuları (Soft UI / Pastel Tasarım) */
    .risk-box { 
        padding: 12px 15px; 
        margin-bottom: 12px; 
        border-radius: 6px; 
        font-weight: 600; 
        font-size: 14px; 
        box-shadow: 0 1px 3px rgba(0,0,0,0.1); 
    }
    
    /* Pastel Kırmızı (Kritik) */
    .risk-red { 
        background-color: #fee2e2 !important; 
        color: #991b1b !important; 
        border-left: 5px solid #dc2626 !important; 
    }
    /* Pastel Turuncu (Uyarı) */
    .risk-orange { 
        background-color: #ffedd5 !important; 
        color: #9a3412 !important; 
        border-left: 5px solid #ea580c !important; 
    }
    /* Pastel Sarı (Bilgi) */
    .risk-yellow { 
        background-color: #fef9c3 !important; 
        color: #854d0e !important; 
        border-left: 5px solid #eab308 !important; 
    }
    
    /* Adres Metni Stili */
    .risk-address {
        font-size: 12px;
        font-weight: 400;
        opacity: 0.85;
        margin-top: 4px;
        display: block;
    }
    </style>
    """, unsafe_allow_html=True)

st.title("Akıllı Kanalizasyon Şebekesi İzleme ve Karar Destek Sistemi")
st.caption("Lokasyon: Bellinge, Odense | Mod: Canlı Veri Simülasyonu (Tüm Topoloji Aktif)")

# --- SHAPEFILE OKUMA ---
@st.cache_data
def load_network_data():
    nodes_dict = {}
    links = []
    
    try:
        gdf_nodes = gpd.read_file("Manholes.shp")
        if gdf_nodes.crs is None: gdf_nodes.set_crs(epsg=25832, inplace=True) 
        gdf_nodes = gdf_nodes.to_crs(epsg=4326) 
        name_col = 'NodeName' if 'NodeName' in gdf_nodes.columns else 'MUID' if 'MUID' in gdf_nodes.columns else None
        
        for index, row in gdf_nodes.iterrows():
            if row.geometry is None: continue
            node_id = str(row[name_col]) if name_col and pd.notna(row[name_col]) else f"Node_{index}"
            nodes_dict[node_id] = {"lat": row.geometry.y, "lon": row.geometry.x}
    except Exception as e:
        pass

    try:
        gdf_links = gpd.read_file("Links.shp")
        if gdf_links.crs is None: gdf_links.set_crs(epsg=25832, inplace=True)
        gdf_links = gdf_links.to_crs(epsg=4326)
        
        for index, row in gdf_links.iterrows():
            if row.geometry is None: continue
            if row.geometry.geom_type == 'LineString':
                links.append([(coord[1], coord[0]) for coord in row.geometry.coords])
            elif row.geometry.geom_type == 'MultiLineString':
                for line in row.geometry.geoms:
                    links.append([(coord[1], coord[0]) for coord in line.coords])
    except Exception as e:
        pass

    return nodes_dict, links

network_nodes, network_links = load_network_data()

# --- SOL PANEL ---
with st.sidebar:
    st.header("Sistem Kontrol Paneli")
    
    if network_nodes:
        node_ids = list(network_nodes.keys())
        target_node = st.selectbox("İncelenecek Sensör (Node ID):", node_ids)
    else:
        target_node = "Veri Bekleniyor"
        
    if target_node not in st.session_state.node_levels:
        st.session_state.node_levels[target_node] = 20
        
    input_level = st.number_input("Manuel Doluluk Oranı Girişi (%)", min_value=0, max_value=100, value=st.session_state.node_levels.get(target_node, 20), step=1)
    st.session_state.node_levels[target_node] = input_level
    
    st.write("---")
    if st.button("Tüm Şebekeyi Sıfırla (Nominal)"):
        st.session_state.node_levels = {}
        st.rerun()

# --- ANA PANEL ---
col1, col2 = st.columns([2.5, 1.5])

with col1:
    st.subheader("Bellinge Dijital İkiz Haritası")
    
    if network_nodes or network_links:
        if network_nodes:
            first_key = list(network_nodes.keys())[0]
            center_lat, center_lon = network_nodes[first_key]["lat"], network_nodes[first_key]["lon"]
        else:
            center_lat, center_lon = network_links[0][0][0], network_links[0][0][1]
            
        m = folium.Map(location=[center_lat, center_lon], zoom_start=14, tiles="CartoDB positron")
        
        for link_coords in network_links:
            folium.PolyLine(locations=link_coords, color="#34495e", weight=1.2, opacity=0.5).add_to(m)

        for nid, data in network_nodes.items():
            val = st.session_state.node_levels.get(nid, 20)
            
            if val > 90: m_color, r_size, fill_op = "#e74c3c", 7, 1.0
            elif val > 70: m_color, r_size, fill_op = "#f39c12", 6, 0.9
            elif val > 60: m_color, r_size, fill_op = "#f1c40f", 5, 0.8
            else: m_color, r_size, fill_op = "#2ecc71", 2.5, 0.5
                
            folium.CircleMarker(
                location=[data["lat"], data["lon"]],
                radius=r_size,
                color=m_color,
                fill=True,
                fill_opacity=fill_op,
                tooltip=f"<b>ID: {nid}</b><br>Doluluk: %{val}",
                z_index_offset=1000 if val > 60 else 0
            ).add_to(m)
            
        components.html(m._repr_html_(), height=650)
    else:
        st.warning("Haritayı oluşturmak için Shapefile dosyaları gereklidir.")

with col2:
    st.subheader("Sensör ve Altyapı Metrikleri")
    
    diameter, material, depth, flow_rate = get_node_metadata(target_node)
    
    col_m1, col_m2 = st.columns(2)
    trend = "+5%" if input_level > 60 else "-2%"
    col_m1.metric("Sensör Doluluk Oranı", f"%{input_level}", delta=f"{trend} (1 Saatte)", delta_color="inverse")
    
    current_flow = round(flow_rate * 0.2, 2) if input_level > 80 else flow_rate
    flow_status = "Kritik Yavaşlama" if input_level > 80 else "Normal Akış"
    col_m2.metric("Sensör Akış Hızı", f"{current_flow} m/s", delta=flow_status, delta_color="off")
    
    st.write("---")
    st.markdown("**(CBS) Statik Altyapı Bilgileri**")
    
    col_m3, col_m4, col_m5 = st.columns(3)
    col_m3.metric("Boru Çapı", f"Ø {diameter} mm")
    col_m4.metric("Rögar Derinliği", f"{depth} m")
    col_m5.metric("Materyal Tipi", f"{material}")

    st.write("---")
    st.write("**Aktif Risk ve Tıkanıklık Raporu**")
    
    risky_nodes = [(nid, val) for nid, val in st.session_state.node_levels.items() if val > 60]
    risky_nodes.sort(key=lambda x: x[1], reverse=True)
    
    if risky_nodes:
        for nid, val in risky_nodes:
            lat, lon = network_nodes[nid]["lat"], network_nodes[nid]["lon"]
            address = get_region_name(lat, lon)
            
            if val > 90: css_class, icon_text = "risk-red", "KRİTİK"
            elif val > 70: css_class, icon_text = "risk-orange", "UYARI"
            else: css_class, icon_text = "risk-yellow", "BİLGİ"
                
            # Yenilenmiş daha şık HTML yapısı
            st.markdown(f"""
            <div class='risk-box {css_class}'>
                {icon_text} | %{val} Doluluk - {nid}
                <span class='risk-address'>📍 Bölge: {address}</span>
            </div>
            """, unsafe_allow_html=True)
    else:
        st.success("Şebekede kapasite aşımı veya tıkanıklık tespiti yoktur. Sistem nominal akışta.")