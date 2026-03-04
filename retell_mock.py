"""
Mocked Retell API integration layer.
Since Retell may not allow free programmatic agent creation,
this module provides:
1. A mock API that simulates Retell agent CRUD operations
2. Clear documentation for manual import into Retell UI
"""

import json
import os
from datetime import datetime, timezone
from scripts.utils import save_json, ensure_dir


class RetellMockClient:
    """
    Mock Retell API client.
    Simulates agent creation/update operations locally.
    Produces spec files that can be manually imported into Retell UI.
    """
    
    def __init__(self, output_dir="outputs"):
        self.output_dir = output_dir
        self.agents_registry = {}
        self._load_registry()
    
    def _registry_path(self):
        return os.path.join(self.output_dir, "retell_agents_registry.json")
    
    def _load_registry(self):
        path = self._registry_path()
        if os.path.exists(path):
            with open(path, 'r') as f:
                self.agents_registry = json.load(f)
    
    def _save_registry(self):
        ensure_dir(self.output_dir)
        save_json(self.agents_registry, self._registry_path())
    
    def create_agent(self, agent_spec):
        """
        Mock: Create a new Retell agent.
        In production, this would call: POST https://api.retellai.com/v2/create-agent
        """
        account_id = agent_spec.get("account_id", "unknown")
        agent_id = f"agent_{account_id}_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}"
        
        result = {
            "agent_id": agent_id,
            "account_id": account_id,
            "status": "created",
            "version": agent_spec.get("version", "v1"),
            "created_at": datetime.now(timezone.utc).isoformat(),
            "agent_name": agent_spec.get("agent_name", ""),
            "note": "MOCK: In production, this would create the agent via Retell API"
        }
        
        self.agents_registry[account_id] = result
        self._save_registry()
        
        return result
    
    def update_agent(self, account_id, agent_spec):
        """
        Mock: Update an existing Retell agent.
        In production, this would call: PATCH https://api.retellai.com/v2/update-agent/{agent_id}
        """
        existing = self.agents_registry.get(account_id, {})
        agent_id = existing.get("agent_id", f"agent_{account_id}")
        
        result = {
            "agent_id": agent_id,
            "account_id": account_id,
            "status": "updated",
            "version": agent_spec.get("version", "v2"),
            "updated_at": datetime.now(timezone.utc).isoformat(),
            "previous_version": existing.get("version", "v1"),
            "agent_name": agent_spec.get("agent_name", ""),
            "note": "MOCK: In production, this would update the agent via Retell API"
        }
        
        self.agents_registry[account_id] = result
        self._save_registry()
        
        return result
    
    def get_agent(self, account_id):
        """Mock: Get agent details."""
        return self.agents_registry.get(account_id)
    
    @staticmethod
    def get_manual_import_instructions():
        """Return instructions for manually importing agent spec into Retell UI."""
        return """
========================================
RETELL MANUAL IMPORT INSTRUCTIONS
========================================

To import the generated agent specification into Retell:

1. Log in to your Retell dashboard at https://app.retellai.com

2. Click "Create Agent" or navigate to an existing agent

3. In the agent configuration:
   a. Set the Agent Name from the "agent_name" field in the spec
   b. Copy the entire "system_prompt" content into the Agent Prompt field
   c. Set voice style to match "voice_style" field
   d. Configure any webhook URLs for tool invocations

4. Under Advanced Settings:
   a. Set call transfer timeout from "call_transfer_protocol.timeout_seconds"
   b. Configure fallback behavior from "fallback_protocol"

5. Save the agent configuration

6. Test with a sample call to verify the flows work correctly

Note: The tool_invocation_placeholders define what tools the agent can use.
      Configure these as Retell custom functions/webhooks in the dashboard.
========================================
"""