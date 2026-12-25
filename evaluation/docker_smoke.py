"""Exercise the Compose stack in an isolated project with no API credentials."""

from contextlib import contextmanager
import asyncio
import os
import subprocess
from uuid import uuid4

import httpx

from evaluation.mcp_smoke import verify
from evaluation.smoke import verify_restart


def main():
    project = "smoke-" + uuid4().hex
    env = dict(os.environ)
    for key in ("REPO_AGENT_HOST_ROOT", "GITHUB_REPO", "GITHUB_TOKEN", "GEMINI_API_KEY", "LANGSMITH_API_KEY",
                "REPO_AGENT_ACCESS_TOKEN", "REPO_AGENT_GEMINI_MODEL"):
        env[key] = ""
    env.update(REPO_AGENT_DEMO_APPROVAL="1", REPO_AGENT_LANGSMITH="0")

    base = ["compose", "--env-file", os.devnull, "-f", "compose.yaml", "-p", project]

    def compose(*args):
        subprocess.run(["docker", *base, *args], env=env, check=True)

    @contextmanager
    def open_client():
        compose("up", "--force-recreate", "--wait", "--wait-timeout", "120")
        with httpx.Client(base_url="http://127.0.0.1:8000", timeout=300,
                          trust_env=False) as client:
            yield client

    try:
        compose("--profile", "mcp", "build")
        verify_restart(open_client)
        compose("exec", "-T", "assistant", "test", "-s", "/data/chroma/chroma.sqlite3")
        asyncio.run(verify("docker", [*base, "run", "--rm", "--no-deps", "-T", "mcp"], env))
        if os.getenv("EXPORT_TESTED_IMAGE") == "true":
            # Save the image itself, never the running container or its data volumes.
            image = subprocess.check_output(
                ["docker", *base, "images", "-q", "assistant"], env=env, text=True
            ).strip()
            subprocess.run(["docker", "tag", image, "repo-agent:tested"], check=True)
            subprocess.run(["docker", "save", "-o", "tested-image.tar", "repo-agent:tested"],
                           check=True)
    finally:
        compose("--profile", "mcp", "down", "--volumes", "--rmi", "local")


if __name__ == "__main__":
    main()
