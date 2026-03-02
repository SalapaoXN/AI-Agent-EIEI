"""
Gradio UI — BI Agent (lean version)

Flow:
  1. get_slim_schema() — cached, ดึงครั้งเดียว
  2. bi_core_agent    — generate SQL + viz + explain
  3. execute_sql_and_format(sql)
  4. ถ้า error → error_recovery_agent → retry execute ครั้งเดียว
  5. แสดงผล
"""

import gradio as gr
import asyncio
import pandas as pd
import altair as alt
import re
from dotenv import load_dotenv
from google.genai import types

from bi_agent import core_runner, recovery_runner
from bi_agent.tools import get_slim_schema, execute_sql_and_format

load_dotenv(dotenv_path='bi_agent/.env')

MAX_RETRIES = 1  # retry ได้แค่ 1 ครั้ง


# ============================================================================
# Schema Cache
# ============================================================================

_schema_cache: str = ""

def get_schema_cached() -> str:
    global _schema_cache
    if not _schema_cache:
        print("[CACHE] Loading slim schema...")
        _schema_cache = get_slim_schema()
        print(f"[CACHE] Slim schema: {len(_schema_cache)} chars")
    return _schema_cache


# ============================================================================
# Parsers
# ============================================================================

def clean_code_block(text: str) -> str:
    text = re.sub(r'```[a-zA-Z]*\n?', '', text)
    text = re.sub(r'```', '', text)
    return text.strip()


def parse_bi_response(response_text: str) -> dict:
    result = {'sql_query': '', 'chart_spec': '', 'explanation_text': ''}

    sql_match = re.search(r'=== SQL QUERY ===\s*\n(.*?)(?=\n===|\Z)', response_text, re.DOTALL)
    if sql_match:
        result['sql_query'] = clean_code_block(sql_match.group(1))

    viz_match = re.search(r'=== VISUALIZATION CODE ===\s*\n(.*?)(?=\n===|\Z)', response_text, re.DOTALL)
    if viz_match:
        result['chart_spec'] = clean_code_block(viz_match.group(1))

    exp_match = re.search(r'=== EXPLANATION ===\s*\n(.*?)(?=\n===|\Z)', response_text, re.DOTALL)
    if exp_match:
        result['explanation_text'] = exp_match.group(1).strip()

    return result


# ============================================================================
# Agent Runners
# ============================================================================

async def run_agent(runner, app_name: str, prompt: str, output_key: str) -> str:
    """Generic async agent runner — returns state value for output_key"""
    session = await runner.session_service.create_session(
        user_id='user', app_name=app_name
    )
    content = types.Content(role='user', parts=[types.Part(text=prompt)])

    per_author_state = {}
    async for event in runner.run_async(
        user_id='user', session_id=session.id, new_message=content
    ):
        author = getattr(event, 'author', '?')
        delta  = event.actions.state_delta if event.actions and event.actions.state_delta else {}
        if delta:
            per_author_state.setdefault(author, {}).update(delta)
            print(f"[EVENT] author={author} | delta={list(delta.keys())}")

    final_state = {}
    for state in per_author_state.values():
        final_state.update(state)

    return final_state.get(output_key, '')


async def run_bi_pipeline_async(user_question: str):
    print(f"\n{'='*50}\nUSER QUESTION: {user_question}\n{'='*50}")

    schema = get_schema_cached()

    # ── Step 1: bi_core_agent generate SQL + viz + explain ──
    core_prompt = f"""DATABASE SCHEMA:
{schema}

USER QUESTION: {user_question}

QUERY RESULTS: [write SQL first — viz code should use variable query_results as list of dicts]
"""
    print("[AGENT] Running bi_core_agent...")
    bi_response = await run_agent(core_runner, 'bi_agent', core_prompt, 'bi_response')
    print(f"[bi_response] {repr(bi_response[:200]) if bi_response else 'EMPTY'}")

    parsed    = parse_bi_response(bi_response)
    sql_query = parsed['sql_query']
    print(f"[PARSED SQL] {repr(sql_query[:150])}")

    # ── Step 2: Execute SQL ──
    df    = None
    error = None

    if sql_query:
        print("[TOOL] Executing SQL...")
        result = execute_sql_and_format(sql_query)
        print(f"[TOOL] row_count={result.get('row_count',0)}, error={result.get('error')}")

        if result.get('error'):
            error = result['error']
        elif result.get('data'):
            df = pd.DataFrame(result['data'])

    # ── Step 3: Error Recovery (ถ้า SQL พัง) ──
    if error and sql_query:
        print(f"[RECOVERY] SQL failed: {error}")
        print("[RECOVERY] Running error_recovery_agent...")

        recovery_prompt = f"""ORIGINAL SQL:
{sql_query}

ERROR MESSAGE:
{error}

DATABASE SCHEMA:
{schema}
"""
        recovered_sql = await run_agent(recovery_runner, 'bi_agent', recovery_prompt, 'recovered_sql')
        recovered_sql = clean_code_block(recovered_sql)
        print(f"[RECOVERY] Fixed SQL: {repr(recovered_sql[:150])}")

        if recovered_sql:
            print("[TOOL] Retrying with recovered SQL...")
            retry_result = execute_sql_and_format(recovered_sql)
            print(f"[TOOL] retry row_count={retry_result.get('row_count',0)}, error={retry_result.get('error')}")

            if not retry_result.get('error') and retry_result.get('data'):
                sql_query = recovered_sql
                df        = pd.DataFrame(retry_result['data'])
                error     = None
            else:
                # ยัง error อยู่ — แสดง recovered SQL แต่บอก error
                sql_query = recovered_sql
                error     = retry_result.get('error', error)

    return {
        'bi_response':      bi_response,
        'sql_query':        sql_query,
        'chart_spec':       parsed['chart_spec'],
        'explanation_text': parsed['explanation_text'],
        'df':               df,
        'error':            error,
    }


# ============================================================================
# Process Request
# ============================================================================

async def process_request_async(message: str):
    try:
        if not message.strip():
            return "Please enter a question", None, None, "Please enter a question"

        state = await run_bi_pipeline_async(message)

        sql_query        = state['sql_query']
        df               = state['df']
        chart_spec       = state['chart_spec']
        explanation_text = state['explanation_text']
        error            = state['error']

        # ถ้ายัง error อยู่ ใส่ไว้ใน sql output
        if error:
            sql_query += f"\n\n-- Error: {error}"

        print(f"[PARSED chart_spec] {repr(chart_spec[:150])}")

        # Execute chart code — skip ถ้าข้อมูลน้อยเกินไป หรือ SQL เป็นแค่ listing
        chart = None
        chart_note = ""
        sql_upper = sql_query.upper()
        has_aggregation = any(kw in sql_upper for kw in ['GROUP BY', 'COUNT(', 'SUM(', 'AVG(', 'MAX(', 'MIN('])
        has_ranking = 'ORDER BY' in sql_upper and df is not None and len(df.select_dtypes(include='number').columns) > 0
        is_listing = not has_aggregation and not has_ranking
        if df is not None and len(df) <= 2:
            chart_note = f"📊 Chart not shown — only {len(df)} row(s) returned. See Data table above."
        elif not chart_spec or chart_spec.strip() in ('', 'None', 'chart = None'):
            chart_note = "📊 Chart not shown — no visualization generated."
        elif chart_spec and df is not None and len(df) > 2:
            try:
                namespace = {
                    'alt': alt, 'pd': pd,
                    'df': df,
                    'query_results': df.to_dict('records')
                }
                exec(chart_spec, namespace)
                chart = namespace.get('chart')
                if chart is None:
                    print("[CHART] chart is None after exec")
                else:
                    print(f"[CHART] OK: {type(chart)}")
                if 'df' in namespace and namespace['df'] is not df:
                    df = namespace['df']
            except Exception as e:
                import traceback
                traceback.print_exc()
                print(f"[CHART ERROR] {e}")
                sql_query += f"\n\n-- Chart Error: {e}"

        return sql_query, df, chart, explanation_text, chart_note

    except Exception as e:
        import traceback
        traceback.print_exc()
        err = f"Error: {str(e)}"
        return err, None, None, err, ""


def process_request(message: str):
    try:
        return asyncio.run(process_request_async(message))
    except Exception as e:
        err = f"Error: {str(e)}"
        return err, None, None, err, ""


# ============================================================================
# Gradio UI
# ============================================================================

CSS = """
@import url('https://fonts.googleapis.com/css2?family=Bebas+Neue&family=DM+Sans:wght@300;400;500;600&display=swap');

/* ── Base ── */
body, .gradio-container {
    background: #111111 !important;
    font-family: 'DM Sans', sans-serif !important;
}
.gradio-container { max-width: 1400px !important; margin: 0 auto !important; padding: 0 2rem !important; }

/* ── Header ── */
.bi-header { padding: 2rem 0 1.5rem 0; border-bottom: 1px solid #222; margin-bottom: 1.5rem; }
.bi-header h1 {
    font-family: 'Bebas Neue', sans-serif !important;
    font-size: 2.4rem !important;
    font-weight: 400 !important;
    color: #f0f0f0 !important;
    letter-spacing: 0.05em !important;
    margin: 0 !important;
    line-height: 1 !important;
}
.bi-header h1 span { color: #ff4d00 !important; }
.bi-header p {
    color: #555 !important;
    font-size: 0.75rem !important;
    margin: 0.35rem 0 0 0 !important;
    letter-spacing: 0.1em !important;
    text-transform: uppercase !important;
}

/* ── Input fix ── */
.input-row { align-items: center !important; gap: 0.5rem !important; }
.input-row > div:first-child { flex: 1 !important; }
.input-row label > span { display: none !important; }
.input-row textarea {
    background: #1c1c1c !important;
    border: 1px solid #2e2e2e !important;
    border-radius: 6px !important;
    color: #e0e0e0 !important;
    font-size: 0.92rem !important;
    font-family: 'DM Sans', sans-serif !important;
    padding: 0.75rem 1rem !important;
    height: 48px !important;
    min-height: 48px !important;
    max-height: 48px !important;
    resize: none !important;
    overflow: hidden !important;
    line-height: 1.5 !important;
    display: flex !important;
    align-items: center !important;
}
.input-row textarea::placeholder { color: #444 !important; }
.input-row textarea:focus {
    border-color: #ff4d00 !important;
    box-shadow: 0 0 0 2px rgba(255,77,0,0.1) !important;
    outline: none !important;
}

/* ── Buttons ── */
.btn-analyze {
    background: #ff4d00 !important;
    border: none !important;
    border-radius: 6px !important;
    color: #fff !important;
    font-weight: 600 !important;
    font-size: 0.78rem !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    min-height: 48px !important;
    max-width: 130px !important;
    transition: background 0.15s, transform 0.1s !important;
    white-space: nowrap !important;
}
.btn-analyze:hover { background: #e04300 !important; transform: translateY(-1px) !important; }
.btn-clear {
    background: transparent !important;
    border: 1px solid #2e2e2e !important;
    border-radius: 6px !important;
    color: #555 !important;
    font-size: 0.78rem !important;
    letter-spacing: 0.06em !important;
    text-transform: uppercase !important;
    min-height: 48px !important;
    max-width: 90px !important;
    transition: border-color 0.15s, color 0.15s !important;
    white-space: nowrap !important;
}
.btn-clear:hover { border-color: #ff4d00 !important; color: #ff4d00 !important; }

/* ── Example tabs ── */
.example-tabs .tab-nav { border-bottom: 1px solid #222 !important; margin-bottom: 0.6rem !important; }
.example-tabs .tab-nav button {
    background: transparent !important;
    border: none !important;
    border-bottom: 2px solid transparent !important;
    color: #555 !important;
    font-size: 0.75rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    padding: 0.4rem 0.8rem !important;
    transition: color 0.15s !important;
    font-family: 'DM Sans', sans-serif !important;
}
.example-tabs .tab-nav button:hover { color: #ff4d00 !important; }
.example-tabs .tab-nav button.selected {
    color: #ff4d00 !important;
    border-bottom-color: #ff4d00 !important;
}
.example-tabs .tabitem { padding: 0.25rem 0 !important; }
.example-btn {
    background: #1a1a1a !important;
    border: 1px solid #262626 !important;
    border-radius: 5px !important;
    color: #666 !important;
    font-size: 0.78rem !important;
    padding: 0.3rem 0.75rem !important;
    cursor: pointer !important;
    transition: border-color 0.15s, color 0.15s !important;
    white-space: normal !important;
    word-break: break-word !important;
    text-align: left !important;
    font-family: 'DM Sans', sans-serif !important;
    line-height: 1.4 !important;
}
.example-btn:hover { border-color: #ff4d00 !important; color: #ff9966 !important; }

/* ── Section labels ── */
.section-label {
    font-size: 0.65rem !important;
    font-weight: 600 !important;
    letter-spacing: 0.14em !important;
    text-transform: uppercase !important;
    color: #ff4d00 !important;
    margin-bottom: 0.5rem !important;
    display: flex !important;
    align-items: center !important;
    gap: 0.4rem !important;
}

/* ── Panels ── */
.panel-box {
    background: #1a1a1a !important;
    border: 1px solid #242424 !important;
    border-radius: 8px !important;
    padding: 1.25rem 1.5rem !important;
    margin-bottom: 0.75rem !important;
}
.panel-box:last-child { margin-bottom: 0 !important; }

/* ── Code ── */
.panel-box .codemirror-wrapper { background: #111 !important; border-radius: 5px !important; }
.panel-box code { font-size: 0.8rem !important; }

/* ── DataFrame ── */
.panel-box table { font-size: 0.8rem !important; width: 100% !important; }
.panel-box thead th {
    background: #111 !important;
    color: #ff4d00 !important;
    font-weight: 600 !important;
    font-size: 0.7rem !important;
    letter-spacing: 0.08em !important;
    text-transform: uppercase !important;
    padding: 0.5rem 0.75rem !important;
    border-bottom: 1px solid #2a2a2a !important;
}
.panel-box tbody tr { border-bottom: 1px solid #1f1f1f !important; }
.panel-box tbody tr:hover { background: #202020 !important; }
.panel-box tbody td { color: #b0b0b0 !important; padding: 0.45rem 0.75rem !important; }

/* ── Insight ── */
.insight-text {
    color: #888 !important;
    font-size: 0.88rem !important;
    line-height: 1.7 !important;
    padding: 0.5rem 0.25rem !important;
}
.insight-text p { margin: 0 !important; }
.insight-text em { color: #555 !important; font-style: italic !important; }

/* ── Chart note ── */
.chart-note {
    color: #3a3a3a !important;
    font-size: 0.75rem !important;
    padding: 0.5rem 0 0 0 !important;
    letter-spacing: 0.03em !important;
}

/* ── Divider ── */
.divider { border: none !important; border-top: 1px solid #1e1e1e !important; margin: 1rem 0 !important; }
"""

with gr.Blocks(
    title="BI Agent",
    css=CSS,
    theme=gr.themes.Base(primary_hue="orange", neutral_hue="slate")
) as demo:

    # ── Header ──
    gr.HTML("""
    <div class="bi-header">
        <h1>BI <span>AGENT</span></h1>
        <p>Ask a question in plain language — get SQL, chart &amp; insight instantly</p>
    </div>
    """)

    # ── Input ──
    with gr.Row(elem_classes="input-row"):
        user_input = gr.Textbox(
            label="Question",
            placeholder="e.g.  What are the top 10 products by transfer price?",
            lines=1,
            scale=8,
        )
        submit_btn = gr.Button("Analyze →", scale=1, elem_classes="btn-analyze", min_width=120)
        clear_btn  = gr.Button("Clear", scale=1, elem_classes="btn-clear", min_width=80)

    # ── Categorized Examples ──
    with gr.Tabs(elem_classes="example-tabs"):
        with gr.TabItem("🛒 Products"):
            with gr.Row():
                eq1 = gr.Button("Top 10 products by transfer price", elem_classes="example-btn", scale=1)
                eq2 = gr.Button("List all Bikes category products", elem_classes="example-btn", scale=1)
                eq3 = gr.Button("Most expensive product?", elem_classes="example-btn", scale=1)
                eq4 = gr.Button("Count products per category", elem_classes="example-btn", scale=1)

        with gr.TabItem("📈 Sales"):
            with gr.Row():
                es1 = gr.Button("Monthly revenue trend", elem_classes="example-btn", scale=1)
                es2 = gr.Button("Country with highest revenue", elem_classes="example-btn", scale=1)
                es3 = gr.Button("Revenue by product category", elem_classes="example-btn", scale=1)
                es4 = gr.Button("Top 5 sales offices by amount", elem_classes="example-btn", scale=1)

        with gr.TabItem("💰 Finance"):
            with gr.Row():
                ef1 = gr.Button("Gross profit margin by category", elem_classes="example-btn", scale=1)
                ef2 = gr.Button("Average price per category", elem_classes="example-btn", scale=1)
                ef3 = gr.Button("Category with highest discount", elem_classes="example-btn", scale=1)
                ef4 = gr.Button("Revenue vs transfer price by product line", elem_classes="example-btn", scale=1)

    gr.HTML('<hr class="divider">')

    # ── Results: SQL + Insight | Data ──
    with gr.Row(equal_height=False):
        with gr.Column(scale=1):
            gr.HTML('<div class="section-label">🗄 SQL Query</div>')
            with gr.Group(elem_classes="panel-box"):
                sql_output = gr.Code(
                    label="", show_label=False,
                    language="sql",
                    value="-- your query will appear here",
                )

            gr.HTML('<div class="section-label">💬 Insight</div>')
            with gr.Group(elem_classes="panel-box"):
                explanation_output = gr.Markdown(
                    value="*Ask a question to see insights.*",
                    elem_classes="insight-text",
                )

        with gr.Column(scale=1):
            gr.HTML('<div class="section-label">📋 Data</div>')
            with gr.Group(elem_classes="panel-box"):
                data_output = gr.DataFrame(label="", show_label=False, wrap=True)

    # ── Chart full width ──
    gr.HTML('<div class="section-label" style="margin-top:0.5rem">📈 Visualization</div>')
    with gr.Group(elem_classes="panel-box"):
        chart_output      = gr.Plot(label="", show_label=False)
        chart_note_output = gr.Markdown(value="", elem_classes="chart-note")

    # ── Wiring: submit + clear ──
    def set_input(q): return q

    submit_btn.click(fn=process_request, inputs=[user_input],
        outputs=[sql_output, data_output, chart_output, explanation_output, chart_note_output])
    user_input.submit(fn=process_request, inputs=[user_input],
        outputs=[sql_output, data_output, chart_output, explanation_output, chart_note_output])
    clear_btn.click(
        fn=lambda: ("", "-- your query will appear here", None, None, "*Ask a question to see insights.*", ""),
        outputs=[user_input, sql_output, data_output, chart_output, explanation_output, chart_note_output])

    # ── Wiring: example buttons ──
    for btn, q in [
        (eq1, "What are the top 10 products by transfer price?"),
        (eq2, "List all products in the Bikes category"),
        (eq3, "What is the most expensive product?"),
        (eq4, "How many products are there in each category?"),
        (es1, "Show monthly revenue trend"),
        (es2, "Which sales country has the highest revenue?"),
        (es3, "Revenue by product category this year"),
        (es4, "Top 5 sales offices by total sales amount"),
        (ef1, "What is the gross profit margin by category?"),
        (ef2, "Show me product categories and their average prices"),
        (ef3, "Which category has the highest average discount?"),
        (ef4, "Compare revenue vs transfer price by product line"),
    ]:
        btn.click(fn=set_input, inputs=gr.State(q), outputs=user_input)


if __name__ == "__main__":
    print("[STARTUP] Pre-loading slim schema cache...")
    get_schema_cached()
    demo.launch()