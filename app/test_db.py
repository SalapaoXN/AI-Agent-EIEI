"""
Test database connection and schema retrieval
"""
from bi_agent.db import test_connection, get_database_schema

# Test connection
success, message = test_connection()
print(message)

if success:
    print("\n" + "="*50)
    print("Database Schema:")
    print("="*50)
    schema = get_database_schema()
    print(schema)