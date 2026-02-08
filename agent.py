"""
Simplified single-agent BI pipeline - uses only 1 API call per question
"""

from google.adk.agents.llm_agent import LlmAgent
from google.adk.runners import InMemoryRunner
from bi_agent.tools import execute_sql_and_format, get_database_schema

GEMINI_MODEL = "gemini-2.5-flash"


# ============================================================================
# Single Unified Agent - ทำทุกอย่างในครั้งเดียว
# ============================================================================

unified_bi_agent = LlmAgent(
    model=GEMINI_MODEL,
    name="unified_bi_agent",
    instruction="""
You are a Business Intelligence assistant that converts natural language questions into insights.

WORKFLOW - Complete all steps in ONE response:

STEP 1: GET SCHEMA
- Call get_database_schema tool first
- Study the available tables and columns

STEP 2: GENERATE SQL
- Write a SQL SELECT query based on the question
- Use proper table names from schema
- Use TOP N for limiting results
- SQL should be executable on Microsoft SQL Server

STEP 3: EXECUTE QUERY
- Call execute_sql_and_format tool with your SQL query
- Check if query succeeded or failed

STEP 4: CREATE VISUALIZATION CODE
- Generate Python code using pandas and Altair
- Create a chart appropriate for the data type
- Code must assign chart to variable 'chart'

STEP 5: EXPLAIN RESULTS
- Provide 2-4 sentence business insight
- Use plain English, include specific numbers
- No technical jargon

OUTPUT FORMAT:
Return your response in this exact format:

=== SQL QUERY ===
[Your SQL query here - raw SQL, no markdown]

=== VISUALIZATION CODE ===
```python
[Your Python code here]
```

=== EXPLANATION ===
[Your 2-4 sentence explanation here]

IMPORTANT:
- If query fails, explain the error and suggest fix
- If no data returned, say so clearly
- Keep visualizations simple and clear
- Focus on actionable business insights
""",
    tools=[get_database_schema, execute_sql_and_format],
    output_key="bi_response"
)

# Runner for unified agent
root_agent = unified_bi_agent
root_runner = InMemoryRunner(agent=root_agent, app_name='bi_agent')

# Export for compatibility
text_to_sql_agent = unified_bi_agent
text_to_sql_runner = root_runner
sql_executor_agent = unified_bi_agent
data_formatter_agent = unified_bi_agent
visualization_agent = unified_bi_agent
explanation_agent = unified_bi_agent
insight_pipeline = unified_bi_agent
insight_runner = root_runner

GEMINI_MODEL = GEMINI_MODEL