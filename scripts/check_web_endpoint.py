"""Check the public routes of a GPT-with-Gemini bridge without pairing or reading files."""

import argparse
import json
import sys
from urllib.error import HTTPError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


def probe(url, read_json=False):
    request = Request(url, headers={"Accept": "application/json", "User-Agent": "GPT-with-Gemini/1.0 (endpoint check)"})
    try:
        with urlopen(request, timeout=12) as response:
            document = json.load(response) if read_json else None
            return response.status, document
    except HTTPError as error:
        return error.code, None


def check(endpoint):
    parsed = urlsplit(endpoint)
    if (
        parsed.scheme != "https" or not parsed.hostname or parsed.username is not None
        or parsed.password is not None or parsed.path != "/mcp" or parsed.query or parsed.fragment
    ):
        raise ValueError("Expected a public https://HOST/mcp URL.")
    origin = f"https://{parsed.netloc}"
    health, _ = probe(origin + "/health")
    anonymous, _ = probe(endpoint)
    discovery, metadata = probe(origin + "/.well-known/oauth-authorization-server", read_json=True)
    issuer = metadata.get("issuer") if isinstance(metadata, dict) else None
    return {
        "health_http": health,
        "anonymous_mcp_http": anonymous,
        "discovery_http": discovery,
        "issuer_matches": isinstance(issuer, str) and issuer.rstrip("/") == origin,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mcp_url", help="The stable HTTPS URL ending in /mcp")
    try:
        result = check(parser.parse_args().mcp_url)
    except (ValueError, OSError) as error:
        print(f"Public endpoint check failed: {error}", file=sys.stderr)
        return 1
    print(json.dumps(result))
    healthy = (
        result["health_http"] == 200 and result["anonymous_mcp_http"] == 401
        and result["discovery_http"] == 200 and result["issuer_matches"]
    )
    return 0 if healthy else 1


if __name__ == "__main__":
    sys.exit(main())
