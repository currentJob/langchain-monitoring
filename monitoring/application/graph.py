from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, StateGraph

from monitoring.application.nodes.actions import (
    emergency_stop,
    normal_action,
    route_status,
    warning_action,
)
from monitoring.application.nodes.analysis import (
    analyze_equipment,
    generate_failure_cause,
)
from monitoring.application.nodes.intelligence import llm_analysis
from monitoring.application.nodes.persistence import generate_report, save_event_node
from monitoring.application.nodes.retrieval import retrieve_similar_events
from monitoring.domain.state import FactoryState

def build_graph():
    g = StateGraph(FactoryState)

    g.add_node("analyze_equipment",       analyze_equipment)
    g.add_node("generate_failure_cause",  generate_failure_cause)
    g.add_node("retrieve_similar_events", retrieve_similar_events)
    g.add_node("emergency_stop",          emergency_stop)
    g.add_node("warning_action",          warning_action)
    g.add_node("normal_action",           normal_action)
    g.add_node("llm_analysis",            llm_analysis)
    g.add_node("save_event",              save_event_node)
    g.add_node("generate_report",         generate_report)

    g.set_entry_point("analyze_equipment")

    g.add_edge("analyze_equipment",      "generate_failure_cause")
    g.add_edge("generate_failure_cause", "retrieve_similar_events")

    g.add_conditional_edges(
        "retrieve_similar_events",
        route_status,
        {
            "emergency_stop": "emergency_stop",
            "warning_action": "warning_action",
            "normal_action":  "normal_action",
        },
    )

    g.add_edge("emergency_stop", "llm_analysis")
    g.add_edge("warning_action", "llm_analysis")
    g.add_edge("normal_action",  "llm_analysis")

    g.add_edge("llm_analysis",    "save_event")
    g.add_edge("save_event",      "generate_report")
    g.add_edge("generate_report", END)

    return g.compile(checkpointer=MemorySaver())
