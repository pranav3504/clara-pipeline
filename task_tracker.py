"""
Local task tracker (zero-cost alternative to Asana).
Tracks pipeline tasks and account processing status.
"""

import os
import json
from datetime import datetime, timezone
from scripts.utils import save_json, ensure_dir


class TaskTracker:
    """JSON-file-based task tracker."""
    
    def __init__(self, tracker_file="outputs/task_tracker.json"):
        self.tracker_file = tracker_file
        self.tasks = []
        self._load()
    
    def _load(self):
        if os.path.exists(self.tracker_file):
            with open(self.tracker_file, 'r') as f:
                self.tasks = json.load(f)
    
    def _save(self):
        ensure_dir(os.path.dirname(self.tracker_file))
        save_json(self.tasks, self.tracker_file)
    
    def create_task(self, account_id, company_name, task_type, status="pending", details=""):
        """Create a new tracking task."""
        # Check idempotency - don't create duplicate tasks
        for task in self.tasks:
            if task["account_id"] == account_id and task["task_type"] == task_type:
                task["status"] = status
                task["updated_at"] = datetime.now(timezone.utc).isoformat()
                task["details"] = details or task["details"]
                self._save()
                return task
        
        task = {
            "task_id": f"TASK_{len(self.tasks)+1:04d}",
            "account_id": account_id,
            "company_name": company_name,
            "task_type": task_type,
            "status": status,
            "details": details,
            "created_at": datetime.now(timezone.utc).isoformat(),
            "updated_at": datetime.now(timezone.utc).isoformat()
        }
        
        self.tasks.append(task)
        self._save()
        return task
    
    def update_task(self, account_id, task_type, status, details=""):
        """Update an existing task."""
        for task in self.tasks:
            if task["account_id"] == account_id and task["task_type"] == task_type:
                task["status"] = status
                task["updated_at"] = datetime.now(timezone.utc).isoformat()
                if details:
                    task["details"] = details
                self._save()
                return task
        return None
    
    def get_summary(self):
        """Get summary of all tasks."""
        summary = {
            "total_tasks": len(self.tasks),
            "by_status": {},
            "by_type": {}
        }
        for task in self.tasks:
            status = task["status"]
            ttype = task["task_type"]
            summary["by_status"][status] = summary["by_status"].get(status, 0) + 1
            summary["by_type"][ttype] = summary["by_type"].get(ttype, 0) + 1
        return summary