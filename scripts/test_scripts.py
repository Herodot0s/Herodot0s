#!/usr/bin/env python3
"""Unit tests for update_signal_log.py and generate_telemetry.py."""

import unittest
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta, timezone

import generate_telemetry as gt
import update_signal_log as usl


class SignalLogTests(unittest.TestCase):
    def test_sanitize_strips_html_urls_and_markdown(self) -> None:
        raw = '[signal] Hello <script>alert(1)</script> visit https://evil.com and [here](http://bad.io)!'
        cleaned, reason = usl.sanitize_message(raw)
        self.assertEqual(reason, "ok")
        self.assertIsNotNone(cleaned)
        assert cleaned is not None
        self.assertNotIn("<script>", cleaned)
        self.assertNotIn("https://", cleaned)
        self.assertNotIn("http://", cleaned)
        self.assertEqual(cleaned, "Hello visit and here!")

    def test_sanitize_enforces_80_chars_and_rejects_placeholder(self) -> None:
        long_msg = "[SIGNAL] " + ("A" * 120)
        cleaned, _ = usl.sanitize_message(long_msg)
        self.assertIsNotNone(cleaned)
        assert cleaned is not None
        self.assertEqual(len(cleaned), 80)

        placeholder, reason = usl.sanitize_message("[SIGNAL] Replace with your message")
        self.assertIsNone(placeholder)
        self.assertIn("Placeholder", reason)

        empty, _ = usl.sanitize_message("[SIGNAL] https://only-a-link.com")
        self.assertIsNone(empty)

    def test_extract_mood_handles_template_and_fallback(self) -> None:
        template_changed = "Mood (⚡ | 🔥 | 👾 | 🛰️ | 🌙 | 🚀 | 💜): 🚀"
        self.assertEqual(usl.extract_mood(template_changed), "🚀")

        template_default = "Mood (⚡ | 🔥 | 👾 | 🛰️ | 🌙 | 🚀 | 💜): ⚡"
        self.assertEqual(usl.extract_mood(template_default), "⚡")

        plain_emoji = "Just dropping by 🔥"
        self.assertEqual(usl.extract_mood(plain_emoji), "🔥")

        no_emoji = "Hello there!"
        self.assertEqual(usl.extract_mood(no_emoji), "⚡")

    def test_upsert_signal_dedupes_case_insensitively_and_caps_at_5(self) -> None:
        entries = [
            {"author": "Alice", "mood": "⚡", "message": "First", "date": "2026-12-01"},
            {"author": "Bob", "mood": "🔥", "message": "Two", "date": "2026-12-02"},
            {"author": "Carol", "mood": "👾", "message": "Three", "date": "2026-12-03"},
            {"author": "Dave", "mood": "🌙", "message": "Four", "date": "2026-12-04"},
            {"author": "Eve", "mood": "💜", "message": "Five", "date": "2026-12-05"},
        ]
        updated = usl.upsert_signal(entries, "alice", "🚀", "Updated slot", "2026-12-13")
        self.assertEqual(len(updated), 5)
        self.assertEqual(updated[0]["author"], "alice")
        self.assertEqual(updated[0]["message"], "Updated slot")
        self.assertEqual([e["author"].lower() for e in updated].count("alice"), 1)

        with_sixth = usl.upsert_signal(updated, "Frank", "🛰️", "Sixth", "2026-12-14")
        self.assertEqual(len(with_sixth), 5)
        self.assertEqual(with_sixth[0]["author"], "Frank")
        self.assertNotIn("Eve", [e["author"] for e in with_sixth])

    def test_render_svg_is_valid_xml_with_special_chars(self) -> None:
        signals = [
            {
                "author": "Tester&1",
                "mood": "⚡",
                "message": 'Testing <chars> & "quotes" \'here\'',
                "date": "2026-12-13",
            }
        ]
        svg_text = usl.render_svg(signals)
        root = ET.fromstring(svg_text)
        self.assertTrue(root.tag.endswith("svg"))


class TelemetryTests(unittest.TestCase):
    def test_extract_public_pulse_excludes_profile_and_private(self) -> None:
        now = datetime(2026, 12, 13, 22, 0, tzinfo=timezone(timedelta(hours=8)))
        events = [
            {
                "type": "PushEvent",
                "public": False,
                "repo": {"name": "Herodot0s/CropLens-V2"},
                "created_at": "2026-12-13T12:00:00Z",
            },
            {
                "type": "PushEvent",
                "public": True,
                "repo": {"name": "Herodot0s/Herodot0s"},
                "created_at": "2026-12-13T11:00:00Z",
            },
            {
                "type": "PushEvent",
                "public": True,
                "repo": {"name": "Herodot0s/NailssentialsQC"},
                "created_at": "2026-12-13T10:00:00Z",
            },
        ]
        repo, desc = gt.extract_public_pulse(events, now)
        self.assertEqual(repo, "NailssentialsQC")
        self.assertIn("Push", desc)

    def test_render_telemetry_svg_is_valid_xml(self) -> None:
        svg_text = gt.render_telemetry_svg(
            {
                "local_time": "22:30 UTC+8",
                "local_date": "Sun, Dec 13 2026 • NIGHT PHASE",
                "weather_primary": "27°C • Partly Cloudy",
                "weather_sub": "Feels 30°C • Night Phase",
                "pulse_primary": "NailssentialsQC",
                "pulse_sub": "Push • 4h ago",
            }
        )
        root = ET.fromstring(svg_text)
        self.assertTrue(root.tag.endswith("svg"))


if __name__ == "__main__":
    unittest.main()
