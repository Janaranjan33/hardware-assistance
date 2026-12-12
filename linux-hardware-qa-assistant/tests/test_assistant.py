import unittest
from unittest.mock import patch
from hardware_assistant.assistant import HardwareAssistant, _format_answer
from hardware_assistant.inspector import _run


class AssistantTests(unittest.TestCase):
    def test_memory_answer_does_not_invent_max_capacity(self):
        facts = {"memory": {
            "installed_gb": 16.0, "available_gb": 8.0,
            "memory_slots": None, "used_slots": None,
            "maximum_capacity_gb": None, "modules": []
        }}
        answer = _format_answer("Can I add more RAM?", facts)
        self.assertIn("16.0 GB", answer)
        self.assertIn("wasn't available", answer)

    def test_allowlist_rejects_unknown_command(self):
        with self.assertRaises(ValueError):
            _run(["bash", "-c", "echo unsafe"])

    @patch("hardware_assistant.assistant.TOOLS", {"get_memory": lambda: {
        "installed_gb": 8, "available_gb": 3
    }})
    def test_deterministic_memory_response(self):
        assistant = HardwareAssistant()
        answer = assistant.answer("How much RAM do I have?")
        self.assertIn("8 GB", answer)


if __name__ == "__main__":
    unittest.main()
