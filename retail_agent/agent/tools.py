"""Agent Tools Module.

Defines the tools available to the LangGraph agent.
"""
import logging
import time
from typing import Annotated

from langchain_core.tools import tool

from ..core.bq_client import BigQueryRunner
from ..core.sql_validator import VALID_TABLES
from ..core.metrics import get_metrics
from ..knowledge.golden_bucket import get_retriever

logger = logging.getLogger(__name__)

# Lazy initialization of BigQuery client
_bq_client: BigQueryRunner | None = None


def get_bq_client() -> BigQueryRunner:
    """Get or create BigQuery client singleton."""
    global _bq_client
    if _bq_client is None:
        _bq_client = BigQueryRunner()
    return _bq_client


@tool
def execute_sql_query(
    sql_query: Annotated[str, "The SQL query to execute against BigQuery"]
) -> str:
    """Execute a SQL query against the retail database and return results.
    
    The query should use fully qualified table names like:
    `bigquery-public-data.thelook_ecommerce.orders`
    
    Results will have PII automatically masked for privacy.
    """
    logger.info(f"Executing SQL query")
    metrics = get_metrics()
    
    try:
        client = get_bq_client()
        
        # Time the SQL execution
        start_time = time.time()
        result = client.execute_query(sql_query, mask_pii=True, validate=True)
        execution_time_ms = (time.time() - start_time) * 1000
        
        if not result["success"]:
            # Record error metrics
            metrics.record_sql_execution(execution_time_ms, success=False)
            metrics.record_error("sql_error", result.get('error', 'Unknown error'))
            return f"Query failed: {result.get('error', 'Unknown error')}"
        
        df = result["data"]
        
        # Record success metrics
        pii_count = len(result.get("pii_warning", {}).get("pii_columns", [])) if result.get("pii_warning") else 0
        metrics.record_sql_execution(execution_time_ms, success=True)
        metrics.record_sql_result(row_count=len(df), pii_columns=pii_count)
        
        if df.empty:
            return "Query executed successfully but returned no results."
        
        # Format results for the agent
        row_count = result["row_count"]
        
        # Limit display for large results
        if row_count > 20:
            display_df = df.head(20)
            output = f"Query returned {row_count} rows. Showing first 20:\n\n"
        else:
            display_df = df
            output = f"Query returned {row_count} rows:\n\n"
        
        output += display_df.to_markdown(index=False)
        
        # Add PII warning if applicable
        if result.get("pii_warning"):
            output += "\n\n⚠️ Note: Some columns contained PII and have been automatically masked."
        
        return output
        
    except Exception as e:
        logger.error(f"Tool execution failed: {e}")
        metrics.record_error("tool_exception", str(e))
        return f"Error executing query: {str(e)}"


@tool
def get_table_schema(
    table_name: Annotated[str, "Name of the table (orders, order_items, products, users)"]
) -> str:
    """Get the schema (column names and types) for a specific table.
    
    Available tables: orders, order_items, products, users
    """
    if table_name not in VALID_TABLES:
        return f"Invalid table name. Available tables: {', '.join(VALID_TABLES)}"
    
    try:
        client = get_bq_client()
        schema = client.get_table_schema(table_name)
        
        output = f"Schema for table '{table_name}':\n\n"
        output += "| Column | Type | Mode |\n"
        output += "|--------|------|------|\n"
        
        for field in schema:
            pii_marker = " ⚠️PII" if field["name"] in ["first_name", "last_name", "email", "street_address"] else ""
            output += f"| {field['name']}{pii_marker} | {field['type']} | {field['mode']} |\n"
        
        return output
        
    except Exception as e:
        logger.error(f"Failed to get schema: {e}")
        return f"Error getting schema: {str(e)}"


@tool
def search_similar_analyses(
    question: Annotated[str, "The business question to find similar analyses for"]
) -> str:
    """Search for similar historical analyses from the Golden Knowledge Bucket.
    
    Returns relevant past Question → SQL → Report examples that analysts have created.
    Use this to understand how similar questions were answered before.
    """
    metrics = get_metrics()
    
    # Time RAG retrieval
    start_time = time.time()
    retriever = get_retriever()
    trios = retriever.retrieve(question, top_k=2)
    retrieval_time_ms = (time.time() - start_time) * 1000
    
    # Record RAG metrics
    top_score = trios[0].similarity_score if trios else 0.0
    metrics.record_rag_retrieval(retrieval_time_ms, top_score, len(trios))
    
    if not trios:
        return "No similar historical analyses found in the knowledge base."
    
    output = "Found similar historical analyses:\n\n"
    
    for i, trio in enumerate(trios, 1):
        output += f"### Similar Analysis {i}\n"
        output += f"**Original Question:** {trio.question}\n"
        output += f"**Category:** {trio.category}\n"
        output += f"**Relevance Score:** {trio.similarity_score:.0%}\n"
        output += f"**SQL Query Used:**\n```sql\n{trio.sql.strip()}\n```\n"
        output += f"**Analyst Notes:** {trio.analyst_report[:300]}...\n\n"
    
    return output


@tool  
def list_available_tables() -> str:
    """List all available tables in the retail database with brief descriptions."""
    return """Available tables in bigquery-public-data.thelook_ecommerce:

| Table | Description | Key Columns |
|-------|-------------|-------------|
| orders | Customer order records | order_id, user_id, status, created_at |
| order_items | Individual line items in orders | order_id, product_id, sale_price |
| products | Product catalog | id, name, brand, category, retail_price |
| users | Customer information (contains PII) | id, age, gender, city, country, traffic_source |

Note: The users table contains PII (names, emails, addresses) which will be automatically masked in query results.
"""


# Export all tools for the agent
ALL_TOOLS = [
    execute_sql_query,
    get_table_schema,
    search_similar_analyses,
    list_available_tables
]
