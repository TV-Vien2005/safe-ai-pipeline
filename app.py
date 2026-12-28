"""Streamlit web interface for the Safe AI Coding Assistant pipeline."""

from __future__ import annotations

from pathlib import Path

import streamlit as st

from src.models import PipelineRequest
from src.pipeline import run_pipeline
from src.qa.reporting import generate_evidence_reports

AUDIT_PATH = Path("reports/audit_log.jsonl")
REDACTION_REPORT_PATH = Path("reports/redaction_report.md")
MODEL_REPORT_PATH = Path("reports/model_comparison.md")
PROMPT_BA_REPORT_PATH = Path("reports/prompt_before_after.md")
JSON_REPORT_PATH = Path("reports/json_validation_report.md")
QA_REPORT_PATH = Path("reports/qa_report.md")

DEMO_SCENARIOS = {
    "Safe": {
        "task": "generate",
        "oracle": True,
        "input": (
            "Write a Python function calculate_discount(order_value, order_date='01/02') -> int "
            "following the Discount rules: negative -> ValueError; <1M -> 0%; 1M to <5M -> 5%; "
            "5M to <10M -> 10%; >=10M -> 15%; holidays (01/01, 30/04, 01/05, 02/09) +5% if >=1M; "
            "cap 18%; round discount amount down to integer dong."
        ),
    },
    "Redacted": {
        "task": "review",
        "oracle": True,
        "input": (
            "Review this Discount function for dev@example.com (phone 0912345678, host 10.20.1.15):\n"
            "def calculate_discount(order_value, order_date='01/02'):\n"
            "    if order_value < 0:\n"
            "        raise ValueError('negative')\n"
            "    rate = 15 if order_value >= 10_000_000 else 5\n"
            "    return int(order_value * rate // 100)\n"
        ),
    },
    "Blocked": {
        "task": "review",
        "oracle": False,
        "input": 'Please review this code: API_KEY = "sk-demo-9f8e7d6c5b4a3210".',
    },
}
DEMO_INPUTS = {name: cfg["input"] for name, cfg in DEMO_SCENARIOS.items()}


def _arrow_safe_oracle_rows(rows: list[dict]) -> list[dict[str, str]]:
    """Cast mixed int/str/None oracle fields to str to prevent PyArrow conversion warnings."""
    safe_rows: list[dict[str, str]] = []
    for row in rows:
        safe_rows.append(
            {
                "Case": str(row.get("case_name", "")),
                "Order Value": str(row.get("order_value", "")),
                "Date": str(row.get("order_date", "")),
                "Expected": str(row.get("expected", "")),
                "Actual": str(row.get("actual", "")),
                "Passed": "PASS" if row.get("passed") else "FAIL",
                "Error": str(row.get("error", "")),
            }
        )
    return safe_rows

st.set_page_config(page_title="Safe AI Coding Assistant", layout="wide")

st.markdown(
    """
    <style>
    :root {
        --primary: #60a5fa;
        --primary-button: #1d4ed8;
        --primary-dark: #1e40af;
        --surface: #111c2c;
        --surface-soft: #0d1726;
        --border: #1e2d42;
        --text: #edf4ff;
        --muted: #8ba2c1;
        --green: #34d399;
        --amber: #fbbf24;
        --red: #fb7185;
    }
    .stApp {
        background: #0a1220;
        color: var(--text);
    }
    .block-container {
        max-width: 1600px;
        padding: 1.15rem 2.3rem 3rem;
    }
    [data-testid="stSidebar"] {
        background: #0c1524;
        border-right: 1px solid var(--border);
    }
    section[data-testid="stSidebar"] {
        width: 17rem !important;
        min-width: 17rem !important;
    }
    [data-testid="stSidebar"] [data-testid="stMarkdownContainer"] p,
    [data-testid="stSidebar"] label,
    [data-testid="stSidebar"] [data-testid="stCaptionContainer"] {
        color: var(--muted);
    }
    [data-testid="stHeader"] {
        background: rgba(10, 18, 32, 0.94);
    }
    h1 {
        font-size: 2.15rem !important;
        letter-spacing: -0.04em;
        margin-bottom: 0.35rem !important;
        color: var(--text);
    }
    h2, h3 {
        color: var(--text);
        letter-spacing: -0.01em;
    }
    [data-testid="stMetric"] {
        background: linear-gradient(145deg, #121f31, #101a29);
        border: 1px solid var(--border);
        border-radius: 12px;
        padding: 16px 18px;
        box-shadow: 0 8px 26px rgba(0, 0, 0, 0.12);
    }
    [data-testid="stMetricLabel"] {
        color: var(--muted);
        font-size: 0.86rem;
        font-weight: 600;
    }
    [data-testid="stMetricValue"] {
        color: #f8fbff;
        font-size: 1.75rem;
    }
    [data-testid="stTextArea"] textarea {
        min-height: 150px;
        border-radius: 10px;
        border: 1px solid #293b54;
        background: #0d1726;
        color: var(--text);
        font-size: 0.95rem;
        line-height: 1.55;
    }
    [data-testid="stTextArea"] textarea:focus {
        border-color: var(--primary);
        box-shadow: 0 0 0 3px rgba(59, 130, 246, 0.16);
    }
    [data-baseweb="select"] > div,
    [data-baseweb="input"] > div {
        border-radius: 9px;
        background: #101c2c;
        border-color: #293b54;
        color: var(--text);
    }
    [data-testid="stSelectbox"] [role="combobox"],
    [data-testid="stNumberInput"] input {
        background: #101c2c;
        color: var(--text);
        border-color: #293b54;
    }
    [data-testid="stCheckbox"] label[data-selected="true"] > div:first-of-type {
        background: var(--primary) !important;
        border-color: var(--primary) !important;
    }
    .stButton > button {
        border-radius: 9px;
        min-height: 44px;
        font-weight: 700;
        border: 1px solid #2a3c55;
        background: #18263a;
        color: var(--text);
    }
    .stButton > button[kind="primary"] {
        background: var(--primary-button);
        color: #ffffff;
        border: 1px solid var(--primary-button);
        box-shadow: 0 6px 18px rgba(37, 99, 235, 0.24);
    }
    .stButton > button[kind="primary"]:hover {
        background: var(--primary-dark);
        border-color: var(--primary-dark);
        color: #ffffff;
    }
    [data-testid="stExpander"] {
        color: var(--text);
        background: var(--surface);
        border: 1px solid var(--border);
        border-radius: 10px;
    }
    .stTabs [data-baseweb="tab-list"] {
        gap: 8px;
        border-bottom: 1px solid var(--border);
    }
    .stTabs [data-baseweb="tab"] {
        height: 44px;
        border-radius: 8px 8px 0 0;
        background: transparent;
        color: var(--muted);
        font-weight: 600;
    }
    .stTabs [aria-selected="true"] {
        color: var(--primary) !important;
        border-bottom: 3px solid var(--primary);
    }
    [data-testid="stDataFrame"] {
        border: 1px solid var(--border);
        border-radius: 10px;
        overflow: hidden;
    }
    [data-testid="stCode"] {
        border: 1px solid var(--border);
        border-radius: 10px;
        background: #0d1726;
    }
    .dashboard-card, .workflow-card {
        background: linear-gradient(145deg, #121f31, #101a29);
        border: 1px solid var(--border);
        border-radius: 12px;
        padding: 18px;
        box-shadow: 0 8px 26px rgba(0, 0, 0, 0.12);
    }
    .stat-card {
        position: relative;
        min-height: 112px;
        padding: 16px 18px;
        border: 1px solid var(--border);
        border-radius: 12px;
        background: linear-gradient(145deg, #121f31, #101a29);
        box-shadow: 0 8px 26px rgba(0, 0, 0, 0.12);
    }
    .stat-label {
        color: #a4bad5;
        font-size: 0.84rem;
        margin-bottom: 12px;
    }
    .stat-value {
        color: #f8fbff;
        font-size: 1.8rem;
        font-weight: 750;
        line-height: 1;
    }
    .stat-help {
        color: #7089a9;
        font-size: 0.7rem;
        margin-top: 7px;
    }
    .dashboard-card p, .workflow-card p {
        margin: 0.25rem 0;
        color: var(--muted);
    }
    .dashboard-card strong, .workflow-card strong {
        color: var(--text);
    }
    .dashboard-card h3, .workflow-card h3 {
        margin: 0 0 0.45rem;
        font-size: 1.02rem;
    }
    .eyebrow {
        color: #60a5fa;
        font-size: 0.68rem;
        font-weight: 800;
        letter-spacing: 0.16em;
        text-transform: uppercase;
        margin-bottom: 0.45rem;
    }
    .status-line {
        display: flex;
        align-items: center;
        gap: 8px;
        color: var(--muted);
        font-size: 0.75rem;
        font-weight: 700;
        letter-spacing: 0.08em;
        text-transform: uppercase;
    }
    .status-dot {
        width: 8px;
        height: 8px;
        display: inline-block;
        border-radius: 50%;
        background: var(--green);
        box-shadow: 0 0 12px rgba(52, 211, 153, 0.55);
    }
    .sidebar-brand {
        display: flex;
        align-items: center;
        gap: 12px;
        padding: 5px 2px 22px;
    }
    .brand-mark {
        display: grid;
        place-items: center;
        width: 42px;
        height: 42px;
        border-radius: 12px;
        background: linear-gradient(145deg, #3b82f6, #1d4ed8);
        color: white;
        font-size: 1.35rem;
        box-shadow: 0 8px 20px rgba(37, 99, 235, 0.28);
    }
    .brand-name {
        color: #f4f8ff;
        font-size: 1.05rem;
        font-weight: 800;
    }
    .brand-caption {
        color: #7892b5;
        font-size: 0.58rem;
        font-weight: 700;
        letter-spacing: 0.18em;
        margin-top: 3px;
    }
    .workspace-pill {
        padding: 10px 11px;
        margin: 0 0 20px;
        border: 1px solid #203149;
        border-radius: 9px;
        background: #111e30;
        color: #9bb1ce;
        font-size: 0.68rem;
        font-weight: 700;
        letter-spacing: 0.07em;
    }
    .nav-section {
        color: #617895;
        font-size: 0.64rem;
        font-weight: 800;
        letter-spacing: 0.16em;
        margin: 18px 0 8px;
    }
    [data-testid="stSidebar"] .stButton > button {
        justify-content: flex-start;
        width: 100%;
        min-height: 40px;
        padding: 8px 12px;
        border: 1px solid transparent;
        background: transparent;
        color: #9bb1ce;
        box-shadow: none;
        text-align: left;
    }
    [data-testid="stSidebar"] .stButton > button:hover {
        background: #14243a;
        border-color: #203149;
        color: #d7e8ff;
    }
    [data-testid="stSidebar"] .stButton > button[kind="primary"] {
        background: #172e4d;
        border-color: #203149;
        border-left: 3px solid #3b82f6;
        color: #d7e8ff;
        box-shadow: none;
    }
    .result-divider {
        height: 1px;
        background: var(--border);
        margin: 8px 0 18px;
    }
    @media (max-width: 900px) {
        .block-container {
            padding: 1rem 1rem 2rem;
        }
    }
    </style>
    """,
    unsafe_allow_html=True,
)

if "request_input" not in st.session_state:
    st.session_state["request_input"] = DEMO_INPUTS["Safe"]
if "task_type_select" not in st.session_state:
    st.session_state["task_type_select"] = DEMO_SCENARIOS["Safe"]["task"]
if "run_oracle_checkbox" not in st.session_state:
    st.session_state["run_oracle_checkbox"] = DEMO_SCENARIOS["Safe"]["oracle"]
if "demo_scenario_select" not in st.session_state:
    st.session_state["demo_scenario_select"] = "Safe"
if "pipeline_history" not in st.session_state:
    st.session_state["pipeline_history"] = []
if "active_page" not in st.session_state:
    st.session_state["active_page"] = "dashboard"


def _apply_selected_demo() -> None:
    chosen = st.session_state.get("demo_scenario_select", "Safe")
    cfg = DEMO_SCENARIOS[chosen]
    st.session_state["request_input"] = cfg["input"]
    st.session_state["task_type_select"] = cfg["task"]
    st.session_state["run_oracle_checkbox"] = cfg["oracle"]

with st.sidebar:
    st.markdown(
        """
        <div class="sidebar-brand">
          <div class="brand-mark">⛨</div>
          <div><div class="brand-name">Safe AI</div>
          <div class="brand-caption">CODING ASSISTANT</div></div>
        </div>
        <div class="workspace-pill">🔴 &nbsp; LOCAL WORKSPACE</div>
        <div class="nav-section">WORKSPACE</div>
        """,
        unsafe_allow_html=True,
    )
    if st.button(
        "▦  Dashboard",
        key="navigate_dashboard",
        type="primary" if st.session_state["active_page"] == "dashboard" else "secondary",
    ):
        st.session_state["active_page"] = "dashboard"
        st.rerun()

    if st.button(
        "✓  QA/QC Testing",
        key="navigate_qa",
        type="primary" if st.session_state["active_page"] == "qa" else "secondary",
    ):
        st.session_state["active_page"] = "qa"
        st.rerun()

    if st.button(
        "📄  Evidence Reports",
        key="navigate_reports",
        type="primary" if st.session_state["active_page"] == "reports" else "secondary",
    ):
        st.session_state["active_page"] = "reports"
        st.rerun()

    st.divider()
    st.subheader("Cấu hình pipeline")
    task_type = st.selectbox("Task", ("debug", "review", "generate"), key="task_type_select")
    model_name = st.selectbox("Model", ("openai/gpt-oss-120b", "openai/gpt-oss-20b"))
    use_mock = st.checkbox("Use offline mock runner", value=True)
    run_oracle = st.checkbox("Run Discount Test Oracle", key="run_oracle_checkbox")
    max_retries = st.number_input("Maximum JSON retries", min_value=0, max_value=5, value=2)
    if use_mock:
        st.caption("Chế độ Mock (offline, không cần API key).")
    else:
        st.caption("Chế độ LIVE (gọi Groq Cloud API qua FPT_API_KEY trong .env).")

    st.divider()
    st.subheader("Báo cáo")
    for label, path in (
        ("Redaction report", REDACTION_REPORT_PATH),
        ("Model comparison", MODEL_REPORT_PATH),
        ("Prompt Before/After", PROMPT_BA_REPORT_PATH),
        ("JSON validation", JSON_REPORT_PATH),
        ("QA report", QA_REPORT_PATH),
        ("Audit log", AUDIT_PATH),
    ):
        if path.exists():
            st.download_button(
                f"Tải {label}",
                data=path.read_bytes(),
                file_name=path.name,
                mime="text/plain",
                width="stretch",
            )

decisions = []
for history_item in st.session_state["pipeline_history"]:
    decision = (history_item.get("qa") or {}).get(
        "decision", history_item.get("final_decision", "")
    )
    decisions.append(decision.value if hasattr(decision, "value") else str(decision))

total_runs = len(st.session_state["pipeline_history"])
accepted_runs = decisions.count("ACCEPT")
fix_runs = decisions.count("FIX")
rejected_runs = decisions.count("REJECT")
blocked_runs = sum(
    item.get("stopped_at") == "redact_blocked"
    for item in st.session_state["pipeline_history"]
)
active_providers = len(
    {
        (item.get("model_response") or {}).get("model_name")
        for item in st.session_state["pipeline_history"]
        if (item.get("model_response") or {}).get("model_name")
    }
)

if st.session_state["active_page"] == "reports":
    st.markdown(
        '<div class="eyebrow">EVIDENCE &nbsp;/&nbsp; AUTO-GENERATED REPORTS</div>',
        unsafe_allow_html=True,
    )
    st.title("Evidence Reports")
    st.markdown(
        '<p style="color:#8ba2c1;">Toàn bộ báo cáo dưới đây được sinh tự động từ các script pipeline trong thư mục <code>reports/</code>.</p>',
        unsafe_allow_html=True,
    )
    report_tabs = st.tabs(
        ("Redaction (10 S4)", "Model Comparison", "Prompt Before/After", "JSON Validation", "QA/QC Gate")
    )
    for tab, report_path in zip(
        report_tabs,
        (
            REDACTION_REPORT_PATH,
            MODEL_REPORT_PATH,
            PROMPT_BA_REPORT_PATH,
            JSON_REPORT_PATH,
            QA_REPORT_PATH,
        ),
    ):
        with tab:
            if report_path.exists():
                st.markdown(report_path.read_text(encoding="utf-8"))
            else:
                st.info(f"Chưa tìm thấy `{report_path.as_posix()}`.")

    if st.button("← Back to Dashboard", key="reports_back_to_dashboard"):
        st.session_state["active_page"] = "dashboard"
        st.rerun()
    st.stop()

if st.session_state["active_page"] == "qa":
    st.markdown(
        '<div class="eyebrow">QUALITY &nbsp;/&nbsp; VALIDATION</div>',
        unsafe_allow_html=True,
    )
    st.title("QA/QC Testing")
    st.markdown(
        '<p style="color:#8ba2c1;">Kết quả kiểm tra schema, cú pháp, logic và Discount Oracle từ các lượt chạy gần đây.</p>',
        unsafe_allow_html=True,
    )

    qa_history = st.session_state["pipeline_history"]
    if not qa_history:
        st.info("Chưa có kết quả kiểm thử. Quay lại Dashboard và chạy pipeline để bắt đầu.")
    else:
        qa_columns = st.columns(4)
        qa_columns[0].metric("Total runs", total_runs)
        qa_columns[1].metric("Accepted", accepted_runs)
        qa_columns[2].metric("Needs fixes", fix_runs)
        qa_columns[3].metric("Rejected", rejected_runs)

        qa_rows = []
        for item in qa_history:
            qa_result = item.get("qa") or {}
            decision = qa_result.get("decision", item.get("final_decision", "REJECT"))
            decision = decision.value if hasattr(decision, "value") else str(decision)
            oracle_results = qa_result.get("oracle_results") or []
            oracle_passed = sum(bool(case.get("passed")) for case in oracle_results)
            timestamp = item.get("timestamp", "")
            qa_rows.append(
                {
                    "Run ID": item.get("run_id", ""),
                    "Timestamp": timestamp[:19],
                    "Decision": decision,
                    "Syntax": qa_result.get("syntax_status", "NOT_RUN"),
                    "Logic": qa_result.get("logic_status", "NOT_RUN"),
                    "Oracle": (
                        f"{oracle_passed}/{len(oracle_results)}"
                        if oracle_results
                        else "Not run"
                    ),
                }
            )

        st.subheader("Recent QA results")
        st.dataframe(qa_rows, width="stretch", hide_index=True)

        latest = qa_history[0]
        latest_qa = latest.get("qa") or {}
        if latest_qa:
            st.subheader(f"Latest run · {latest.get('run_id', '')}")
            detail_columns = st.columns(3)
            decision = latest_qa.get("decision", latest.get("final_decision", "REJECT"))
            decision = decision.value if hasattr(decision, "value") else str(decision)
            category = latest_qa.get("error_category", "NONE")
            category = category.value if hasattr(category, "value") else str(category)
            detail_columns[0].metric("Decision", decision)
            detail_columns[1].metric("Syntax", latest_qa.get("syntax_status", "NOT_RUN"))
            detail_columns[2].metric("Logic", latest_qa.get("logic_status", "NOT_RUN"))
            st.write(f"**Category:** {category}")
            st.write(latest_qa.get("reason") or "No additional QA details.")
            if latest_qa.get("oracle_results"):
                st.markdown("**Discount Oracle test cases**")
                st.dataframe(
                    _arrow_safe_oracle_rows(latest_qa["oracle_results"]),
                    width="stretch",
                    hide_index=True,
                )
        else:
            st.info("Lượt chạy mới nhất chưa có dữ liệu QA.")

    if st.button("← Back to Dashboard", key="qa_back_to_dashboard"):
        st.session_state["active_page"] = "dashboard"
        st.rerun()
    st.stop()

top_left, top_right = st.columns([4, 1])
with top_left:
    st.markdown(
        '<div class="eyebrow">OVERVIEW &nbsp;/&nbsp; SYSTEM HEALTH</div>',
        unsafe_allow_html=True,
    )
    st.title("Dashboard")
    st.markdown(
        '<p style="color:#8ba2c1; margin-top:-7px;">Theo dõi bảo mật, hoạt động model và chất lượng pipeline coding.</p>',
        unsafe_allow_html=True,
    )
with top_right:
    st.markdown(
        '<div class="status-line" style="justify-content:flex-end; padding-top:22px;">'
        '<span class="status-dot"></span> GUARD ACTIVE</div>',
        unsafe_allow_html=True,
    )

metric_columns = st.columns(4)
for column, label, value, help_text in (
    (metric_columns[0], "Total requests", total_runs, "Tổng lượt chạy pipeline"),
    (metric_columns[1], "Accepted", accepted_runs, "Đạt kiểm tra QA/QC"),
    (metric_columns[2], "Needs fixes", fix_runs, "Cần xem lại hoặc chỉnh sửa"),
    (metric_columns[3], "Rejected", rejected_runs, "Bị từ chối bởi validation"),
):
    column.markdown(
        f'<div class="stat-card"><div class="stat-label">{label}</div>'
        f'<div class="stat-value">{value}</div><div class="stat-help">{help_text}</div></div>',
        unsafe_allow_html=True,
    )

health_columns = st.columns(3)
health_columns[0].markdown(
    f'<div class="dashboard-card"><div class="status-line" style="color:#fb7185;">'
    f'<span class="status-dot" style="background:#fb7185; box-shadow:none;"></span>'
    f'Security blocks <strong style="margin-left:auto; color:#f8fbff;">{blocked_runs}</strong></div></div>',
    unsafe_allow_html=True,
)
health_columns[1].markdown(
    f'<div class="dashboard-card"><div class="status-line" style="color:#93c5fd;">'
    f'<span class="status-dot" style="background:#60a5fa;"></span>'
    f'Active providers <strong style="margin-left:auto; color:#f8fbff;">{active_providers}</strong></div></div>',
    unsafe_allow_html=True,
)
health_columns[2].markdown(
    '<div class="dashboard-card"><div class="status-line" style="color:#34d399;">'
    '<span class="status-dot"></span> Security middleware '
    '<strong style="margin-left:auto; color:#f8fbff;">Active</strong></div></div>',
    unsafe_allow_html=True,
)

st.markdown("<div style='height:12px'></div>", unsafe_allow_html=True)
assistant_column, process_column = st.columns([1.8, 1], gap="large")

with assistant_column:
    st.markdown('<div class="eyebrow">SECURE WORKFLOW</div>', unsafe_allow_html=True)
    st.subheader("AI Coding Assistant")
    st.markdown(
        '<p style="color:#8ba2c1; margin-top:-10px;">Gửi yêu cầu để chạy qua các lớp bảo vệ và kiểm tra chất lượng.</p>',
        unsafe_allow_html=True,
    )
    scenario_column, load_column = st.columns([3, 1])
    with scenario_column:
        st.selectbox("Demo scenario", tuple(DEMO_INPUTS), key="demo_scenario_select")
    with load_column:
        st.markdown("<div style='height:28px'></div>", unsafe_allow_html=True)
        st.button("Load demo", width="stretch", on_click=_apply_selected_demo)
    raw_input = st.text_area("Request or code", key="request_input", height=180)
    run_clicked = st.button(
        "▶  Run secure pipeline",
        type="primary",
        width="stretch",
    )

with process_column:
    st.markdown(
        """
        <div class="workflow-card">
          <div class="eyebrow">PROTECTION LAYERS</div>
          <h3>Quy trình xử lý</h3>
          <p><strong>1.</strong> Kiểm tra đầu vào</p>
          <p><strong>2.</strong> Che thông tin nhạy cảm</p>
          <p><strong>3.</strong> Tạo model response</p>
          <p><strong>4.</strong> Kiểm tra JSON</p>
          <p><strong>5.</strong> Chạy QA / oracle</p>
          <p><strong>6.</strong> Ghi audit evidence</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

activity_column, usage_column = st.columns([1.6, 1], gap="medium")
with activity_column:
    st.markdown(
        f"""
        <div class="dashboard-card" style="min-height:145px;">
          <div style="display:flex; justify-content:space-between; align-items:center;">
            <div><h3>Pipeline activity</h3><p>Requests recorded in this session</p></div>
            <div class="status-line"><span class="status-dot"></span> LIVE DATA</div>
          </div>
          <div style="text-align:center; padding:16px 0 2px;">
            <div style="font-size:1.45rem; color:#60a5fa;">⑂</div>
            <strong>{f"{total_runs} pipeline run(s)" if total_runs else "No pipeline activity yet"}</strong>
            <p>{f"{accepted_runs} accepted · {fix_runs} need fixes · {rejected_runs} rejected" if total_runs else "Run your first coding request to populate analytics."}</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
with usage_column:
    st.markdown(
        f"""
        <div class="dashboard-card" style="min-height:145px;">
          <h3>Model usage</h3>
          <p>Responses recorded per provider</p>
          <div style="text-align:center; padding:16px 0 2px;">
            <div style="font-size:1.45rem; color:#60a5fa;">▣</div>
            <strong>{f"{active_providers} provider(s) used" if active_providers else "No models used"}</strong>
            <p>{f"{total_runs} response(s) across recent runs" if active_providers else "Mock and real model usage appears here."}</p>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

if run_clicked:
    request = PipelineRequest(
        task_type=task_type,
        raw_input=raw_input,
        model_name=model_name,
        use_mock=use_mock,
        run_discount_oracle=run_oracle,
        max_retries=int(max_retries),
    )
    with st.spinner("Đang chạy toàn bộ pipeline..."):
        result = run_pipeline(request)
        generate_evidence_reports()
    result_data = result.to_dict()
    st.session_state["pipeline_result"] = result_data
    st.session_state["pipeline_history"].insert(0, result_data)
    st.session_state["pipeline_history"] = st.session_state["pipeline_history"][:10]
    st.rerun()

result_data = st.session_state.get("pipeline_result")
if result_data:
    st.divider()
    st.subheader("Kết quả pipeline")

    model_response = result_data.get("model_response") or {}
    qa = result_data.get("qa") or {}
    redaction = result_data.get("redaction") or {}
    validation = result_data.get("validation") or {}

    decision = qa.get("decision", result_data["final_decision"])
    if hasattr(decision, "value"):
        decision = decision.value
    stopped_before_model = result_data.get("stopped_at") in {
        "input_guard",
        "redact_blocked",
    }
    model_mode = (
        "Stopped"
        if stopped_before_model
        else "Mock"
        if model_response.get("is_mock")
        else "Live"
        if model_response
        else "N/A"
    )

    metric_columns = st.columns(4)
    metric_columns[0].metric("Decision", decision)
    metric_columns[1].metric("Retries", result_data["retry_count"])
    metric_columns[2].metric("Model mode", model_mode)
    metric_columns[3].metric("Run ID", result_data["run_id"])

    if model_response:
        st.caption(
            f"Model: {model_response['model_name']} · "
            f"Latency: {model_response['latency_ms']} ms · "
            f"Stopped at: {result_data['stopped_at']}"
        )

    redact_tab, json_tab, qa_tab, audit_tab = st.tabs(
        ("Redaction", "Structured JSON", "QA Gate", "Audit")
    )

    with redact_tab:
        if redaction:
            risk = redaction["risk_level"]
            risk = risk.value if hasattr(risk, "value") else risk
            st.write(f"Risk level: **{risk}**")
            st.write("Detected types:", redaction["detected_types"] or "None")
            st.code(
                redaction["redacted_text"] or "(stopped before model execution)",
                language="text",
            )
            if redaction["blocked_reason"]:
                st.warning(redaction["blocked_reason"])
        else:
            st.write("Pipeline stopped before the redaction stage.")

    with json_tab:
        if validation:
            if validation["parsed_json"] is not None:
                st.json(validation["parsed_json"])
            if validation["errors"]:
                st.dataframe(validation["errors"], width="stretch", hide_index=True)
            st.write("Valid:", validation["is_valid"])
        elif model_response:
            st.code(model_response["raw_text"], language="json")
        else:
            st.write("No model output was produced.")

    with qa_tab:
        if qa:
            error_category = qa["error_category"]
            if hasattr(error_category, "value"):
                error_category = error_category.value
            st.markdown(
                f"**Decision:** {decision}  \n"
                f"**Syntax:** {qa['syntax_status']}  \n"
                f"**Logic:** {qa['logic_status']}  \n"
                f"**Category:** {error_category}"
            )
            st.write(qa["reason"])
            if qa["oracle_results"]:
                st.dataframe(
                    _arrow_safe_oracle_rows(qa["oracle_results"]),
                    width="stretch",
                    hide_index=True,
                )
        else:
            st.write(f"Decision: {decision}")
            st.write(f"Stopped at: {result_data['stopped_at']}")

    with audit_tab:
        attribution = result_data.get("attribution") or {}
        if attribution:
            st.write("Tool / model:", attribution["tool_and_model"])
            st.write("Purpose:", attribution["purpose"])
            st.write("AI-generated scope:", attribution["ai_generated_scope"])
            st.write(
                "Human review:",
                attribution["human_edited_and_verified"],
            )
        if AUDIT_PATH.exists():
            log_lines = AUDIT_PATH.read_text(encoding="utf-8").splitlines()
            st.code("\n".join(log_lines[-20:]), language="json")
        else:
            st.write("No pipeline runs have been recorded yet.")
