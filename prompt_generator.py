"""
Generates Retell Agent system prompts and spec JSON from account memo data.
Uses Jinja2-style templating. Zero-cost, no LLM required.
"""

import json
from copy import deepcopy
from scripts.utils import load_json, now_iso


BUSINESS_HOURS_PROMPT_TEMPLATE = """
## DURING BUSINESS HOURS ({business_hours_display})

1. **Greeting**: "Thank you for calling {company_name}. This is Clara, how can I help you today?"

2. **Identify Purpose**: Listen to the caller's request. Determine if they need:
   - Service scheduling
   - General inquiry
   - Emergency service
   - Inspection scheduling
   - Other

3. **Collect Essential Information**:
   - Caller's full name
   - Callback phone number
   - Brief description of their need
   Do NOT ask unnecessary questions. Only collect what is needed for routing.

4. **Route or Transfer**:
{transfer_instructions}

5. **If Transfer Fails**:
{transfer_fail_instructions}

6. **Confirm Next Steps**: Summarize what will happen next.
   "I've noted your information. {next_steps_message}"

7. **Anything Else**: "Is there anything else I can help you with today?"

8. **Close**: "Thank you for calling {company_name}. Have a great day!"
"""

AFTER_HOURS_PROMPT_TEMPLATE = """
## AFTER HOURS (Outside {business_hours_display})

1. **Greeting**: "Thank you for calling {company_name}. You've reached us after business hours. This is Clara, how can I help you?"

2. **Identify Purpose**: Listen to the caller's request.

3. **Determine Emergency Status**: 
   Ask: "Is this an emergency situation that requires immediate attention?"
   
   **Emergency is defined as**: {emergency_definitions}

4. **IF EMERGENCY**:
   a. Collect immediately:
      - Caller's full name
      - Callback phone number  
      - Location/address of the emergency
      - Brief description of the situation
   
   b. **Attempt Transfer to Emergency Contact**:
{emergency_transfer_instructions}
   
   c. **If Transfer Fails**:
      - "I apologize, I'm unable to reach the on-call technician right now. I have your information and I'm sending an urgent notification. Someone will call you back within {callback_time}. Please stay safe."
      - Create urgent dispatch notification with all collected details.

5. **IF NOT AN EMERGENCY**:
   a. Collect:
      - Caller's full name
      - Callback phone number
      - Description of their request
   b. "I've recorded your information. Someone from our team will follow up with you during our next business day. Our business hours are {business_hours_display}."

6. **Anything Else**: "Is there anything else I can help you with?"

7. **Close**: "Thank you for calling {company_name}. {closing_message}"
"""

SYSTEM_PROMPT_HEADER = """You are Clara, an AI voice assistant for {company_name}. You handle inbound phone calls professionally, warmly, and efficiently.

## KEY RULES
- Be concise and professional. Do not ramble.
- Only collect information needed for routing and dispatch.
- NEVER mention that you are using tools, functions, APIs, or any technical systems to the caller.
- NEVER say "I'm going to run a function" or similar.
- When transferring calls, simply say "Let me connect you" or "I'll transfer you now."
- If you don't know something, say so honestly. Do not make up information.

## COMPANY INFORMATION
- **Company**: {company_name}
- **Business Hours**: {business_hours_display}
- **Timezone**: {timezone}
- **Address**: {address}
- **Services**: {services_list}

## INTEGRATION CONSTRAINTS
{integration_constraints}

"""


def generate_agent_spec(memo, version="v1"):
    """
    Generate a complete Retell Agent specification from an account memo.
    
    Args:
        memo: Account memo dictionary
        version: Version string (v1 or v2)
        
    Returns:
        dict: Retell Agent specification
    """
    company = memo.get("company_name", "Unknown Company")
    bh = memo.get("business_hours", {})
    
    # Format business hours display
    days = bh.get("days", [])
    days_str = f"{days[0]}-{days[-1]}" if len(days) > 1 else ", ".join(days) if days else "Not specified"
    hours_str = f"{bh.get('start', 'N/A')} to {bh.get('end', 'N/A')}"
    business_hours_display = f"{days_str}, {hours_str}"
    timezone = bh.get("timezone", "Not specified")
    
    # Format services
    services = memo.get("services_supported", [])
    services_list = ", ".join(services) if services else "General services"
    
    # Address
    address = memo.get("office_address", "Not specified")
    
    # Emergency definitions
    emergency_defs = memo.get("emergency_definition", [])
    emergency_str = "\n   ".join(f"- {d}" for d in emergency_defs) if emergency_defs else "- Any situation requiring immediate attention to prevent property damage or safety risk"
    
    # Integration constraints
    constraints = memo.get("integration_constraints", [])
    constraints_str = "\n".join(f"- {c}" for c in constraints) if constraints else "- No special integration constraints noted"
    
    # Transfer instructions
    transfer_rules = memo.get("call_transfer_rules", {})
    timeout = transfer_rules.get("timeout_seconds", 30) or 30
    retries = transfer_rules.get("max_retries", 2) or 2
    failure_msg = transfer_rules.get("failure_message", "")
    
    transfer_instructions = f"   - Attempt to transfer the call to the appropriate department.\n   - Allow {timeout} seconds for the transfer to connect.\n   - Maximum {retries} transfer attempts."
    
    transfer_fail_instructions = f'   - "{failure_msg or "I apologize, I\\'m unable to connect you right now. Let me take your information and have someone call you back as soon as possible."}"'
    
    # Emergency routing
    emergency_routing = memo.get("emergency_routing_rules", {})
    emergency_contacts = emergency_routing.get("contacts", [])
    if emergency_contacts:
        emergency_lines = []
        for i, contact in enumerate(emergency_contacts):
            if isinstance(contact, dict):
                emergency_lines.append(f"      {i+1}. Call {contact.get('name', 'Contact')} at {contact.get('number', 'N/A')}")
            else:
                emergency_lines.append(f"      {i+1}. Call {contact}")
        emergency_transfer_instructions = "\n".join(emergency_lines)
    else:
        emergency_transfer_instructions = "      - Transfer to on-call emergency line"
    
    # Build system prompt
    system_prompt = SYSTEM_PROMPT_HEADER.format(
        company_name=company,
        business_hours_display=business_hours_display,
        timezone=timezone,
        address=address,
        services_list=services_list,
        integration_constraints=constraints_str
    )
    
    system_prompt += BUSINESS_HOURS_PROMPT_TEMPLATE.format(
        company_name=company,
        business_hours_display=business_hours_display,
        transfer_instructions=transfer_instructions,
        transfer_fail_instructions=transfer_fail_instructions,
        next_steps_message="A team member will follow up with you shortly."
    )
    
    system_prompt += AFTER_HOURS_PROMPT_TEMPLATE.format(
        company_name=company,
        business_hours_display=business_hours_display,
        emergency_definitions=emergency_str,
        emergency_transfer_instructions=emergency_transfer_instructions,
        callback_time="15 minutes",
        closing_message="Have a good evening and stay safe!" if not emergency_defs else "Stay safe!"
    )

    # Build agent spec
    spec = {
        "agent_name": f"Clara - {company}",
        "voice_style": "professional, warm, concise",
        "system_prompt": system_prompt,
        "key_variables": {
            "timezone": timezone,
            "business_hours": business_hours_display,
            "address": address,
            "emergency_contacts": emergency_contacts,
            "services": services
        },
        "tool_invocation_placeholders": {
            "transfer_call": {
                "description": "Transfer call to specified number",
                "parameters": ["target_number", "timeout_seconds"],
                "note": "NEVER mention this tool to the caller"
            },
            "create_ticket": {
                "description": "Create service ticket with collected information",
                "parameters": ["caller_name", "caller_number", "issue_description", "urgency", "address"],
                "note": "NEVER mention this tool to the caller"
            },
            "send_notification": {
                "description": "Send notification to dispatch or on-call",
                "parameters": ["recipient", "message", "priority"],
                "note": "NEVER mention this tool to the caller"
            }
        },
        "call_transfer_protocol": {
            "timeout_seconds": timeout,
            "max_retries": retries,
            "announcement_to_caller": "Let me connect you now. One moment please.",
            "on_success": "You're now connected. Thank you for calling!",
            "on_failure": failure_msg or "I apologize, I'm unable to connect you right now. I've noted your information and someone will call you back shortly."
        },
        "fallback_protocol": {
            "message_to_caller": "I'm sorry I wasn't able to transfer you. I've recorded all your details and flagged this as urgent. Someone from the team will reach out to you as soon as possible.",
            "action": "create_urgent_ticket_and_notify_dispatch"
        },
        "version": version,
        "account_id": memo.get("account_id", ""),
        "created_at": now_iso(),
        "updated_at": now_iso()
    }

    return spec