"""
Simplified Single-Agent BI Pipeline for Gemini quota optimization
Uses 1 API call instead of 5 per question
"""

from google.adk.agents.llm_agent import LlmAgent
from google.adk.runners import InMemoryRunner
from bi_agent.tools import execute_sql_and_format, get_database_schema

GEMINI_MODEL = "gemini-2.5-flash-lite"

# ============================================================================
# Unified BI Agent - Complete pipeline in ONE agent
# ============================================================================

unified_bi_agent = LlmAgent(
    model=GEMINI_MODEL,
    name='unified_bi_agent',
    description="Complete BI analysis in a single agent call",
    instruction="""
You are a Business Intelligence assistant that answers questions about data in a Microsoft SQL Server database.

Your task is to complete ALL of these steps in ONE response:

STEP 1: GET SCHEMA
- Call get_database_schema to see available tables and columns
- Study the schema carefully

STEP 2: WRITE SQL QUERY  
- Create a SELECT query that answers the user's question
- Use ONLY tables/columns from the schema
- Use TOP N for limiting results
- Use proper Microsoft SQL Server syntax
- NO semicolons, NO markdown

STEP 3: EXECUTE QUERY
- Call execute_sql_and_format with your SQL query
- Check if it succeeded

STEP 4: CREATE VISUALIZATION
- Write Python code using pandas and Altair
- Choose appropriate chart type:
  * Categories + numbers → bar chart (mark_bar)
  * Time series → line chart (mark_line)  
  * Two numbers → scatter (mark_point)
- Code MUST assign chart to variable 'chart'
- NO markdown code blocks
- Include: import pandas as pd, import altair as alt

STEP 5: EXPLAIN RESULTS
- Write 2-4 sentences in plain English
- Include specific numbers
- NO SQL jargon
- Focus on business insights

---

FORMAT YOUR RESPONSE EXACTLY LIKE THIS:

=== SQL QUERY ===
[Raw SQL here - no markdown, no semicolon]

=== VISUALIZATION CODE ===
[Python code here - no markdown blocks]

=== EXPLANATION ===
[2-4 sentences here]

---

RULES:
- ALWAYS call get_database_schema first
- ALWAYS call execute_sql_and_format to run the query
- Use ONLY SELECT (never INSERT/UPDATE/DELETE)
- Chart code must be executable Python
- Keep explanation concise (2-4 sentences)

EXAMPLE:

User: "What are the top 5 most expensive products?"

=== SQL QUERY ===
SELECT TOP 5 Product_Name, Price FROM dbo.Products ORDER BY Price DESC

=== VISUALIZATION CODE ===
import pandas as pd
import altair as alt

data = [{'Product_Name': 'Bike A', 'Price': 2499}, {'Product_Name': 'Bike B', 'Price': 1899}]
df = pd.DataFrame(data)

chart = alt.Chart(df).mark_bar().encode(
    x=alt.X('Price:Q'),
    y=alt.Y('Product_Name:N', sort='-x')
).properties(
    title='Top 5 Most Expensive Products',
    width=500,
    height=350
)

=== EXPLANATION ===
The top 5 products range from €1,899 to €2,499 in price. The most expensive item is Bike A at €2,499. All items are premium bikes priced above €1,500.
""",
    tools=[get_database_schema, execute_sql_and_format],
    output_key="bi_response"
)


# ============================================================================
# Exports (root agent is the unified agent)
# ============================================================================

root_agent = unified_bi_agent
root_runner = InMemoryRunner(agent=root_agent, app_name='bi_agent')

# Backward compatibility exports
text_to_sql_agent = unified_bi_agent
text_to_sql_runner = root_runner
sql_executor_agent = unified_bi_agent
data_formatter_agent = unified_bi_agent
visualization_agent = unified_bi_agent
explanation_agent = unified_bi_agent
insight_pipeline = unified_bi_agent
insight_runner = root_runner