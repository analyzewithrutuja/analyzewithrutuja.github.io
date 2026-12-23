"""
Tests every path through the agent graph using a fake search and a fake LLM,
so no API key or embedding model call is needed.

Run: python test_agent.py
"""
import unittest

from agent import build_agent, citations_are_valid


def fake_search(score_for):
    def search(query, k=4):
        return [{"score": score_for(query), "doc": "Doc", "page": 1, "text": "passage"}]
    return search


class AgentPaths(unittest.TestCase):
    def run_agent(self, question, search, llm=None):
        return build_agent(llm=llm, search=search).invoke({"question": question})

    def test_relevant_question_is_answered_with_citation(self):
        state = self.run_agent("grid resilience", fake_search(lambda q: 0.7))
        self.assertTrue(state["citations_ok"])
        self.assertNotIn("rewrites", state)

    def test_weak_question_is_rewritten_then_answered(self):
        search = fake_search(lambda q: 0.7 if "reliability" in q else 0.2)
        state = self.run_agent("how do we keep the lights on", search)
        self.assertEqual(state["search_query"], "electric grid reliability")
        self.assertTrue(state["citations_ok"])

    def test_off_topic_question_is_refused(self):
        state = self.run_agent("chocolate cake", fake_search(lambda q: 0.1))
        self.assertIn("do not cover", state["answer"])
        self.assertNotIn("generations", state)

    def test_rewrite_that_is_still_weak_is_refused(self):
        state = self.run_agent("storm", fake_search(lambda q: 0.1))
        self.assertIn("do not cover", state["answer"])
        self.assertEqual(state["rewrites"], 1)

    def test_llm_can_decline_to_rewrite(self):
        state = self.run_agent("bitcoin price", fake_search(lambda q: 0.4),
                               llm=lambda prompt: "NONE")
        self.assertIn("do not cover", state["answer"])

    def test_bad_citation_is_retried(self):
        replies = iter(["see [9]", "see [1]"])
        state = self.run_agent("q", fake_search(lambda q: 0.7),
                               llm=lambda prompt: next(replies))
        self.assertEqual(state["generations"], 2)
        self.assertEqual(state["answer"], "see [1]")

    def test_uncited_answers_fall_back_to_sources(self):
        state = self.run_agent("q", fake_search(lambda q: 0.7),
                               llm=lambda prompt: "no citation")
        self.assertIn("[1] Doc, p.1", state["answer"])

    def test_citation_check(self):
        self.assertTrue(citations_are_valid("a [1] b [Source 2]", 2))
        self.assertFalse(citations_are_valid("a [3]", 2))
        self.assertFalse(citations_are_valid("a", 2))


if __name__ == "__main__":
    unittest.main()
