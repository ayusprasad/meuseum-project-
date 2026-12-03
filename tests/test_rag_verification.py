"""Regression checks for the local RAG answer-verification gate."""

import unittest
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import streamlit_rag


class AnswerVerificationTests(unittest.TestCase):
    def test_rejects_an_explicitly_unsupported_answer(self):
        self.assertFalse(
            streamlit_rag.answer_verification_passes(
                {"supported": False, "reason": "Evidence does not entail it."}
            )
        )

    def test_requires_an_explicit_support_decision(self):
        self.assertFalse(
            streamlit_rag.answer_verification_passes(
                {"reason": "The verifier omitted the support decision."}
            )
        )

    def test_accepts_only_an_explicit_support_decision(self):
        self.assertFalse(streamlit_rag.answer_verification_passes(None))
        self.assertTrue(
            streamlit_rag.answer_verification_passes(
                {"supported": True, "reason": "Every claim has cited evidence."}
            )
        )


if __name__ == "__main__":
    unittest.main()
