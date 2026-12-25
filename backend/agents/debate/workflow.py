from langgraph.graph import END, START, StateGraph

from backend.agents.debate.analysts import ANALYSTS, make_analyst
from backend.agents.debate.committee import make_committee, should_reflect
from backend.agents.debate.state import DebateState
from backend.core.guardrails import validate_ticker


def build_debate_workflow(retriever, llm):
    workflow = StateGraph(DebateState)
    workflow.add_node("start_debate", lambda state: {})
    workflow.add_node("committee", make_committee(llm))
    workflow.add_edge(START, "start_debate")
    for name in ANALYSTS:
        workflow.add_node(name, make_analyst(name, retriever, llm))
        workflow.add_edge("start_debate", name)
    workflow.add_edge(list(ANALYSTS), "committee")  # wait for all four
    workflow.add_conditional_edges(
        "committee", should_reflect, {"reflect": "start_debate", "end": END}
    )
    return workflow.compile()


def run_debate(ticker: str, retriever, llm) -> dict:
    ticker = validate_ticker(ticker)
    state = build_debate_workflow(retriever, llm).invoke({"ticker": ticker})
    return {
        "ticker": ticker,
        "recommendation": state["final_recommendation"],
        "confidence": state["confidence"],
        "rounds": state["reflection_count"],
        "committee_feedback": state["committee_feedback"],
        **{key: state.get(key, []) for key, _, _ in ANALYSTS.values()},
    }
