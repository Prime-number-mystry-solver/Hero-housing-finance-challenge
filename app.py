import os, re, io, glob, math, requests, pandas as pd, streamlit as st
from fpdf import FPDF
from datetime import datetime
from streamlit_js_eval import get_geolocation
st.set_page_config(page_title='Hero ValueIQ', page_icon='🏛', layout='wide')
DEFAULT_TOKEN = 'pk.eyJ1IjoianlvdGlqYWlzMjQ1IiwiYSI6ImNteHh2ZG93ejAxM2gzMHM4dGo4ZTZwaGIifQ.Xsin-w77COi_jkJgD6WaLQ'
CONS = {'क':'k','ख':'kh','ग':'g','घ':'gh','ङ':'ng','च':'ch','छ':'chh','ज':'j','झ':'jh','ञ':'ny','ट':'t','ठ':'th','ड':'d','ढ':'dh','ण':'n','त':'t','थ':'th','द':'d','ध':'dh','न':'n','प':'p','फ':'ph','ब':'b','भ':'bh','म':'m','य':'y','र':'r','ल':'l','व':'v','श':'sh','ष':'sh','स':'s','ह':'h','ळ':'l','क़':'q','ख़':'kh','ग़':'gh','ज़':'z','ड़':'d','ढ़':'dh','फ़':'f'}
VOWELS = {'अ':'a','आ':'a','इ':'i','ई':'i','उ':'u','ऊ':'u','ऋ':'ri','ए':'e','ऐ':'ai','ओ':'o','औ':'au'}
MATRAS = {'ा':'a','ि':'i','ी':'i','ु':'u','ू':'u','ृ':'ri','े':'e','ै':'ai','ो':'o','ौ':'au','ं':'n','ँ':'n','ः':'h','्':''}
def hi_to_en(text):
    s = str(text or '')
    out = []
    i, n = 0, len(s)
    while i < n:
        ch = s[i]
        if ch in VOWELS: out.append(VOWELS[ch]); i += 1
        elif ch in CONS:
            nxt = s[i+1] if i+1 < n else ''
            if nxt in MATRAS: out.append(CONS[ch] + MATRAS[nxt]); i += 2
            elif nxt == '़' and (ch + nxt) in CONS: out.append(CONS[ch + nxt] + 'a'); i += 2
            else: out.append(CONS[ch] + ('a' if nxt in CONS else '')); i += 1
        elif ch in MATRAS: out.append(MATRAS[ch]); i += 1
        else: out.append(ch); i += 1
    return re.sub(r'\s+', ' ', ''.join(out)).strip().title()
def clean_place(text):
    s = str(text or '')
    s = re.sub(r'(?i)\bward\s*(?:no\.?|number)?\s*[-:/]?\s*\d+\b', ' ', s)
    s = re.sub(r'वार्ड\s*(?:नं\.?|संख्या)?\s*[-:/]?\s*[\d०-९]+', ' ', s)
    return re.sub(r'\s+', ' ', s).strip(' ,-/')
def haversine_km(lat1, lon1, lat2, lon2):
    r = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp, dl = math.radians(lat2 - lat1), math.radians(lon2 - lon1)
    a = math.sin(dp/2)**2 + math.cos(p1)*math.cos(p2)*math.sin(dl/2)**2
    return 2 * r * math.atan2(math.sqrt(a), math.sqrt(1 - a))
@st.cache_data(show_spinner=False)
def geo_mapbox(query, token):
    r = requests.get('https://api.mapbox.com/search/geocode/v6/forward', params={'q': query, 'country': 'in', 'worldview': 'in', 'limit': 1, 'access_token': token}, timeout=6)
    r.raise_for_status()
    feats = r.json().get('features') or []
    if not feats: return None
    coords = feats[0].get('geometry', {}).get('coordinates') or []
    if len(coords) >= 2: return float(coords[1]), float(coords[0]), feats[0].get('properties', {}).get('full_address', query)
    return None
@st.cache_data(show_spinner=False)
def reverse_mapbox(lat, lon, token):
    try:
        r = requests.get('https://api.mapbox.com/search/geocode/v6/reverse', params={'longitude': lon, 'latitude': lat, 'country': 'in', 'worldview': 'in', 'limit': 1, 'access_token': token}, timeout=6)
        if r.ok:
            feats = r.json().get('features') or []
            if feats: return feats[0].get('properties', {}).get('full_address', f'{lat:.5f}, {lon:.5f}')
    except Exception: pass
    return f'{lat:.5f}, {lon:.5f}'
def resolve_lat_lon(mohalla, ward_area, district, token):
    m_en = hi_to_en(clean_place(mohalla))
    w_en = hi_to_en(clean_place(ward_area))
    d_en = hi_to_en(clean_place(district)) or 'Lucknow'
    candidates = []
    if m_en and w_en and m_en.lower() != w_en.lower(): candidates.append(f'{m_en}, {w_en}, {d_en}, Uttar Pradesh, India')
    if m_en: candidates.append(f'{m_en}, {d_en}, Uttar Pradesh, India')
    if w_en: candidates.append(f'{w_en}, {d_en}, Uttar Pradesh, India')
    candidates.append(f'{d_en}, Uttar Pradesh, India')
    for q in candidates:
        try:
            res = geo_mapbox(q, token.strip())
            if res: return res[0], res[1], f'Mapbox ({q}): {res[2]}'
        except Exception: pass
    return 26.8467, 80.9462, 'Fallback: Lucknow'
@st.cache_data(show_spinner=False)
def fetch_landmarks(lat, lon, token):
    found = {'metro': None, 'highway': None, 'park': None, 'market': None}
    queries = {'metro': 'metro station', 'highway': 'national highway', 'park': 'park garden', 'market': 'market mall'}
    for key, q in queries.items():
        try:
            r = requests.get('https://api.mapbox.com/search/searchbox/v1/forward', params={'q': q, 'proximity': f'{lon},{lat}', 'country': 'IN', 'limit': 1, 'access_token': token}, timeout=5)
            if r.ok:
                feats = r.json().get('features') or []
                if feats:
                    props = feats[0].get('properties', {})
                    coords = feats[0].get('geometry', {}).get('coordinates') or []
                    if len(coords) >= 2:
                        dist = haversine_km(lat, lon, float(coords[1]), float(coords[0]))
                        if dist <= 4.0:
                            found[key] = f"{props.get('name', q)} ({dist:.1f} km)"
        except Exception: pass
    return found
def get_static_map_bytes(lat, lon, token):
    url = f'https://api.mapbox.com/styles/v1/mapbox/streets-v12/static/pin-l+e11d48({lon},{lat})/{lon},{lat},14,0/700x360?access_token={token}'
    try:
        r = requests.get(url, timeout=8)
        if r.ok: return r.content
    except Exception: pass
    return None
def build_pdf(loc_en, ward_en, dist_en, lat, lon, road_opt, length, width, unit, area_sqm, base_rate, metro_pct, nh_pct, land_label, land_pct, corner, eff_rate, fmv, lm, map_bytes):
    pdf = FPDF()
    pdf.add_page()
    pdf.set_auto_page_break(auto=True, margin=12)
    pdf.set_fill_color(15, 23, 42)
    pdf.rect(0, 0, 210, 28, 'F')
    pdf.set_text_color(255, 255, 255)
    pdf.set_font('Helvetica', 'B', 16)
    pdf.set_xy(12, 7)
    pdf.cell(0, 8, 'Hero ValueIQ - Property Valuation Summary', ln=True)
    pdf.set_font('Helvetica', '', 9)
    pdf.set_x(12)
    pdf.cell(0, 6, f'Generated: {datetime.now().strftime("%d-%b-%Y %H:%M")} | IGRS Circle Rate Assessment', ln=True)
    pdf.set_text_color(15, 23, 42)
    pdf.set_y(35)
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(0, 7, '1. Location & Coordinates', ln=True)
    pdf.set_font('Helvetica', '', 10)
    pdf.cell(0, 6, f'Locality: {loc_en}' + (f', {ward_en}' if ward_en else '') + f', {dist_en}', ln=True)
    pdf.cell(0, 6, f'Coordinates: Latitude {lat:.6f} | Longitude {lon:.6f}', ln=True)
    pdf.cell(0, 6, f'Road Category: {road_opt}', ln=True)
    pdf.ln(3)
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(0, 7, '2. Area & Valuation Breakdown', ln=True)
    pdf.set_font('Helvetica', '', 10)
    rows = [
        ('Dimensions', f'{length} x {width} ({unit})'),
        ('Calculated Area', f'{area_sqm:,.2f} sqm ({area_sqm/0.092903:,.1f} sqft)'),
        ('Base Circle Rate', f'Rs. {base_rate:,.0f} / sqm'),
        ('Metro Adjustment', f'+{metro_pct}%'),
        ('Highway Adjustment', f'+{nh_pct}%'),
        ('Landscape / Frontage', f'{land_label} ({land_pct:+d}%)'),
        ('Corner / 2 Roads', '+10%' if corner else '0%'),
        ('Effective Rate', f'Rs. {eff_rate:,.0f} / sqm'),
    ]
    for k, v in rows:
        pdf.set_fill_color(241, 245, 249)
        pdf.cell(75, 7, k, border=1, fill=True)
        pdf.cell(110, 7, str(v), border=1, ln=True)
    pdf.set_font('Helvetica', 'B', 12)
    pdf.set_fill_color(219, 234, 254)
    pdf.cell(75, 9, 'Estimated Property Value', border=1, fill=True)
    pdf.cell(110, 9, f'Rs. {fmv/1e5:,.2f} Lakhs (Rs. {fmv:,.0f})', border=1, fill=True, ln=True)
    pdf.ln(3)
    pdf.set_font('Helvetica', 'B', 11)
    pdf.cell(0, 7, '3. Nearby Landmarks (within 4 km)', ln=True)
    pdf.set_font('Helvetica', '', 10)
    pdf.cell(0, 6, f"Metro: {lm['metro'] or 'None'} | Highway: {lm['highway'] or 'None'}", ln=True)
    pdf.cell(0, 6, f"Park: {lm['park'] or 'None'} | Market: {lm['market'] or 'None'}", ln=True)
    if map_bytes:
        pdf.ln(4)
        pdf.set_font('Helvetica', 'B', 11)
        pdf.cell(0, 7, '4. Location Map View', ln=True)
        tmp_img = '/tmp/val_map.png'
        with open(tmp_img, 'wb') as f: f.write(map_bytes)
        pdf.image(tmp_img, x=12, y=pdf.get_y() + 1, w=185)
    out = pdf.output()
    return bytes(out) if isinstance(out, (bytes, bytearray)) else out.encode('latin-1')
def num_val(v):
    if v is None or (isinstance(v, float) and pd.isna(v)): return None
    m = re.search(r'-?\d+(?:\.\d+)?', str(v).replace(',', ''))
    return float(m.group()) if m else None
def discover_excel_files():
    found = []
    for pat in ['/content/*.xlsx', '/content/*.xls', '/content/frontend/*.xlsx', '/content/frontend/*.xls']:
        for p in glob.glob(pat):
            if os.path.isfile(p) and not os.path.basename(p).startswith('~$') and p not in found:
                found.append(p)
    return sorted(found, key=os.path.getmtime, reverse=True)
@st.cache_data(show_spinner=False)
def parse_excel_source(source_key, up_bytes):
    if up_bytes is not None:
        xls = pd.ExcelFile(io.BytesIO(up_bytes))
    else:
        xls = pd.ExcelFile(source_key)
    sheet = 'Master_162_Localities' if 'Master_162_Localities' in xls.sheet_names else xls.sheet_names[0]
    df = pd.read_excel(xls, sheet_name=sheet).dropna(how='all').reset_index(drop=True)
    loc_col = next((c for c in df.columns if ('राजस्व ग्राम' in str(c) or 'मोहल्ले' in str(c) or any(k in str(c).lower() for k in ['loc', 'mohalla', 'mauja', 'place', 'village', 'colony']))), df.columns[1] if len(df.columns) > 1 else df.columns[0])
    ward_area_col = next((c for c in df.columns if 'सीमा' in str(c) or 'boundary' in str(c).lower()), None)
    dist_col = next((c for c in df.columns if any(k in str(c).lower() for k in ['dist', 'city', 'town', 'tehsil', 'district', 'जिला', 'तहसील'])), None)
    r1 = next((c for c in df.columns if '<9' in str(c)), None)
    r2 = next((c for c in df.columns if '9-12' in str(c)), None)
    r3 = next((c for c in df.columns if '12-18' in str(c)), None)
    r4 = next((c for c in df.columns if '>18' in str(c)), None)
    fallback_r = next((c for c in df.columns if c != loc_col and ('दर' in str(c) or any(k in str(c).lower() for k in ['rate', 'price', 'value', 'amount', 'sqm']))), None)
    base_s = df[r1 or fallback_r].apply(num_val).fillna(25000.0) if (r1 or fallback_r) else pd.Series([25000.0]*len(df))
    out = pd.DataFrame({
        'Location': df[loc_col].astype(str).str.strip(),
        'WardArea': df[ward_area_col].astype(str).str.strip() if ward_area_col else '',
        'District': df[dist_col].astype(str).str.strip() if dist_col else 'Lucknow',
        'R_lt9': base_s,
        'R_9_12': df[r2].apply(num_val).fillna(base_s) if r2 else base_s,
        'R_12_18': df[r3].apply(num_val).fillna(base_s) if r3 else base_s,
        'R_gt18': df[r4].apply(num_val).fillna(base_s) if r4 else base_s,
    })
    out = out[out['Location'].str.len() > 1].reset_index(drop=True)
    return out, sheet
if 'idx' not in st.session_state: st.session_state.idx = 0
excel_files = discover_excel_files()
c_up, c_prev, c_sel, c_next = st.columns([2.2, 0.6, 2.6, 0.6])
with c_up: up = st.file_uploader('Upload Excel', type=['xlsx', 'xls'], label_visibility='collapsed')
with st.sidebar:
    st.markdown('### Controls')
    selected_excel = None
    if up is None and excel_files:
        selected_excel = st.selectbox('Colab Excel File (Auto)', excel_files, format_func=os.path.basename)
if up is not None:
    df, active_sheet = parse_excel_source(up.name, up.getvalue())
    src_label = f'Uploaded: {up.name} ({active_sheet}, {len(df)} rows)'
elif selected_excel is not None:
    df, active_sheet = parse_excel_source(selected_excel, None)
    src_label = f'Auto-loaded: {os.path.basename(selected_excel)} ({active_sheet}, {len(df)} rows)'
else:
    df = pd.DataFrame({'Location': ['Gomti Nagar', 'Hazratganj', 'Aliganj', 'Indira Nagar'], 'WardArea': ['']*4, 'District': ['Lucknow']*4, 'R_lt9': [34000.0, 58000.0, 32000.0, 29000.0], 'R_9_12': [36000.0, 60000.0, 34000.0, 31000.0], 'R_12_18': [38000.0, 62000.0, 36000.0, 33000.0], 'R_gt18': [42000.0, 66000.0, 39000.0, 36000.0]})
    src_label = 'Sample fallback (upload .xlsx to /content/ in Colab)'
locs = df['Location'].tolist()
if st.session_state.idx >= len(locs): st.session_state.idx = 0
with c_prev:
    if st.button('◀'): st.session_state.idx = (st.session_state.idx - 1) % len(locs); st.rerun()
with c_next:
    if st.button('▶'): st.session_state.idx = (st.session_state.idx + 1) % len(locs); st.rerun()
with c_sel:
    loc = st.selectbox('Location', locs, index=st.session_state.idx, label_visibility='collapsed')
    st.session_state.idx = locs.index(loc)
row = df[df['Location'] == loc].iloc[0]
default_dist = row['District'] if row['District'] and row['District'].lower() != 'nan' else 'Lucknow'
ward_area_val = row['WardArea'] if 'WardArea' in row and row['WardArea'] and row['WardArea'].lower() != 'nan' else ''
with st.sidebar:
    st.caption(src_label)
    use_my_loc = st.toggle('📍 Use My Current Location (GPS)', value=False)
    gps_data = get_geolocation() if use_my_loc else None
    mb_token = st.text_input('Mapbox Access Token', value=os.environ.get('MAPBOX_TOKEN', DEFAULT_TOKEN), type='password')
    district = st.text_input('District / City', value=default_dist)
    road_opt = st.selectbox('Road Width (Excel Rate)', ['< 9m Road', '9m - 12m Road', '12m - 18m Road', '> 18m Road'])
    st.markdown('#### Ghar / Plot Area')
    unit = st.radio('Unit', ['Meter (m)', 'Feet (ft)'], horizontal=True)
    length = st.number_input('Length', min_value=1.0, value=15.0, step=1.0)
    width = st.number_input('Width', min_value=1.0, value=10.0, step=1.0)
    raw_area = length * width
    area_sqm = raw_area if unit == 'Meter (m)' else raw_area * 0.092903
    st.caption(f'Area: {area_sqm:,.2f} sqm ({area_sqm / 0.092903:,.1f} sqft)')
if use_my_loc and gps_data and 'coords' in gps_data:
    lat = float(gps_data['coords']['latitude']); lon = float(gps_data['coords']['longitude'])
    src_info = f'My GPS Location: {reverse_mapbox(lat, lon, mb_token)}'
else:
    lat, lon, src_info = resolve_lat_lon(loc, ward_area_val, district, mb_token)
    if use_my_loc: st.sidebar.info('Allow location permission in your browser to lock GPS.')
lm = fetch_landmarks(lat, lon, mb_token)
with st.sidebar:
    st.markdown('#### Nearby & Landscape Hike')
    has_metro = st.checkbox(f"Metro Nearby ({lm['metro'] or 'Not within 4km'})", value=bool(lm['metro']))
    metro_pct = st.slider('Metro Hike %', 0, 30, 10) if has_metro else 0
    has_nh = st.checkbox(f"National Highway ({lm['highway'] or 'Not within 4km'})", value=bool(lm['highway']))
    nh_pct = st.slider('Highway Hike %', 0, 30, 12) if has_nh else 0
    landscape = st.selectbox('Landscape / Frontage', ['Standard Residential', 'Park / Green Belt (+10%)', 'River / Lake View (+15%)', 'Commercial / Main Market (+20%)', 'Low-lying / Narrow Lane (-10%)'])
    corner = st.checkbox('Corner / 2 Roads (+10%)')
rate_map = {'< 9m Road': row['R_lt9'], '9m - 12m Road': row['R_9_12'], '12m - 18m Road': row['R_12_18'], '> 18m Road': row['R_gt18']}
base_rate = float(rate_map[road_opt])
base_val = base_rate * area_sqm
metro_add = base_val * (metro_pct / 100.0)
nh_add = base_val * (nh_pct / 100.0)
land_pct = {'Standard Residential': 0, 'Park / Green Belt (+10%)': 10, 'River / Lake View (+15%)': 15, 'Commercial / Main Market (+20%)': 20, 'Low-lying / Narrow Lane (-10%)': -10}[landscape]
land_add = base_val * (land_pct / 100.0)
corner_add = base_val * (0.10 if corner else 0.0)
total_adj_pct = metro_pct + nh_pct + land_pct + (10 if corner else 0)
eff_rate = base_rate * (1.0 + total_adj_pct / 100.0)
fmv = base_val + metro_add + nh_add + land_add + corner_add
loc_en, ward_en, dist_en = hi_to_en(clean_place(loc)), hi_to_en(clean_place(ward_area_val)), hi_to_en(clean_place(district)) or 'Lucknow'
m1, m2, m3, m4 = st.columns(4)
m1.metric('Location', 'My GPS' if (use_my_loc and gps_data and 'coords' in gps_data) else loc)
m2.metric('Area (sqm)', f'{area_sqm:,.2f}')
m3.metric('Effective Rate', f'₹{eff_rate:,.0f}/sqm', f'{total_adj_pct:+d}% vs base ₹{base_rate:,.0f}')
m4.metric('Estimated Value', f'₹{fmv/1e5:,.2f} Lakhs')
st.markdown('### What shaped the price?')
b_df = pd.DataFrame([
    {'Factor': 'Base Circle Rate (' + road_opt + ')', 'Impact (%)': 'Base', 'Impact (₹ Lakhs)': round(base_val / 1e5, 2)},
    {'Factor': 'Metro Proximity', 'Impact (%)': f'+{metro_pct}%', 'Impact (₹ Lakhs)': round(metro_add / 1e5, 2)},
    {'Factor': 'National Highway', 'Impact (%)': f'+{nh_pct}%', 'Impact (₹ Lakhs)': round(nh_add / 1e5, 2)},
    {'Factor': 'Landscape (' + landscape.split(' (')[0] + ')', 'Impact (%)': f'{land_pct:+d}%', 'Impact (₹ Lakhs)': round(land_add / 1e5, 2)},
    {'Factor': 'Corner / 2 Roads', 'Impact (%)': '+10%' if corner else '0%', 'Impact (₹ Lakhs)': round(corner_add / 1e5, 2)},
])
c_tbl, c_bar = st.columns([1.2, 1.0])
with c_tbl: st.dataframe(b_df, use_container_width=True, hide_index=True)
with c_bar: st.bar_chart(b_df.set_index('Factor')['Impact (₹ Lakhs)'], height=220, horizontal=True)
l1, l2, l3, l4 = st.columns(4)
l1.info(f"🚇 Metro: {lm['metro'] or 'None (<4km)'}")
l2.info(f"🛣️ Highway: {lm['highway'] or 'None (<4km)'}")
l3.info(f"🌳 Park: {lm['park'] or 'None (<4km)'}")
l4.info(f"🏬 Market: {lm['market'] or 'None (<4km)'}")
map_bytes = get_static_map_bytes(lat, lon, mb_token)
pdf_bytes = build_pdf(loc_en, ward_en, dist_en, lat, lon, road_opt, length, width, unit, area_sqm, base_rate, metro_pct, nh_pct, landscape, land_pct, corner, eff_rate, fmv, lm, map_bytes)
st.download_button('📄 Download Valuation Report (PDF with Map)', data=pdf_bytes, file_name=f'Valuation_{loc_en.replace(" ", "_")}.pdf', mime='application/pdf', type='primary', use_container_width=True)
st.code(f'{loc_en}, {ward_en}, {dist_en} | Lat: {lat:.6f}, Lon: {lon:.6f} | {src_info}')
st.map(pd.DataFrame({'lat': [lat], 'lon': [lon]}), zoom=14, size=80, color='#EF4444')
