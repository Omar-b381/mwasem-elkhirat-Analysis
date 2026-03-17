import pandas as pd
import matplotlib.pyplot as plt
import seaborn as sns
import streamlit as st

import os
from dotenv import load_dotenv
from supabase import create_client, Client
import plotly.express as px


# Load environment variables from .env file
load_dotenv()

def set_page_config():
    st.set_page_config(
        page_title="تحليل بيانات مواسم الخيرات",
        page_icon=":bar_chart:",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    st.markdown("<style> footer {visibility: hidden;} </style>", unsafe_allow_html=True)
set_page_config()

url = os.getenv("SUPABASE_URL")
key = os.getenv("SUPABASE_KEY")

if not url or not key:
    st.error("تأكد من وجود متغيرات البيئة SUPABASE_URL و SUPABASE_KEY في ملف .env")
    st.stop()


supabase: Client = create_client(url, key)

@st.cache_data(ttl=600)

def get_data():
    
    inv_res = supabase.table("invoices").select("invoice_id","invoice_date","sub_total","discount_amount","status").execute()
    item_res = supabase.table("invoice_items").select("invoice_id","product_name","quantity","variant_name","sub_total").execute()
    
    df_invoices = pd.DataFrame(inv_res.data)
    df_items = pd.DataFrame(item_res.data)
    
    df_invoices['invoice_date'] = pd.to_datetime(df_invoices['invoice_date'])
    
    return df_invoices, df_items

df_inv, df_items = get_data()

if "filtered_data" not in st.session_state:
    st.session_state.filtered_data = False
    
def apply_filters():
    st.session_state.filtered_data = True
    
st.sidebar.header("تصفية البيانات")
status = df_inv['status'].unique().tolist()
selected_status = st.sidebar.selectbox("اختر حالة الفاتورة", options=["الكل"] + status)

months = df_inv['invoice_date'].dt.month_name().unique().tolist()
selected_month = st.sidebar.selectbox("اختر الشهر", options=["الكل"] + months)

products = df_items['product_name'].unique().tolist()
selected_product = st.sidebar.selectbox("اختر المنتج", options=["الكل"] + products)

st.sidebar.button("تطبيق التصفية", on_click=apply_filters)


# Main Page Content
st.title("تحليل بيانات مواسم الخيرات")

if st.session_state.filtered_data:
    
    if selected_status != "الكل":
        df_inv = df_inv[df_inv['status'] == selected_status]
        
    if selected_month != "الكل":
        df_inv = df_inv[df_inv['invoice_date'].dt.month_name() == selected_month]
    
    if selected_product != "الكل":
        df_items = df_items[df_items['product_name'] == selected_product]
        valid_invoices = df_items['invoice_id'].unique()
        df_inv = df_inv[df_inv['invoice_id'].isin(valid_invoices)]
        
    df_items = df_items[df_items['invoice_id'].isin(df_inv['invoice_id'])]
        
    st.success(f"عدد البيانات بعد التصفية: {len(df_inv)} فواتير و {len(df_items)} عناصر")
    
    col1, col2, col3, col4 = st.columns(4)
    
    with col1:
        st.metric("إجمالي الفواتير", len(df_inv),border=True)
        
    with col2:
        st.metric("إجمالي المبيعات", f"{df_inv['sub_total'].sum():,.2f} ج.م",border=True)
    
    with col3:
        st.metric("إجمالي الخصومات", f"{df_inv['discount_amount'].sum():,.2f} ج.م",border=True)
        
    with col4:
        st.metric("متوسط الفاتورة", f"{df_inv['sub_total'].mean():,.2f} ج.م",border=True)

        
    st.divider()
    
    
    
    chart_col1, chart_col2 = st.columns(2)
    
    with chart_col1:
        df_daily = df_inv.groupby(df_inv['invoice_date'].dt.date)['sub_total'].sum().reset_index()

        df_daily = df_daily.set_index('invoice_date')
        
        st.subheader("المبيعات اليومية")

        st.line_chart(df_daily)
        

        

    with chart_col2:
        df_top_products = df_items.groupby('product_name')['sub_total'].sum().reset_index().sort_values(by='sub_total', ascending=False).head(10)
        df_top_products = df_top_products.set_index('product_name')
        st.subheader("أكثر 10 منتجات مبيعًا")
        st.bar_chart(df_top_products)
        
        
    chart_col3, chart_col4 = st.columns(2)
    
    with chart_col3:
        df_monthly = df_inv.groupby(df_inv['invoice_date'].dt.month_name())['sub_total'].sum().reset_index()
        df_monthly = df_monthly.set_index('invoice_date')
        st.subheader("المبيعات الشهرية")
        st.area_chart(df_monthly)
        

        

        
    
    

