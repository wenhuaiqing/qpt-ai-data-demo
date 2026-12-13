"""Endpoints and keys for search and Azure OpenAI.

Keys come from environment variables when set (the web app gets them as
Container Apps secrets), otherwise from the signed-in Azure CLI at run time.
Nothing is written to disk. The assistant uses the search *query* key, which
can read the index but not change it; only the build uses the admin key.
"""
from __future__ import annotations

import functools
import json
import os
import subprocess
import time
import urllib.error
import urllib.request

RG = os.environ.get("AZURE_RESOURCE_GROUP", "rg-trustee-ai")
SEARCH = os.environ.get("SEARCH_SERVICE", "srch-qptai")
AOAI = os.environ.get("AOAI_ACCOUNT", "aoai-qptai")
STORAGE = os.environ.get("STORAGE_ACCOUNT", "stqptaidocs")
CONTAINER = "policies"
INDEX = "policy-chunks"

SEARCH_ENDPOINT = f"https://{SEARCH}.search.windows.net"
SEARCH_API = "2024-07-01"
AOAI_ENDPOINT = os.environ.get("AOAI_ENDPOINT", "https://aoai-qptai-trustee.openai.azure.com")
AOAI_API = "2024-10-21"
CHAT_DEPLOYMENT = os.environ.get("CHAT_DEPLOYMENT", "gpt-4.1-mini")
EMBED_DEPLOYMENT = os.environ.get("EMBED_DEPLOYMENT", "text-embedding-3-small")


def _az(*args: str) -> str:
    return subprocess.run(["az", *args, "-o", "tsv"], check=True, capture_output=True, text=True).stdout.strip()


@functools.cache
def search_admin_key() -> str:
    return os.environ.get("SEARCH_ADMIN_KEY") or _az(
        "search", "admin-key", "show", "-g", RG, "--service-name", SEARCH, "--query", "primaryKey")


@functools.cache
def search_query_key() -> str:
    return os.environ.get("SEARCH_QUERY_KEY") or _az(
        "search", "query-key", "list", "-g", RG, "--service-name", SEARCH, "--query", "[0].key")


@functools.cache
def aoai_key() -> str:
    return os.environ.get("AOAI_KEY") or _az(
        "cognitiveservices", "account", "keys", "list", "-g", RG, "-n", AOAI, "--query", "key1")


@functools.cache
def storage_connection_string() -> str:
    return _az("storage", "account", "show-connection-string", "-g", RG, "-n", STORAGE, "--query", "connectionString")


class HttpError(RuntimeError):
    def __init__(self, status, body):
        super().__init__(f"HTTP {status}: {body[:800]}")
        self.status, self.body = status, body


def http(method: str, url: str, body=None, headers=None, timeout=60, raw=False):
    data = body if isinstance(body, (bytes, type(None))) else json.dumps(body).encode()
    h = {"Content-Type": "application/json", **(headers or {})}
    for attempt in range(4):
        req = urllib.request.Request(url, data=data, method=method, headers=h)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as r:
                payload = r.read()
                if raw:
                    return payload
                return json.loads(payload) if payload else None
        except urllib.error.HTTPError as e:
            text = e.read().decode(errors="replace")
            if e.code in (429, 503) and attempt < 3:
                time.sleep(float(e.headers.get("Retry-After") or 2 ** (attempt + 1)))
                continue
            raise HttpError(e.code, text) from None


def search_call(method: str, path: str, body=None, admin=False, timeout=60):
    key = search_admin_key() if admin else search_query_key()
    sep = "&" if "?" in path else "?"
    return http(method, f"{SEARCH_ENDPOINT}{path}{sep}api-version={SEARCH_API}", body, {"api-key": key}, timeout)


def chat(messages, response_format=None, temperature=0.0, max_tokens=900) -> dict:
    body = {"messages": messages, "temperature": temperature, "max_tokens": max_tokens}
    if response_format:
        body["response_format"] = response_format
    url = f"{AOAI_ENDPOINT.rstrip('/')}/openai/deployments/{CHAT_DEPLOYMENT}/chat/completions?api-version={AOAI_API}"
    return http("POST", url, body, {"api-key": aoai_key()}, timeout=60)
