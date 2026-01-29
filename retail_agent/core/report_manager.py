"""Saved Reports Manager with High-Stakes Oversight.

Implements Requirement #3: High-Stakes Oversight (Destructive Ops).
- Stores all agent reports/analyses
- Supports GDPR-compliant deletion with strict confirmation flow
- Maintains audit log of all destructive operations
"""
import json
import re
import logging
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, asdict
import uuid

logger = logging.getLogger(__name__)

# Storage paths
DATA_DIR = Path(__file__).parent.parent / "data"
REPORTS_FILE = DATA_DIR / "saved_reports.json"
AUDIT_LOG_FILE = DATA_DIR / "deletion_audit_log.json"


@dataclass
class SavedReport:
    """A saved report/analysis from the agent."""
    id: str
    timestamp: str
    user_query: str
    agent_response: str
    persona_used: str
    keywords: List[str]  # Extracted keywords for search
    
    def to_dict(self) -> Dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> "SavedReport":
        return cls(**data)


@dataclass
class DeletionAuditEntry:
    """Audit log entry for destructive operations."""
    id: str
    timestamp: str
    action: str  # "DELETE_SINGLE", "DELETE_BULK", "DELETE_BY_SEARCH"
    search_term: Optional[str]
    reports_deleted: List[str]  # List of report IDs
    deleted_by: str  # User/session identifier
    reason: str  # GDPR, user request, etc.


class ReportManager:
    """Manages saved reports with GDPR-compliant deletion capabilities."""
    
    def __init__(self):
        self.reports: Dict[str, SavedReport] = {}
        self.pending_deletion: Optional[Dict] = None  # Pending destructive op
        self._load_reports()
    
    def _load_reports(self) -> None:
        """Load saved reports from disk."""
        if REPORTS_FILE.exists():
            try:
                with open(REPORTS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.reports = {
                        k: SavedReport.from_dict(v) 
                        for k, v in data.items()
                    }
                logger.info(f"Loaded {len(self.reports)} saved reports")
            except Exception as e:
                logger.error(f"Failed to load reports: {e}")
                self.reports = {}
        else:
            self.reports = {}
    
    def _save_reports(self) -> None:
        """Persist reports to disk."""
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(REPORTS_FILE, "w", encoding="utf-8") as f:
                json.dump(
                    {k: v.to_dict() for k, v in self.reports.items()},
                    f, indent=2
                )
        except Exception as e:
            logger.error(f"Failed to save reports: {e}")
    
    def _log_deletion(self, entry: DeletionAuditEntry) -> None:
        """Append to audit log for compliance."""
        try:
            audit_log = []
            if AUDIT_LOG_FILE.exists():
                with open(AUDIT_LOG_FILE, "r", encoding="utf-8") as f:
                    audit_log = json.load(f)
            
            audit_log.append(asdict(entry))
            
            with open(AUDIT_LOG_FILE, "w", encoding="utf-8") as f:
                json.dump(audit_log, f, indent=2)
            
            logger.info(f"Audit log updated: {entry.action} - {len(entry.reports_deleted)} reports")
        except Exception as e:
            logger.error(f"Failed to update audit log: {e}")
    
    def _extract_keywords(self, text: str) -> List[str]:
        """Extract searchable keywords from text."""
        # Remove common words and extract meaningful terms
        text_lower = text.lower()
        
        # Extract potential names (capitalized words)
        names = re.findall(r'\b[A-Z][a-z]+(?:\s+[A-Z][a-z]+)*\b', text)
        
        # Extract emails (masked or not)
        emails = re.findall(r'\b[\w.*]+@[\w.]+\b', text_lower)
        
        # Extract IDs
        ids = re.findall(r'\b(?:id|customer|user|order)[:\s]*(\d+)\b', text_lower)
        
        # Combine and deduplicate
        keywords = list(set(
            [n.lower() for n in names] + 
            emails + 
            [f"id:{i}" for i in ids]
        ))
        
        return keywords
    
    def save_report(
        self, 
        user_query: str, 
        agent_response: str, 
        persona_used: str = "default"
    ) -> str:
        """Save a new report and return its ID."""
        report_id = str(uuid.uuid4())[:8]
        
        # Extract keywords for searchability
        combined_text = f"{user_query} {agent_response}"
        keywords = self._extract_keywords(combined_text)
        
        report = SavedReport(
            id=report_id,
            timestamp=datetime.now().isoformat(),
            user_query=user_query,
            agent_response=agent_response,
            persona_used=persona_used,
            keywords=keywords
        )
        
        self.reports[report_id] = report
        self._save_reports()
        
        logger.info(f"Saved report {report_id}: {user_query[:50]}...")
        return report_id
    
    def list_reports(self, limit: int = 10) -> List[SavedReport]:
        """List recent reports."""
        sorted_reports = sorted(
            self.reports.values(),
            key=lambda r: r.timestamp,
            reverse=True
        )
        return sorted_reports[:limit]
    
    def get_report(self, report_id: str) -> Optional[SavedReport]:
        """Get a specific report by ID."""
        return self.reports.get(report_id)
    
    def search_reports(self, search_term: str) -> List[SavedReport]:
        """Search reports by keyword, name, or content.
        
        Supports:
        - Simple text search (case-insensitive)
        - Partial matching
        - Keyword matching
        """
        search_lower = search_term.lower().strip()
        results = []
        
        for report in self.reports.values():
            # Check in keywords
            if any(search_lower in kw for kw in report.keywords):
                results.append(report)
                continue
            
            # Check in query and response (case-insensitive)
            combined = f"{report.user_query} {report.agent_response}".lower()
            if search_lower in combined:
                results.append(report)
                continue
            
            # Check with word boundaries for names
            pattern = rf'\b{re.escape(search_lower)}\b'
            if re.search(pattern, combined):
                results.append(report)
        
        return results
    
    def initiate_deletion(
        self, 
        search_term: str,
        reason: str = "User request"
    ) -> Dict[str, Any]:
        """Initiate a deletion request - requires confirmation.
        
        Returns a pending deletion object that must be confirmed.
        """
        matching_reports = self.search_reports(search_term)
        
        if not matching_reports:
            return {
                "status": "no_matches",
                "message": f"No reports found matching '{search_term}'",
                "count": 0
            }
        
        # Create pending deletion (requires confirmation)
        self.pending_deletion = {
            "id": str(uuid.uuid4())[:8],
            "search_term": search_term,
            "reason": reason,
            "reports": [r.id for r in matching_reports],
            "report_previews": [
                {
                    "id": r.id,
                    "timestamp": r.timestamp,
                    "query_preview": r.user_query[:100] + "..." if len(r.user_query) > 100 else r.user_query
                }
                for r in matching_reports
            ],
            "created_at": datetime.now().isoformat()
        }
        
        return {
            "status": "pending_confirmation",
            "message": f"Found {len(matching_reports)} report(s) matching '{search_term}'",
            "count": len(matching_reports),
            "pending": self.pending_deletion
        }
    
    def confirm_deletion(self, confirmation_code: str) -> Dict[str, Any]:
        """Confirm and execute a pending deletion.
        
        Requires the exact confirmation code to proceed.
        """
        if not self.pending_deletion:
            return {
                "status": "error",
                "message": "No pending deletion to confirm. Use /reports delete <search_term> first."
            }
        
        expected_code = f"DELETE-{self.pending_deletion['id']}"
        
        if confirmation_code != expected_code:
            return {
                "status": "error",
                "message": f"Invalid confirmation code. Expected: {expected_code}"
            }
        
        # Execute deletion
        deleted_ids = self.pending_deletion["reports"]
        search_term = self.pending_deletion["search_term"]
        reason = self.pending_deletion["reason"]
        
        for report_id in deleted_ids:
            if report_id in self.reports:
                del self.reports[report_id]
        
        self._save_reports()
        
        # Log to audit trail
        audit_entry = DeletionAuditEntry(
            id=str(uuid.uuid4())[:8],
            timestamp=datetime.now().isoformat(),
            action="DELETE_BY_SEARCH",
            search_term=search_term,
            reports_deleted=deleted_ids,
            deleted_by="cli_user",  # In production, track actual user
            reason=reason
        )
        self._log_deletion(audit_entry)
        
        # Clear pending
        self.pending_deletion = None
        
        return {
            "status": "success",
            "message": f"Deleted {len(deleted_ids)} report(s) matching '{search_term}'",
            "deleted_ids": deleted_ids
        }
    
    def cancel_deletion(self) -> Dict[str, Any]:
        """Cancel a pending deletion."""
        if not self.pending_deletion:
            return {
                "status": "error", 
                "message": "No pending deletion to cancel."
            }
        
        search_term = self.pending_deletion["search_term"]
        self.pending_deletion = None
        
        return {
            "status": "cancelled",
            "message": f"Deletion request for '{search_term}' has been cancelled."
        }
    
    def delete_single(self, report_id: str, reason: str = "User request") -> Dict[str, Any]:
        """Delete a single report by ID (still requires confirmation flow)."""
        if report_id not in self.reports:
            return {
                "status": "error",
                "message": f"Report {report_id} not found."
            }
        
        report = self.reports[report_id]
        
        # Create pending deletion
        self.pending_deletion = {
            "id": str(uuid.uuid4())[:8],
            "search_term": f"id:{report_id}",
            "reason": reason,
            "reports": [report_id],
            "report_previews": [{
                "id": report.id,
                "timestamp": report.timestamp,
                "query_preview": report.user_query[:100]
            }],
            "created_at": datetime.now().isoformat()
        }
        
        return {
            "status": "pending_confirmation",
            "message": f"Ready to delete report {report_id}",
            "count": 1,
            "pending": self.pending_deletion
        }
    
    def get_audit_log(self, limit: int = 20) -> List[Dict]:
        """Get recent audit log entries."""
        if not AUDIT_LOG_FILE.exists():
            return []
        
        try:
            with open(AUDIT_LOG_FILE, "r", encoding="utf-8") as f:
                audit_log = json.load(f)
            return audit_log[-limit:]
        except Exception as e:
            logger.error(f"Failed to read audit log: {e}")
            return []


# Singleton instance
_report_manager: Optional[ReportManager] = None

def get_report_manager() -> ReportManager:
    """Get or create the report manager singleton."""
    global _report_manager
    if _report_manager is None:
        _report_manager = ReportManager()
    return _report_manager
