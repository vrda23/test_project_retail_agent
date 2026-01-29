#!/usr/bin/env python
"""Run the Quality Assurance evaluation suite.

Usage:
    python run_evaluation.py [--quick] [--verbose]
    
Options:
    --quick     Run only 5 test cases (faster)
    --verbose   Show detailed output (default: True)
"""
import sys
import os

# Suppress logging for clean output
import warnings
warnings.filterwarnings("ignore")
import logging
logging.disable(logging.CRITICAL)

# Set API key
from dotenv import load_dotenv
load_dotenv()

from retail_agent.agent.graph import RetailAgent
from retail_agent.evaluation.test_suite import run_evaluation, save_report, TEST_CASES


def main():
    quick_mode = "--quick" in sys.argv
    verbose = "--verbose" in sys.argv or "--quick" not in sys.argv
    
    print("\n" + "="*60)
    print("RETAIL AGENT - QUALITY ASSURANCE EVALUATION")
    print("="*60 + "\n")
    
    # Initialize agent
    print("[Initializing agent...]")
    try:
        agent = RetailAgent(persona_name="default")
        print("[Agent ready!]\n")
    except Exception as e:
        print(f"[ERROR] Failed to initialize agent: {e}")
        print("[INFO] Make sure GEMINI_API_KEY is set in .env file")
        return 1
    
    # Select test cases
    if quick_mode:
        test_cases = TEST_CASES[:5]
        print(f"[Quick mode: running {len(test_cases)} tests]\n")
    else:
        test_cases = TEST_CASES
        print(f"[Full mode: running {len(test_cases)} tests]\n")
    
    # Run evaluation
    report = run_evaluation(agent, test_cases=test_cases, verbose=verbose)
    
    # Save report
    filepath = save_report(report)
    print(f"[Report saved to: {filepath}]\n")
    
    # Summary
    print("="*60)
    print("SUMMARY")
    print("="*60)
    print(f"Total Tests:    {report.total_tests}")
    print(f"Passed:         {report.passed_tests}")
    print(f"Failed:         {report.failed_tests}")
    print(f"Overall Score:  {report.overall_score:.1%}")
    print("="*60 + "\n")
    
    # Return non-zero if too many failures
    if report.overall_score < 0.6:
        print("[WARNING] Score below 60% threshold - review test failures")
        return 1
    
    return 0


if __name__ == "__main__":
    sys.exit(main())
