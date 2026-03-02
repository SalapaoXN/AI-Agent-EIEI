import sys
import os
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
import pandas as pd
import json
import altair as alt


# Add root directory to path to find app.py and bi_agent
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import run_bi_pipeline_async

app = FastAPI(title="BI Agent API")

# Enable CORS so your HTML file can talk to this server
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

@app.get("/api/analyze")
async def analyze(question: str):
    state = await run_bi_pipeline_async(question)
    df = state.get('df')
    chart_spec_python = state.get('chart_spec', "")
    
    final_chart_json = None
    
    if df is not None and chart_spec_python:
        try:
            # 1. Prepare the environment just like in your app.py
            namespace = {
                'alt': alt, 'pd': pd, 
                'df': df, 
                'query_results': df.to_dict('records')
            }
            # 2. Execute the Python code string to create the 'chart' object
            exec(chart_spec_python, namespace)
            chart_obj = namespace.get('chart')
            
            # 3. Convert the Altair chart object to a JSON string
            if chart_obj:
                final_chart_json = chart_obj.to_json() 
        except Exception as e:
            print(f"Chart conversion error: {e}")

    return {
        "sql": state.get('sql_query', ""),
        "explanation": state.get('explanation_text', ""),
        "chart_spec": final_chart_json, # Now this is a valid JSON string
        "data": df.to_dict(orient="records") if df is not None else [],
        "error": state.get('error')
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)