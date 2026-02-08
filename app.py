"""
Gradio UI for the Business Intelligence Agent Pipeline.

Optimized for Gemini quota: Uses 1 API call instead of 5 per question
"""

import gradio as gr
import asyncio
import os
import pandas as pd
import altair as alt
import re
from dotenv import load_dotenv
from google.genai import types

# Import root agent runner
from bi_agent import root_runner

# Load environment variables from bi_agent/.env
load_dotenv(dotenv_path='bi_agent/.env')


def parse_unified_response(response_text: str) -> dict:
    """
    Parse unified agent response into structured components.
    
    Expected format:
    === SQL QUERY ===
    [SQL here]
    
    === VISUALIZATION CODE ===
    [Python code here]
    
    === EXPLANATION ===
    [Explanation here]
    
    Returns:
        dict with keys: sql_query, chart_spec, explanation_text
    """
    result = {
        'sql_query': '',
        'chart_spec': '',
        'explanation_text': ''
    }
    
    # Extract SQL query
    sql_match = re.search(r'=== SQL QUERY ===\s*\n(.*?)(?:\n\n===|\n===|$)', response_text, re.DOTALL)
    if sql_match:
        result['sql_query'] = sql_match.group(1).strip()
    
    # Extract visualization code
    viz_match = re.search(r'=== VISUALIZATION CODE ===\s*\n(.*?)(?:\n\n===|\n===|$)', response_text, re.DOTALL)
    if viz_match:
        result['chart_spec'] = viz_match.group(1).strip()
    
    # Extract explanation
    explanation_match = re.search(r'=== EXPLANATION ===\s*\n(.*?)$', response_text, re.DOTALL)
    if explanation_match:
        result['explanation_text'] = explanation_match.group(1).strip()
    
    return result


async def run_bi_pipeline_async(user_question: str):
    """
    Run the unified BI agent (1 API call instead of 5).
    """
    print(f"\n=== USER QUESTION ===")
    print(user_question)
    
    # Create session
    session = await root_runner.session_service.create_session(
        user_id='user',
        app_name='bi_agent'
    )

    # Create user message
    content = types.Content(
        role='user',
        parts=[types.Part(text=user_question)]
    )

    # Run the unified agent
    events_async = root_runner.run_async(
        user_id='user',
        session_id=session.id,
        new_message=content
    )

    # Extract bi_response from state
    bi_response = ''
    all_state = {}
    
    async for event in events_async:
        if event.actions and event.actions.state_delta:
            all_state.update(event.actions.state_delta)
            if 'bi_response' in event.actions.state_delta:
                bi_response = event.actions.state_delta['bi_response']
    
    print(f"\n=== ALL STATE KEYS ===")
    print(list(all_state.keys()))
    
    print(f"\n=== BI RESPONSE ===")
    print(bi_response[:500] if bi_response else "EMPTY!")
    
    # Parse the unified response
    parsed = parse_unified_response(bi_response)
    
    print(f"\n=== PARSED RESULTS ===")
    print(f"SQL Query: {parsed.get('sql_query', 'NONE')[:100]}")
    print(f"Chart Spec: {parsed.get('chart_spec', 'NONE')[:100]}")
    print(f"Explanation: {parsed.get('explanation_text', 'NONE')[:100]}")
    
    return parsed

async def process_request_async(message: str):
    """
    Process user request through the unified BI agent.

    Args:
        message: User's natural language question

    Returns:
        Tuple of (sql_query, df, chart, explanation_text)
    """
    try:
        # Validate input
        if not message.strip():
            return "Error: Please enter a question", None, None, "Error: No question provided"

        # Run the unified BI agent (1 API call)
        results = await run_bi_pipeline_async(message)

        # Extract and clean SQL query
        sql_query = results.get('sql_query', '')
        sql_query = sql_query.strip()
        
        # Remove markdown if present
        if sql_query.startswith("```sql"):
            sql_query = sql_query.replace("```sql", "").replace("```", "").strip()
        elif sql_query.startswith("```"):
            sql_query = sql_query.replace("```", "").strip()

        # Extract chart specification and explanation
        chart_spec = results.get('chart_spec', '')
        explanation_text = results.get('explanation_text', '')

        # Execute the chart specification to get data and chart
        chart = None
        df = None
        
        if chart_spec:
            try:
                # Clean chart spec
                chart_spec_clean = chart_spec.strip()
                if chart_spec_clean.startswith("```python"):
                    chart_spec_clean = chart_spec_clean.replace("```python", "").replace("```", "").strip()
                elif chart_spec_clean.startswith("```"):
                    chart_spec_clean = chart_spec_clean.replace("```", "").strip()

                # Create namespace and execute chart code
                namespace = {
                    'alt': alt,
                    'pd': pd
                }

                exec(chart_spec_clean, namespace)

                # Extract chart and data
                if 'chart' in namespace:
                    chart = namespace['chart']
                
                if 'df' in namespace:
                    df = namespace['df']
                elif 'data' in namespace:
                    # If data dict exists, create DataFrame from it
                    df = pd.DataFrame(namespace['data'])
                    
            except Exception as e:
                error_msg = f"Chart generation error: {str(e)}"
                print(error_msg)
                import traceback
                traceback.print_exc()
                sql_query = f"{sql_query}\n\n-- Chart Error: {error_msg}"

        # Return all four outputs
        return sql_query, df, chart, explanation_text

    except Exception as e:
        error_msg = f"Error: {str(e)}"
        print(f"Full error: {e}")
        import traceback
        traceback.print_exc()
        return error_msg, None, None, error_msg


def process_request(message: str):
    """
    Synchronous wrapper for Gradio.

    Database credentials are read from environment variables in bi_agent/.env
    """
    try:
        sql_query, df, chart, explanation = asyncio.run(
            process_request_async(message)
        )
        return sql_query, df, chart, explanation
    except Exception as e:
        error_msg = f"Error: {str(e)}"
        return error_msg, None, None, error_msg


# ============================================================================
# Gradio UI
# ============================================================================

with gr.Blocks(title="Business Intelligence Agent") as demo:
    gr.Markdown("""
    # Business Intelligence Agent (Google ADK + Gemini)

    **Optimized for Gemini Free Tier** - Uses **1 API call** per question instead of 5!

    This unified agent:
    1. ✅ Retrieves database schema
    2. ✅ Generates SQL query
    3. ✅ Executes query
    4. ✅ Creates visualization
    5. ✅ Provides business insights

    **All in ONE API call!** 🚀

    Database credentials are configured in `bi_agent/.env`

    Enter your question below and click "Analyze Data".
    """)

    with gr.Row():
        user_input = gr.Textbox(
            label="Your Question",
            placeholder="e.g., 'What are the top 10 products by price?'",
            lines=3
        )

    with gr.Row():
        submit_btn = gr.Button("Analyze Data", variant="primary")
        clear_btn = gr.Button("Clear")

    gr.Markdown("## Results")

    # Four output panels
    with gr.Row():
        with gr.Column(scale=1):
            gr.Markdown("### Generated SQL")
            sql_output = gr.Code(
                label="SQL Query",
                language="sql",
                value="-- Waiting for input..."
            )

        with gr.Column(scale=1):
            gr.Markdown("### Query Results")
            data_output = gr.DataFrame(
                label="Data Table",
                wrap=True
            )

    with gr.Row():
        with gr.Column(scale=1):
            gr.Markdown("### Visualization")
            chart_output = gr.Plot(label="Chart")

        with gr.Column(scale=1):
            gr.Markdown("### Insights")
            explanation_output = gr.Markdown(
                value="*Waiting for input...*"
            )

    # Examples
    gr.Examples(
        examples=[
            ["What are the top 10 products by transfer price?"],
            ["Show me the product categories and their average prices"],
            ["List all products in the Bikes category"],
            ["How many products are there in each category?"],
            ["What is the most expensive product?"],
        ],
        inputs=user_input
    )

    # Button actions
    submit_btn.click(
        fn=process_request,
        inputs=[user_input],
        outputs=[sql_output, data_output, chart_output, explanation_output]
    )

    clear_btn.click(
        fn=lambda: (
            "",
            "-- Waiting for input...",
            None,
            None,
            "*Waiting for input...*"
        ),
        inputs=None,
        outputs=[user_input, sql_output, data_output, chart_output, explanation_output]
    )


if __name__ == "__main__":
    demo.launch()