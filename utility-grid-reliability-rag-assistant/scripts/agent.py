"""
Utility Grid Reliability RAG Assistant - LangGraph agent

Turns the one-shot "retrieve then generate" flow into a graph that checks its
own work:

    retrieve -> grade --(relevant)--> generate -> verify -> END
                  |                      ^          |
                  |                      +-(bad citations, retry once)
                  +--(weak)--> rewrite --> retrieve
                  +--(still weak)--> refuse -> END

With GROQ_API_KEY set, Llama-3.1-8B rewrites weak questions and writes the
answer. Without a key, rewriting uses a small glossary and the "answer" is the
top source passages quoted with their citations.

Run: python agent.py "How does the grid handle extreme weather?"
"""
import os
import re
import sys
from typing import List, TypedDict

from langgraph.graph import END, START, StateGraph

from query_index import retrieve

# Cosine similarity of the best passage below this counts as "weak".
# Picked from a handful of on-topic (0.58-0.67) and off-topic (0.10-0.43)
# questions, so it is a starting point, not a tuned value.
RELEVANCE_THRESHOLD = 0.5
MAX_REWRITES = 1
MAX_GENERATIONS = 2
MODEL = "llama-3.1-8b-instant"

# Plain-language phrase -> wording the source documents use (offline rewrite).
GLOSSARY = {
    "lights on": "electric grid reliability",
    "blackout": "power outage grid resilience",
    "storm": "extreme weather grid resilience",
    "hurricane": "extreme weather grid resilience",
    "heat wave": "summer peak demand electric reliability",
    "upgrade the grid": "grid modernization investments",
}


class AgentState(TypedDict, total=False):
    question: str
    search_query: str
    results: List[dict]
    rewrites: int
    generations: int
    answer: str
    citations_ok: bool
    trace: List[str]


def groq_llm():
    """Return a prompt -> text function, or None when no API key is set."""
    if not os.environ.get("GROQ_API_KEY"):
        return None
    from groq import Groq
    client = Groq(api_key=os.environ["GROQ_API_KEY"])

    def call(prompt):
        completion = client.chat.completions.create(
            model=MODEL,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2,
        )
        return completion.choices[0].message.content.strip()

    return call


def citations_are_valid(answer, n_sources):
    """True if the answer cites at least one source and no nonexistent ones."""
    cited = [int(n) for n in re.findall(r"\[(?:Source )?(\d+)\]", answer)]
    return bool(cited) and all(1 <= n <= n_sources for n in cited)


def extractive_answer(results):
    return "\n".join(
        f"[{i}] {r['doc']}, p.{r['page']}: {' '.join(r['text'].split())[:300]}..."
        for i, r in enumerate(results[:2], start=1))


def build_agent(llm=None, search=retrieve):
    def log(state, message):
        return state.get("trace", []) + [message]

    def retrieve_node(state):
        query = state.get("search_query") or state["question"]
        results = search(query, k=4)
        best = results[0]["score"] if results else 0.0
        return {"search_query": query, "results": results,
                "trace": log(state, f"retrieve: '{query}' (best score {best:.3f})")}

    def is_relevant(state):
        results = state["results"]
        return bool(results) and results[0]["score"] >= RELEVANCE_THRESHOLD

    def route_after_retrieve(state):
        if is_relevant(state):
            return "generate"
        if state.get("rewrites", 0) < MAX_REWRITES:
            return "rewrite"
        return "refuse"

    def rewrite_node(state):
        question = state["question"]
        new_query = None
        if llm:
            reply = llm(
                "Rewrite this question as a short search query over US electric "
                "grid reliability documents. If it is not about the electric "
                f"grid, reply with exactly NONE.\n\nQuestion: {question}")
            if reply.strip().upper() != "NONE":
                new_query = reply.strip()
        else:
            for phrase, term in GLOSSARY.items():
                if phrase in question.lower():
                    new_query = term
                    break
        update = {"rewrites": state.get("rewrites", 0) + 1}
        if new_query:
            update["search_query"] = new_query
            update["trace"] = log(state, f"rewrite: '{new_query}'")
        else:
            update["trace"] = log(state, "rewrite: no on-topic rewrite found")
        return update

    def route_after_rewrite(state):
        changed = state["search_query"] != state["question"]
        return "retrieve" if changed else "refuse"

    def generate_node(state):
        results = state["results"]
        attempt = state.get("generations", 0) + 1
        if llm:
            context = "\n\n".join(
                f"[{i}] {r['doc']}, p.{r['page']}\n{r['text']}"
                for i, r in enumerate(results, start=1))
            answer = llm(
                "Answer the question using ONLY the numbered sources below. "
                "Cite every claim with its source number in square brackets, "
                "like [1]. If the sources do not contain the answer, say so.\n\n"
                f"{context}\n\nQuestion: {state['question']}\nAnswer:")
        else:
            answer = extractive_answer(results)
        return {"answer": answer, "generations": attempt,
                "trace": log(state, f"generate: attempt {attempt}")}

    def verify_node(state):
        ok = citations_are_valid(state["answer"], len(state["results"]))
        trace = log(state, "verify: citations "
                    + ("valid" if ok else "missing or invalid"))
        update = {"citations_ok": ok, "trace": trace}
        if not ok and state["generations"] >= MAX_GENERATIONS:
            # Never return an uncited answer: fall back to quoting the sources.
            update["answer"] = extractive_answer(state["results"])
            trace.append("verify: fell back to quoted sources")
        return update

    def route_after_verify(state):
        if state["citations_ok"] or state["generations"] >= MAX_GENERATIONS:
            return END
        return "generate"

    def refuse_node(state):
        return {"answer": "The source documents do not cover this question.",
                "trace": log(state, "refuse: no relevant passage")}

    graph = StateGraph(AgentState)
    graph.add_node("retrieve", retrieve_node)
    graph.add_node("rewrite", rewrite_node)
    graph.add_node("generate", generate_node)
    graph.add_node("verify", verify_node)
    graph.add_node("refuse", refuse_node)

    graph.add_edge(START, "retrieve")
    graph.add_conditional_edges("retrieve", route_after_retrieve,
                                ["generate", "rewrite", "refuse"])
    graph.add_conditional_edges("rewrite", route_after_rewrite,
                                ["retrieve", "refuse"])
    graph.add_edge("generate", "verify")
    graph.add_conditional_edges("verify", route_after_verify, ["generate", END])
    graph.add_edge("refuse", END)
    return graph.compile()


def ask(question, agent=None):
    agent = agent or build_agent(llm=groq_llm())
    return agent.invoke({"question": question})


if __name__ == "__main__":
    question = " ".join(sys.argv[1:]) or "How does the grid respond to extreme weather events?"
    state = ask(question)
    print("\n".join(state["trace"]))
    print("\n" + state["answer"])
