"""
Rule-based extraction engine for Clara pipeline.
Extracts structured account data from call transcripts without any paid LLM.
Uses keyword matching, regex patterns, and heuristic rules.
"""

import re
import json
from copy import deepcopy
from scripts.utils import load_json, generate_account_id, now_iso


# ─── Keyword Dictionaries ────────────────────────────────────────────────────

EMERGENCY_KEYWORDS = [
    "emergency", "urgent", "fire alarm", "sprinkler leak", "sprinkler burst",
    "flooding", "water leak", "gas leak", "no heat", "no cooling", "pipe burst",
    "fire", "smoke", "alarm going off", "alarm triggered", "broken pipe",
    "system down", "power outage", "electrical fire", "carbon monoxide",
    "co alarm", "life safety", "immediate", "critical"
]

SERVICE_KEYWORDS = [
    "fire protection", "sprinkler", "fire alarm", "extinguisher",
    "fire suppression", "backflow", "inspection", "hydrant",
    "hvac", "heating", "cooling", "air conditioning", "plumbing",
    "electrical", "generator", "security", "monitoring",
    "kitchen hood", "clean agent", "standpipe", "fire pump",
    "alarm monitoring", "duct cleaning", "maintenance"
]

DAYS_OF_WEEK = [
    "monday", "tuesday", "wednesday", "thursday", "friday",
    "saturday", "sunday"
]

TIMEZONE_PATTERNS = [
    (r'\b(eastern|est|et|edt)\b', 'US/Eastern'),
    (r'\b(central|cst|ct|cdt)\b', 'US/Central'),
    (r'\b(mountain|mst|mt|mdt)\b', 'US/Mountain'),
    (r'\b(pacific|pst|pt|pdt)\b', 'US/Pacific'),
    (r'\b(arizona)\b', 'US/Arizona'),
]

INTEGRATION_KEYWORDS = [
    "servicetrade", "service trade", "service titan", "servicetitan",
    "salesforce", "hubspot", "quickbooks", "jobber"
]


class TranscriptExtractor:
    """Rule-based extractor for call transcripts."""

    def __init__(self, template_path="templates/account_memo_template.json"):
        self.template = load_json(template_path)

    def extract(self, transcript_text, filename="", call_type="demo"):
        """
        Extract structured account memo from transcript text.
        
        Args:
            transcript_text: Raw transcript string
            filename: Source filename for ID generation
            call_type: 'demo' or 'onboarding'
            
        Returns:
            dict: Structured account memo
        """
        memo = deepcopy(self.template)
        text_lower = transcript_text.lower()
        lines = transcript_text.split('\n')

        # Extract each field
        company_name = self._extract_company_name(transcript_text, lines)
        memo["company_name"] = company_name
        memo["account_id"] = generate_account_id(company_name, filename)
        memo["business_hours"] = self._extract_business_hours(text_lower, transcript_text)
        memo["office_address"] = self._extract_address(transcript_text)
        memo["services_supported"] = self._extract_services(text_lower)
        memo["emergency_definition"] = self._extract_emergency_definitions(text_lower, transcript_text)
        memo["emergency_routing_rules"] = self._extract_emergency_routing(text_lower, transcript_text)
        memo["non_emergency_routing_rules"] = self._extract_non_emergency_routing(text_lower, transcript_text)
        memo["call_transfer_rules"] = self._extract_transfer_rules(text_lower, transcript_text)
        memo["integration_constraints"] = self._extract_integration_constraints(text_lower, transcript_text)
        memo["after_hours_flow_summary"] = self._extract_after_hours_flow(text_lower, transcript_text)
        memo["office_hours_flow_summary"] = self._extract_office_hours_flow(text_lower, transcript_text)
        memo["questions_or_unknowns"] = self._identify_unknowns(memo)
        memo["notes"] = self._extract_notes(transcript_text, call_type)
        memo["version"] = "v1" if call_type == "demo" else "v2"
        memo["source"] = call_type
        memo["created_at"] = now_iso()
        memo["updated_at"] = now_iso()

        return memo

    def _extract_company_name(self, text, lines):
        """Extract company name from transcript."""
        patterns = [
            r"(?:company|business|we(?:'re| are)|this is|welcome to|calling from|with)\s+(?:called\s+)?([A-Z][A-Za-z&\s]+(?:Inc|LLC|Corp|Co|Services|Protection|Mechanical|Fire|Electric|Plumbing|HVAC|Heating|Cooling)?\.?)",
            r"(?:my name is.*?(?:from|with|at))\s+([A-Z][A-Za-z&\s]+(?:Inc|LLC|Corp|Co|Services|Protection|Mechanical)?\.?)",
            r"^#?\s*(?:Company|Client|Account):\s*(.+)$",
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.MULTILINE | re.IGNORECASE)
            if match:
                name = match.group(1).strip().rstrip('.,;:')
                # Clean up common trailing words
                name = re.sub(r'\s+(and|the|a|an|is|are|we|our|I)$', '', name, flags=re.IGNORECASE)
                if len(name) > 2 and len(name) < 100:
                    return name

        # Fallback: look for capitalized multi-word phrases near start
        for line in lines[:20]:
            match = re.search(r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+)+(?:\s+(?:Fire|Protection|Services|Mechanical|Electric|HVAC|Plumbing|Inc|LLC))+)', line)
            if match:
                return match.group(1).strip()

        return ""

    def _extract_business_hours(self, text_lower, text_original):
        """Extract business hours information."""
        hours = {"days": [], "start": "", "end": "", "timezone": ""}

        # Time patterns
        time_patterns = [
            r'(\d{1,2})\s*(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)\s*(?:to|through|-|–|until)\s*(\d{1,2})\s*(?::(\d{2}))?\s*(am|pm|a\.m\.|p\.m\.)',
            r'(\d{1,2}(?::\d{2})?)\s*(?:to|through|-|–|until)\s*(\d{1,2}(?::\d{2})?)',
        ]
        
        for pattern in time_patterns:
            match = re.search(pattern, text_lower)
            if match:
                groups = match.groups()
                if len(groups) >= 6:
                    start_h = groups[0]
                    start_m = groups[1] or "00"
                    start_p = groups[2].replace('.', '')
                    end_h = groups[3]
                    end_m = groups[4] or "00"
                    end_p = groups[5].replace('.', '')
                    hours["start"] = f"{start_h}:{start_m} {start_p}".upper()
                    hours["end"] = f"{end_h}:{end_m} {end_p}".upper()
                elif len(groups) >= 2:
                    hours["start"] = groups[0]
                    hours["end"] = groups[1]
                break

        # Days patterns
        day_patterns = [
            r'(monday)\s*(?:through|to|-|–)\s*(friday)',
            r'(monday)\s*(?:through|to|-|–)\s*(saturday)',
            r'(mon)\s*(?:through|to|-|–)\s*(fri)',
            r'(mon)\s*(?:through|to|-|–)\s*(sat)',
        ]
        
        for pattern in day_patterns:
            match = re.search(pattern, text_lower)
            if match:
                start_day = match.group(1)[:3].lower()
                end_day = match.group(2)[:3].lower()
                day_abbrs = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun']
                full_days = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday']
                try:
                    s_idx = day_abbrs.index(start_day)
                    e_idx = day_abbrs.index(end_day)
                    hours["days"] = full_days[s_idx:e_idx+1]
                except ValueError:
                    pass
                break

        # Check individual day mentions if no range found
        if not hours["days"]:
            found_days = []
            for day in DAYS_OF_WEEK:
                if day in text_lower:
                    found_days.append(day.capitalize())
            if found_days:
                hours["days"] = found_days

        # Timezone
        for pattern, tz in TIMEZONE_PATTERNS:
            if re.search(pattern, text_lower):
                hours["timezone"] = tz
                break

        return hours

    def _extract_address(self, text):
        """Extract office address."""
        # Common address patterns
        patterns = [
            r'(\d+\s+[A-Z][a-zA-Z\s]+(?:Street|St|Avenue|Ave|Boulevard|Blvd|Road|Rd|Drive|Dr|Lane|Ln|Way|Circle|Cir|Court|Ct|Pike|Highway|Hwy|Suite|Ste)\.?\s*(?:#?\s*\d+)?\s*,?\s*[A-Z][a-zA-Z\s]+,?\s*[A-Z]{2}\s*\d{5}(?:-\d{4})?)',
            r'(?:address|located at|office at|based out of|headquartered at)\s*[:\-]?\s*(.+?)(?:\.|$)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text, re.MULTILINE | re.IGNORECASE)
            if match:
                addr = match.group(1).strip().rstrip('.,;')
                if len(addr) > 10:
                    return addr
        return ""

    def _extract_services(self, text_lower):
        """Extract supported services."""
        found = []
        for service in SERVICE_KEYWORDS:
            if service in text_lower:
                found.append(service.title())
        return list(set(found)) if found else []

    def _extract_emergency_definitions(self, text_lower, text_original):
        """Extract what constitutes an emergency for this client."""
        definitions = []
        
        # Look for explicit emergency definitions
        emergency_section_patterns = [
            r'(?:emergency|emergencies)\s*(?:is|are|include|would be|means?|defined as|considered)\s*[:\-]?\s*(.+?)(?:\.|$)',
            r'(?:what|which)\s+(?:is|are|would be)\s+(?:an?\s+)?(?:emergency|emergencies)\s*[:\-]?\s*(.+?)(?:\.|$)',
            r'(?:consider|treat)\s+(?:it\s+)?(?:as\s+)?(?:an?\s+)?emergency\s+(?:if|when)\s+(.+?)(?:\.|$)',
        ]
        
        for pattern in emergency_section_patterns:
            matches = re.findall(pattern, text_lower, re.IGNORECASE)
            for match in matches:
                cleaned = match.strip().rstrip('.,;')
                if len(cleaned) > 5:
                    definitions.append(cleaned)

        # Also capture emergency keywords in context
        for keyword in EMERGENCY_KEYWORDS:
            pattern = rf'(?:[^.]*{re.escape(keyword)}[^.]*\.)'
            matches = re.findall(pattern, text_lower)
            for match in matches:
                if any(trigger in match for trigger in ['if', 'when', 'means', 'consider', 'is a', 'are']):
                    cleaned = match.strip()
                    if len(cleaned) > 10 and cleaned not in definitions:
                        definitions.append(cleaned)

        return definitions[:10]  # Cap at 10

    def _extract_emergency_routing(self, text_lower, text_original):
        """Extract emergency routing rules."""
        routing = {"contacts": [], "order": "sequential", "fallback": ""}
        
        # Extract phone numbers in emergency context
        phone_pattern = r'(\(?\d{3}\)?[\s\-\.]?\d{3}[\s\-\.]?\d{4})'
        
        # Look for emergency-related phone numbers
        emergency_sections = re.findall(
            r'(?:emergency|urgent|after.?hours|on.?call)[^.]*' + phone_pattern,
            text_lower
        )
        if emergency_sections:
            routing["contacts"] = list(set(emergency_sections))

        # Look for named contacts
        contact_patterns = [
            r'(?:call|contact|reach|transfer to|forward to)\s+([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s+(?:at|on)\s+' + phone_pattern,
            r'([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)\s*[:\-]\s*' + phone_pattern,
        ]
        
        for pattern in contact_patterns:
            matches = re.findall(pattern, text_original)
            for match in matches:
                if isinstance(match, tuple) and len(match) >= 2:
                    routing["contacts"].append({
                        "name": match[0],
                        "number": match[1]
                    })

        # Fallback patterns
        fallback_patterns = [
            r'(?:if\s+(?:no\s+)?(?:one|nobody)\s+(?:answers|picks up|responds))[,\s]+(.+?)(?:\.|$)',
            r'(?:fallback|backup|last resort)\s*[:\-]?\s*(.+?)(?:\.|$)',
        ]
        
        for pattern in fallback_patterns:
            match = re.search(pattern, text_lower)
            if match:
                routing["fallback"] = match.group(1).strip()
                break

        return routing

    def _extract_non_emergency_routing(self, text_lower, text_original):
        """Extract non-emergency routing rules."""
        routing = {"action": "", "details": ""}
        
        patterns = [
            r'(?:non.?emergency|regular|routine|normal)\s+(?:calls?|requests?|inquir)\s*(?:should|will|are|get)\s+(.+?)(?:\.|$)',
            r'(?:if\s+(?:it(?:\'s| is)\s+)?not\s+(?:an?\s+)?emergency)\s*[,\s]+(.+?)(?:\.|$)',
        ]
        
        for pattern in patterns:
            match = re.search(pattern, text_lower)
            if match:
                routing["action"] = "collect_and_schedule"
                routing["details"] = match.group(1).strip()
                return routing

        # Default if nothing specific found
        if not routing["action"]:
            routing["action"] = "collect_information_and_follow_up"
            routing["details"] = "Collect caller details and schedule callback during business hours"

        return routing

    def _extract_transfer_rules(self, text_lower, text_original):
        """Extract call transfer rules."""
        rules = {"timeout_seconds": None, "max_retries": None, "failure_message": ""}
        
        # Timeout
        timeout_patterns = [
            r'(\d+)\s*(?:seconds?|sec)\s*(?:timeout|ring|before)',
            r'(?:timeout|ring\s+for|wait)\s*(?:of\s+)?(\d+)\s*(?:seconds?|sec)',
            r'(?:let it ring|rings?)\s*(?:for\s+)?(\d+)\s*(?:times?|seconds?|sec)',
        ]
        
        for pattern in timeout_patterns:
            match = re.search(pattern, text_lower)
            if match:
                rules["timeout_seconds"] = int(match.group(1))
                break

        # Retries
        retry_patterns = [
            r'(?:try|attempt|retry)\s*(?:up to\s+)?(\d+)\s*times?',
            r'(\d+)\s*(?:attempts?|retries|tries)',
        ]
        
        for pattern in retry_patterns:
            match = re.search(pattern, text_lower)
            if match:
                rules["max_retries"] = int(match.group(1))
                break

        # Failure message
        failure_patterns = [
            r'(?:if\s+(?:the\s+)?transfer\s+fails?|if\s+(?:we\s+)?can(?:\'t|not)\s+(?:reach|connect|transfer))\s*[,\s]+(?:say\s+|tell\s+(?:them\s+)|let\s+(?:them\s+)?know\s+)?(.+?)(?:\.|$)',
        ]
        
        for pattern in failure_patterns:
            match = re.search(pattern, text_lower)
            if match:
                rules["failure_message"] = match.group(1).strip()
                break

        return rules

    def _extract_integration_constraints(self, text_lower, text_original):
        """Extract integration constraints."""
        constraints = []
        
        for integration in INTEGRATION_KEYWORDS:
            if integration in text_lower:
                # Find sentences mentioning this integration
                sentences = re.findall(
                    rf'[^.]*{re.escape(integration)}[^.]*\.',
                    text_lower
                )
                for s in sentences:
                    if any(word in s for word in ['never', 'don\'t', 'do not', 'should not', 'shouldn\'t', 'avoid', 'only', 'always', 'must']):
                        constraints.append(s.strip())

        return constraints

    def _extract_after_hours_flow(self, text_lower, text_original):
        """Extract after-hours flow summary."""
        patterns = [
            r'(?:after\s*(?:business\s*)?hours?|evening|night|weekend)\s*[:\-,]?\s*(.+?)(?:\.\s*(?:[A-Z]|$))',
            r'(?:when\s+(?:the\s+)?office\s+is\s+closed|outside\s+(?:of\s+)?(?:business\s+)?hours)\s*[,:\-]?\s*(.+?)(?:\.|$)',
        ]
        
        summaries = []
        for pattern in patterns:
            matches = re.findall(pattern, text_lower, re.DOTALL)
            for match in matches:
                cleaned = match.strip()
                if len(cleaned) > 10:
                    summaries.append(cleaned)

        return " | ".join(summaries) if summaries else ""

    def _extract_office_hours_flow(self, text_lower, text_original):
        """Extract office hours flow summary."""
        patterns = [
            r'(?:during\s+(?:business|office|regular|normal)\s+hours?)\s*[:\-,]?\s*(.+?)(?:\.\s*(?:[A-Z]|$))',
            r'(?:when\s+(?:the\s+)?office\s+is\s+open|during\s+the\s+day)\s*[,:\-]?\s*(.+?)(?:\.|$)',
        ]
        
        summaries = []
        for pattern in patterns:
            matches = re.findall(pattern, text_lower, re.DOTALL)
            for match in matches:
                cleaned = match.strip()
                if len(cleaned) > 10:
                    summaries.append(cleaned)

        return " | ".join(summaries) if summaries else ""

    def _identify_unknowns(self, memo):
        """Identify missing or unclear fields."""
        unknowns = []
        
        if not memo["company_name"]:
            unknowns.append("Company name not identified in transcript")
        if not memo["business_hours"]["days"]:
            unknowns.append("Business days not specified")
        if not memo["business_hours"]["start"] or not memo["business_hours"]["end"]:
            unknowns.append("Business hours (start/end times) not specified")
        if not memo["business_hours"]["timezone"]:
            unknowns.append("Timezone not specified")
        if not memo["office_address"]:
            unknowns.append("Office address not provided")
        if not memo["services_supported"]:
            unknowns.append("Specific services not clearly listed")
        if not memo["emergency_definition"]:
            unknowns.append("Emergency definition not explicitly stated")
        if not memo["emergency_routing_rules"]["contacts"]:
            unknowns.append("Emergency contact numbers not provided")
        if memo["call_transfer_rules"]["timeout_seconds"] is None:
            unknowns.append("Call transfer timeout not specified")
        if memo["call_transfer_rules"]["max_retries"] is None:
            unknowns.append("Transfer retry count not specified")
        if not memo["after_hours_flow_summary"]:
            unknowns.append("After-hours flow not clearly described")
        if not memo["office_hours_flow_summary"]:
            unknowns.append("Office hours flow not clearly described")

        return unknowns

    def _extract_notes(self, text, call_type):
        """Extract general notes."""
        word_count = len(text.split())
        return f"Extracted from {call_type} call transcript. Transcript length: {word_count} words."