"""Language-model providers. Each one takes a prompt and a JSON schema and returns
the parsed JSON object.

  anthropic  Claude through the official SDK (ANTHROPIC_API_KEY or `ant auth login`)
  openai     any OpenAI-compatible endpoint: Ollama, LM Studio, OpenRouter, OpenAI...
  command    any program: the prompt goes to its stdin, JSON comes back on stdout
             (for example ["claude", "-p", "--output-format", "json"])
  none       no model: only words already in the glossary get hints
"""
from __future__ import annotations

import http.client
import json
import subprocess
import urllib.error
import urllib.request


class LLMError(RuntimeError):
    """A failed call. fatal=True means every later call would fail the same way
    (bad credentials, unknown model), so the run should stop."""

    def __init__(self, msg: str, fatal: bool = False):
        super().__init__(msg)
        self.fatal = fatal


class Truncated(LLMError):
    """The reply hit the output limit: retry with a smaller batch."""


def parse_json(text: str):
    """JSON from a reply that may wrap it in prose or a code fence."""
    text = text.strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        pass
    starts = [i for i in (text.find("{"), text.find("[")) if i >= 0]
    if not starts:
        raise LLMError(f"no JSON in reply: {text[:200]!r}")
    a = min(starts)
    b = text.rfind("}" if text[a] == "{" else "]")
    try:
        return json.loads(text[a:b + 1])
    except json.JSONDecodeError as e:
        raise LLMError(f"bad JSON in reply ({e}): {text[a:a + 200]!r}") from e


class Provider:
    name = "none"

    def complete_json(self, prompt: str, schema: dict) -> dict:
        raise NotImplementedError


class NoProvider(Provider):
    def complete_json(self, prompt, schema):
        raise LLMError("no language model configured (llm.provider: none)", fatal=True)


class AnthropicProvider(Provider):
    name = "anthropic"

    def __init__(self, model: str, effort: str = "medium", timeout: float = 900, api_key: str | None = None):
        import anthropic
        self._anthropic = anthropic
        kwargs = {"timeout": timeout}
        if api_key:
            kwargs["api_key"] = api_key
        self.client = anthropic.Anthropic(**kwargs)
        self.model = model
        self.effort = effort

    def complete_json(self, prompt: str, schema: dict) -> dict:
        a = self._anthropic
        output_config = {"format": {"type": "json_schema", "schema": schema}}
        if self.effort:
            output_config["effort"] = self.effort
        try:
            resp = self.client.beta.messages.create(
                model=self.model,
                max_tokens=16000,
                betas=["server-side-fallback-2026-07-01"],
                fallbacks="default",
                output_config=output_config,
                messages=[{"role": "user", "content": prompt}],
            )
        except a.AuthenticationError as e:
            raise LLMError("Anthropic rejected the credentials: set ANTHROPIC_API_KEY "
                           "(or run `ant auth login`)", fatal=True) from e
        except a.PermissionDeniedError as e:
            raise LLMError(f"Anthropic: no access to {self.model}: {e.message}", fatal=True) from e
        except a.NotFoundError as e:
            raise LLMError(f"Anthropic: unknown model {self.model!r}", fatal=True) from e
        except a.BadRequestError as e:
            raise LLMError(f"Anthropic: bad request: {e.message}", fatal=True) from e
        except a.RateLimitError as e:
            raise LLMError("Anthropic: still rate limited after retries; try later") from e
        except a.APIStatusError as e:
            raise LLMError(f"Anthropic: HTTP {e.status_code}: {e.message}") from e
        except a.APIConnectionError as e:
            raise LLMError(f"Anthropic: network error: {e}") from e
        if resp.stop_reason == "refusal":
            raise LLMError("the model declined this batch")
        if resp.stop_reason == "max_tokens":
            raise Truncated("reply hit max_tokens")
        text = next((b.text for b in resp.content if b.type == "text"), "")
        return parse_json(text)


class OpenAICompatibleProvider(Provider):
    name = "openai"

    def __init__(self, base_url: str, model: str, api_key: str | None = None, timeout: float = 900):
        self.url = base_url.rstrip("/") + "/chat/completions"
        self.model = model
        self.api_key = api_key
        self.timeout = timeout

    def complete_json(self, prompt: str, schema: dict) -> dict:
        body = {
            "model": self.model,
            "messages": [{"role": "user", "content": prompt + "\n\nReply with JSON only, matching this "
                          "schema:\n" + json.dumps(schema)}],
            "response_format": {"type": "json_object"},
            "temperature": 0,
        }
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        req = urllib.request.Request(self.url, json.dumps(body).encode(), headers)
        try:
            with urllib.request.urlopen(req, timeout=self.timeout) as r:
                data = json.loads(r.read())
        except urllib.error.HTTPError as e:
            detail = e.read().decode(errors="replace")[:300]
            raise LLMError(f"{self.url}: HTTP {e.code}: {detail}", fatal=e.code in (401, 403, 404)) from e
        except (urllib.error.URLError, OSError, http.client.HTTPException, json.JSONDecodeError) as e:
            raise LLMError(f"{self.url}: {type(e).__name__}: {e}") from e
        try:
            choice = data["choices"][0]
            content = choice["message"]["content"] or ""
        except (KeyError, IndexError, TypeError) as e:
            raise LLMError(f"{self.url}: unexpected reply: {str(data)[:200]}") from e
        if choice.get("finish_reason") == "length":
            raise Truncated("reply hit the length limit")
        return parse_json(content)


class CommandProvider(Provider):
    name = "command"

    def __init__(self, argv: list[str], timeout: float = 900):
        self.argv = argv
        self.timeout = timeout

    def complete_json(self, prompt: str, schema: dict) -> dict:
        full = prompt + "\n\nReply with JSON only, matching this schema:\n" + json.dumps(schema)
        try:
            r = subprocess.run(self.argv, input=full, capture_output=True, encoding="utf-8", errors="replace",
                               timeout=self.timeout)
        except FileNotFoundError as e:
            raise LLMError(f"command not found: {self.argv[0]}", fatal=True) from e
        except subprocess.TimeoutExpired as e:
            raise LLMError(f"command timed out after {self.timeout:.0f} s") from e
        if r.returncode:
            raise LLMError(f"{self.argv[0]} exited {r.returncode}: {r.stderr.strip()[-300:]}")
        out = parse_json(r.stdout)
        # `claude -p --output-format json` wraps the reply: {"type": "result", "result": "..."}
        if isinstance(out, dict) and isinstance(out.get("result"), str):
            out = parse_json(out["result"])
        return out


def make_provider(cfg) -> Provider:
    llm = cfg["llm"]
    kind = llm["provider"]
    if kind == "anthropic":
        return AnthropicProvider(llm["model"], llm["effort"], llm["timeout_seconds"], cfg.api_key())
    if kind == "openai":
        return OpenAICompatibleProvider(llm["base_url"], llm["model"], cfg.api_key(), llm["timeout_seconds"])
    if kind == "command":
        return CommandProvider(list(llm["command"]), llm["timeout_seconds"])
    return NoProvider()
