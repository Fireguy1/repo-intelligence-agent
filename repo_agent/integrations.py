"""Optional external integrations for the local assistant."""

import re

import httpx


class GitHubWriter:
    def __init__(self, repository: str, token: str):
        if not re.fullmatch(r"[\w.-]+/[\w.-]+", repository, flags=re.ASCII):
            raise ValueError("GITHUB_REPO must be an owner/repository pair.")
        if any(part in {".", ".."} for part in repository.split("/")):
            raise ValueError("Invalid GITHUB_REPO.")
        self.repository = repository
        self.token = token

    def __call__(self, action: dict) -> dict:
        # A marker gives the operator something to look for after an ambiguous response.
        body = f"{action['body']}\n\n<!-- repo-agent-action:{action['id']} -->"
        response = httpx.post(
            f"https://api.github.com/repos/{self.repository}/issues",
            headers={"Authorization": f"Bearer {self.token}",
                     "Accept": "application/vnd.github+json"},
            json={"title": action["title"], "body": body},
            timeout=15,
        )
        if response.status_code != 201:
            raise RuntimeError("GitHub did not confirm issue creation.")
        data = response.json()
        return {"url": data["html_url"], "number": data["number"]}


def gemini_tools(api_key, model, store):
    from langchain_google_genai import ChatGoogleGenerativeAI
    from typing import Literal
    from pydantic import BaseModel, Field
    from .reporting import make_reporter

    class Route(BaseModel):
        tool: Literal["search_code", "query_issues", "preview_draft", "help"]
        argument: str = Field(max_length=500)

    class Plan(BaseModel):
        steps: list[Route] = Field(min_length=1, max_length=4)

    llm = ChatGoogleGenerativeAI(model=model, api_key=api_key, temperature=0,
                                 timeout=25, max_retries=1)
    choose = llm.with_structured_output(Plan)

    def classify(request):
        try:
            result = choose.invoke([
                ("system", "Plan the user's repository request in order. Use search_code with "
                 "a code search phrase, query_issues with a complete natural language reporting "
                 "question, preview_draft with a title only for explicit requests to create a "
                 "GitHub issue, or help for unsupported requests. Never execute actions."),
                ("human", request),
            ])
            return [{"name": step.tool, "argument": step.argument.strip()}
                    for step in result.steps if step.argument.strip() or step.tool == "help"]
        except Exception:
            return None

    return classify, make_reporter(store, llm)
