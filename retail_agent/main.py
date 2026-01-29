"""CLI Entry Point for Retail Data Agent.

A simple command-line interface for interacting with the agent.
"""
import sys
import logging
import warnings
from pathlib import Path

# ============================================================
# SUPPRESS ALL CONSOLE OUTPUT FOR CLEAN UX
# (Errors still logged to data/logs/ for debugging)
# ============================================================

# Suppress Python warnings completely
warnings.filterwarnings("ignore")

# Remove default StreamHandler from root logger
logging.root.handlers = []

# Set root logger to not propagate to any console handler
logging.root.setLevel(logging.CRITICAL + 1)  # Above all levels = silent

# For our file-based metrics logger, we'll configure it separately in metrics.py

# ============================================================

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from retail_agent.agent.graph import RetailAgent
from retail_agent.config import load_persona, save_persona, PersonaConfig
from retail_agent.core.report_manager import get_report_manager
from retail_agent.core.metrics import get_metrics
from retail_agent.knowledge.memory import get_memory_manager


def print_welcome():
    """Print welcome message and available commands."""
    print("\n" + "=" * 60)
    print("    RETAIL DATA ANALYSIS AGENT")
    print("=" * 60)
    print("""
Welcome! I'm your AI assistant for analyzing retail data.

QUICK START:
  Just type your question to analyze data!

KEY COMMANDS:
  /help              - Show ALL available commands
  /login <username>  - Login for personalized experience
  /persona [name]    - Switch persona (default, executive, casual)
  /config            - View/edit persona settings
  /reports           - View saved reports
  /metrics           - View session statistics
  /quit              - Exit

EXAMPLE QUESTIONS:
  - "Who are our top 10 customers by spending?"
  - "What's the monthly revenue trend?"
  - "Which product categories perform best?"
  - "Show me the order status distribution"

Type /help for the complete command reference.
""")
    print("=" * 60 + "\n")


def print_help():
    """Print help information."""
    print("""
AVAILABLE COMMANDS:
--------------------------------------------------
PERSONA & CONFIGURATION:
  /persona [name]           - Switch persona: default, executive, casual
  /config                   - View current persona configuration
  /config edit              - Edit all persona settings interactively
  /config tone [value]      - Set tone: professional, casual, executive
  /config style [value]     - Set style: detailed, concise, bullet_points
  /config instruct          - Set custom instructions (multi-line input)

DATA EXPLORATION:
  /schema [table]           - Show table schema
                              Tables: orders, order_items, products, users

SAVED REPORTS (GDPR Compliant):
  /reports                  - List recent saved reports
  /reports search <term>    - Search reports by keyword/name
  /reports view <id>        - View a specific report
  /reports delete <term>    - Delete reports matching term (requires confirmation)
  /reports confirm          - Confirm pending deletion
  /reports cancel           - Cancel pending deletion
  /reports audit            - View deletion audit log

METRICS & LOGGING:
  /metrics                  - Show current session statistics
  /metrics export           - Export logs to JSON file
  /metrics reset            - Reset session counters

USER & MEMORY:
  /login <username>         - Login as a user (enables personalization)
  /logout                   - Logout current user
  /whoami                   - Show current user info
  /prefer <key> <value>     - Set preference (style, format, or custom)
                              e.g., /prefer style bullet_points
                              e.g., /prefer format tables
  /memory                   - Show system memory learnings
  /memory update            - Force system memory update

QUALITY ASSURANCE:
  /eval                     - Run quick evaluation (5 tests)
  /eval full                - Run full evaluation suite (12 tests)

SESSION:
  /reset                    - Clear conversation history
  /help                     - Show this help message
  /quit, /exit              - Exit the application
--------------------------------------------------
""")


def show_persona_config(persona_name: str):
    """Display current persona configuration."""
    persona = load_persona(persona_name)
    print(f"""
CURRENT PERSONA CONFIGURATION [{persona_name}]
{"-" * 50}
  Name:         {persona.name}
  Tone:         {persona.tone}
  Report Style: {persona.report_style}
  Greeting:     {persona.greeting[:50]}...
  Sign-off:     {persona.sign_off[:50]}...
  
  Custom Instructions:
  {persona.custom_instructions if persona.custom_instructions else "(none set)"}
{"-" * 50}

To edit, use:
  /config tone [professional|casual|executive]
  /config style [detailed|concise|bullet_points]
  /config instruct
  /config edit (interactive mode)
""")


def edit_persona_interactive(persona_name: str, agent: RetailAgent):
    """Interactive persona editor."""
    persona = load_persona(persona_name)
    print(f"\n[Editing persona: {persona_name}]")
    print("Press Enter to keep current value, or type new value.\n")
    
    # Edit tone
    print(f"Current tone: {persona.tone}")
    print("Options: professional, casual, executive")
    new_tone = input("New tone (or Enter to skip): ").strip().lower()
    if new_tone in ["professional", "casual", "executive"]:
        persona.tone = new_tone
    
    # Edit report style
    print(f"\nCurrent report style: {persona.report_style}")
    print("Options: detailed, concise, bullet_points")
    new_style = input("New style (or Enter to skip): ").strip().lower()
    if new_style in ["detailed", "concise", "bullet_points"]:
        persona.report_style = new_style
    
    # Edit greeting
    print(f"\nCurrent greeting: {persona.greeting}")
    new_greeting = input("New greeting (or Enter to skip): ").strip()
    if new_greeting:
        persona.greeting = new_greeting
    
    # Edit custom instructions
    print(f"\nCurrent custom instructions: {persona.custom_instructions or '(none)'}")
    print("Enter new instructions (or Enter to skip):")
    print("(For multi-line, type your text and press Enter twice to finish)")
    
    lines = []
    while True:
        line = input()
        if line == "":
            if lines:
                break
            else:
                break  # Skip if empty
        lines.append(line)
    
    if lines:
        persona.custom_instructions = "\n".join(lines)
    
    # Save changes
    save_persona(persona, persona_name)
    print(f"\n[Persona '{persona_name}' updated successfully!]")
    
    # Reload agent with new persona
    agent.change_persona(persona_name)
    print("[Agent reloaded with new settings.]\n")


def set_custom_instructions(persona_name: str, agent: RetailAgent):
    """Set custom instructions for the agent."""
    persona = load_persona(persona_name)
    
    print(f"\n[Setting custom instructions for persona: {persona_name}]")
    print(f"Current instructions: {persona.custom_instructions or '(none)'}\n")
    print("Enter new instructions for the agent.")
    print("This will be added to the system prompt.")
    print("Examples:")
    print("  - 'Focus on KPIs and avoid technical jargon'")
    print("  - 'Always include a recommendation section'")
    print("  - 'Be very concise, maximum 3 bullet points'")
    print("\nType your instructions (press Enter twice to finish, or 'cancel' to abort):")
    
    lines = []
    while True:
        line = input()
        if line.lower() == "cancel":
            print("[Cancelled.]\n")
            return
        if line == "" and lines:
            break
        if line == "" and not lines:
            print("[No instructions entered. Cancelled.]\n")
            return
        lines.append(line)
    
    persona.custom_instructions = "\n".join(lines)
    save_persona(persona, persona_name)
    
    print(f"\n[Custom instructions saved!]")
    print(f"New instructions: {persona.custom_instructions}\n")
    
    # Reload agent
    agent.change_persona(persona_name)
    print("[Agent reloaded with new instructions.]\n")


def handle_reports_command(args: str, current_persona: str):
    """Handle /reports commands with GDPR-compliant deletion flow."""
    report_manager = get_report_manager()
    args_parts = args.split(maxsplit=1)
    subcommand = args_parts[0].lower() if args_parts else ""
    subargs = args_parts[1] if len(args_parts) > 1 else ""
    
    if subcommand == "" or subcommand == "list":
        # List recent reports
        reports = report_manager.list_reports(limit=10)
        if not reports:
            print("\n[No saved reports yet.]\n")
            return
        
        print(f"\nSAVED REPORTS ({len(reports)} most recent)")
        print("-" * 60)
        for r in reports:
            query_preview = r.user_query[:50] + "..." if len(r.user_query) > 50 else r.user_query
            print(f"  [{r.id}] {r.timestamp[:10]} | {query_preview}")
        print("-" * 60)
        print("Use '/reports view <id>' to see full report")
        print("Use '/reports search <term>' to find specific reports\n")
    
    elif subcommand == "search":
        if not subargs:
            print("[Usage: /reports search <term>]\n")
            return
        
        results = report_manager.search_reports(subargs)
        if not results:
            print(f"\n[No reports found matching '{subargs}']\n")
            return
        
        print(f"\nSEARCH RESULTS: '{subargs}' ({len(results)} found)")
        print("-" * 60)
        for r in results:
            query_preview = r.user_query[:50] + "..." if len(r.user_query) > 50 else r.user_query
            print(f"  [{r.id}] {r.timestamp[:10]} | {query_preview}")
        print("-" * 60 + "\n")
    
    elif subcommand == "view":
        if not subargs:
            print("[Usage: /reports view <id>]\n")
            return
        
        report = report_manager.get_report(subargs)
        if not report:
            print(f"[Report '{subargs}' not found.]\n")
            return
        
        print(f"\nREPORT [{report.id}]")
        print("=" * 60)
        print(f"Timestamp: {report.timestamp}")
        print(f"Persona: {report.persona_used}")
        print(f"Keywords: {', '.join(report.keywords[:5])}")
        print("-" * 60)
        print(f"QUERY: {report.user_query}")
        print("-" * 60)
        print(f"RESPONSE:\n{report.agent_response}")
        print("=" * 60 + "\n")
    
    elif subcommand == "delete":
        if not subargs:
            print("[Usage: /reports delete <search_term>]")
            print("[Example: /reports delete 'John Smith' - for GDPR compliance]\n")
            return
        
        result = report_manager.initiate_deletion(subargs, reason="GDPR/User request")
        
        if result["status"] == "no_matches":
            print(f"\n[{result['message']}]\n")
            return
        
        # Show pending deletion with confirmation requirement
        pending = result["pending"]
        print(f"\n{'!'*60}")
        print("  WARNING: DESTRUCTIVE OPERATION")
        print(f"{'!'*60}")
        print(f"\nFound {result['count']} report(s) matching '{subargs}':\n")
        
        for preview in pending["report_previews"]:
            print(f"  [{preview['id']}] {preview['timestamp'][:10]}")
            print(f"       {preview['query_preview']}")
        
        print(f"\n{'!'*60}")
        print("  TO CONFIRM DELETION, type:")
        print(f"  /reports confirm DELETE-{pending['id']}")
        print("")
        print("  TO CANCEL, type:")
        print("  /reports cancel")
        print(f"{'!'*60}\n")
    
    elif subcommand == "confirm":
        if not subargs:
            print("[Usage: /reports confirm DELETE-<code>]\n")
            return
        
        result = report_manager.confirm_deletion(subargs)
        
        if result["status"] == "success":
            print(f"\n[SUCCESS] {result['message']}")
            print(f"[Deleted IDs: {', '.join(result['deleted_ids'])}]")
            print("[This action has been logged to the audit trail.]\n")
        else:
            print(f"\n[ERROR] {result['message']}\n")
    
    elif subcommand == "cancel":
        result = report_manager.cancel_deletion()
        print(f"\n[{result['message']}]\n")
    
    elif subcommand == "audit":
        audit_log = report_manager.get_audit_log(limit=10)
        if not audit_log:
            print("\n[No deletion audit entries yet.]\n")
            return
        
        print(f"\nDELETION AUDIT LOG ({len(audit_log)} entries)")
        print("-" * 60)
        for entry in reversed(audit_log):
            print(f"  [{entry['timestamp'][:10]}] {entry['action']}")
            print(f"       Search: '{entry.get('search_term', 'N/A')}'")
            print(f"       Deleted: {len(entry['reports_deleted'])} reports")
            print(f"       Reason: {entry['reason']}")
        print("-" * 60 + "\n")
    
    else:
        print("[Unknown reports command. Use: /reports, /reports search, /reports view, /reports delete]\n")


def handle_metrics_command(args: str):
    """Handle /metrics commands."""
    metrics = get_metrics()
    args_parts = args.split(maxsplit=1)
    subcommand = args_parts[0].lower() if args_parts else ""
    
    if subcommand == "" or subcommand == "show":
        # Show current session metrics
        print(metrics.get_session_summary())
    
    elif subcommand == "export":
        # Export logs to JSON
        filepath = metrics.export_logs()
        print(f"\n[Metrics exported to: {filepath}]\n")
    
    elif subcommand == "reset":
        metrics.reset()
        print("\n[Session metrics reset.]\n")
    
    else:
        print("[Unknown metrics command. Use: /metrics, /metrics export, /metrics reset]\n")


def handle_user_command(command: str, args: str, agent: RetailAgent):
    """Handle user and memory commands."""
    memory = get_memory_manager()
    
    if command == "login":
        if not args:
            print("[Usage: /login <username>]")
            print("[Example: /login manager_alice]\n")
            return
        
        user = memory.login(args.strip())
        print(f"\n[Logged in as: {user.user_id}]")
        print(f"[Preferences: style={user.preferred_style}, format={user.preferred_format}]")
        if user.query_count > 0:
            print(f"[Previous queries: {user.query_count}]")
        print("[Your preferences will be used to personalize responses.]\n")
        
        # Reload agent to pick up user context
        agent.reset()
    
    elif command == "logout":
        current = memory.current_user
        if current:
            memory.current_user = None
            print(f"[Logged out from: {current}]\n")
        else:
            print("[Not logged in.]\n")
    
    elif command == "whoami":
        user = memory.get_current_user()
        if user:
            print(f"""
CURRENT USER: {user.user_id}
{'=' * 40}
  Created:     {user.created_at[:10]}
  Last seen:   {user.last_seen[:10]}
  Queries:     {user.query_count}
  
  Preferences:
    Style:     {user.preferred_style}
    Format:    {user.preferred_format}
  
  Common topics: {', '.join(user.common_topics[:5]) if user.common_topics else 'none yet'}
  
  Explicit preferences:
    {chr(10).join('- ' + p for p in user.explicit_preferences[:5]) if user.explicit_preferences else '(none set)'}
{'=' * 40}
""")
        else:
            print("\n[Not logged in. Use /login <username> to enable personalization.]\n")
    
    elif command == "prefer":
        if not memory.current_user:
            print("[Please login first with /login <username>]\n")
            return
        
        parts = args.split(maxsplit=1)
        if len(parts) < 2:
            print("[Usage: /prefer <key> <value>]")
            print("[Keys: style (detailed/concise/bullet_points), format (tables/prose/mixed)]")
            print("[Example: /prefer style bullet_points]")
            print("[Example: /prefer format tables]\n")
            return
        
        key, value = parts[0].lower(), parts[1].lower()
        
        if memory.set_user_preference(key, value):
            print(f"[Preference saved: {key} = {value}]\n")
            agent.reset()  # Reload to apply new preferences
        else:
            print(f"[Invalid preference. Check /prefer for valid options.]\n")
    
    elif command == "memory":
        args_parts = args.split(maxsplit=1)
        subcommand = args_parts[0].lower() if args_parts else ""
        
        if subcommand == "" or subcommand == "show":
            sm = memory.system_memory
            print(f"""
SYSTEM MEMORY
{'=' * 50}
Last updated: {sm.last_updated[:19] if sm.last_updated else 'Never'}
Total interactions: {sm.total_interactions}

Common question types:
{chr(10).join('  - ' + q for q in sm.common_questions[:5]) if sm.common_questions else '  (none learned yet)'}

Successful patterns:
{chr(10).join('  - ' + p for p in sm.successful_patterns[:3]) if sm.successful_patterns else '  (none learned yet)'}

Summary:
  {sm.summary if sm.summary else '(no summary yet - will be generated after more interactions)'}
{'=' * 50}
""")
        elif subcommand == "update":
            print("[Forcing system memory update...]\n")
            memory.force_memory_update()
            print("[System memory updated.]\n")
        else:
            print("[Unknown memory command. Use: /memory, /memory update]\n")


def main():
    """Main CLI loop."""
    print_welcome()
    
    # Track current persona
    current_persona = "default"
    
    # Initialize agent, report manager, and metrics
    print("[Initializing agent...]")
    try:
        agent = RetailAgent(persona_name=current_persona)
        report_manager = get_report_manager()
        metrics = get_metrics()
        metrics.set_persona(current_persona)
        print(f"[Agent ready! {len(report_manager.reports)} saved reports loaded.]")
        print(f"[Session ID: {metrics.session_id}]\n")
    except Exception as e:
        print(f"[ERROR] Failed to initialize agent: {e}")
        print("[INFO] Make sure GEMINI_API_KEY is set in .env file")
        return
    
    # Get initial greeting from persona
    persona = load_persona(current_persona)
    print(f"Agent: {persona.greeting}\n")
    
    while True:
        try:
            # Get user input
            user_input = input("You: ").strip()
            
            if not user_input:
                continue
            
            # Handle commands
            if user_input.startswith("/"):
                command_parts = user_input[1:].strip().split(maxsplit=1)
                command = command_parts[0].lower()
                args = command_parts[1] if len(command_parts) > 1 else ""
                
                if command in ["quit", "exit", "q"]:
                    print("Goodbye!")
                    break
                
                elif command == "help":
                    print_help()
                    continue
                
                elif command == "reset":
                    agent.reset()
                    print("[Conversation history cleared.]\n")
                    continue
                
                elif command == "persona":
                    if args in ["default", "executive", "casual"]:
                        current_persona = args
                        agent.change_persona(args)
                        metrics.set_persona(args)
                        new_persona = load_persona(args)
                        print(f"[Switched to {args} persona.]")
                        print(f"Agent: {new_persona.greeting}\n")
                    else:
                        print("[Available personas: default, executive, casual]\n")
                    continue
                
                elif command == "config":
                    args_parts = args.split(maxsplit=1)
                    subcommand = args_parts[0].lower() if args_parts else ""
                    subargs = args_parts[1] if len(args_parts) > 1 else ""
                    
                    if subcommand == "":
                        # Show current config
                        show_persona_config(current_persona)
                    
                    elif subcommand == "edit":
                        edit_persona_interactive(current_persona, agent)
                    
                    elif subcommand == "instruct":
                        set_custom_instructions(current_persona, agent)
                    
                    elif subcommand == "tone":
                        if subargs in ["professional", "casual", "executive"]:
                            persona = load_persona(current_persona)
                            persona.tone = subargs
                            save_persona(persona, current_persona)
                            agent.change_persona(current_persona)
                            print(f"[Tone changed to: {subargs}]\n")
                        else:
                            print("[Available tones: professional, casual, executive]\n")
                    
                    elif subcommand == "style":
                        if subargs in ["detailed", "concise", "bullet_points"]:
                            persona = load_persona(current_persona)
                            persona.report_style = subargs
                            save_persona(persona, current_persona)
                            agent.change_persona(current_persona)
                            print(f"[Report style changed to: {subargs}]\n")
                        else:
                            print("[Available styles: detailed, concise, bullet_points]\n")
                    
                    else:
                        print("[Unknown config command. Use: /config, /config edit, /config tone, /config style, /config instruct]\n")
                    
                    continue
                
                elif command == "schema":
                    if args in ["orders", "order_items", "products", "users"]:
                        response = agent.chat(f"Show me the schema for the {args} table")
                        print(f"\nAgent:\n{response}\n")
                    else:
                        print("[Available tables: orders, order_items, products, users]\n")
                    continue
                
                elif command == "reports":
                    handle_reports_command(args, current_persona)
                    continue
                
                elif command == "metrics":
                    handle_metrics_command(args)
                    continue
                
                elif command in ["login", "logout", "whoami", "prefer", "memory"]:
                    handle_user_command(command, args, agent)
                    continue
                
                elif command == "eval":
                    from retail_agent.evaluation.test_suite import run_evaluation, save_report, TEST_CASES
                    
                    if args.lower() == "full":
                        test_cases = TEST_CASES
                        print(f"\n[Running FULL evaluation: {len(test_cases)} tests...]\n")
                    else:
                        test_cases = TEST_CASES[:5]
                        print(f"\n[Running QUICK evaluation: {len(test_cases)} tests...]\n")
                    
                    report = run_evaluation(agent, test_cases=test_cases, verbose=True)
                    filepath = save_report(report)
                    print(f"[Report saved to: {filepath}]\n")
                    continue
                
                else:
                    print(f"[Unknown command: {command}. Type /help for available commands.]\n")
                    continue
            
            # Regular message - send to agent with metrics tracking
            print("[Analyzing...]\n")
            
            # Start metrics tracking for this query
            correlation_id = metrics.start_query(user_input)
            
            try:
                response = agent.chat(user_input)
                metrics.end_query(success=True)
            except Exception as query_error:
                metrics.record_error("agent_error", str(query_error))
                metrics.end_query(success=False)
                raise
            
            # Save report automatically
            report_id = report_manager.save_report(
                user_query=user_input,
                agent_response=response,
                persona_used=current_persona
            )
            
            # Record interaction for memory learning
            memory_manager = get_memory_manager()
            memory_manager.record_interaction(user_input, response, success=True)
            
            print(f"Agent:\n{response}\n")
            
            # Show user context if logged in
            user_info = f"[User: {memory_manager.current_user}] " if memory_manager.current_user else ""
            print(f"{user_info}[Report saved: {report_id}] [Trace: {correlation_id}]")
            print("-" * 60 + "\n")
            
        except KeyboardInterrupt:
            print("\n[Use /quit to exit]")
            continue
        except EOFError:
            print("\nGoodbye!")
            break
        except Exception as e:
            print(f"[ERROR] {e}\n")
            logging.exception("Unexpected error in main loop")
            continue


if __name__ == "__main__":
    main()
