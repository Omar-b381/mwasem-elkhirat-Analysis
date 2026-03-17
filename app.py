import pandas as pd
import streamlit as st
import os
import datetime
from dotenv import load_dotenv
from supabase import create_client, Client

# --- 1. إعدادات الصفحة ---
def set_page_config():
    st.set_page_config(
        page_title="تحليل بيانات مواسم الخيرات",
        page_icon=":bar_chart:",
        layout="wide",
        initial_sidebar_state="expanded",
    )
    # إخفاء الفوتر الافتراضي الخاص بـ Streamlit
    st.markdown("<style> footer {visibility: hidden;} </style>", unsafe_allow_html=True)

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
    
    # الحل السحري لمشكلة المنطقة الزمنية: تحويل التاريخ وإزالة الـ Timezone
    if not df_invoices.empty:
        df_invoices['invoice_date'] = pd.to_datetime(df_invoices['invoice_date']).dt.tz_localize(None)
    
    return df_invoices, df_items

# تحميل البيانات الأصلية وأخذ نسخة للعمل عليها
df_inv_original, df_items_original = get_data()

# التأكد من وجود بيانات قبل إكمال الكود لتجنب الأخطاء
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
st.sidebar.header("تصفية البيانات")
st.sidebar.image("logo.png", use_container_width=True)
st.sidebar.markdown("""
<div style="text-align: center; background-color: #f8f9fa; padding: 15px; border-radius: 10px; margin-bottom: 20px;">
    <h5 style="color: #2c3e50; margin-bottom: 5px;">إحدى شركات السويفي للاستثمار المتكامل</h5>
    <h6 style="color: #7f8c8d; margin-top: 0; margin-bottom: 15px;">El Sewify Integrated Investment</h6>
    <p style="color: #555555; font-size: 13px; line-height: 1.6; margin: 0;">
        تأسست شركة مواسم الخيرات لتصبح رائدة فى مجال المنتجات الغذائية الطبيعية بمنهج علمي وفقاً للتحاليل المعملية بالمراكز المتخصصة.
    </p>
</div>
""", unsafe_allow_html=True)
# حساب أقدم وأحدث تاريخ للاستخدام كقيم افتراضية
min_date = df_inv['invoice_date'].min().date()
max_date = df_inv['invoice_date'].max().date()

# استخدام Form لمنع التحديث التلقائي
with st.sidebar.form("filter_form"):
    
    selected_dates = st.date_input(
        "اختر فترة التاريخ",
        value=(min_date, max_date),
        min_value=min_date,
        max_value=max_date
    )
    
    status_list = df_inv_original['status'].dropna().unique().tolist()
    selected_status = st.selectbox("اختر حالة الفاتورة", options=["الكل"] + status_list)

    months_list = df_inv_original['invoice_date'].dt.month_name().unique().tolist()
    selected_month = st.selectbox("اختر الشهر", options=["الكل"] + months_list)

    products_list = df_items_original['product_name'].dropna().unique().tolist()
    selected_product = st.selectbox("اختر المنتج", options=["الكل"] + products_list)

    # زر تطبيق الفلتر الخاص بالفورم
    submit_btn = st.form_submit_button("تطبيق التصفية")

# زر مسح التصفية (خارج الفورم ليعمل بشكل مستقل)
clear_btn = st.sidebar.button("مسح التصفية / عرض كل البيانات")

# --- 6. منطق الأزرار ---
if clear_btn:
    st.session_state.filtered_data = False
    st.rerun()

if submit_btn:
    # التأكد من أن المستخدم اختار تاريخ بداية ونهاية (تجنباً للأخطاء إذا اختار يوماً واحداً ولم يكمل)
    if isinstance(selected_dates, tuple) and len(selected_dates) == 2:
        st.session_state.filtered_data = True
        st.session_state.selected_dates = selected_dates
        st.session_state.selected_status = selected_status
        st.session_state.selected_month = selected_month
        st.session_state.selected_product = selected_product
    else:
        st.sidebar.error("يرجى اختيار تاريخ بداية وتاريخ نهاية.")
        st.session_state.filtered_data = False

# --- 7. محتوى الصفحة الرئيسي وتطبيق التصفية ---
st.title("تحليل بيانات مواسم الخيرات")

if st.session_state.filtered_data:
    # 1. فلترة التاريخ
    start_date, end_date = st.session_state.selected_dates
    start_dt = pd.to_datetime(start_date)
    # إضافة يوم لتاريخ النهاية لضمان شمول مبيعات اليوم الأخير بالكامل
    end_dt = pd.to_datetime(end_date) + pd.Timedelta(days=1, seconds=-1)
    
    df_inv = df_inv[(df_inv['invoice_date'] >= start_dt) & (df_inv['invoice_date'] <= end_dt)]
        
    # 2. فلترة الحالة
    if st.session_state.selected_status != "الكل":
        df_inv = df_inv[df_inv['status'] == st.session_state.selected_status]
        
    # 3. فلترة الشهر
    if st.session_state.selected_month != "الكل":
        df_inv = df_inv[df_inv['invoice_date'].dt.month_name() == st.session_state.selected_month]
    
    # 4. فلترة المنتج
    if st.session_state.selected_product != "الكل":
        df_items = df_items[df_items['product_name'] == st.session_state.selected_product]
        valid_invoices = df_items['invoice_id'].unique()
        df_inv = df_inv[df_inv['invoice_id'].isin(valid_invoices)]
        
    # مزامنة العناصر مع الفواتير المتبقية
    df_items = df_items[df_items['invoice_id'].isin(df_inv['invoice_id'])]
        
    st.success(f"نتيجة التصفية: {len(df_inv)} فاتورة و {len(df_items)} عنصر مبيع")

# --- 8. عرض المؤشرات (Metrics) ---
col1, col2, col3, col4 = st.columns(4)

with col1:
    st.metric("إجمالي الفواتير", f"{len(df_inv):,}",border=True)
    
with col2:
    st.metric("إجمالي المبيعات", f"{df_inv['sub_total'].sum():,.2f} ج.م",border=True)

with col3:
    st.metric("إجمالي الخصومات", f"{df_inv['discount_amount'].sum():,.2f} ج.م",border=True)
    
with col4:
    # لتجنب قسمة على صفر إذا كانت البيانات فارغة بعد الفلترة
    avg_invoice = df_inv['sub_total'].mean() if not df_inv.empty else 0
    st.metric("متوسط الفاتورة", f"{avg_invoice:,.2f} ج.م",border=True)

st.divider()

# --- 9. الرسوم البيانية ---
chart_col1, chart_col2 = st.columns(2)

with chart_col1:
    st.subheader("المبيعات اليومية")
    if not df_inv.empty:
        df_daily = df_inv.groupby(df_inv['invoice_date'].dt.date)['sub_total'].sum().reset_index()
        df_daily['invoice_date'] = pd.to_datetime(df_daily['invoice_date'])
        df_daily = df_daily.set_index('invoice_date').sort_index()
        st.line_chart(df_daily)
    else:
        st.info("لا توجد بيانات لعرض المبيعات اليومية.")

with chart_col2:
    st.subheader("أكثر 10 منتجات مبيعًا")
    if not df_items.empty:
        df_top_products = df_items.groupby('product_name')['sub_total'].sum().reset_index()
        df_top_products = df_top_products.sort_values(by='sub_total', ascending=False).head(10)
        df_top_products = df_top_products.set_index('product_name')
        st.bar_chart(df_top_products)
    else:
        st.info("لا توجد بيانات لعرض المنتجات.")
        
chart_col3, chart_col4 = st.columns(2)

with chart_col3:
    st.subheader("المبيعات الشهرية")
    if not df_inv.empty:
        df_monthly = df_inv.groupby(df_inv['invoice_date'].dt.to_period("M"))['sub_total'].sum().reset_index()
        # تحويل الفترة إلى صيغة نصية عشان Streamlit تقرأها بشكل صحيح كـ Index
        df_monthly['invoice_date'] = df_monthly['invoice_date'].astype(str)
        df_monthly = df_monthly.set_index('invoice_date')
        st.area_chart(df_monthly)
    else:
        st.info("لا توجد بيانات لعرض المبيعات الشهرية.")
        
with chart_col4:
    st.subheader("توزيع حالات الفواتير")
    if not df_inv.empty:
        df_status = df_inv['status'].value_counts().reset_index()
        df_status.columns = ['status', 'count']
        df_status = df_status.set_index('status')
        st.bar_chart(df_status)
    else:
        st.info("لا توجد بيانات لعرض حالات الفواتير.")