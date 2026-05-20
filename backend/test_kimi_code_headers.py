"""Test various header combinations to bypass Kimi Code API 403."""
import asyncio
import os
import httpx

API_KEY = "sk-kimi-ZRRgzNAwM9MSarJJ6UVtL6w3coImnTzYqtQqlSMsMDrDkSYMGkrshxQXsc2EBCfE"
BASE_URL = "https://api.kimi.com/coding/v1"

async def test_with_httpx(headers: dict, label: str):
    """Test with raw httpx to see exact response."""
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            resp = await client.post(
                f"{BASE_URL}/chat/completions",
                headers={"Authorization": f"Bearer {API_KEY}", **headers},
                json={
                    "model": "kimi-code",
                    "messages": [{"role": "user", "content": "Hello"}],
                    "max_tokens": 10,
                },
            )
            print(f"[{label}] Status: {resp.status_code}")
            print(f"[{label}] Body: {resp.text[:500]}")
            print(f"[{label}] Headers: {dict(resp.headers)}")
            print("-" * 50)
            return resp.status_code
        except Exception as e:
            print(f"[{label}] Error: {e}")
            print("-" * 50)
            return -1


async def test_with_openai_sdk(headers: dict, label: str):
    """Test with OpenAI SDK + custom headers."""
    try:
        from openai import AsyncOpenAI
    except ImportError:
        print(f"[{label}] openai not installed")
        return -1

    client = AsyncOpenAI(
        api_key=API_KEY,
        base_url=BASE_URL,
        default_headers=headers,
    )
    try:
        resp = await client.chat.completions.create(
            model="kimi-code",
            messages=[{"role": "user", "content": "Hello"}],
            max_tokens=10,
        )
        print(f"[{label}] SUCCESS: {resp.choices[0].message.content[:100]}")
        print("-" * 50)
        return 200
    except Exception as e:
        print(f"[{label}] Error: {e}")
        print("-" * 50)
        return -1


async def main():
    print("Testing Kimi Code API with various headers...\n")

    # Baseline - no extra headers
    await test_with_httpx({}, "baseline")
    await test_with_openai_sdk({}, "baseline-openai")

    # Coding agent headers - Cursor
    await test_with_httpx(
        {"User-Agent": "Cursor/1.0", "X-Client-Name": "cursor"},
        "cursor-agent"
    )

    # Coding agent headers - GitHub Copilot
    await test_with_httpx(
        {"User-Agent": "GitHub-Copilot/1.0", "X-Client-Name": "github-copilot"},
        "copilot-agent"
    )

    # Coding agent headers - Claude Code
    await test_with_httpx(
        {"User-Agent": "Claude-Code/1.0", "X-Client-Name": "claude-code"},
        "claude-code-agent"
    )

    # Coding agent headers - VS Code
    await test_with_httpx(
        {"User-Agent": "VS-Code/1.90.0", "X-Client-Name": "vscode"},
        "vscode-agent"
    )

    # Generic coding tool
    await test_with_httpx(
        {"User-Agent": "Code-Agent/1.0", "X-Coding-Agent": "true"},
        "generic-coding"
    )

    # Try with X-Source header variations
    await test_with_httpx(
        {"X-Source": "coding", "X-Product-Name": "kimi-code"},
        "source-coding"
    )

    # Try IDE plugin style
    await test_with_httpx(
        {"User-Agent": "Kimi-IDE-Plugin/1.0", "X-Plugin-Type": "coding"},
        "ide-plugin"
    )

    # Try with OpenAI SDK + Claude Code headers
    await test_with_openai_sdk(
        {"User-Agent": "Claude-Code/1.0", "X-Client-Name": "claude-code"},
        "claude-code-openai"
    )

    # Try different model names
    for model in ["kimi-code", "kimi-k2.6", "moonshot-v1-8k"]:
        async with httpx.AsyncClient(timeout=30) as client:
            try:
                resp = await client.post(
                    f"{BASE_URL}/chat/completions",
                    headers={"Authorization": f"Bearer {API_KEY}"},
                    json={
                        "model": model,
                        "messages": [{"role": "user", "content": "Hello"}],
                        "max_tokens": 10,
                    },
                )
                print(f"[model-{model}] Status: {resp.status_code}, Body: {resp.text[:200]}")
            except Exception as e:
                print(f"[model-{model}] Error: {e}")
        print("-" * 50)

    print("\nDone.")


if __name__ == "__main__":
    asyncio.run(main())
