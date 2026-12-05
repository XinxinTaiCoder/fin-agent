"""Start the API: python -m src.api

Binds to localhost only (the Next.js server is the public entry point) and
turns off uvicorn's proxy-header handling, which would otherwise rewrite the
client address from a spoofable X-Forwarded-For before the rate limiter sees
it. Forwarded addresses are handled by src.api.security.client_key instead.
"""

import os

import uvicorn

if __name__ == "__main__":
    uvicorn.run(
        "src.api.main:app",
        host=os.environ.get("API_HOST", "127.0.0.1"),
        port=int(os.environ.get("API_PORT", "8000")),
        proxy_headers=False,
        server_header=False,
    )
