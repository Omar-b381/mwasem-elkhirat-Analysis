import pandas as pd
import streamlit as st
import os
import datetime
import plotly.express as px
from dotenv import load_dotenv
from supabase import create_client, Client

# --- 1. إعدادات الصفحة والتصميم (CSS) ---
def set_page_config():
    st.set_page_config(
        page_title="تحليل بيانات مواسم الخيرات",
        page_icon=":seedling:", 
        layout="wide",
        initial_sidebar_state="expanded",
    )
    
    custom_css = """
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Tajawal:wght@400;500;700&display=swap');
        
        * {
            font-family: 'Tajawal', sans-serif !important;
        }
        
        footer {visibility: hidden;}
        
        .stApp {
            background-image: radial-gradient(circle at 50% 0%, #FFFFFF 0%, #F4F9F5 100%);
        }
        
        h1, h2, h3 {
            color: #1A5235 !important; 
        }
        
        [data-testid="stMetric"] {
            background-color: #FFFFFF;
            border: 1px solid #E1E8E3;
            border-radius: 15px !important;
            padding: 20px !important;
            box-shadow: 0 4px 10px rgba(0, 0, 0, 0.04) !important;
            transition: transform 0.3s ease, box-shadow 0.3s ease, border-color 0.3s ease !important;
        }
        
        [data-testid="stMetric"]:hover {
            transform: translateY(-5px);
            box-shadow: 0 8px 15px rgba(39, 174, 96, 0.15) !important;
            border-color: #27AE60 !important;
        }

        [data-testid="stMetricValue"] {
            color: #27AE60 !important; 
        }
    </style>
    """
    st.markdown(custom_css, unsafe_allow_html=True)

set_page_config()

# --- 2. الاتصال بقاعدة البيانات ---
load_dotenv()
url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")

if not url or not key:
    st.error("تأكد من وجود متغيرات البيئة SUPABASE_URL و SUPABASE_KEY في ملف .env")
    st.stop()

supabase: Client = create_client(url, key)

# --- 3. جلب البيانات ---
@st.cache_data(ttl=600)
def get_data():
    inv_res = supabase.table("invoices").select("invoice_id","invoice_date","sub_total","discount_amount","status").execute()
    item_res = supabase.table("invoice_items").select("invoice_id","product_name","quantity","variant_name","sub_total").execute()
    
    df_invoices = pd.DataFrame(inv_res.data)
    df_items = pd.DataFrame(item_res.data)
    
    if not df_invoices.empty:
        df_invoices['invoice_date'] = pd.to_datetime(df_invoices['invoice_date']).dt.tz_localize(None)
    
    return df_invoices, df_items

df_inv_original, df_items_original = get_data()

if df_inv_original.empty or df_items_original.empty:
    st.warning("لا توجد بيانات حالياً في قاعدة البيانات.")
    st.stop()

df_inv = df_inv_original.copy()
df_items = df_items_original.copy()

# --- 4. إدارة حالة التصفية (Session State) ---
if "filtered_data" not in st.session_state:
    st.session_state.filtered_data = False
    st.session_state.selected_dates = None
    st.session_state.selected_status = "الكل"
    st.session_state.selected_month = "الكل"
    st.session_state.selected_product = "الكل"

# --- 5. شريط التصفية (السايدبار) ---
st.sidebar.image("logo.png", use_container_width=True)

st.sidebar.markdown("""
<div style="text-align: center; background: linear-gradient(135deg, #ffffff 0%, #f4f9f5 100%); padding: 15px; border-radius: 12px; border: 1px solid #e1e8e3; margin-bottom: 25px; box-shadow: 0 2px 5px rgba(0,0,0,0.02);">
    <h5 style="color: #1A5235; margin-bottom: 5px; font-weight: bold;">إحدى شركات السويفي للاستثمار المتكامل</h5>
    <h6 style="color: #27AE60; margin-top: 0; margin-bottom: 15px; font-size: 12px;">El Sewify Integrated Investment</h6>
    <p style="color: #546E7A; font-size: 13px; line-height: 1.6; margin: 0;">
        تأسست شركة مواسم الخيرات لتصبح رائدة فى مجال المنتجات الغذائية الطبيعية بمنهج علمي وفقاً للتحاليل المعملية بالمراكز المتخصصة.
    </p>
</div>
""", unsafe_allow_html=True)

st.sidebar.header("تصفية البيانات 🔎")

min_date = df_inv['invoice_date'].min().date()
max_date = df_inv['invoice_date'].max().date()

with st.sidebar.form("filter_form"):
    selected_dates = st.date_input("اختر فترة التاريخ", value=(min_date, max_date), min_value=min_date, max_value=max_date)
    status_list = df_inv_original['status'].dropna().unique().tolist()
    selected_status = st.selectbox("اختر حالة الفاتورة", options=["الكل"] + status_list)
    months_list = df_inv_original['invoice_date'].dt.month_name().unique().tolist()
    selected_month = st.selectbox("اختر الشهر", options=["الكل"] + months_list)
    products_list = df_items_original['product_name'].dropna().unique().tolist()
    selected_product = st.selectbox("اختر المنتج", options=["الكل"] + products_list)
    submit_btn = st.form_submit_button("تطبيق التصفية ✔️")

clear_btn = st.sidebar.button("مسح التصفية 🔄", use_container_width=True)

# --- 6. منطق الأزرار ---
if clear_btn:
    st.session_state.filtered_data = False
    st.rerun()

if submit_btn:
    if isinstance(selected_dates, tuple) and len(selected_dates) == 2:
        st.session_state.filtered_data = True
        st.session_state.selected_dates = selected_dates
        st.session_state.selected_status = selected_status
        st.session_state.selected_month = selected_month
        st.session_state.selected_product = selected_product
    else:
        st.sidebar.error("يرجى اختيار تاريخ بداية وتاريخ نهاية.")
        st.session_state.filtered_data = False

# --- 7. محتوى الصفحة الرئيسي ---
st.title("📊 تحليل بيانات مواسم الخيرات")

if st.session_state.filtered_data:
    start_date, end_date = st.session_state.selected_dates
    start_dt = pd.to_datetime(start_date)
    end_dt = pd.to_datetime(end_date) + pd.Timedelta(days=1, seconds=-1)
    
    df_inv = df_inv[(df_inv['invoice_date'] >= start_dt) & (df_inv['invoice_date'] <= end_dt)]
    if st.session_state.selected_status != "الكل":
        df_inv = df_inv[df_inv['status'] == st.session_state.selected_status]
    if st.session_state.selected_month != "الكل":
        df_inv = df_inv[df_inv['invoice_date'].dt.month_name() == st.session_state.selected_month]
    if st.session_state.selected_product != "الكل":
        df_items = df_items[df_items['product_name'] == st.session_state.selected_product]
        valid_invoices = df_items['invoice_id'].unique()
        df_inv = df_inv[df_inv['invoice_id'].isin(valid_invoices)]
        
    df_items = df_items[df_items['invoice_id'].isin(df_inv['invoice_id'])]
    st.success(f"✨ نتيجة التصفية: {len(df_inv)} فاتورة و {len(df_items)} عنصر مبيع")

# --- 8. عرض المؤشرات (Metrics) ---
st.write("") 
col1, col2, col3, col4 = st.columns(4)

# ملحوظة: شلت `border=True` عشان الـ CSS اللي فوق بيعمل نفس شكل الكارت وعلشان نتجنب أي مشكلة مع إصدارات Streamlit الأقدم
with col1:
    st.metric("🧾 إجمالي الفواتير", f"{len(df_inv):,}")
with col2:
    st.metric("💰 إجمالي المبيعات", f"{df_inv['sub_total'].sum():,.2f} ج.م")
with col3:
    st.metric("📉 إجمالي الخصومات", f"{df_inv['discount_amount'].sum():,.2f} ج.م")
with col4:
    avg_invoice = df_inv['sub_total'].mean() if not df_inv.empty else 0
    st.metric("⚖️ متوسط الفاتورة", f"{avg_invoice:,.2f} ج.م")

st.divider()

# --- 9. إعدادات التصميم العامة لرسوم Plotly (المعدلة لحل الخطأ) ---
plotly_layout = dict(
    font=dict(family='Tajawal', color='#2C3E50'),
    plot_bgcolor='rgba(0,0,0,0)',
    paper_bgcolor='rgba(0,0,0,0)',
    xaxis=dict(
        tickfont=dict(size=14, color='#1A5235'), 
        title=dict(font=dict(size=16, color='#1A5235')) # التعديل هنا
    ),
    yaxis=dict(
        tickfont=dict(size=12), 
        title=dict(font=dict(size=14)) # والتعديل هنا أيضاً
    ),
    margin=dict(l=20, r=20, t=40, b=20)
)

# --- 10. الرسوم البيانية المحدثة (Plotly) ---
chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    st.subheader("📈 المبيعات اليومية")
    if not df_inv.empty:
        df_daily = df_inv.groupby(df_inv['invoice_date'].dt.date)['sub_total'].sum().reset_index()
        df_daily['invoice_date'] = pd.to_datetime(df_daily['invoice_date'])
        df_daily = df_daily.sort_values('invoice_date')
        
        fig1 = px.line(df_daily, x='invoice_date', y='sub_total', labels={'invoice_date': 'التاريخ', 'sub_total': 'إجمالي المبيعات'})
        fig1.update_layout(**plotly_layout)
        fig1.update_traces(line_color='#27AE60', line_width=4)
        st.plotly_chart(fig1, use_container_width=True)
    else:
        st.info("لا توجد بيانات لعرض المبيعات اليومية.")

with chart_col2:
    st.subheader("📦 أكثر 10 منتجات مبيعًا")
    if not df_items.empty:
        df_top_products = df_items.groupby('product_name')['sub_total'].sum().reset_index()
        df_top_products = df_top_products.sort_values(by='sub_total', ascending=False).head(10)
        
        fig2 = px.bar(df_top_products, x='product_name', y='sub_total', text_auto='.2s', labels={'product_name': 'المنتج', 'sub_total': 'المبيعات'})
        fig2.update_layout(**plotly_layout)
        fig2.update_traces(marker_color='#27AE60', textposition='outside')
        st.plotly_chart(fig2, use_container_width=True)
    else:
        st.info("لا توجد بيانات لعرض المنتجات.")
        
chart_col3, chart_col4 = st.columns(2)

with chart_col3:
    st.subheader("📅 المبيعات الشهرية")
    if not df_inv.empty:
        df_monthly = df_inv.groupby(df_inv['invoice_date'].dt.to_period("M"))['sub_total'].sum().reset_index()
        df_monthly['invoice_date'] = df_monthly['invoice_date'].astype(str)
        
        fig3 = px.area(df_monthly, x='invoice_date', y='sub_total', labels={'invoice_date': 'الشهر', 'sub_total': 'المبيعات'})
        fig3.update_layout(**plotly_layout)
        fig3.update_traces(line_color='#1A5235', fillcolor='rgba(39, 174, 96, 0.4)')
        st.plotly_chart(fig3, use_container_width=True)
    else:
        st.info("لا توجد بيانات لعرض المبيعات الشهرية.")
        
with chart_col4:
    st.subheader("📊 توزيع حالات الفواتير")
    if not df_inv.empty:
        df_status = df_inv['status'].value_counts().reset_index()
        df_status.columns = ['status', 'count']
        
        fig4 = px.bar(df_status, x='status', y='count', text_auto=True, color='status', labels={'status': 'حالة الفاتورة', 'count': 'العدد'})
        fig4.update_layout(**plotly_layout, showlegend=False)
        st.plotly_chart(fig4, use_container_width=True)
    else:
        st.info("لا توجد بيانات لعرض حالات الفواتير.")