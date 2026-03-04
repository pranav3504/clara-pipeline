"""
Pipeline A: Demo Call → Preliminary Agent (v1)

Takes a demo call transcript and produces:
1. Account Memo JSON (v1)
2. Retell Agent Draft Spec (v1)
3. Stored artifacts
4. Task tracker entry
"""

import os
import logging
from scripts.extractor import TranscriptExtractor
from scripts.prompt_generator import generate_agent_spec
from scripts.retell_mock import RetellMockClient
from scripts.task_tracker import TaskTracker
from scripts.utils import load_text, save_json, save_text, ensure_dir, now_iso

logger = logging.getLogger("clara_pipeline.pipeline_a")


def run_pipeline_a(transcript_path, output_base_dir="outputs/accounts", 
                    tracker=None, retell_client=None):
    """
    Execute Pipeline A for a single demo call transcript.
    
    Args:
        transcript_path: Path to the transcript file
        output_base_dir: Base directory for outputs
        tracker: TaskTracker instance
        retell_client: RetellMockClient instance
        
    Returns:
        dict: Pipeline result with account_id, memo, spec, and status
    """
    filename = os.path.basename(transcript_path)
    logger.info(f"=" * 60)
    logger.info(f"Pipeline A: Processing demo transcript: {filename}")
    logger.info(f"=" * 60)
    
    result = {
        "status": "success",
        "account_id": None,
        "filename": filename,
        "errors": []
    }
    
    try:
        # Step 1: Load transcript
        logger.info("Step 1: Loading transcript...")
        transcript_text = load_text(transcript_path)
        if not transcript_text.strip():
            raise ValueError(f"Empty transcript file: {filename}")
        logger.info(f"  Loaded {len(transcript_text)} characters")
        
        # Step 2: Extract structured data
        logger.info("Step 2: Extracting structured account data...")
        extractor = TranscriptExtractor()
        memo = extractor.extract(transcript_text, filename, call_type="demo")
        account_id = memo["account_id"]
        result["account_id"] = account_id
        logger.info(f"  Account ID: {account_id}")
        logger.info(f"  Company: {memo['company_name'] or 'Not identified'}")
        logger.info(f"  Services found: {len(memo['services_supported'])}")
        logger.info(f"  Unknowns flagged: {len(memo['questions_or_unknowns'])}")
        
        # Step 3: Generate agent spec
        logger.info("Step 3: Generating Retell Agent spec...")
        agent_spec = generate_agent_spec(memo, version="v1")
        logger.info(f"  Agent name: {agent_spec['agent_name']}")
        
        # Step 4: Store outputs
        logger.info("Step 4: Storing outputs...")
        account_dir = ensure_dir(os.path.join(output_base_dir, account_id, "v1"))
        
        save_json(memo, os.path.join(account_dir, "account_memo.json"))
        save_json(agent_spec, os.path.join(account_dir, "agent_spec.json"))
        save_text(agent_spec["system_prompt"], os.path.join(account_dir, "system_prompt.txt"))
        save_text(transcript_text, os.path.join(account_dir, "source_transcript.txt"))
        
        # Save metadata
        metadata = {
            "account_id": account_id,
            "company_name": memo["company_name"],
            "version": "v1",
            "source_file": filename,
            "pipeline": "A",
            "processed_at": now_iso(),
            "questions_or_unknowns": memo["questions_or_unknowns"]
        }
        save_json(metadata, os.path.join(account_dir, "metadata.json"))
        logger.info(f"  Outputs saved to: {account_dir}")
        
        # Step 5: Mock Retell agent creation
        logger.info("Step 5: Creating mock Retell agent...")
        if retell_client:
            retell_result = retell_client.create_agent(agent_spec)
            save_json(retell_result, os.path.join(account_dir, "retell_api_response.json"))
            logger.info(f"  Mock agent created: {retell_result['agent_id']}")
        
        # Step 6: Create task tracker entry
        logger.info("Step 6: Creating task tracker entry...")
        if tracker:
            tracker.create_task(
                account_id=account_id,
                company_name=memo["company_name"],
                task_type="demo_processed",
                status="completed",
                details=f"v1 agent created from demo transcript. {len(memo['questions_or_unknowns'])} unknowns flagged."
            )
            tracker.create_task(
                account_id=account_id,
                company_name=memo["company_name"],
                task_type="onboarding_pending",
                status="waiting",
                details="Awaiting onboarding call/form to create v2 configuration."
            )
        
        logger.info(f"Pipeline A COMPLETE for {account_id}")
        
    except Exception as e:
        logger.error(f"Pipeline A FAILED for {filename}: {str(e)}")
        result["status"] = "failed"
        result["errors"].append(str(e))
    
    return result