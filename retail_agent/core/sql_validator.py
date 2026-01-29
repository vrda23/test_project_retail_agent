"""SQL Validation and Error Handling Module.

Implements Requirement #5: Resilience & Graceful Error Handling.
- Validates SQL syntax before execution
- Detects common errors and attempts self-correction
- Provides helpful error messages without exposing internals
"""
import re
from typing import Tuple, Optional
from dataclasses import dataclass

# The dataset we're working with
DATASET = "bigquery-public-data.thelook_ecommerce"
VALID_TABLES = {"orders", "order_items", "products", "users"}


@dataclass
class ValidationResult:
    """Result of SQL validation."""
    is_valid: bool
    error_message: Optional[str] = None
    corrected_sql: Optional[str] = None
    error_type: Optional[str] = None


@dataclass
class ExecutionError:
    """Structured error from SQL execution."""
    error_type: str
    message: str
    original_sql: str
    suggestion: Optional[str] = None
    can_retry: bool = False


def validate_sql_syntax(sql: str) -> ValidationResult:
    """Basic SQL syntax validation before sending to BigQuery.
    
    Checks for common issues that can be caught statically.
    """
    sql_clean = sql.strip()
    
    # Check for empty query
    if not sql_clean:
        return ValidationResult(
            is_valid=False,
            error_message="Empty SQL query provided.",
            error_type="empty_query"
        )
    
    # Check for dangerous operations (should be read-only)
    dangerous_keywords = ["DELETE", "DROP", "TRUNCATE", "INSERT", "UPDATE", "ALTER", "CREATE"]
    sql_upper = sql_clean.upper()
    for keyword in dangerous_keywords:
        if re.search(rf'\b{keyword}\b', sql_upper):
            return ValidationResult(
                is_valid=False,
                error_message=f"Write operations ({keyword}) are not allowed. Database is read-only.",
                error_type="write_operation"
            )
    
    # Check for SELECT statement
    if not sql_upper.strip().startswith("SELECT"):
        return ValidationResult(
            is_valid=False,
            error_message="Only SELECT queries are allowed.",
            error_type="non_select"
        )
    
    # Check for table references
    tables_found = []
    for table in VALID_TABLES:
        if table in sql_clean.lower():
            tables_found.append(table)
    
    if not tables_found:
        return ValidationResult(
            is_valid=False,
            error_message=f"Query must reference at least one valid table: {', '.join(VALID_TABLES)}",
            error_type="no_valid_table"
        )
    
    return ValidationResult(is_valid=True)


def fix_common_errors(sql: str, error_message: str) -> Tuple[Optional[str], str]:
    """Attempt to fix common SQL errors.
    
    Returns:
        Tuple of (corrected_sql or None, explanation)
    """
    error_lower = error_message.lower()
    
    # Fix: Missing backticks around table names
    if "not found" in error_lower and "table" in error_lower:
        corrected = sql
        for table in VALID_TABLES:
            # Replace unquoted table references with fully qualified names
            pattern = rf'\b{table}\b(?!\s*\.)'
            replacement = f"`{DATASET}.{table}`"
            corrected = re.sub(pattern, replacement, corrected, flags=re.IGNORECASE)
        
        if corrected != sql:
            return corrected, "Fixed table references to use fully qualified names."
    
    # Fix: Column ambiguity in JOINs
    if "ambiguous" in error_lower:
        return None, "Column name is ambiguous. Please specify the table alias (e.g., orders.user_id instead of user_id)."
    
    # Fix: Syntax error near specific keyword
    if "syntax error" in error_lower:
        # Check for common issues
        if "group by" in sql.lower() and "order by" in sql.lower():
            # Check if GROUP BY comes after ORDER BY (wrong order)
            group_pos = sql.lower().find("group by")
            order_pos = sql.lower().find("order by")
            if group_pos > order_pos:
                # Swap them
                corrected = sql[:order_pos] + sql[group_pos:sql.lower().find("order by", group_pos) if "order by" in sql.lower()[group_pos:] else len(sql)]
                return None, "GROUP BY should come before ORDER BY. Please restructure the query."
    
    # Fix: Invalid column name
    if "unrecognized name" in error_lower or "unknown field" in error_lower:
        return None, "One or more column names are invalid. Please check the table schema."
    
    # Fix: Type mismatch
    if "type mismatch" in error_lower or "cannot coerce" in error_lower:
        return None, "There's a data type mismatch. Ensure you're comparing compatible types."
    
    return None, "Unable to automatically fix this error."


def parse_bigquery_error(error: Exception) -> ExecutionError:
    """Parse BigQuery exception into a structured error.
    
    Provides user-friendly messages without exposing system internals.
    """
    error_str = str(error)
    
    # Categorize the error
    if "400" in error_str and "syntax" in error_str.lower():
        return ExecutionError(
            error_type="syntax_error",
            message="The SQL query has a syntax error.",
            original_sql="",
            suggestion="Check for missing commas, parentheses, or incorrect keywords.",
            can_retry=True
        )
    
    if "404" in error_str or "not found" in error_str.lower():
        return ExecutionError(
            error_type="not_found",
            message="A table or column referenced in the query was not found.",
            original_sql="",
            suggestion="Verify table and column names against the schema.",
            can_retry=True
        )
    
    if "403" in error_str or "permission" in error_str.lower():
        return ExecutionError(
            error_type="permission_error",
            message="Access denied to the requested resource.",
            original_sql="",
            suggestion="This may be a temporary issue. Please try again.",
            can_retry=False
        )
    
    if "timeout" in error_str.lower() or "deadline" in error_str.lower():
        return ExecutionError(
            error_type="timeout",
            message="The query took too long to execute.",
            original_sql="",
            suggestion="Try simplifying the query or adding LIMIT clause.",
            can_retry=True
        )
    
    if "resources exceeded" in error_str.lower():
        return ExecutionError(
            error_type="resource_limit",
            message="Query exceeded resource limits.",
            original_sql="",
            suggestion="Simplify the query or reduce the data being processed.",
            can_retry=False
        )
    
    # Generic error
    return ExecutionError(
        error_type="unknown",
        message="An error occurred while executing the query.",
        original_sql="",
        suggestion="Please try rephrasing your question.",
        can_retry=True
    )


def validate_result(df, original_question: str) -> dict:
    """Validate that query results make sense for the question.
    
    Basic sanity checks on the returned data.
    """
    issues = []
    
    if df is None:
        return {"valid": False, "issues": ["Query returned no result object."]}
    
    if df.empty:
        issues.append("Query returned no data. This might be expected for very specific filters.")
    
    if len(df) > 10000:
        issues.append(f"Query returned {len(df)} rows. Consider adding a LIMIT clause for better performance.")
    
    # Check for all NULL columns
    null_columns = [col for col in df.columns if df[col].isna().all()]
    if null_columns:
        issues.append(f"Columns with all NULL values: {', '.join(null_columns)}")
    
    return {
        "valid": len(issues) == 0 or (len(issues) == 1 and "no data" in issues[0].lower()),
        "issues": issues,
        "row_count": len(df),
        "column_count": len(df.columns)
    }


class SQLErrorHandler:
    """Handles SQL errors with retry logic and self-correction."""
    
    def __init__(self, max_retries: int = 2):
        self.max_retries = max_retries
        self.attempt_history = []
    
    def handle_error(self, sql: str, error: Exception) -> dict:
        """Process an error and determine next steps.
        
        Returns:
            dict with keys:
                - should_retry: bool
                - corrected_sql: optional corrected query
                - user_message: message to show user
                - internal_log: detailed error for logging
        """
        parsed_error = parse_bigquery_error(error)
        parsed_error.original_sql = sql
        
        self.attempt_history.append({
            "sql": sql,
            "error": parsed_error
        })
        
        # Check if we've exceeded retries
        if len(self.attempt_history) >= self.max_retries:
            return {
                "should_retry": False,
                "corrected_sql": None,
                "user_message": f"I encountered an issue: {parsed_error.message} {parsed_error.suggestion or ''}",
                "internal_log": parsed_error
            }
        
        # Attempt to fix if error is retryable
        if parsed_error.can_retry:
            corrected, explanation = fix_common_errors(sql, str(error))
            if corrected:
                return {
                    "should_retry": True,
                    "corrected_sql": corrected,
                    "user_message": f"Adjusting query: {explanation}",
                    "internal_log": parsed_error
                }
        
        return {
            "should_retry": False,
            "corrected_sql": None,
            "user_message": f"I couldn't complete this query: {parsed_error.message} {parsed_error.suggestion or ''}",
            "internal_log": parsed_error
        }
    
    def reset(self):
        """Reset attempt history for new query."""
        self.attempt_history = []
