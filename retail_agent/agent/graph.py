"""LangGraph Agent Definition.

The main agent graph that orchestrates the retail data analysis workflow.
"""
import logging
from typing import Annotated, TypedDict, Literal

from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import HumanMessage, AIMessage, SystemMessage, ToolMessage
from langgraph.graph import StateGraph, END
from langgraph.graph.message import add_messages
from langgraph.prebuilt import ToolNode

from ..config import GEMINI_API_KEY, GEMINI_MODEL, load_persona
from .prompts import get_system_prompt
from .tools import ALL_TOOLS

logger = logging.getLogger(__name__)


class AgentState(TypedDict):
    """State passed between nodes in the agent graph."""
    messages: Annotated[list, add_messages]
    persona: str


def create_agent(persona_name: str = "default"):
    """Create and return the LangGraph agent.
    
    Args:
        persona_name: Which persona to use (default, executive, casual)
        
    Returns:
        Compiled LangGraph workflow
    """
    if not GEMINI_API_KEY:
        raise ValueError("GEMINI_API_KEY not found in environment variables")
    
    # Initialize the LLM
    llm = ChatGoogleGenerativeAI(
        model=GEMINI_MODEL,
        google_api_key=GEMINI_API_KEY,
        temperature=0.1,  # Low temperature for consistent, factual responses
        convert_system_message_to_human=True  # Gemini compatibility
    )
    
    # Bind tools to the model
    llm_with_tools = llm.bind_tools(ALL_TOOLS)
    
    # Get system prompt for persona
    system_prompt = get_system_prompt(persona_name)
    
    def should_continue(state: AgentState) -> Literal["tools", "end"]:
        """Determine if we should continue to tools or end."""
        messages = state["messages"]
        last_message = messages[-1]
        
        # If the LLM made tool calls, continue to tools
        if hasattr(last_message, "tool_calls") and last_message.tool_calls:
            return "tools"
        
        # Otherwise, we're done
        return "end"
    
    def call_model(state: AgentState) -> dict:
        """Call the LLM with current state."""
        messages = state["messages"]
        
        # Add system message if not present
        if not messages or not isinstance(messages[0], SystemMessage):
            messages = [SystemMessage(content=system_prompt)] + list(messages)
        
        try:
            response = llm_with_tools.invoke(messages)
            return {"messages": [response]}
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            error_message = AIMessage(content=f"I encountered an issue processing your request. Please try rephrasing your question. Error: {str(e)}")
            return {"messages": [error_message]}
    
    # Create the tool node
    tool_node = ToolNode(ALL_TOOLS)
    
    # Build the graph
    workflow = StateGraph(AgentState)
    
    # Add nodes
    workflow.add_node("agent", call_model)
    workflow.add_node("tools", tool_node)
    
    # Set entry point
    workflow.set_entry_point("agent")
    
    # Add conditional edges
    workflow.add_conditional_edges(
        "agent",
        should_continue,
        {
            "tools": "tools",
            "end": END
        }
    )
    
    # Tools always go back to agent
    workflow.add_edge("tools", "agent")
    
    # Compile the graph
    return workflow.compile()


class RetailAgent:
    """High-level interface for the retail data agent."""
    
    def __init__(self, persona_name: str = "default"):
        """Initialize the agent with a specific persona.
        
        Args:
            persona_name: Which persona to use (default, executive, casual)
        """
        self.persona_name = persona_name
        self.persona = load_persona(persona_name)
        self.graph = create_agent(persona_name)
        self.conversation_history: list = []
        logger.info(f"RetailAgent initialized with persona: {persona_name}")
    
    def chat(self, user_message: str) -> str:
        """Send a message to the agent and get a response.
        
        Args:
            user_message: The user's question or message
            
        Returns:
            The agent's response as a string
        """
        # Add user message to history
        self.conversation_history.append(HumanMessage(content=user_message))
        
        # Prepare state
        state = {
            "messages": self.conversation_history,
            "persona": self.persona_name
        }
        
        try:
            # Run the agent
            result = self.graph.invoke(state)
            
            # Extract the final response
            messages = result["messages"]
            
            # Update conversation history
            self.conversation_history = messages
            
            # Get the last AI message (not tool calls)
            for msg in reversed(messages):
                if isinstance(msg, AIMessage) and not getattr(msg, "tool_calls", None):
                    content = msg.content
                    # Handle Gemini's list-based content format
                    if isinstance(content, list):
                        # Extract text from content blocks
                        text_parts = []
                        for block in content:
                            if isinstance(block, dict) and "text" in block:
                                text_parts.append(block["text"])
                            elif isinstance(block, str):
                                text_parts.append(block)
                        return "\n".join(text_parts)
                    return content
            
            return "I processed your request but couldn't generate a response."
            
        except Exception as e:
            logger.error(f"Agent execution failed: {e}")
            return f"I'm sorry, I encountered an error: {str(e)}"
    
    def reset(self):
        """Reset conversation history."""
        self.conversation_history = []
        logger.info("Conversation history reset")
    
    def change_persona(self, persona_name: str):
        """Switch to a different persona."""
        self.persona_name = persona_name
        self.persona = load_persona(persona_name)
        self.graph = create_agent(persona_name)
        self.reset()
        logger.info(f"Switched to persona: {persona_name}")
