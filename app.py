import pandas as pd
import streamlit as st
import os
import datetime
import re
import numpy as np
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
    inv_res = supabase.table("invoices").select("*").execute()
    item_res = supabase.table("invoice_items").select("invoice_id","product_name","quantity","variant_name","sub_total").execute()
    
    df_invoices = pd.DataFrame(inv_res.data)
    df_items = pd.DataFrame(item_res.data)
    
    if not df_invoices.empty:
        df_invoices['invoice_date'] = pd.to_datetime(df_invoices['invoice_date']).dt.tz_localize(None)
    
    return df_invoices, df_items


def detect_customer_column(df):
    candidate_columns = [
        "customer_id",
        "customer_name",
        "customer",
        "client_id",
        "client_name",
        "buyer_id",
        "buyer_name",
        "account_id",
        "account_name",
        "customer_code",
        "customer_no",
        "party_name",
    ]

    normalized_columns = {column.lower(): column for column in df.columns}
    for candidate in candidate_columns:
        if candidate in normalized_columns:
            return normalized_columns[candidate]

    for column in df.columns:
        normalized = column.lower().replace(" ", "_")
        if "customer" in normalized or "client" in normalized or "buyer" in normalized:
            return column

    return None


def detect_customer_identity_columns(df):
    candidate_groups = {
        "name": ["customer_name", "customer", "client_name", "client", "buyer_name", "buyer", "name"],
        "phone": ["customer_phone", "phone", "mobile", "mobile_number", "phone_number", "tel", "telephone"],
        "email": ["customer_email", "email", "mail", "e-mail"],
    }

    normalized_columns = {column.lower(): column for column in df.columns}
    matched_columns = {}

    for key, candidates in candidate_groups.items():
        for candidate in candidates:
            if candidate in normalized_columns:
                matched_columns[key] = normalized_columns[candidate]
                break

        if key not in matched_columns:
            for column in df.columns:
                normalized = column.lower().replace(" ", "_")
                if key in normalized:
                    matched_columns[key] = column
                    break

    return matched_columns


def normalize_identity_value(value):
    if pd.isna(value):
        return ""

    normalized_value = str(value).strip().lower()
    normalized_value = normalized_value.replace(" ", "")
    normalized_value = normalized_value.replace("-", "")
    normalized_value = normalized_value.replace("_", "")
    normalized_value = normalized_value.replace(".", "")
    normalized_value = normalized_value.replace("/", "")
    return normalized_value


def extract_package_size(value):
    if pd.isna(value):
        return "غير محدد"

    text_value = str(value).strip()
    size_match = re.search(r"\b\d+(?:\.\d+)?\s*(?:g|kg|ml|l|oz|lb)\b", text_value, flags=re.IGNORECASE)
    if size_match:
        return size_match.group(0).replace(" ", "").lower()

    compact_match = re.search(r"\b\d+(?:\.\d+)?(?:g|kg|ml|l|oz|lb)\b", text_value, flags=re.IGNORECASE)
    if compact_match:
        return compact_match.group(0).lower()

    return text_value


def build_product_sales_analysis(df_inv, df_items):
    if df_inv.empty or df_items.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    start_date = pd.Timestamp("2026-01-01")
    end_date = pd.Timestamp("2026-04-30 23:59:59")

    analysis_invoices = df_inv[(df_inv["invoice_date"] >= start_date) & (df_inv["invoice_date"] <= end_date)][
        ["invoice_id", "invoice_date"]
    ].copy()
    if analysis_invoices.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    merged_sales = df_items.merge(analysis_invoices, on="invoice_id", how="inner")
    if merged_sales.empty:
        return pd.DataFrame(), pd.DataFrame(), pd.DataFrame()

    merged_sales = merged_sales.copy()
    merged_sales["package_size"] = merged_sales["variant_name"].apply(extract_package_size)
    merged_sales["month"] = merged_sales["invoice_date"].dt.to_period("M").astype(str)
    merged_sales["unit_price"] = merged_sales.apply(
        lambda row: row["sub_total"] / row["quantity"] if row["quantity"] not in [0, None] else 0,
        axis=1,
    )

    monthly_summary = merged_sales.groupby(["month", "product_name", "package_size"]).agg(
        quantity_sold=("quantity", "sum"),
        revenue=("sub_total", "sum"),
        line_count=("invoice_id", "count"),
    ).reset_index()
    monthly_summary["average_unit_price"] = monthly_summary.apply(
        lambda row: row["revenue"] / row["quantity_sold"] if row["quantity_sold"] else 0,
        axis=1,
    )

    product_summary = merged_sales.groupby(["product_name", "package_size"]).agg(
        quantity_sold=("quantity", "sum"),
        revenue=("sub_total", "sum"),
        orders=("invoice_id", "nunique"),
    ).reset_index()
    product_summary["average_unit_price"] = product_summary.apply(
        lambda row: row["revenue"] / row["quantity_sold"] if row["quantity_sold"] else 0,
        axis=1,
    )

    return merged_sales, monthly_summary, product_summary


def score_rfm_dimension(series, higher_is_better=True):
    if series.empty:
        return pd.Series(dtype=int)

    quantile_count = min(5, max(1, series.nunique()))
    if quantile_count == 1:
        return pd.Series([3] * len(series), index=series.index, dtype=int)

    ranked = series.rank(method="first")
    try:
        buckets = pd.qcut(ranked, q=quantile_count, labels=False, duplicates="drop")
    except ValueError:
        return pd.Series([3] * len(series), index=series.index, dtype=int)

    scores = buckets.astype(int) + 1
    if not higher_is_better:
        scores = quantile_count - scores + 1

    if quantile_count < 5:
        scores = np.rint((scores - 1) * 4 / (quantile_count - 1) + 1)

    return pd.Series(scores, index=series.index).astype(int).clip(1, 5)


def assign_rfm_segment(recency_score, frequency_score, monetary_score):
    if recency_score >= 4 and frequency_score >= 4 and monetary_score >= 4:
        return "الأبطال"
    if recency_score >= 4 and frequency_score >= 3:
        return "العملاء الأوفياء"
    if recency_score >= 4 and monetary_score >= 4:
        return "المنفقون الكبار"
    if recency_score >= 4 and frequency_score <= 2:
        return "العملاء الجدد"
    if recency_score <= 2 and frequency_score >= 4 and monetary_score >= 3:
        return "لا يمكن خسارتهم"
    if recency_score <= 2 and frequency_score >= 3:
        return "معرضون للخطر"
    if recency_score <= 2 and frequency_score <= 2:
        return "العملاء الخاملون"
    return "بحاجة إلى اهتمام"


def build_rfm_analysis(df):
    identity_columns = detect_customer_identity_columns(df)
    if not identity_columns:
        return None, None

    required_columns = ["invoice_id", "invoice_date", "sub_total"] + list(identity_columns.values())
    available_columns = [column for column in required_columns if column in df.columns]
    if len(available_columns) < 4:
        return None, None

    rfm_source = df[available_columns].dropna(subset=["invoice_id", "invoice_date"]).copy()
    if rfm_source.empty:
        return pd.DataFrame(), None

    name_column = identity_columns.get("name")
    phone_column = identity_columns.get("phone")
    email_column = identity_columns.get("email")

    if not any([name_column, phone_column, email_column]):
        return None, None

    identity_parts = []
    for label, column_name in [("name", name_column), ("phone", phone_column), ("email", email_column)]:
        if column_name and column_name in rfm_source.columns:
            identity_parts.append(rfm_source[column_name].map(normalize_identity_value).rename(label))

    if not identity_parts:
        return None, None

    identity_frame = pd.concat(identity_parts, axis=1)
    identity_frame = identity_frame.fillna("")

    rfm_source["customer_key"] = identity_frame.apply(
        lambda row: "|".join([value for value in row.tolist() if value]),
        axis=1,
    )
    rfm_source = rfm_source[rfm_source["customer_key"].str.len() > 0].copy()
    if rfm_source.empty:
        return pd.DataFrame(), None

    rfm_source["customer_label"] = rfm_source["customer_key"]
    if name_column and name_column in rfm_source.columns:
        rfm_source["customer_label"] = rfm_source[name_column].fillna(rfm_source["customer_label"])

    customer_column = "customer_label"

    reference_date = rfm_source["invoice_date"].max() + pd.Timedelta(days=1)
    rfm = rfm_source.groupby("customer_key").agg(
        customer_label=("customer_label", "first"),
        recency=("invoice_date", lambda values: (reference_date - values.max()).days),
        frequency=("invoice_id", "nunique"),
        monetary=("sub_total", "sum"),
    ).reset_index()

    rfm["recency_score"] = score_rfm_dimension(rfm["recency"], higher_is_better=False)
    rfm["frequency_score"] = score_rfm_dimension(rfm["frequency"], higher_is_better=True)
    rfm["monetary_score"] = score_rfm_dimension(rfm["monetary"], higher_is_better=True)
    rfm["segment"] = rfm.apply(
        lambda row: assign_rfm_segment(row["recency_score"], row["frequency_score"], row["monetary_score"]),
        axis=1,
    )

    return rfm, customer_column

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

analysis_tab, rfm_tab, product_tab = st.tabs(["📊 التحليلات العامة", "👥 RFM العملاء", "🛍️ تحليل المنتجات 2026"])

with analysis_tab:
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

with rfm_tab:
    st.subheader("👥 تحليل RFM لتقسيم العملاء")
    rfm_df, customer_column = build_rfm_analysis(df_inv)

    if customer_column is None:
        st.warning("لم يتم العثور على عمود خاص بالعميل داخل جدول الفواتير. أضف عموداً مثل customer_id أو customer_name لتفعيل تحليل RFM.")
    elif rfm_df is None or rfm_df.empty:
        st.info("لا توجد بيانات كافية لبناء تحليل RFM بعد الفلاتر الحالية.")
    else:
        segment_summary = rfm_df.groupby('segment').agg(
            customers=('customer_key', 'nunique'),
            orders=('frequency', 'sum'),
            revenue=('monetary', 'sum'),
        ).reset_index()
        segment_summary['avg_order_value'] = segment_summary['revenue'] / segment_summary['orders']
        segment_summary = segment_summary.sort_values(by='revenue', ascending=False)

        metric_col1, metric_col2, metric_col3 = st.columns(3)
        with metric_col1:
            st.metric("👤 عدد العملاء", f"{len(rfm_df):,}")
        with metric_col2:
            st.metric("🧾 عدد الطلبات", f"{rfm_df['frequency'].sum():,}")
        with metric_col3:
            st.metric("💵 متوسط قيمة الطلب", f"{(rfm_df['monetary'].sum() / rfm_df['frequency'].sum()):,.2f} ج.م")

        st.markdown("#### تصفية العملاء حسب الشريحة")
        available_segments = ["الكل"] + sorted(rfm_df['segment'].dropna().unique().tolist())
        selected_segment = st.selectbox("اختر الشريحة", options=available_segments)

        filtered_customers = rfm_df.copy()
        if selected_segment != "الكل":
            filtered_customers = filtered_customers[filtered_customers['segment'] == selected_segment]

        filtered_customers = filtered_customers.copy()
        filtered_customers['avg_order_value'] = filtered_customers['monetary'] / filtered_customers['frequency']
        filtered_customers = filtered_customers.rename(columns={
            'customer_label': 'customer_name',
            'recency': 'days_since_last_purchase',
            'frequency': 'total_purchases',
            'monetary': 'total_spent',
            'segment': 'category',
        })
        filtered_customers = filtered_customers[[
            'customer_name',
            'category',
            'days_since_last_purchase',
            'total_purchases',
            'total_spent',
            'avg_order_value',
        ]].sort_values(by=['category', 'total_spent'], ascending=[True, False])

        if filtered_customers.empty:
            st.info("لا توجد عملاء ضمن الشريحة المحددة.")
        else:
            st.dataframe(
                filtered_customers,
                use_container_width=True,
                hide_index=True,
            )

        rfm_chart_col1, rfm_chart_col2 = st.columns(2)

        with rfm_chart_col1:
            st.markdown("#### توزيع العملاء حسب الشريحة")
            fig_rfm_count = px.bar(
                segment_summary,
                x='customers',
                y='segment',
                orientation='h',
                text='customers',
                labels={'segment': 'الشريحة', 'customers': 'عدد العملاء'},
            )
            fig_rfm_count.update_layout(**plotly_layout, showlegend=False)
            fig_rfm_count.update_traces(marker_color='#1A5235', textposition='outside')
            st.plotly_chart(fig_rfm_count, use_container_width=True)

        with rfm_chart_col2:
            st.markdown("#### متوسط قيمة الطلب لكل شريحة")
            fig_rfm_aov = px.bar(
                segment_summary.sort_values(by='avg_order_value', ascending=True),
                x='avg_order_value',
                y='segment',
                orientation='h',
                text_auto='.2s',
                labels={'segment': 'الشريحة', 'avg_order_value': 'متوسط قيمة الطلب'},
            )
            fig_rfm_aov.update_layout(**plotly_layout, showlegend=False)
            fig_rfm_aov.update_traces(marker_color='#27AE60', textposition='outside')
            st.plotly_chart(fig_rfm_aov, use_container_width=True)

        st.markdown("#### ملخص الشرائح")
        display_summary = segment_summary[['segment', 'customers', 'orders', 'revenue', 'avg_order_value']].copy()
        display_summary.columns = ['الشريحة', 'عدد العملاء', 'عدد الطلبات', 'إجمالي الإيراد', 'متوسط قيمة الطلب']
        st.dataframe(display_summary, use_container_width=True, hide_index=True)

with product_tab:
    st.subheader("🛍️ تحليل مبيعات المنتجات من يناير إلى أبريل 2026")
    st.caption("يتم تحليل المبيعات خلال الفترة 2026-01-01 إلى 2026-04-30 مع إمكانية التصفية حسب المنتج وحجم العبوة.")

    product_sales_df, monthly_summary, product_summary = build_product_sales_analysis(df_inv_original, df_items_original)

    if product_sales_df.empty:
        st.info("لا توجد بيانات مبيعات خلال الأشهر الأربعة الأولى من 2026.")
    else:
        available_products = ["الكل"] + sorted(product_sales_df["product_name"].dropna().unique().tolist())
        selected_product_name = st.selectbox("اختر المنتج", options=available_products)

        filtered_product_sales = product_sales_df.copy()
        if selected_product_name != "الكل":
            filtered_product_sales = filtered_product_sales[filtered_product_sales["product_name"] == selected_product_name]

        available_sizes = ["الكل"] + sorted(filtered_product_sales["package_size"].dropna().unique().tolist())
        selected_package_size = st.selectbox("اختر حجم العبوة", options=available_sizes)

        if selected_package_size != "الكل":
            filtered_product_sales = filtered_product_sales[filtered_product_sales["package_size"] == selected_package_size]

        if filtered_product_sales.empty:
            st.warning("لا توجد نتائج مطابقة للفلاتر الحالية.")
        else:
            total_quantity = filtered_product_sales["quantity"].sum()
            total_revenue = filtered_product_sales["sub_total"].sum()
            total_orders = filtered_product_sales["invoice_id"].nunique()
            avg_unit_price = total_revenue / total_quantity if total_quantity else 0

            metric_a, metric_b, metric_c, metric_d = st.columns(4)
            with metric_a:
                st.metric("📦 إجمالي الكمية", f"{total_quantity:,.0f}")
            with metric_b:
                st.metric("💰 إجمالي المبيعات", f"{total_revenue:,.2f} ج.م")
            with metric_c:
                st.metric("🧾 عدد الطلبات", f"{total_orders:,}")
            with metric_d:
                st.metric("⚖️ متوسط سعر الوحدة", f"{avg_unit_price:,.2f} ج.م")

            monthly_filtered = filtered_product_sales.groupby(filtered_product_sales["invoice_date"].dt.to_period("M")).agg(
                quantity_sold=("quantity", "sum"),
                revenue=("sub_total", "sum"),
            ).reset_index()
            monthly_filtered["month"] = monthly_filtered["invoice_date"].astype(str)

            chart_a, chart_b = st.columns(2)

            with chart_a:
                st.markdown("#### المبيعات الشهرية للمنتج")
                fig_product_monthly = px.line(
                    monthly_filtered,
                    x="month",
                    y="revenue",
                    markers=True,
                    labels={"month": "الشهر", "revenue": "إجمالي المبيعات"},
                )
                fig_product_monthly.update_layout(**plotly_layout)
                fig_product_monthly.update_traces(line_color="#27AE60", line_width=4)
                st.plotly_chart(fig_product_monthly, use_container_width=True)

            with chart_b:
                st.markdown("#### الكمية المباعة شهريًا")
                fig_product_qty = px.bar(
                    monthly_filtered,
                    x="month",
                    y="quantity_sold",
                    text_auto=True,
                    labels={"month": "الشهر", "quantity_sold": "الكمية"},
                )
                fig_product_qty.update_layout(**plotly_layout, showlegend=False)
                fig_product_qty.update_traces(marker_color="#1A5235")
                st.plotly_chart(fig_product_qty, use_container_width=True)

            st.markdown("#### تفاصيل المنتج/العبوة")
            detail_summary = filtered_product_sales.groupby(["product_name", "package_size", "month"]).agg(
                quantity_sold=("quantity", "sum"),
                revenue=("sub_total", "sum"),
                orders=("invoice_id", "nunique"),
            ).reset_index()
            detail_summary["average_unit_price"] = detail_summary.apply(
                lambda row: row["revenue"] / row["quantity_sold"] if row["quantity_sold"] else 0,
                axis=1,
            )
            detail_summary = detail_summary.sort_values(by=["revenue", "quantity_sold"], ascending=[False, False])
            detail_summary.columns = ["المنتج", "حجم العبوة", "الشهر", "الكمية المباعة", "إجمالي المبيعات", "عدد الطلبات", "متوسط سعر الوحدة"]
            st.dataframe(detail_summary, use_container_width=True, hide_index=True)

            st.markdown("#### إجمالي المنتج حسب العبوة")
            package_summary = filtered_product_sales.groupby(["product_name", "package_size"]).agg(
                quantity_sold=("quantity", "sum"),
                revenue=("sub_total", "sum"),
                orders=("invoice_id", "nunique"),
            ).reset_index()
            package_summary["average_unit_price"] = package_summary.apply(
                lambda row: row["revenue"] / row["quantity_sold"] if row["quantity_sold"] else 0,
                axis=1,
            )
            package_summary = package_summary.sort_values(by="revenue", ascending=False)
            package_summary.columns = ["المنتج", "حجم العبوة", "الكمية المباعة", "إجمالي المبيعات", "عدد الطلبات", "متوسط سعر الوحدة"]
            st.dataframe(package_summary, use_container_width=True, hide_index=True)