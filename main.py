"""
Clara Pipeline: Main Entry Point

Usage:
    python -m scripts.main                           # Run full pipeline on all files
    python -m scripts.main --demo-only               # Run only Pipeline A
    python -m scripts.main --onboarding-only         # Run only Pipeline B
    python -m scripts.main --demo-file path/to/file  # Process single demo file
    python -m scripts.main --onboard-file path/to/file --account-id ACC_XXXX  # Process single onboarding
"""

import os
import sys
import json
import argparse
import logging
from datetime import datetime

from scripts.utils import (
    setup_logging, find_transcript_files, save_json, 
    save_text, ensure_dir, now_iso
)
from scripts.pipeline_a_demo import run_pipeline_a
from scripts.pipeline_b_onboarding import run_pipeline_b
from scripts.retell_mock import RetellMockClient
from scripts.task_tracker import TaskTracker


def parse_args():
    parser = argparse.ArgumentParser(description="Clara Answers Automation Pipeline")
    parser.add_argument("--demo-dir", default="data/demo_transcripts",
                        help="Directory containing demo call transcripts")
    parser.add_argument("--onboarding-dir", default="data/onboarding_transcripts",
                        help="Directory containing onboarding call transcripts")
    parser.add_argument("--output-dir", default="outputs/accounts",
                        help="Base output directory")
    parser.add_argument("--demo-only", action="store_true",
                        help="Run only Pipeline A (demo processing)")
    parser.add_argument("--onboarding-only", action="store_true",
                        help="Run only Pipeline B (onboarding processing)")
    parser.add_argument("--demo-file", type=str,
                        help="Process a single demo transcript file")
    parser.add_argument("--onboard-file", type=str,
                        help="Process a single onboarding transcript file")
    parser.add_argument("--account-id", type=str,
                        help="Force account ID for onboarding matching")
    return parser.parse_args()


def run_batch(args):
    """Run the full pipeline in batch mode."""
    logger = setup_logging()
    logger.info("=" * 70)
    logger.info("CLARA ANSWERS AUTOMATION PIPELINE")
    logger.info(f"Started at: {now_iso()}")
    logger.info("=" * 70)
    
    # Initialize shared components
    retell_client = RetellMockClient(output_dir=args.output_dir.replace("/accounts", ""))
    tracker = TaskTracker(os.path.join(args.output_dir.replace("/accounts", ""), "task_tracker.json"))
    
    results = {
        "pipeline_a_results": [],
        "pipeline_b_results": [],
        "summary": {},
        "started_at": now_iso(),
        "completed_at": None
    }
    
    # ─── Pipeline A: Process Demo Transcripts ────────────────────
    if not args.onboarding_only:
        logger.info("\n" + "=" * 70)
        logger.info("PIPELINE A: Processing Demo Transcripts")
        logger.info("=" * 70)
        
        if args.demo_file:
            demo_files = [args.demo_file]
        else:
            demo_files = find_transcript_files(args.demo_dir)
        
        if not demo_files:
            logger.warning(f"No demo transcripts found in {args.demo_dir}")
            logger.warning("Please add .txt transcript files to the demo_transcripts directory")
        
        for filepath in demo_files:
            result = run_pipeline_a(
                filepath, 
                output_base_dir=args.output_dir,
                tracker=tracker,
                retell_client=retell_client
            )
            results["pipeline_a_results"].append(result)
            logger.info(f"  → {result['status'].upper()}: {result['filename']} -> {result['account_id']}")
    
    # ─── Pipeline B: Process Onboarding Transcripts ──────────────
    if not args.demo_only:
        logger.info("\n" + "=" * 70)
        logger.info("PIPELINE B: Processing Onboarding Transcripts")
        logger.info("=" * 70)
        
        if args.onboard_file:
            onboarding_files = [args.onboard_file]
        else:
            onboarding_files = find_transcript_files(args.onboarding_dir)
        
        if not onboarding_files:
            logger.warning(f"No onboarding transcripts found in {args.onboarding_dir}")
        
        # Build account mapping for matching
        # Match by file ordering: demo_1 → onboarding_1, etc.
        demo_accounts = []
        if results["pipeline_a_results"]:
            demo_accounts = [r["account_id"] for r in results["pipeline_a_results"] if r["status"] == "success"]
        else:
            # Load from existing outputs
            if os.path.exists(args.output_dir):
                for d in sorted(os.listdir(args.output_dir)):
                    if os.path.exists(os.path.join(args.output_dir, d, "v1")):
                        demo_accounts.append(d)
        
        for i, filepath in enumerate(onboarding_files):
            account_id = args.account_id
            if not account_id and i < len(demo_accounts):
                account_id = demo_accounts[i]
            
            result = run_pipeline_b(
                filepath,
                output_base_dir=args.output_dir,
                account_id_override=account_id,
                tracker=tracker,
                retell_client=retell_client
            )
            results["pipeline_b_results"].append(result)
            logger.info(f"  → {result['status'].upper()}: {result['filename']} -> {result['account_id']} ({result.get('changes_count', 0)} changes)")
    
    # ─── Summary ──────────────────────────────────────────────────
    results["completed_at"] = now_iso()
    
    a_success = sum(1 for r in results["pipeline_a_results"] if r["status"] == "success")
    a_failed = sum(1 for r in results["pipeline_a_results"] if r["status"] == "failed")
    b_success = sum(1 for r in results["pipeline_b_results"] if r["status"] == "success")
    b_failed = sum(1 for r in results["pipeline_b_results"] if r["status"] == "failed")
    
    results["summary"] = {
        "pipeline_a": {"success": a_success, "failed": a_failed, "total": a_success + a_failed},
        "pipeline_b": {"success": b_success, "failed": b_failed, "total": b_success + b_failed},
        "total_processed": a_success + a_failed + b_success + b_failed,
        "total_success": a_success + b_success,
        "total_failed": a_failed + b_failed
    }
    
    # Save run results
    output_parent = args.output_dir.replace("/accounts", "")
    save_json(results, os.path.join(output_parent, "pipeline_run_results.json"))
    
    # Print summary
    logger.info("\n" + "=" * 70)
    logger.info("PIPELINE RUN COMPLETE")
    logger.info("=" * 70)
    logger.info(f"Pipeline A (Demo → v1):        {a_success} success, {a_failed} failed")
    logger.info(f"Pipeline B (Onboarding → v2):  {b_success} success, {b_failed} failed")
    logger.info(f"Total processed:               {results['summary']['total_processed']}")
    logger.info(f"Task tracker:                  {tracker.get_summary()}")
    logger.info(f"Outputs directory:             {args.output_dir}")
    logger.info("=" * 70)
    
    # Print Retell manual import instructions
    logger.info("\n" + RetellMockClient.get_manual_import_instructions())
    
    return results


if __name__ == "__main__":
    args = parse_args()
    run_batch(args)