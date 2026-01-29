"""Metrics and Logging Module.

Implements Requirement #7: Logging & Metrics.
- Structured JSON logging for analysis
- Session-level metrics aggregation
- Correlation IDs for request tracing
- Exportable logs for deep dive analysis
"""
import json
import logging
import time
import uuid
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, field, asdict
from contextlib import contextmanager

# Storage paths
DATA_DIR = Path(__file__).parent.parent / "data"
LOGS_DIR = DATA_DIR / "logs"
METRICS_FILE = DATA_DIR / "session_metrics.json"

# Ensure logs directory exists
LOGS_DIR.mkdir(parents=True, exist_ok=True)


@dataclass
class QueryMetrics:
    """Metrics for a single query/request."""
    correlation_id: str
    timestamp: str
    user_query: str
    
    # Timing metrics (milliseconds)
    total_latency_ms: float = 0.0
    sql_execution_ms: float = 0.0
    rag_retrieval_ms: float = 0.0
    llm_response_ms: float = 0.0
    
    # Quality metrics
    sql_retries: int = 0
    sql_success: bool = True
    rag_top_score: float = 0.0
    rag_matches_found: int = 0
    row_count: int = 0
    pii_columns_masked: int = 0
    
    # Error tracking
    error_type: Optional[str] = None
    error_message: Optional[str] = None
    
    # Token estimation (rough)
    estimated_tokens: int = 0
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class SessionMetrics:
    """Aggregated metrics for a session."""
    session_id: str
    started_at: str
    persona_used: str = "default"
    
    # Counters
    total_queries: int = 0
    successful_queries: int = 0
    failed_queries: int = 0
    sql_retries_total: int = 0
    
    # Latency stats
    avg_latency_ms: float = 0.0
    max_latency_ms: float = 0.0
    min_latency_ms: float = float('inf')
    
    # Quality stats
    avg_rag_score: float = 0.0
    total_rows_returned: int = 0
    empty_result_count: int = 0
    
    # Error breakdown
    errors_by_type: Dict[str, int] = field(default_factory=dict)
    
    # Token tracking
    total_estimated_tokens: int = 0
    
    def to_dict(self) -> Dict:
        d = asdict(self)
        # Handle inf for JSON serialization
        if d['min_latency_ms'] == float('inf'):
            d['min_latency_ms'] = 0.0
        return d


class MetricsCollector:
    """Collects and manages metrics for the agent."""
    
    def __init__(self):
        self.session_id = str(uuid.uuid4())[:8]
        self.session_metrics = SessionMetrics(
            session_id=self.session_id,
            started_at=datetime.now().isoformat()
        )
        self.query_logs: List[QueryMetrics] = []
        self.current_query: Optional[QueryMetrics] = None
        self._timers: Dict[str, float] = {}
        
        # Set up structured logger
        self._setup_logger()
    
    def _setup_logger(self):
        """Configure structured JSON logger."""
        self.logger = logging.getLogger(f"metrics.{self.session_id}")
        self.logger.setLevel(logging.DEBUG)
        self.logger.propagate = False  # Don't propagate to root (no console output)
        
        # Clear any existing handlers
        self.logger.handlers = []
        
        # Create log file for this session
        log_file = LOGS_DIR / f"session_{self.session_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl"
        
        # JSON Lines format handler - FILE ONLY
        file_handler = logging.FileHandler(log_file, encoding='utf-8')
        file_handler.setLevel(logging.DEBUG)
        
        # Custom formatter for JSON
        class JsonFormatter(logging.Formatter):
            def format(self, record):
                log_entry = {
                    "timestamp": datetime.now().isoformat(),
                    "level": record.levelname,
                    "session_id": self.session_id if hasattr(self, 'session_id') else "unknown",
                    "message": record.getMessage()
                }
                if hasattr(record, 'extra_data'):
                    log_entry.update(record.extra_data)
                return json.dumps(log_entry)
        
        formatter = JsonFormatter()
        formatter.session_id = self.session_id
        file_handler.setFormatter(formatter)
        
        self.logger.addHandler(file_handler)
        self.log_file = log_file
    
    def start_query(self, user_query: str) -> str:
        """Start tracking a new query. Returns correlation ID."""
        correlation_id = f"req_{uuid.uuid4().hex[:8]}"
        
        self.current_query = QueryMetrics(
            correlation_id=correlation_id,
            timestamp=datetime.now().isoformat(),
            user_query=user_query[:200]  # Truncate for storage
        )
        
        self._timers['query_start'] = time.time()
        
        self._log("query_started", {
            "correlation_id": correlation_id,
            "query_preview": user_query[:100]
        })
        
        return correlation_id
    
    def end_query(self, success: bool = True):
        """End tracking for current query."""
        if not self.current_query:
            return
        
        # Calculate total latency
        if 'query_start' in self._timers:
            self.current_query.total_latency_ms = (time.time() - self._timers['query_start']) * 1000
        
        self.current_query.sql_success = success
        
        # Estimate tokens (rough: ~4 chars per token)
        self.current_query.estimated_tokens = len(self.current_query.user_query) // 4 + 500
        
        # Update session metrics
        self._update_session_metrics()
        
        # Log completion
        self._log("query_completed", self.current_query.to_dict())
        
        # Store query log
        self.query_logs.append(self.current_query)
        self.current_query = None
        self._timers.clear()
    
    def record_error(self, error_type: str, error_message: str):
        """Record an error for the current query."""
        if self.current_query:
            self.current_query.error_type = error_type
            self.current_query.error_message = error_message[:200]
            self.current_query.sql_success = False
        
        self._log("error_occurred", {
            "error_type": error_type,
            "error_message": error_message[:200]
        }, level="ERROR")
    
    def record_sql_execution(self, execution_time_ms: float, success: bool, retries: int = 0):
        """Record SQL execution metrics."""
        if self.current_query:
            self.current_query.sql_execution_ms = execution_time_ms
            self.current_query.sql_retries = retries
            self.current_query.sql_success = success
    
    def record_sql_result(self, row_count: int, pii_columns: int = 0):
        """Record SQL result metrics."""
        if self.current_query:
            self.current_query.row_count = row_count
            self.current_query.pii_columns_masked = pii_columns
    
    def record_rag_retrieval(self, retrieval_time_ms: float, top_score: float, matches: int):
        """Record RAG retrieval metrics."""
        if self.current_query:
            self.current_query.rag_retrieval_ms = retrieval_time_ms
            self.current_query.rag_top_score = top_score
            self.current_query.rag_matches_found = matches
    
    @contextmanager
    def timer(self, name: str):
        """Context manager for timing operations."""
        start = time.time()
        try:
            yield
        finally:
            elapsed_ms = (time.time() - start) * 1000
            self._timers[name] = elapsed_ms
            
            # Update current query if relevant
            if self.current_query:
                if name == 'sql':
                    self.current_query.sql_execution_ms = elapsed_ms
                elif name == 'rag':
                    self.current_query.rag_retrieval_ms = elapsed_ms
                elif name == 'llm':
                    self.current_query.llm_response_ms = elapsed_ms
    
    def _update_session_metrics(self):
        """Update aggregated session metrics."""
        if not self.current_query:
            return
        
        q = self.current_query
        s = self.session_metrics
        
        s.total_queries += 1
        
        if q.sql_success and not q.error_type:
            s.successful_queries += 1
        else:
            s.failed_queries += 1
            if q.error_type:
                s.errors_by_type[q.error_type] = s.errors_by_type.get(q.error_type, 0) + 1
        
        s.sql_retries_total += q.sql_retries
        
        # Latency stats
        if q.total_latency_ms > 0:
            s.max_latency_ms = max(s.max_latency_ms, q.total_latency_ms)
            s.min_latency_ms = min(s.min_latency_ms, q.total_latency_ms)
            # Running average
            s.avg_latency_ms = (
                (s.avg_latency_ms * (s.total_queries - 1) + q.total_latency_ms) 
                / s.total_queries
            )
        
        # RAG stats
        if q.rag_top_score > 0:
            s.avg_rag_score = (
                (s.avg_rag_score * (s.total_queries - 1) + q.rag_top_score)
                / s.total_queries
            )
        
        s.total_rows_returned += q.row_count
        if q.row_count == 0 and q.sql_success:
            s.empty_result_count += 1
        
        s.total_estimated_tokens += q.estimated_tokens
    
    def _log(self, event: str, data: Dict = None, level: str = "INFO"):
        """Write structured log entry."""
        log_func = getattr(self.logger, level.lower(), self.logger.info)
        
        extra = {"extra_data": {
            "event": event,
            "correlation_id": self.current_query.correlation_id if self.current_query else None,
            **(data or {})
        }}
        
        record = self.logger.makeRecord(
            self.logger.name, 
            getattr(logging, level), 
            "", 0, event, (), None
        )
        record.extra_data = extra["extra_data"]
        self.logger.handle(record)
    
    def get_session_summary(self) -> str:
        """Get human-readable session summary."""
        s = self.session_metrics
        
        success_rate = (s.successful_queries / s.total_queries * 100) if s.total_queries > 0 else 0
        
        summary = f"""
SESSION METRICS [{s.session_id}]
{'=' * 50}
Started: {s.started_at}
Persona: {s.persona_used}

QUERY STATISTICS:
  Total Queries:     {s.total_queries}
  Successful:        {s.successful_queries} ({success_rate:.1f}%)
  Failed:            {s.failed_queries}
  SQL Retries:       {s.sql_retries_total}
  Empty Results:     {s.empty_result_count}

PERFORMANCE:
  Avg Latency:       {s.avg_latency_ms:.0f}ms
  Max Latency:       {s.max_latency_ms:.0f}ms
  Min Latency:       {s.min_latency_ms:.0f}ms

QUALITY:
  Avg RAG Score:     {s.avg_rag_score:.2f}
  Total Rows:        {s.total_rows_returned}

COST ESTIMATE:
  Est. Tokens Used:  {s.total_estimated_tokens:,}
"""
        
        if s.errors_by_type:
            summary += "\nERRORS BY TYPE:\n"
            for error_type, count in s.errors_by_type.items():
                summary += f"  {error_type}: {count}\n"
        
        summary += f"\nLog File: {self.log_file}\n"
        summary += "=" * 50
        
        return summary
    
    def export_logs(self, filepath: Optional[Path] = None) -> Path:
        """Export all query logs to a JSON file."""
        if filepath is None:
            filepath = DATA_DIR / f"export_{self.session_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        export_data = {
            "session": self.session_metrics.to_dict(),
            "queries": [q.to_dict() for q in self.query_logs],
            "exported_at": datetime.now().isoformat()
        }
        
        with open(filepath, "w", encoding="utf-8") as f:
            json.dump(export_data, f, indent=2)
        
        return filepath
    
    def reset(self):
        """Reset session metrics (keep session ID)."""
        self.session_metrics = SessionMetrics(
            session_id=self.session_id,
            started_at=datetime.now().isoformat(),
            persona_used=self.session_metrics.persona_used
        )
        self.query_logs.clear()
        self._log("session_reset", {})
    
    def set_persona(self, persona_name: str):
        """Update the persona being used."""
        self.session_metrics.persona_used = persona_name


# Singleton instance
_metrics: Optional[MetricsCollector] = None

def get_metrics() -> MetricsCollector:
    """Get or create the metrics collector singleton."""
    global _metrics
    if _metrics is None:
        _metrics = MetricsCollector()
    return _metrics
