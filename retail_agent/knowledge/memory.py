"""User & System Memory Module.

Implements Requirement #4: Continuous Improvement (The Learning Loop).
- User-Level: Remember individual user preferences
- System-Level: Learn from past interactions and extract insights
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, Optional, List
from dataclasses import dataclass, asdict, field

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, SystemMessage

from ..config import GEMINI_API_KEY, GEMINI_MODEL

logger = logging.getLogger(__name__)

# Storage paths
DATA_DIR = Path(__file__).parent.parent / "data"
USER_PREFS_FILE = DATA_DIR / "user_preferences.json"
SYSTEM_MEMORY_FILE = DATA_DIR / "system_memory.json"

# How often to update system memory (every N conversations)
SYSTEM_MEMORY_UPDATE_INTERVAL = 5


@dataclass
class UserPreferences:
    """Preferences for a specific user."""
    user_id: str
    created_at: str
    last_seen: str
    
    # Inferred preferences
    preferred_style: str = "detailed"  # detailed, concise, bullet_points
    preferred_format: str = "tables"   # tables, prose, mixed
    
    # Tracked patterns
    common_topics: List[str] = field(default_factory=list)
    query_count: int = 0
    
    # Explicit preferences (user-stated)
    explicit_preferences: List[str] = field(default_factory=list)
    
    def to_dict(self) -> Dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> "UserPreferences":
        return cls(**data)


@dataclass  
class SystemMemory:
    """System-level learnings from all interactions."""
    last_updated: str
    total_interactions: int = 0
    
    # Extracted insights
    common_questions: List[str] = field(default_factory=list)
    successful_patterns: List[str] = field(default_factory=list)
    failed_patterns: List[str] = field(default_factory=list)
    
    # Summary for context injection
    summary: str = ""
    
    def to_dict(self) -> Dict:
        return asdict(self)
    
    @classmethod
    def from_dict(cls, data: Dict) -> "SystemMemory":
        return cls(**data)


class MemoryManager:
    """Manages user preferences and system-level memory."""
    
    def __init__(self):
        self.current_user: Optional[str] = None
        self.user_preferences: Dict[str, UserPreferences] = {}
        self.system_memory: SystemMemory = SystemMemory(
            last_updated=datetime.now().isoformat()
        )
        self.session_interactions: List[Dict] = []
        
        self._load_data()
    
    def _load_data(self):
        """Load persisted memory data."""
        # Load user preferences
        if USER_PREFS_FILE.exists():
            try:
                with open(USER_PREFS_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.user_preferences = {
                        k: UserPreferences.from_dict(v) 
                        for k, v in data.items()
                    }
            except Exception as e:
                logger.error(f"Failed to load user preferences: {e}")
        
        # Load system memory
        if SYSTEM_MEMORY_FILE.exists():
            try:
                with open(SYSTEM_MEMORY_FILE, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    self.system_memory = SystemMemory.from_dict(data)
            except Exception as e:
                logger.error(f"Failed to load system memory: {e}")
    
    def _save_user_preferences(self):
        """Persist user preferences."""
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(USER_PREFS_FILE, "w", encoding="utf-8") as f:
                json.dump(
                    {k: v.to_dict() for k, v in self.user_preferences.items()},
                    f, indent=2
                )
        except Exception as e:
            logger.error(f"Failed to save user preferences: {e}")
    
    def _save_system_memory(self):
        """Persist system memory."""
        try:
            DATA_DIR.mkdir(parents=True, exist_ok=True)
            with open(SYSTEM_MEMORY_FILE, "w", encoding="utf-8") as f:
                json.dump(self.system_memory.to_dict(), f, indent=2)
        except Exception as e:
            logger.error(f"Failed to save system memory: {e}")
    
    # ==================== USER MANAGEMENT ====================
    
    def login(self, user_id: str) -> UserPreferences:
        """Login a user, creating profile if new."""
        self.current_user = user_id
        
        if user_id not in self.user_preferences:
            # New user
            self.user_preferences[user_id] = UserPreferences(
                user_id=user_id,
                created_at=datetime.now().isoformat(),
                last_seen=datetime.now().isoformat()
            )
            self._save_user_preferences()
            return self.user_preferences[user_id]
        
        # Existing user
        self.user_preferences[user_id].last_seen = datetime.now().isoformat()
        self._save_user_preferences()
        return self.user_preferences[user_id]
    
    def get_current_user(self) -> Optional[UserPreferences]:
        """Get current logged-in user's preferences."""
        if self.current_user and self.current_user in self.user_preferences:
            return self.user_preferences[self.current_user]
        return None
    
    def set_user_preference(self, key: str, value: str) -> bool:
        """Set an explicit preference for the current user."""
        user = self.get_current_user()
        if not user:
            return False
        
        if key == "style":
            if value in ["detailed", "concise", "bullet_points"]:
                user.preferred_style = value
        elif key == "format":
            if value in ["tables", "prose", "mixed"]:
                user.preferred_format = value
        else:
            # Store as explicit preference
            pref_str = f"{key}: {value}"
            if pref_str not in user.explicit_preferences:
                user.explicit_preferences.append(pref_str)
        
        self._save_user_preferences()
        return True
    
    def list_users(self) -> List[str]:
        """List all known users."""
        return list(self.user_preferences.keys())
    
    # ==================== INTERACTION TRACKING ====================
    
    def record_interaction(self, query: str, response: str, success: bool = True):
        """Record an interaction for learning."""
        user = self.get_current_user()
        
        # Track for user
        if user:
            user.query_count += 1
            # Extract topic keywords (simple approach)
            topics = self._extract_topics(query)
            for topic in topics:
                if topic not in user.common_topics:
                    user.common_topics.append(topic)
                    if len(user.common_topics) > 10:
                        user.common_topics = user.common_topics[-10:]
            self._save_user_preferences()
        
        # Track for system
        self.session_interactions.append({
            "timestamp": datetime.now().isoformat(),
            "user": self.current_user or "anonymous",
            "query": query[:200],
            "response_preview": response[:300],
            "success": success
        })
        
        self.system_memory.total_interactions += 1
        
        # Check if we should update system memory
        if len(self.session_interactions) >= SYSTEM_MEMORY_UPDATE_INTERVAL:
            self._update_system_memory()
    
    def _extract_topics(self, query: str) -> List[str]:
        """Extract topic keywords from a query (simple approach)."""
        topic_keywords = {
            "revenue": ["revenue", "sales", "income", "earnings"],
            "customers": ["customer", "customers", "user", "buyer", "spending"],
            "products": ["product", "products", "item", "category", "brand"],
            "orders": ["order", "orders", "purchase", "transaction"],
            "trends": ["trend", "monthly", "yearly", "growth", "time"],
            "performance": ["performance", "best", "top", "worst", "compare"]
        }
        
        query_lower = query.lower()
        found_topics = []
        
        for topic, keywords in topic_keywords.items():
            if any(kw in query_lower for kw in keywords):
                found_topics.append(topic)
        
        return found_topics
    
    # ==================== SYSTEM MEMORY ====================
    
    def _update_system_memory(self):
        """Use LLM to extract learnings from recent interactions."""
        if not self.session_interactions:
            return
        
        try:
            # Prepare interaction summary for LLM
            interactions_text = "\n".join([
                f"- User '{i['user']}' asked: \"{i['query']}\" (success: {i['success']})"
                for i in self.session_interactions[-10:]
            ])
            
            prompt = f"""Analyze these recent user interactions with a retail data analysis agent and extract key learnings.

RECENT INTERACTIONS:
{interactions_text}

CURRENT SYSTEM KNOWLEDGE:
Common questions: {', '.join(self.system_memory.common_questions[:5])}
Successful patterns: {', '.join(self.system_memory.successful_patterns[:3])}

Please provide:
1. COMMON_QUESTIONS: List 3-5 common question types users ask (one per line)
2. SUCCESSFUL_PATTERNS: List 2-3 patterns that lead to good results (one per line)  
3. SUMMARY: A 2-3 sentence summary of what users typically need help with

Format your response exactly as:
COMMON_QUESTIONS:
- question type 1
- question type 2

SUCCESSFUL_PATTERNS:
- pattern 1
- pattern 2

SUMMARY:
Your summary here.
"""
            
            # Call LLM
            llm = ChatGoogleGenerativeAI(
                model=GEMINI_MODEL,
                google_api_key=GEMINI_API_KEY,
                temperature=0.3
            )
            
            response = llm.invoke([HumanMessage(content=prompt)])
            response_text = response.content if hasattr(response, 'content') else str(response)
            
            # Parse response
            self._parse_memory_update(response_text)
            
            # Clear session interactions after processing
            self.session_interactions = []
            
            # Save updated memory
            self.system_memory.last_updated = datetime.now().isoformat()
            self._save_system_memory()
            
            logger.info("System memory updated successfully")
            
        except Exception as e:
            logger.error(f"Failed to update system memory: {e}")
    
    def _parse_memory_update(self, response: str):
        """Parse LLM response and update system memory."""
        lines = response.strip().split('\n')
        
        current_section = None
        
        for line in lines:
            line = line.strip()
            if not line:
                continue
            
            if line.startswith("COMMON_QUESTIONS"):
                current_section = "questions"
            elif line.startswith("SUCCESSFUL_PATTERNS"):
                current_section = "patterns"
            elif line.startswith("SUMMARY"):
                current_section = "summary"
            elif line.startswith("- ") and current_section == "questions":
                item = line[2:].strip()
                if item and item not in self.system_memory.common_questions:
                    self.system_memory.common_questions.append(item)
                    if len(self.system_memory.common_questions) > 10:
                        self.system_memory.common_questions = self.system_memory.common_questions[-10:]
            elif line.startswith("- ") and current_section == "patterns":
                item = line[2:].strip()
                if item and item not in self.system_memory.successful_patterns:
                    self.system_memory.successful_patterns.append(item)
                    if len(self.system_memory.successful_patterns) > 5:
                        self.system_memory.successful_patterns = self.system_memory.successful_patterns[-5:]
            elif current_section == "summary" and not line.startswith("SUMMARY"):
                self.system_memory.summary = line
    
    def force_memory_update(self):
        """Force an immediate system memory update."""
        self._update_system_memory()
    
    # ==================== CONTEXT GENERATION ====================
    
    def get_user_context(self) -> str:
        """Get context string for current user to inject into prompts."""
        user = self.get_current_user()
        if not user:
            return ""
        
        context_parts = [f"## Current User: {user.user_id}"]
        
        context_parts.append(f"Preferred report style: {user.preferred_style}")
        context_parts.append(f"Preferred format: {user.preferred_format}")
        
        if user.common_topics:
            context_parts.append(f"Frequently asks about: {', '.join(user.common_topics[:5])}")
        
        if user.explicit_preferences:
            context_parts.append(f"Explicit preferences: {'; '.join(user.explicit_preferences[:3])}")
        
        return "\n".join(context_parts)
    
    def get_system_context(self) -> str:
        """Get system memory context to inject into prompts."""
        if not self.system_memory.summary:
            return ""
        
        context_parts = ["## Learned Patterns"]
        
        if self.system_memory.summary:
            context_parts.append(f"Overview: {self.system_memory.summary}")
        
        if self.system_memory.common_questions:
            context_parts.append(f"Common question types: {', '.join(self.system_memory.common_questions[:3])}")
        
        if self.system_memory.successful_patterns:
            context_parts.append(f"What works well: {', '.join(self.system_memory.successful_patterns[:2])}")
        
        return "\n".join(context_parts)
    
    def get_full_context(self) -> str:
        """Get combined user + system context for prompts."""
        parts = []
        
        user_ctx = self.get_user_context()
        if user_ctx:
            parts.append(user_ctx)
        
        sys_ctx = self.get_system_context()
        if sys_ctx:
            parts.append(sys_ctx)
        
        return "\n\n".join(parts) if parts else ""


# Singleton instance
_memory_manager: Optional[MemoryManager] = None

def get_memory_manager() -> MemoryManager:
    """Get or create the memory manager singleton."""
    global _memory_manager
    if _memory_manager is None:
        _memory_manager = MemoryManager()
    return _memory_manager
