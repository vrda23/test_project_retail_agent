"""Golden Bucket RAG Module with Hybrid Search.

Retrieves relevant historical Question → SQL → Report trios using:
1. Vector similarity (semantic search via embeddings)
2. Keyword matching (lexical search)
3. Combined hybrid score

Implements Requirement #1: Hybrid Intelligence.
"""
import yaml
import logging
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass

import chromadb
from chromadb.config import Settings
from langchain_google_genai import GoogleGenerativeAIEmbeddings

from ..config import GEMINI_API_KEY

logger = logging.getLogger(__name__)

# Path to golden bucket data
DATA_DIR = Path(__file__).parent.parent / "data"
GOLDEN_BUCKET_FILE = DATA_DIR / "golden_bucket.yaml"
CHROMA_PERSIST_DIR = DATA_DIR / "chroma_db"


@dataclass
class GoldenTrio:
    """A historical Question → SQL → Report trio."""
    id: str
    category: str
    question: str
    sql: str
    analyst_report: str
    similarity_score: float = 0.0
    vector_score: float = 0.0
    keyword_score: float = 0.0


class GoldenBucketRetriever:
    """Retrieves relevant golden trios using hybrid search.
    
    Combines:
    - Vector similarity (ChromaDB + Google embeddings)
    - Keyword matching (Jaccard similarity)
    """
    
    def __init__(self, vector_weight: float = 0.7, keyword_weight: float = 0.3):
        """Initialize the retriever with hybrid search weights.
        
        Args:
            vector_weight: Weight for vector similarity (default 0.7)
            keyword_weight: Weight for keyword matching (default 0.3)
        """
        self.vector_weight = vector_weight
        self.keyword_weight = keyword_weight
        self.trios: List[Dict[str, Any]] = []
        self.collection = None
        self.embeddings = None
        
        self._load_trios()
        self._initialize_vector_store()
    
    def _load_trios(self) -> None:
        """Load golden trios from YAML file."""
        if not GOLDEN_BUCKET_FILE.exists():
            logger.warning(f"Golden bucket file not found: {GOLDEN_BUCKET_FILE}")
            return
        
        try:
            with open(GOLDEN_BUCKET_FILE, "r", encoding="utf-8") as f:
                data = yaml.safe_load(f)
                self.trios = data.get("trios", [])
            logger.info(f"Loaded {len(self.trios)} golden trios")
        except Exception as e:
            logger.error(f"Failed to load golden bucket: {e}")
            self.trios = []
    
    def _initialize_vector_store(self) -> None:
        """Initialize ChromaDB and load/create embeddings."""
        if not self.trios:
            logger.warning("No trios to index")
            return
        
        try:
            # Initialize Google embeddings
            self.embeddings = GoogleGenerativeAIEmbeddings(
                model="models/text-embedding-004",
                google_api_key=GEMINI_API_KEY
            )
            
            # Initialize ChromaDB with persistence
            CHROMA_PERSIST_DIR.mkdir(parents=True, exist_ok=True)
            
            self.chroma_client = chromadb.PersistentClient(
                path=str(CHROMA_PERSIST_DIR),
                settings=Settings(anonymized_telemetry=False)
            )
            
            # Get or create collection
            self.collection = self.chroma_client.get_or_create_collection(
                name="golden_bucket",
                metadata={"description": "Historical analyst Question-SQL-Report trios"}
            )
            
            # Check if we need to populate the collection
            if self.collection.count() < len(self.trios):
                logger.info("Populating vector store with golden trios...")
                self._populate_vector_store()
            else:
                logger.info(f"Vector store already populated with {self.collection.count()} documents")
                
        except Exception as e:
            logger.error(f"Failed to initialize vector store: {e}")
            logger.info("Falling back to keyword-only search")
            self.collection = None
    
    def _populate_vector_store(self) -> None:
        """Populate ChromaDB with golden trio embeddings."""
        if not self.embeddings or not self.collection:
            return
        
        # Prepare documents for embedding
        documents = []
        metadatas = []
        ids = []
        
        for trio in self.trios:
            # Create a rich document combining question and context
            doc_text = f"Question: {trio['question']}\nCategory: {trio['category']}\nSQL approach: {trio['sql'][:200]}"
            documents.append(doc_text)
            metadatas.append({
                "id": trio["id"],
                "category": trio["category"],
                "question": trio["question"]
            })
            ids.append(trio["id"])
        
        # Generate embeddings
        try:
            embeddings_list = self.embeddings.embed_documents(documents)
            
            # Add to ChromaDB
            self.collection.add(
                ids=ids,
                embeddings=embeddings_list,
                documents=documents,
                metadatas=metadatas
            )
            logger.info(f"Added {len(documents)} documents to vector store")
            
        except Exception as e:
            logger.error(f"Failed to populate vector store: {e}")
    
    def _compute_keyword_similarity(self, query: str, trio: Dict) -> float:
        """Compute keyword-based similarity score (Jaccard + category boost)."""
        query_lower = query.lower()
        question_lower = trio["question"].lower()
        
        # Extract keywords (simple tokenization)
        query_words = set(query_lower.split())
        question_words = set(question_lower.split())
        
        # Remove common stop words
        stop_words = {"what", "is", "the", "a", "an", "are", "how", "many", "which", 
                      "who", "where", "when", "do", "does", "our", "we", "i", "me",
                      "for", "to", "of", "in", "by", "with", "and", "or", "can", "you",
                      "show", "me", "tell", "give", "get", "find"}
        
        query_words = query_words - stop_words
        question_words = question_words - stop_words
        
        if not query_words or not question_words:
            return 0.0
        
        # Jaccard similarity
        intersection = query_words & question_words
        union = query_words | question_words
        
        base_score = len(intersection) / len(union) if union else 0.0
        
        # Boost for category keywords
        category_keywords = {
            "customer_behavior": ["customer", "customers", "spending", "spend", "buyer", "user", "top"],
            "product_performance": ["product", "products", "selling", "seller", "revenue", "brand", "category", "best"],
            "time_metrics": ["monthly", "daily", "weekly", "trend", "time", "year", "month", "day", "revenue"],
            "operations": ["order", "status", "fulfillment", "shipping", "delivery", "orders"],
            "advanced_analysis": ["retention", "cohort", "churn", "basket", "together", "frequently"],
            "database_structure": ["table", "schema", "database", "structure", "column", "tables", "available"]
        }
        
        category = trio.get("category", "")
        if category in category_keywords:
            for keyword in category_keywords[category]:
                if keyword in query_lower:
                    base_score += 0.15
        
        return min(base_score, 1.0)
    
    def _vector_search(self, query: str, top_k: int = 5) -> Dict[str, float]:
        """Perform vector similarity search.
        
        Returns:
            Dict mapping trio_id to similarity score (0-1)
        """
        if not self.collection or not self.embeddings:
            return {}
        
        try:
            # Generate query embedding
            query_embedding = self.embeddings.embed_query(query)
            
            # Search ChromaDB
            results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=min(top_k, len(self.trios))
            )
            
            # Convert distances to similarity scores (ChromaDB returns L2 distances)
            scores = {}
            if results and results['ids'] and results['distances']:
                for id_, distance in zip(results['ids'][0], results['distances'][0]):
                    # Convert L2 distance to similarity (0-1 range)
                    # Lower distance = higher similarity
                    similarity = 1.0 / (1.0 + distance)
                    scores[id_] = similarity
            
            return scores
            
        except Exception as e:
            logger.error(f"Vector search failed: {e}")
            return {}
    
    def retrieve(self, query: str, top_k: int = 3) -> List[GoldenTrio]:
        """Retrieve the most relevant golden trios using hybrid search.
        
        Combines vector similarity and keyword matching with configurable weights.
        
        Args:
            query: User's question
            top_k: Number of trios to return
            
        Returns:
            List of GoldenTrio objects sorted by hybrid relevance score
        """
        if not self.trios:
            return []
        
        # Get vector search scores
        vector_scores = self._vector_search(query, top_k=len(self.trios))
        
        # Compute hybrid scores for all trios
        scored_trios = []
        for trio in self.trios:
            trio_id = trio["id"]
            
            # Get individual scores
            keyword_score = self._compute_keyword_similarity(query, trio)
            vector_score = vector_scores.get(trio_id, 0.0)
            
            # Compute hybrid score
            if vector_score > 0:
                # Use weighted combination when vector search is available
                hybrid_score = (
                    self.vector_weight * vector_score + 
                    self.keyword_weight * keyword_score
                )
            else:
                # Fall back to keyword-only if vector search failed
                hybrid_score = keyword_score
            
            if hybrid_score > 0.05:  # Minimum threshold
                scored_trios.append(GoldenTrio(
                    id=trio_id,
                    category=trio["category"],
                    question=trio["question"],
                    sql=trio["sql"],
                    analyst_report=trio["analyst_report"],
                    similarity_score=hybrid_score,
                    vector_score=vector_score,
                    keyword_score=keyword_score
                ))
        
        # Sort by hybrid score and return top_k
        scored_trios.sort(key=lambda x: x.similarity_score, reverse=True)
        
        if scored_trios:
            logger.info(f"Hybrid search: top result '{scored_trios[0].question[:50]}...' "
                       f"(hybrid={scored_trios[0].similarity_score:.3f}, "
                       f"vector={scored_trios[0].vector_score:.3f}, "
                       f"keyword={scored_trios[0].keyword_score:.3f})")
        
        return scored_trios[:top_k]
    
    def get_by_category(self, category: str) -> List[GoldenTrio]:
        """Get all trios in a specific category."""
        return [
            GoldenTrio(
                id=trio["id"],
                category=trio["category"],
                question=trio["question"],
                sql=trio["sql"],
                analyst_report=trio["analyst_report"]
            )
            for trio in self.trios
            if trio.get("category") == category
        ]
    
    def format_for_prompt(self, trios: List[GoldenTrio]) -> str:
        """Format retrieved trios for inclusion in LLM prompt."""
        if not trios:
            return "No similar historical analyses found."
        
        formatted = "## Relevant Historical Analyses\n\n"
        for i, trio in enumerate(trios, 1):
            formatted += f"### Example {i}: {trio.question}\n"
            formatted += f"**Category:** {trio.category}\n"
            formatted += f"**Relevance:** {trio.similarity_score:.0%} "
            formatted += f"(vector: {trio.vector_score:.0%}, keyword: {trio.keyword_score:.0%})\n"
            formatted += f"**SQL Query:**\n```sql\n{trio.sql.strip()}\n```\n"
            formatted += f"**Analyst Approach:**\n{trio.analyst_report[:500]}...\n\n"
        
        return formatted
    
    def rebuild_index(self) -> None:
        """Force rebuild of the vector store index."""
        if self.collection:
            # Delete existing collection
            self.chroma_client.delete_collection("golden_bucket")
            logger.info("Deleted existing vector store collection")
        
        # Reinitialize
        self._initialize_vector_store()


# Singleton instance for easy access
_retriever: Optional[GoldenBucketRetriever] = None

def get_retriever() -> GoldenBucketRetriever:
    """Get or create the golden bucket retriever singleton."""
    global _retriever
    if _retriever is None:
        _retriever = GoldenBucketRetriever()
    return _retriever
