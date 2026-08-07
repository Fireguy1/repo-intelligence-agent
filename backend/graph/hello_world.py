# backend/graph/hello_world.py

from typing import TypedDict
from langgraph.graph import StateGraph, START, END
from langchain_google_genai import ChatGoogleGenerativeAI
from backend.config import settings

import os
print("TRACING:", os.environ.get("LANGCHAIN_TRACING_V2"))
print("API KEY SET:", bool(os.environ.get("LANGCHAIN_API_KEY")))
print("PROJECT:", os.environ.get("LANGCHAIN_PROJECT"))

# ── State: the shared object every node reads/writes ──
class GraphState(TypedDict):
    message: str


# ── The model, built once, reused by the node ──
llm = ChatGoogleGenerativeAI(
    model="gemini-3.1-flash-lite",
    google_api_key=settings.gemini_api_key,
)


# ── Node: takes current state, returns a state update ──
def hello_node(state: GraphState) -> GraphState:
    response = llm.invoke("Say 'hello world' and nothing else.")
    return {"message": response.content}


# ── Build the graph ──
builder = StateGraph(GraphState)
builder.add_node("hello", hello_node)
builder.add_edge(START, "hello")
builder.add_edge("hello", END)

# ── Compile: builder → runnable graph ──
graph = builder.compile()


if __name__ == "__main__":
    result = graph.invoke({"message": ""})
    print(result)