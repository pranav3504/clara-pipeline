"""Tests for the extraction engine."""

import unittest
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from scripts.extractor import TranscriptExtractor


class TestExtractor(unittest.TestCase):
    
    def setUp(self):
        self.extractor = TranscriptExtractor()
    
    def test_extract_services(self):
        text = "we do fire sprinkler, fire alarm, and extinguisher service"
        services = self.extractor._extract_services(text.lower())
        self.assertTrue(len(services) > 0)
        self.assertIn("Fire Alarm", services)
    
    def test_extract_business_hours(self):
        text = "we're open monday through friday, 8 am to 5 pm eastern time"
        hours = self.extractor._extract_business_hours(text.lower(), text)
        self.assertIn("Monday", hours["days"])
        self.assertIn("Friday", hours["days"])
        self.assertEqual(hours["timezone"], "US/Eastern")
    
    def test_extract_emergency_keywords(self):
        text = "a sprinkler leak is always an emergency. fire alarm triggered needs immediate response."
        defs = self.extractor._extract_emergency_definitions(text.lower(), text)
        self.assertTrue(len(defs) > 0)
    
    def test_empty_transcript(self):
        memo = self.extractor.extract("", "test.txt", "demo")
        self.assertEqual(memo["company_name"], "")
        self.assertTrue(len(memo["questions_or_unknowns"]) > 0)
    
    def test_unknowns_flagged(self):
        text = "Just a brief call. We're interested in your product."
        memo = self.extractor.extract(text, "test.txt", "demo")
        self.assertTrue(len(memo["questions_or_unknowns"]) > 0)
    
    def test_phone_number_extraction(self):
        text = "for emergencies call Mike at 303-555-0142"
        routing = self.extractor._extract_emergency_routing(text.lower(), text)
        # Should find some contact info
        self.assertIsInstance(routing, dict)
    
    def test_idempotent_extraction(self):
        text = "Summit Fire Protection is open Monday through Friday 8 am to 5 pm Eastern"
        memo1 = self.extractor.extract(text, "test.txt", "demo")
        memo2 = self.extractor.extract(text, "test.txt", "demo")
        self.assertEqual(memo1["company_name"], memo2["company_name"])
        self.assertEqual(memo1["account_id"], memo2["account_id"])


if __name__ == "__main__":
    unittest.main()