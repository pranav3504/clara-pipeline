"""Utility functions for the Clara pipeline."""

import os
import json
import hashlib
import logging
from datetime import datetime, timezone


def setup_logging(log_dir="logs"):
    """Set up logging configuration."""
    os.makedirs(log_dir, exist_ok=True)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_file = os.path.join(log_dir, f"pipeline_{timestamp}.log")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file),
            logging.StreamHandler()
        ]
    )
    return logging.getLogger("clara_pipeline")


def load_json(filepath):
    """Load a JSON file."""
    with open(filepath, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_json(data, filepath):
    """Save data to a JSON file with pretty formatting."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def save_text(text, filepath):
    """Save text to a file."""
    os.makedirs(os.path.dirname(filepath), exist_ok=True)
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(text)


def load_text(filepath):
    """Load a text file."""
    with open(filepath, 'r', encoding='utf-8') as f:
        return f.read()


def generate_account_id(company_name, filename):
    """Generate a deterministic account ID from company name or filename."""
    seed = company_name.lower().strip() if company_name else filename
    return "ACC_" + hashlib.md5(seed.encode()).hexdigest()[:8].upper()


def now_iso():
    """Return current timestamp in ISO format."""
    return datetime.now(timezone.utc).isoformat()


def ensure_dir(path):
    """Ensure a directory exists."""
    os.makedirs(path, exist_ok=True)
    return path


def find_transcript_files(directory, extensions=None):
    """Find all transcript files in a directory."""
    if extensions is None:
        extensions = ['.txt', '.md', '.json', '.transcript']
    
    files = []
    if not os.path.exists(directory):
        return files
    
    for f in sorted(os.listdir(directory)):
        if any(f.lower().endswith(ext) for ext in extensions):
            files.append(os.path.join(directory, f))
    return files


def sanitize_filename(name):
    """Sanitize a string for use as a filename."""
    return "".join(c if c.isalnum() or c in ('-', '_') else '_' for c in name).strip('_')