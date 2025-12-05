import streamlit as st
import pandas as pd
import numpy as np
import matplotlib.pyplot as plt
import plotly.express as px  # NEW: Import Plotly for interactive graphs
import plotly.graph_objects as go  # NEW: Import Plotly Graph Objects

# ----------------------------------------------------
# 0. הגדרות CSS/HTML לשיפור נראות KPIs
# ----------------------------------------------------
KPI_CARD_STYLE = """
<style>
/* CSS מוטבע: צל, גבול עדין, וצבעי טקסט ל-KPIs */
div[data-testid="stMetric"] {{
    background-color: #FFFFFF;
    border: 1px solid #E6EBF1;
    border-radius: 8px;
    padding: 10px;
    box-shadow: 2px 2px 8px rgba(0, 0, 0, 0.05); 
    overflow: hidden;
}}
.st-emotion-cache-1r65h42 {{ /* כותרות KPI */
    font-size: 14px; 
    font-weight: 500;
}}
.red-text {{ color: #E74C3C !important; }}
.green-text {{ color: #2ECC71 !important; }}
.blue-text {{ color: #00AEEF !important; }}
</style>
"""
st.markdown(KPI_CARD_STYLE, unsafe_allow_html=True)


# ----------------------------------------------------
# 1. פונקציית הליבה לחישוב (FP&A Logic) - ללא שינוי
# ----------------------------------------------------

def run_budget_model(drivers, scenario_name, churn_rate, multiplier):
    A_CHURN_ANNUAL = churn_rate
    START_MONTHS = 12
    MONTHLY_CHURN_RATE = 1 - (1 - A_CHURN_ANNUAL) ** (1 / START_MONTHS)

    df = pd.DataFrame({'Month Index': range(1, START_MONTHS + 1)})

    df.loc[0, 'Customers Start'] = drivers['A_CUSTOMERS_START']
    df.loc[0, 'Employees Start'] = drivers['A_EMPLOYEES_START']

    initial_cash_balance = drivers['A_CASH_START']

    def get_quarterly_value(i, driver_list):
        quarter_index = i // 3
        return driver_list[quarter_index]

    for i in range(START_MONTHS):

        base_new_customers = get_quarterly_value(i, drivers['A_NEW_CUSTOMERS_MONTHLY_Q'])
        A_NEW_CUSTOMERS_MONTHLY = base_new_customers * multiplier
        A_S_M_SPEND = get_quarterly_value(i, drivers['A_S_M_SPEND_Q'])

        if i > 0:
            df.loc[i, 'Customers Start'] = df.loc[i - 1, 'Customers End']
            df.loc[i, 'Employees Start'] = df.loc[i - 1, 'Employees End']
            df.loc[i, 'Cumulative Cash'] = df.loc[i - 1, 'Cumulative Cash']
        else:
            df.loc[i, 'Cumulative Cash'] = initial_cash_balance

        df.loc[i, 'Customers Lost'] = np.floor(df.loc[i, 'Customers Start'] * MONTHLY_CHURN_RATE)
        df.loc[i, 'Customers End'] = df.loc[i, 'Customers Start'] - df.loc[
            i, 'Customers Lost'] + A_NEW_CUSTOMERS_MONTHLY
        df.loc[i, 'MRR'] = df.loc[i, 'Customers End'] * drivers['A_ARPPU']

        df.loc[i, 'Employees End'] = df.loc[i, 'Employees Start'] + drivers['A_HIRING_MONTHLY']
        df.loc[i, 'Avg Salary'] = drivers['A_AVG_SALARY_START'] * (1 + drivers['A_SALARY_INCREASE_ANNUAL']) ** (
                    i // START_MONTHS)
        df.loc[i, 'Total Salary Cost'] = df.loc[i, 'Employees End'] * drivers['A_AVG_SALARY_START']

        total_opex = df.loc[i, 'Total Salary Cost'] + drivers['A_GNA_SPEND'] + A_S_M_SPEND
        df.loc[i, 'Total OpEx'] = total_opex

        df.loc[i, 'EBITDA'] = df.loc[i, 'MRR'] - total_opex
        df.loc[i, 'Net Cash Flow'] = df.loc[i, 'MRR'] - total_opex

        df.loc[i, 'Cumulative Cash'] = df.loc[i, 'Cumulative Cash'] + df.loc[i, 'Net Cash Flow']

        if A_NEW_CUSTOMERS_MONTHLY > 0:
            df.loc[i, 'CAC'] = A_S_M_SPEND / A_NEW_CUSTOMERS_MONTHLY
        else:
            df.loc[i, 'CAC'] = 0

        if MONTHLY_CHURN_RATE > 0:
            df.loc[i, 'LTV'] = (drivers['A_ARPPU'] * 12) / MONTHLY_CHURN_RATE
        else:
            df.loc[i, 'LTV'] = 0

        if df.loc[i, 'CAC'] > 0:
            df.loc[i, 'LTV_CAC_Ratio'] = df.loc[i, 'LTV'] / df.loc[i, 'CAC']
        else:
            df.loc[i, 'LTV_CAC_Ratio'] = 0

    df['Month'] = pd.to_datetime(pd.Series(range(1, START_MONTHS + 1)), format='%m').dt.strftime('%b')
    df['Scenario'] = scenario_name  # הוספת שם התרחיש לשורה
    return df


# ----------------------------------------------------
# 2. בניית ממשק Streamlit (GUI) - שדרוג ויזואלי
# ----------------------------------------------------

TOOLTIP_MAP = {
    "Customers (EOP)": "Total number of active customers at the end of the month.",
    "MRR ($)": "Monthly Recurring Revenue (Gross Income).",
    "Total OpEx ($)": "Total Operating Expenses (Fixed Salary + S&M + G&A).",
    "EBITDA ($)": "Earnings Before Interest, Tax, Depreciation & Amortization (Operating Profit).",
    "Net Cash Flow ($)": "Cash inflows less Cash Outflows for the month.",
    "Cumulative Cash ($)": "Total running cash balance in the bank (Runway).",
    "LTV:CAC Ratio": "Lifetime Value vs. Acquisition Cost (Healthy ratio is > 3x)."
}


def main_app():
    # כותרת ראשית מעוצבת ובהירה
    st.markdown("<h1 style='color: #00AEEF;'>⚡ SaaS Financial Forecasting Tool</h1>", unsafe_allow_html=True)
    st.markdown("<h3 style='color: #4A4A4A;'>Interactive Quarterly Budgeting & Scenario Planning</h3>",
                unsafe_allow_html=True)
    st.markdown("---")

    # --- 2.1 הגדרת Drivers בצד (Sidebar) ---
    st.sidebar.header("1. Input Drivers (Base Case)")
    A_CUSTOMERS_START = st.sidebar.number_input("Starting Customers:", value=1000.0, step=100.0,
                                                help="The total number of active customers at the start of the forecast.")
    A_ARPPU = st.sidebar.number_input("Avg. Revenue Per User (ARPPU $):", value=50.0, format="%.2f",
                                      help="The average monthly revenue generated from each customer.")

    st.sidebar.subheader("New Customer Acquisition (Quarterly)")
    A_NEW_CUSTOMERS_Q1 = st.sidebar.number_input("New Customers per Month (Q1):", value=100.0, step=10.0)
    A_NEW_CUSTOMERS_Q2 = st.sidebar.number_input("New Customers per Month (Q2):", value=110.0, step=10.0)
    A_NEW_CUSTOMERS_Q3 = st.sidebar.number_input("New Customers per Month (Q3):", value=120.0, step=10.0)
    A_NEW_CUSTOMERS_Q4 = st.sidebar.number_input("New Customers per Month (Q4):", value=130.0, step=10.0,
                                                 help="New customer target changes quarterly.")

    st.sidebar.subheader("Cash & Operating Costs")
    A_CASH_START = st.sidebar.number_input("Starting Cash Balance ($):", value=1000000.0, format="%.0f", step=100000.0,
                                           help="The company's cash on hand at the start of the forecast.")
    A_GNA_SPEND = st.sidebar.number_input("Monthly G&A / OpEx Spend ($):", value=10000.0, format="%.0f", step=1000.0,
                                          help="General & Administrative / Fixed operating expenses (e.g., rent, utilities).")

    st.sidebar.subheader("S&M Spend (Quarterly)")
    A_S_M_SPEND_Q1 = st.sidebar.number_input("S&M Spend ($) (Q1):", value=15000.0, format="%.0f", step=1000.0)
    A_S_M_SPEND_Q2 = st.sidebar.number_input("S&M Spend ($) (Q2):", value=17000.0, format="%.0f", step=1000.0)
    A_S_M_SPEND_Q3 = st.sidebar.number_input("S&M Spend ($) (Q3):", value=19000.0, format="%.0f", step=1000.0)
    A_S_M_SPEND_Q4 = st.sidebar.number_input("S&M Spend ($) (Q4):", value=22000.0, format="%.0f", step=1000.0,
                                             help="S&M expenses change quarterly.")

    st.sidebar.subheader("Employee Cost Drivers")
    A_EMPLOYEES_START = st.sidebar.number_input("Starting Employees:", value=20.0, step=1.0, help="Current headcount.")
    A_AVG_SALARY_START = st.sidebar.number_input("Avg. Monthly Salary ($):", value=10000.0, format="%.0f", step=1000.0,
                                                 help="Average monthly salary per employee.")
    A_HIRING_MONTHLY = st.sidebar.number_input("New Hires per Month:", value=1.0, step=1.0,
                                               help="Planned monthly new hires.")
    A_SALARY_INCREASE_ANNUAL = st.sidebar.slider("Annual Salary Increase (%):", min_value=0.0, max_value=10.0,
                                                 value=5.0, step=0.5, help="Annual planned salary increase rate.") / 100

    base_drivers = {
        'A_CUSTOMERS_START': A_CUSTOMERS_START, 'A_ARPPU': A_ARPPU,
        'A_NEW_CUSTOMERS_MONTHLY_Q': [A_NEW_CUSTOMERS_Q1, A_NEW_CUSTOMERS_Q2, A_NEW_CUSTOMERS_Q3, A_NEW_CUSTOMERS_Q4],
        'A_EMPLOYEES_START': A_EMPLOYEES_START, 'A_AVG_SALARY_START': A_AVG_SALARY_START,
        'A_HIRING_MONTHLY': A_HIRING_MONTHLY,
        'A_SALARY_INCREASE_ANNUAL': A_SALARY_INCREASE_ANNUAL,
        'A_S_M_SPEND_Q': [A_S_M_SPEND_Q1, A_S_M_SPEND_Q2, A_S_M_SPEND_Q3, A_S_M_SPEND_Q4],
        'A_GNA_SPEND': A_GNA_SPEND,
        'A_CASH_START': A_CASH_START
    }

    # --- 2.2 הגדרת תרחישים ---
    st.header("2. Scenario Definition")
    st.markdown("Define your three scenarios (Base, Optimistic, Pessimistic):")

    scenarios = [
        {"name": "Base", "churn": 0.12, "multiplier": 1.00},
        {"name": "Optimistic", "churn": 0.10, "multiplier": 1.25},
        {"name": "Pessimistic", "churn": 0.15, "multiplier": 0.80}
    ]
    all_results_df = []  # יצירת רשימה לאחסון כל ה-DataFrames

    CHURN_HELP = "The annual churn rate (e.g., 0.12 for 12%). This rate is used to calculate monthly customer loss."
    MULTIPLIER_HELP = "The factor to multiply the Base New Customer target by. Use 1.00 for the base case."

    for scenario in scenarios:
        col1, col2 = st.columns(2)
        with col1:
            churn_rate = st.number_input(f"Churn Rate ({scenario['name']}):", min_value=0.0, max_value=0.5,
                                         value=scenario['churn'], step=0.01, format="%.2f",
                                         key=f"churn_{scenario['name']}", help=CHURN_HELP)
        with col2:
            multiplier = st.number_input(f"New Customers Multiplier ({scenario['name']}):", min_value=0.5,
                                         max_value=2.0, value=scenario['multiplier'], step=0.05, format="%.2f",
                                         key=f"mult_{scenario['name']}", help=MULTIPLIER_HELP)

        df_result = run_budget_model(base_drivers, scenario['name'], churn_rate, multiplier)
        all_results_df.append(df_result)

    # איחוד כל התוצאות ל-DataFrame אחד עבור Plotly
    combined_df = pd.concat(all_results_df)
    base_df = combined_df[combined_df['Scenario'] == 'Base']

    # --- 2.3 הצגת מדדי ה-KPI המרכזיים - Layout משופר ---
    st.header("3. Key Financial Summary")

    avg_ltv = base_df['LTV'].mean()
    avg_cac = base_df['CAC'].mean()
    avg_ratio = base_df['LTV_CAC_Ratio'].mean()

    breakeven_month = base_df[base_df['EBITDA'] > 0]['Month'].iloc[0] if not base_df[
        base_df['EBITDA'] > 0].empty else "N/A (No Breakeven)"

    col_ratio, col_ltv, col_cash, col_be = st.columns([1.5, 1, 1, 1])

    # KPI 1: LTV:CAC Ratio (החשוב ביותר)
    with col_ratio:
        st.metric(label="LTV:CAC Ratio ❓", value=f"{avg_ratio:,.1f}x")
        if avg_ratio >= 3:
            st.markdown("<p class='green-text'>Healthy (> 3x)</p>", unsafe_allow_html=True)
        else:
            st.markdown("<p class='red-text'>Needs Improvement (< 3x)</p>", unsafe_allow_html=True)

    # KPI 2: Breakeven Point
    with col_be:
        st.metric(label="Breakeven Month ❓", value=breakeven_month)

    # KPI 3: Final Cash Balance
    with col_cash:
        final_cash = base_df['Cumulative Cash'].iloc[-1]
        cash_color = 'red-text' if final_cash < 0 else 'blue-text'
        st.metric(label="Final Cash ($) ❓", value=f"${final_cash:,.0f}")
        st.markdown(f"<p class='{cash_color}'>Runway Status</p>", unsafe_allow_html=True)

    # KPI 4: Avg Lifetime Value
    with col_ltv:
        st.metric(label="Lifetime Value (LTV) ❓", value=f"${avg_ltv:,.0f}")

    # **הסבר נסתר (במקום טולטיפים):**
    st.subheader("Metric Definitions (❓)")
    with st.expander("Click to view detailed explanations for Key Financial Metrics:"):
        st.markdown("""
            **Breakeven Point (EBITDA):** The first month in which monthly Operating Profit (EBITDA) becomes positive.

            **LTV:CAC Ratio:** The average ratio between Customer Lifetime Value (LTV) and Customer Acquisition Cost (CAC). A ratio of 3x or higher is considered healthy.

            **Lifetime Value (LTV):** The projected average revenue expected from a single customer over their entire lifespan (Calculated: Annualized ARPPU / Monthly Churn Rate).

            **Final Cash Balance:** The projected cash on hand at the end of the forecast period (Month 12).
        """)

    st.markdown("---")

    # --- 2.4 הצגת הדשבורד (Visualization) - גרפים אינטראקטיביים ---

    # גרף 1: MRR (גרף אינטראקטיבי)
    st.subheader("Monthly Recurring Revenue (MRR) Trends")
    fig1 = px.line(combined_df, x='Month', y='MRR', color='Scenario',
                   title='MRR Forecast by Scenario (Interactive)',
                   template='plotly_white',  # רקע נקי
                   color_discrete_map={'Base': '#00AEEF', 'Optimistic': '#2ECC71', 'Pessimistic': '#FF7F0E'})

    fig1.update_yaxes(title_text='MRR ($)', tickprefix='$')
    st.plotly_chart(fig1, use_container_width=True)

    # גרף 2: תזרים מזומנים מצטבר (Runway) - Plotly
    st.subheader("Cumulative Cash Balance (Runway)")

    fig2 = px.line(base_df, x='Month', y='Cumulative Cash',
                   title='Cash Runway Forecast (Base Scenario)',
                   template='plotly_white')

    # הוספת קו אפס אדום
    fig2.add_shape(type='line', x0=0, x1=11, y0=0, y1=0,
                   line=dict(color='Red', width=2, dash='dot'))

    # הדגשת צביעה של האזור השלילי (מתחת לקו האפס)
    fig2.update_traces(fill='tozeroy',
                       fillcolor='rgba(255, 0, 0, 0.1)',
                       line_color='#00AEEF')

    fig2.update_yaxes(title_text='Cumulative Cash Balance ($)', tickprefix='$')
    st.plotly_chart(fig2, use_container_width=True)
    st.caption(
        "🔴 **Red Dotted Line:** Represents the Cash Zero Line. The shaded area indicates negative cash flow exposure.")

    # גרף 3: EBITDA חודשי (גרף עמודות לבהירות)
    st.subheader("Monthly Operating Profit (EBITDA)")
    fig3 = px.bar(base_df, x='Month', y='EBITDA',
                  title='EBITDA Flow (Base Case)',
                  template='plotly_white')

    # צביעת עמודות: ירוק לרווח, אדום להפסד
    fig3.update_traces(marker_color=['#2ECC71' if x > 0 else '#E74C3C' for x in base_df['EBITDA']])
    fig3.add_hline(y=0, line_color='black', line_width=1)

    st.plotly_chart(fig3, use_container_width=True)

    # --- 2.5 הצגת טבלאות פירוט - יישום Tooltips ---
    st.subheader("4. Detailed Monthly Projection (Base Case)")

    df_display = base_df[['Month', 'Customers End', 'MRR', 'Total OpEx', 'EBITDA', 'Net Cash Flow', 'Cumulative Cash',
                          'LTV_CAC_Ratio']].copy()

    # הגדרת שמות העמודות ו-Tooltips באמצעות HTML ו-CSS פנימי
    TOOLTIP_CSS = """
    <style>
    /* CSS for the tooltip effect */
    .tooltip-container {
      position: relative;
      display: inline-block;
      cursor: pointer;
    }
    .tooltip-container .tooltiptext {
      visibility: hidden;
      width: 180px; background-color: #555; color: #fff;
      text-align: left; border-radius: 6px; padding: 5px;
      position: absolute; z-index: 1000; top: 150%; 
      left: 50%; margin-left: -90px; opacity: 0;
      transition: opacity 0.3s;
    }
    .tooltip-container:hover .tooltiptext {
      visibility: visible; opacity: 1;
    }
    </style>
    """
    st.markdown(TOOLTIP_CSS, unsafe_allow_html=True)

    def create_tooltip_header(text, tooltip):
        return f'<div class="tooltip-container"><strong>{text}</strong><span class="tooltiptext">{tooltip}</span></div>'

    header_html = f"""
    <div style="display: flex; justify-content: space-between; padding-bottom: 10px; font-weight: bold; font-size: 14px;">
        <div style="width: 12%;">{create_tooltip_header("Month", "Forecast Month")}</div>
        <div style="width: 12%;">{create_tooltip_header("Customers (EOP)", TOOLTIP_MAP["Customers (EOP)"])}</div>
        <div style="width: 12%;">{create_tooltip_header("MRR ($)", TOOLTIP_MAP["MRR ($)"])}</div>
        <div style="width: 12%;">{create_tooltip_header("Total OpEx ($)", TOOLTIP_MAP["Total OpEx ($)"])}</div>
        <div style="width: 12%;">{create_tooltip_header("EBITDA ($)", TOOLTIP_MAP["EBITDA ($)"])}</div>
        <div style="width: 12%;">{create_tooltip_header("Net Cash Flow ($)", TOOLTIP_MAP["Net Cash Flow ($)"])}</div>
        <div style="width: 12%;">{create_tooltip_header("Cum. Cash ($)", TOOLTIP_MAP["Cumulative Cash ($)"])}</div>
        <div style="width: 12%;">{create_tooltip_header("LTV:CAC Ratio", TOOLTIP_MAP["LTV:CAC Ratio"])}</div>
    </div>
    """

    st.markdown(header_html, unsafe_allow_html=True)

    # הצגת הנתונים בלבד, ללא הכותרות של Pandas
    df_display = base_df[['Month', 'Customers End', 'MRR', 'Total OpEx', 'EBITDA', 'Net Cash Flow', 'Cumulative Cash',
                          'LTV_CAC_Ratio']].copy()
    df_display.columns = ['Month', 'Customers (EOP)', 'MRR ($)', 'Total OpEx ($)', 'EBITDA ($)', 'Net Cash Flow ($)',
                          'Cumulative Cash ($)', 'LTV:CAC Ratio']

    format_dict = {
        'Customers (EOP)': '{:,.0f}',
        'MRR ($)': '${:,.0f}',
        'Total OpEx ($)': '${:,.0f}',
        'EBITDA ($)': '${:,.0f}',
        'Net Cash Flow ($)': '${:,.0f}',
        'Cumulative Cash ($)': '${:,.0f}',
        'LTV:CAC Ratio': '{:,.1f}x'
    }

    st.dataframe(df_display.style.format(format_dict).hide(axis='columns'))


if __name__ == "__main__":
    main_app()

