"""Evaluation Test Suite for Quality Assurance.

Implements Requirement #6: Quality Assurance.
Verifies that generated SQL actually answers the user's intent.
"""
import json
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List, Optional
from dataclasses import dataclass, asdict, field

# Test cases for evaluation
TEST_CASES = [
    # === CUSTOMER ANALYSIS ===
    {
        "id": "qa_001",
        "category": "customer_analysis",
        "question": "Who are the top 5 customers by total spending?",
        "expected": {
            "tables": ["order_items", "users"],
            "columns_present": ["user_id"],
            "aggregation": "SUM",
            "order_direction": "DESC",
            "has_limit": True,
            "description": "Should aggregate sale_price by user and sort descending"
        }
    },
    {
        "id": "qa_002",
        "category": "customer_analysis",
        "question": "How many customers do we have in each country?",
        "expected": {
            "tables": ["users"],
            "columns_present": ["country"],
            "aggregation": "COUNT",
            "has_group_by": True,
            "description": "Should count users grouped by country"
        }
    },
    {
        "id": "qa_003",
        "category": "customer_analysis",
        "question": "What is the average age of our customers?",
        "expected": {
            "tables": ["users"],
            "columns_present": ["age"],
            "aggregation": "AVG",
            "description": "Should calculate average of age column"
        }
    },
    
    # === REVENUE ANALYSIS ===
    {
        "id": "qa_004",
        "category": "revenue",
        "question": "What is the total revenue for the last 12 months?",
        "expected": {
            "tables": ["order_items"],
            "columns_present": ["sale_price", "created_at"],
            "aggregation": "SUM",
            "has_date_filter": True,
            "description": "Should sum sale_price with date filter for last 12 months"
        }
    },
    {
        "id": "qa_005",
        "category": "revenue",
        "question": "Show me monthly revenue trend",
        "expected": {
            "tables": ["order_items"],
            "columns_present": ["sale_price"],
            "aggregation": "SUM",
            "has_group_by": True,
            "has_date_formatting": True,
            "description": "Should sum sale_price grouped by month"
        }
    },
    
    # === PRODUCT ANALYSIS ===
    {
        "id": "qa_006",
        "category": "product",
        "question": "What are the best selling products?",
        "expected": {
            "tables": ["order_items", "products"],
            "columns_present": ["product_id"],
            "aggregation": "COUNT|SUM",  # Either count or sum
            "order_direction": "DESC",
            "description": "Should count/sum products and sort descending"
        }
    },
    {
        "id": "qa_007",
        "category": "product",
        "question": "Which product categories generate the most revenue?",
        "expected": {
            "tables": ["order_items", "products"],
            "columns_present": ["category", "sale_price"],
            "aggregation": "SUM",
            "has_group_by": True,
            "order_direction": "DESC",
            "description": "Should sum revenue grouped by category"
        }
    },
    {
        "id": "qa_008",
        "category": "product",
        "question": "What are the top 10 brands by sales volume?",
        "expected": {
            "tables": ["order_items", "products"],
            "columns_present": ["brand"],
            "aggregation": "COUNT|SUM",
            "order_direction": "DESC",
            "has_limit": True,
            "description": "Should aggregate by brand with limit 10"
        }
    },
    
    # === ORDER ANALYSIS ===
    {
        "id": "qa_009",
        "category": "orders",
        "question": "What is the order status distribution?",
        "expected": {
            "tables": ["orders"],
            "columns_present": ["status"],
            "aggregation": "COUNT",
            "has_group_by": True,
            "description": "Should count orders grouped by status"
        }
    },
    {
        "id": "qa_010",
        "category": "orders",
        "question": "How many orders were cancelled last month?",
        "expected": {
            "tables": ["orders"],
            "columns_present": ["status"],
            "aggregation": "COUNT",
            "has_date_filter": True,
            "has_status_filter": True,
            "description": "Should count orders with cancelled status and date filter"
        }
    },
    
    # === COMPLEX QUERIES ===
    {
        "id": "qa_011",
        "category": "complex",
        "question": "What is the average order value?",
        "expected": {
            "tables": ["order_items"],
            "aggregation": "AVG|SUM",
            "description": "Should calculate average of order totals"
        }
    },
    {
        "id": "qa_012",
        "category": "complex",
        "question": "Which day of the week has the highest sales?",
        "expected": {
            "tables": ["order_items"],
            "has_date_extraction": True,
            "aggregation": "SUM|COUNT",
            "has_group_by": True,
            "order_direction": "DESC",
            "description": "Should extract day of week and aggregate sales"
        }
    },
]


@dataclass
class TestResult:
    """Result of a single test case."""
    test_id: str
    question: str
    passed: bool
    score: float  # 0.0 to 1.0
    checks_passed: List[str]
    checks_failed: List[str]
    generated_sql: str
    execution_time_ms: float
    error: Optional[str] = None
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class EvaluationReport:
    """Complete evaluation report."""
    timestamp: str
    total_tests: int
    passed_tests: int
    failed_tests: int
    overall_score: float
    by_category: Dict[str, Dict] = field(default_factory=dict)
    results: List[Dict] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return asdict(self)


class SQLEvaluator:
    """Evaluates generated SQL against expected criteria."""
    
    @staticmethod
    def check_tables(sql: str, expected_tables: List[str]) -> bool:
        """Check if SQL references expected tables."""
        sql_lower = sql.lower()
        return all(table in sql_lower for table in expected_tables)
    
    @staticmethod
    def check_columns(sql: str, expected_columns: List[str]) -> bool:
        """Check if SQL references expected columns."""
        sql_lower = sql.lower()
        return all(col in sql_lower for col in expected_columns)
    
    @staticmethod
    def check_aggregation(sql: str, expected_agg: str) -> bool:
        """Check if SQL uses expected aggregation function."""
        sql_upper = sql.upper()
        # Handle multiple valid aggregations (e.g., "COUNT|SUM")
        valid_aggs = expected_agg.split("|")
        return any(agg + "(" in sql_upper for agg in valid_aggs)
    
    @staticmethod
    def check_order_direction(sql: str, expected_dir: str) -> bool:
        """Check if SQL has expected ORDER BY direction."""
        sql_upper = sql.upper()
        return expected_dir in sql_upper and "ORDER BY" in sql_upper
    
    @staticmethod
    def check_has_limit(sql: str) -> bool:
        """Check if SQL has a LIMIT clause."""
        return "LIMIT" in sql.upper()
    
    @staticmethod
    def check_has_group_by(sql: str) -> bool:
        """Check if SQL has a GROUP BY clause."""
        return "GROUP BY" in sql.upper()
    
    @staticmethod
    def check_has_date_filter(sql: str) -> bool:
        """Check if SQL has date-related filtering."""
        sql_upper = sql.upper()
        date_indicators = [
            "TIMESTAMP", "DATE", "MONTH", "YEAR", "DAY",
            "INTERVAL", "CURRENT", "NOW()", "DATE_SUB", "DATE_ADD"
        ]
        return any(ind in sql_upper for ind in date_indicators)
    
    @staticmethod
    def check_has_date_formatting(sql: str) -> bool:
        """Check if SQL formats dates (for grouping by month/year)."""
        sql_upper = sql.upper()
        format_indicators = [
            "FORMAT_TIMESTAMP", "FORMAT_DATE", "DATE_TRUNC",
            "EXTRACT", "STRFTIME", "%Y", "%m"
        ]
        return any(ind in sql_upper for ind in format_indicators)
    
    @staticmethod
    def check_has_date_extraction(sql: str) -> bool:
        """Check if SQL extracts date parts (day of week, etc.)."""
        sql_upper = sql.upper()
        extract_indicators = [
            "DAYOFWEEK", "EXTRACT", "DAY", "WEEKDAY"
        ]
        return any(ind in sql_upper for ind in extract_indicators)
    
    @staticmethod
    def check_has_status_filter(sql: str) -> bool:
        """Check if SQL filters by status."""
        sql_lower = sql.lower()
        return "status" in sql_lower and ("=" in sql_lower or "IN" in sql_lower.upper())
    
    def evaluate_sql(self, sql: str, expected: Dict) -> tuple[float, List[str], List[str]]:
        """Evaluate SQL against expected criteria.
        
        Returns:
            (score, checks_passed, checks_failed)
        """
        checks_passed = []
        checks_failed = []
        total_checks = 0
        
        # Check tables
        if "tables" in expected:
            total_checks += 1
            if self.check_tables(sql, expected["tables"]):
                checks_passed.append(f"Tables: {expected['tables']}")
            else:
                checks_failed.append(f"Missing tables: {expected['tables']}")
        
        # Check columns
        if "columns_present" in expected:
            total_checks += 1
            if self.check_columns(sql, expected["columns_present"]):
                checks_passed.append(f"Columns: {expected['columns_present']}")
            else:
                checks_failed.append(f"Missing columns: {expected['columns_present']}")
        
        # Check aggregation
        if "aggregation" in expected:
            total_checks += 1
            if self.check_aggregation(sql, expected["aggregation"]):
                checks_passed.append(f"Aggregation: {expected['aggregation']}")
            else:
                checks_failed.append(f"Missing aggregation: {expected['aggregation']}")
        
        # Check order direction
        if "order_direction" in expected:
            total_checks += 1
            if self.check_order_direction(sql, expected["order_direction"]):
                checks_passed.append(f"Order: {expected['order_direction']}")
            else:
                checks_failed.append(f"Missing ORDER BY {expected['order_direction']}")
        
        # Check LIMIT
        if expected.get("has_limit"):
            total_checks += 1
            if self.check_has_limit(sql):
                checks_passed.append("Has LIMIT")
            else:
                checks_failed.append("Missing LIMIT clause")
        
        # Check GROUP BY
        if expected.get("has_group_by"):
            total_checks += 1
            if self.check_has_group_by(sql):
                checks_passed.append("Has GROUP BY")
            else:
                checks_failed.append("Missing GROUP BY clause")
        
        # Check date filter
        if expected.get("has_date_filter"):
            total_checks += 1
            if self.check_has_date_filter(sql):
                checks_passed.append("Has date filter")
            else:
                checks_failed.append("Missing date filter")
        
        # Check date formatting
        if expected.get("has_date_formatting"):
            total_checks += 1
            if self.check_has_date_formatting(sql):
                checks_passed.append("Has date formatting")
            else:
                checks_failed.append("Missing date formatting")
        
        # Check date extraction
        if expected.get("has_date_extraction"):
            total_checks += 1
            if self.check_has_date_extraction(sql):
                checks_passed.append("Has date extraction")
            else:
                checks_failed.append("Missing date extraction")
        
        # Check status filter
        if expected.get("has_status_filter"):
            total_checks += 1
            if self.check_has_status_filter(sql):
                checks_passed.append("Has status filter")
            else:
                checks_failed.append("Missing status filter")
        
        # Calculate score
        score = len(checks_passed) / total_checks if total_checks > 0 else 0.0
        
        return score, checks_passed, checks_failed


def extract_sql_from_response(response: str) -> Optional[str]:
    """Extract SQL from agent response (may be in code blocks or inline)."""
    import re
    
    # Try to find SQL in code blocks
    sql_pattern = r'```sql\s*(.*?)\s*```'
    matches = re.findall(sql_pattern, response, re.DOTALL | re.IGNORECASE)
    if matches:
        return matches[0].strip()
    
    # Try generic code blocks
    code_pattern = r'```\s*(SELECT.*?)\s*```'
    matches = re.findall(code_pattern, response, re.DOTALL | re.IGNORECASE)
    if matches:
        return matches[0].strip()
    
    # Try to find inline SELECT statement
    select_pattern = r'(SELECT\s+.*?(?:FROM|LIMIT)\s+.*?)(?:\n\n|$)'
    matches = re.findall(select_pattern, response, re.DOTALL | re.IGNORECASE)
    if matches:
        return matches[0].strip()
    
    return None


def extract_sql_from_agent_history(agent) -> Optional[str]:
    """Extract the SQL that was actually executed from the agent's conversation history.
    
    Looks through the tool calls to find the execute_sql_query tool and extract its input.
    """
    for msg in agent.conversation_history:
        # Look for AIMessage with tool_calls
        if hasattr(msg, 'tool_calls') and msg.tool_calls:
            for tool_call in msg.tool_calls:
                if tool_call.get('name') == 'execute_sql_query':
                    args = tool_call.get('args', {})
                    sql = args.get('sql_query') or args.get('query')
                    if sql:
                        return sql
    return None


def run_evaluation(agent, test_cases: List[Dict] = None, verbose: bool = True) -> EvaluationReport:
    """Run the full evaluation suite.
    
    Args:
        agent: RetailAgent instance
        test_cases: Optional custom test cases (defaults to TEST_CASES)
        verbose: Print progress during evaluation
        
    Returns:
        EvaluationReport with results
    """
    if test_cases is None:
        test_cases = TEST_CASES
    
    evaluator = SQLEvaluator()
    results: List[TestResult] = []
    category_stats: Dict[str, Dict] = {}
    
    if verbose:
        print(f"\n{'='*60}")
        print("RUNNING EVALUATION SUITE")
        print(f"{'='*60}")
        print(f"Test cases: {len(test_cases)}\n")
    
    for i, test in enumerate(test_cases):
        test_id = test["id"]
        question = test["question"]
        expected = test["expected"]
        category = test["category"]
        
        if verbose:
            print(f"[{i+1}/{len(test_cases)}] {test_id}: {question[:50]}...")
        
        # Initialize category stats
        if category not in category_stats:
            category_stats[category] = {"total": 0, "passed": 0, "total_score": 0.0}
        category_stats[category]["total"] += 1
        
        # Run the agent
        start_time = time.time()
        try:
            agent.reset()  # Fresh context for each test
            response = agent.chat(question)
            execution_time_ms = (time.time() - start_time) * 1000
            
            # Extract SQL from tool calls in conversation history
            sql = extract_sql_from_agent_history(agent)
            
            # Fallback: try to extract from the response text
            if not sql:
                sql = extract_sql_from_response(response)
            
            if sql:
                # Evaluate SQL
                score, passed, failed = evaluator.evaluate_sql(sql, expected)
                test_passed = score >= 0.7  # 70% threshold for passing
                
                result = TestResult(
                    test_id=test_id,
                    question=question,
                    passed=test_passed,
                    score=score,
                    checks_passed=passed,
                    checks_failed=failed,
                    generated_sql=sql,
                    execution_time_ms=execution_time_ms
                )
            else:
                # No SQL found in response
                result = TestResult(
                    test_id=test_id,
                    question=question,
                    passed=False,
                    score=0.0,
                    checks_passed=[],
                    checks_failed=["No SQL found in response"],
                    generated_sql="",
                    execution_time_ms=execution_time_ms,
                    error="Could not extract SQL from response"
                )
        
        except Exception as e:
            execution_time_ms = (time.time() - start_time) * 1000
            result = TestResult(
                test_id=test_id,
                question=question,
                passed=False,
                score=0.0,
                checks_passed=[],
                checks_failed=[],
                generated_sql="",
                execution_time_ms=execution_time_ms,
                error=str(e)
            )
        
        results.append(result)
        
        # Update category stats
        if result.passed:
            category_stats[category]["passed"] += 1
        category_stats[category]["total_score"] += result.score
        
        if verbose:
            status = "✓ PASS" if result.passed else "✗ FAIL"
            print(f"    {status} (score: {result.score:.0%})")
    
    # Calculate overall statistics
    passed_count = sum(1 for r in results if r.passed)
    overall_score = sum(r.score for r in results) / len(results) if results else 0.0
    
    # Format category stats
    for cat, stats in category_stats.items():
        stats["avg_score"] = stats["total_score"] / stats["total"] if stats["total"] > 0 else 0.0
        stats["pass_rate"] = stats["passed"] / stats["total"] if stats["total"] > 0 else 0.0
    
    report = EvaluationReport(
        timestamp=datetime.now().isoformat(),
        total_tests=len(results),
        passed_tests=passed_count,
        failed_tests=len(results) - passed_count,
        overall_score=overall_score,
        by_category=category_stats,
        results=[r.to_dict() for r in results]
    )
    
    if verbose:
        print(f"\n{'='*60}")
        print("EVALUATION COMPLETE")
        print(f"{'='*60}")
        print(f"Passed: {passed_count}/{len(results)} ({passed_count/len(results)*100:.1f}%)")
        print(f"Overall Score: {overall_score:.1%}")
        print(f"\nBy Category:")
        for cat, stats in category_stats.items():
            print(f"  {cat}: {stats['passed']}/{stats['total']} ({stats['pass_rate']:.0%})")
        print(f"{'='*60}\n")
    
    return report


def save_report(report: EvaluationReport, filepath: Path = None) -> Path:
    """Save evaluation report to JSON file."""
    if filepath is None:
        data_dir = Path(__file__).parent.parent / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        filepath = data_dir / f"eval_report_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    
    with open(filepath, "w", encoding="utf-8") as f:
        json.dump(report.to_dict(), f, indent=2)
    
    return filepath
