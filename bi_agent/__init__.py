"""
Business Intelligence Agent Package
"""

from bi_agent.agent import (
    root_agent, root_runner,
    bi_core_agent, core_runner,
    error_recovery_agent, recovery_runner,
    # Legacy aliases
    unified_bi_agent, query_validator_agent, follow_up_suggester_agent,
    text_to_sql_agent, text_to_sql_runner,
    sql_executor_agent, data_formatter_agent,
    visualization_agent, explanation_agent,
    insight_pipeline, insight_runner,
    GEMINI_MODEL
)

from bi_agent.bi_service import BIService
from bi_agent.tools import DatabaseTools, execute_sql_and_format, get_database_schema, get_slim_schema

__all__ = [
    'root_agent', 'root_runner',
    'bi_core_agent', 'core_runner',
    'error_recovery_agent', 'recovery_runner',
    'unified_bi_agent', 'query_validator_agent', 'follow_up_suggester_agent',
    'text_to_sql_agent', 'text_to_sql_runner',
    'sql_executor_agent', 'data_formatter_agent',
    'visualization_agent', 'explanation_agent',
    'insight_pipeline', 'insight_runner',
    'GEMINI_MODEL',
    'BIService', 'DatabaseTools',
    'execute_sql_and_format', 'get_database_schema', 'get_slim_schema',
]