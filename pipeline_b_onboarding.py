"""
Pipeline B: Onboarding Call → Agent Modification (v1 → v2)

Takes an onboarding call transcript and:
1. Extracts updated account information
2. Merges with existing v1 memo
3. Generates updated agent spec (v2)
4. Produces changelog
"""

import os
import logging
from scripts.extractor import TranscriptExtractor
from scripts.prompt_generator import generate_agent_spec
from scripts.diff_engine import merge_memos, generate_changelog
from scripts.retell_mock import RetellMockClient
from scripts.task_tracker import TaskTracker
from scripts.utils import load_text, load_json, save_json, save_text, ensure_dir, now_iso

logger = logging.getLogger("clara_pipeline.pipeline_b")


def find_matching_account(onboarding_file, output_base_dir):
    """
    Find the matching v1 account for an onboarding transcript.
    Strategy: Match by filename pattern or by company name extraction.
    """
    filename = os.path.basename(onboarding_file).lower()
    accounts_dir = output_base_dir
    
    if not os.path.exists(accounts_dir):
        return None, None
    
    # Strategy 1: Look for accounts and match by number/name in filename
    for account_id in os.listdir(accounts_dir):
        v1_dir = os.path.join(accounts_dir, account_id, "v1")
        metadata_path = os.path.join(v1_dir, "metadata.json")
        
        if os.path.exists(metadata_path):
            metadata = load_json(metadata_path)
            source_file = metadata.get("source_file", "").lower()
            company = metadata.get("company_name", "").lower()
            
            # Try matching by common identifiers in filenames
            # E.g., "demo_1.txt" matches "onboarding_1.txt"
            import re
            demo_nums = re.findall(r'(\d+)', source_file)
            onboard_nums = re.findall(r'(\d+)', filename)
            
            if demo_nums and onboard_nums and demo_nums[0] == onboard_nums[0]:
                return account_id, v1_dir
            
            # Try matching by company name in filename
            if company and company in filename:
                return account_id, v1_dir
    
    # Strategy 2: Match by order (1st onboarding → 1st demo account)
    return None, None


def run_pipeline_b(transcript_path, output_base_dir="outputs/accounts",
                    account_id_override=None, tracker=None, retell_client=None):
    """
    Execute Pipeline B for a single onboarding transcript.
    
    Args:
        transcript_path: Path to the onboarding transcript
        output_base_dir: Base directory for outputs
        account_id_override: Force a specific account_id match
        tracker: TaskTracker instance
        retell_client: RetellMockClient instance
        
    Returns:
        dict: Pipeline result
    """
    filename = os.path.basename(transcript_path)
    logger.info(f"=" * 60)
    logger.info(f"Pipeline B: Processing onboarding transcript: {filename}")
    logger.info(f"=" * 60)
    
    result = {
        "status": "success",
        "account_id": None,
        "filename": filename,
        "changes_count": 0,
        "errors": []
    }
    
    try:
        # Step 1: Load onboarding transcript
        logger.info("Step 1: Loading onboarding transcript...")
        transcript_text = load_text(transcript_path)
        if not transcript_text.strip():
            raise ValueError(f"Empty transcript file: {filename}")
        
        # Step 2: Find matching v1 account
        logger.info("Step 2: Finding matching v1 account...")
        if account_id_override:
            account_id = account_id_override
            v1_dir = os.path.join(output_base_dir, account_id, "v1")
        else:
            account_id, v1_dir = find_matching_account(transcript_path, output_base_dir)
        
        if not account_id or not v1_dir or not os.path.exists(v1_dir):
            # Create a new account from onboarding directly
            logger.warning("No matching v1 account found. Creating from onboarding directly.")
            extractor = TranscriptExtractor()
            memo = extractor.extract(transcript_text, filename, call_type="onboarding")
            account_id = memo["account_id"]
            v1_dir = ensure_dir(os.path.join(output_base_dir, account_id, "v1"))
            save_json(memo, os.path.join(v1_dir, "account_memo.json"))
            v1_memo = memo
        else:
            v1_memo = load_json(os.path.join(v1_dir, "account_memo.json"))
        
        result["account_id"] = account_id
        logger.info(f"  Matched account: {account_id} ({v1_memo.get('company_name', 'Unknown')})")
        
        # Step 3: Extract onboarding data
        logger.info("Step 3: Extracting onboarding data...")
        extractor = TranscriptExtractor()
        onboarding_extract = extractor.extract(transcript_text, filename, call_type="onboarding")
        
        # Step 4: Load v1 data
        v1_spec_path = os.path.join(v1_dir, "agent_spec.json")
        v1_spec = load_json(v1_spec_path) if os.path.exists(v1_spec_path) else generate_agent_spec(v1_memo, "v1")
        
        # Step 5: Merge to create v2
        logger.info("Step 5: Merging v1 + onboarding → v2...")
        v2_memo = merge_memos(v1_memo, onboarding_extract)
        v2_memo["account_id"] = account_id  # Preserve original account_id
        
        # Recalculate unknowns for v2
        v2_unknowns = []
        extractor_temp = TranscriptExtractor()
        v2_memo["questions_or_unknowns"] = extractor_temp._identify_unknowns(v2_memo)
        
        # Step 6: Generate v2 agent spec
        logger.info("Step 6: Generating v2 agent spec...")
        v2_spec = generate_agent_spec(v2_memo, version="v2")
        
        # Step 7: Compute diff and changelog
        logger.info("Step 7: Computing changelog...")
        changelog_data, changelog_md = generate_changelog(
            account_id, v2_memo.get("company_name", "Unknown"),
            v1_memo, v2_memo, v1_spec, v2_spec
        )
        result["changes_count"] = changelog_data["total_memo_changes"]
        
        # Step 8: Store v2 outputs
        logger.info("Step 8: Storing v2 outputs...")
        v2_dir = ensure_dir(os.path.join(output_base_dir, account_id, "v2"))
        
        save_json(v2_memo, os.path.join(v2_dir, "account_memo.json"))
        save_json(v2_spec, os.path.join(v2_dir, "agent_spec.json"))
        save_text(v2_spec["system_prompt"], os.path.join(v2_dir, "system_prompt.txt"))
        save_text(transcript_text, os.path.join(v2_dir, "source_transcript.txt"))
        
        # Save changelog
        changelog_dir = ensure_dir(os.path.join(output_base_dir, account_id, "changelog"))
        save_json(changelog_data, os.path.join(changelog_dir, "changes.json"))
        save_text(changelog_md, os.path.join(changelog_dir, "changes.md"))
        
        # Save metadata
        metadata = {
            "account_id": account_id,
            "company_name": v2_memo["company_name"],
            "version": "v2",
            "source_file": filename,
            "pipeline": "B",
            "processed_at": now_iso(),
            "changes_from_v1": changelog_data["total_memo_changes"],
            "questions_or_unknowns": v2_memo["questions_or_unknowns"]
        }
        save_json(metadata, os.path.join(v2_dir, "metadata.json"))
        
        logger.info(f"  Outputs saved to: {v2_dir}")
        logger.info(f"  Total memo changes: {changelog_data['total_memo_changes']}")
        
        # Step 9: Mock Retell update
        logger.info("Step 9: Updating mock Retell agent...")
        if retell_client:
            retell_result = retell_client.update_agent(account_id, v2_spec)
            save_json(retell_result, os.path.join(v2_dir, "retell_api_response.json"))
        
        # Step 10: Update task tracker
        logger.info("Step 10: Updating task tracker...")
        if tracker:
            tracker.update_task(
                account_id, "onboarding_pending", "completed",
                f"v2 agent created. {changelog_data['total_memo_changes']} fields updated."
            )
            tracker.create_task(
                account_id=account_id,
                company_name=v2_memo["company_name"],
                task_type="agent_review",
                status="pending",
                details="v2 agent spec ready for human review before deployment."
            )
        
        logger.info(f"Pipeline B COMPLETE for {account_id}")
        
    except Exception as e:
        logger.error(f"Pipeline B FAILED for {filename}: {str(e)}")
        result["status"] = "failed"
        result["errors"].append(str(e))
        import traceback
        logger.error(traceback.format_exc())
    
    return result