"""Dev reverse proxy: one public ngrok URL for Next.js + FastAPI.

  /api/*   -> http://127.0.0.1:8000/*   (strip /api)
  everything else -> http://127.0.0.1:3000/*

WebSockets follow the same rule so Next HMR stays on the frontend and
/api/live/... sessions hit the API.
"""

from __future__ import annotations

import asyncio
import logging

from aiohttp import ClientSession, WSMsgType, web

LISTEN_HOST = "127.0.0.1"
LISTEN_PORT = 8080
FRONTEND = "http://127.0.0.1:3000"
BACKEND = "http://127.0.0.1:8000"

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
log = logging.getLogger("dev_proxy")


def _upstream(path: str) -> tuple[str, str]:
    if path == "/api" or path.startswith("/api/"):
        stripped = path[4:] or "/"
        return BACKEND, stripped
    return FRONTEND, path


async def proxy_http(request: web.Request) -> web.StreamResponse:
    session: ClientSession = request.app["session"]
    base, path = _upstream(request.path)
    url = f"{base}{path}"
    if request.query_string:
        url = f"{url}?{request.query_string}"

    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower() not in {"host", "content-length"}
    }
    body = await request.read()
    async with session.request(
        request.method,
        url,
        headers=headers,
        data=body or None,
        allow_redirects=False,
    ) as resp:
        out = web.StreamResponse(status=resp.status, reason=resp.reason)
        for k, v in resp.headers.items():
            if k.lower() in {
                "transfer-encoding",
                "content-encoding",
                "content-length",
                "connection",
            }:
                continue
            out.headers[k] = v
        await out.prepare(request)
        async for chunk in resp.content.iter_chunked(64 * 1024):
            await out.write(chunk)
        await out.drain()
        return out


async def proxy_ws(request: web.Request) -> web.WebSocketResponse:
    session: ClientSession = request.app["session"]
    base, path = _upstream(request.path)
    url = base.replace("http://", "ws://").replace("https://", "wss://") + path
    if request.query_string:
        url = f"{url}?{request.query_string}"

    client = web.WebSocketResponse(protocols=request.headers.getall("sec-websocket-protocol", []))
    await client.prepare(request)

    headers = {
        k: v
        for k, v in request.headers.items()
        if k.lower()
        in {
            "authorization",
            "cookie",
            "sec-websocket-protocol",
            "ngrok-skip-browser-warning",
        }
    }
    try:
        async with session.ws_connect(url, headers=headers, autoping=True) as remote:

            async def client_to_remote() -> None:
                async for msg in client:
                    if msg.type == WSMsgType.TEXT:
                        await remote.send_str(msg.data)
                    elif msg.type == WSMsgType.BINARY:
                        await remote.send_bytes(msg.data)
                    elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED):
                        await remote.close()
                        break

            async def remote_to_client() -> None:
                async for msg in remote:
                    if msg.type == WSMsgType.TEXT:
                        await client.send_str(msg.data)
                    elif msg.type == WSMsgType.BINARY:
                        await client.send_bytes(msg.data)
                    elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED):
                        await client.close()
                        break

            await asyncio.wait(
                [
                    asyncio.create_task(client_to_remote()),
                    asyncio.create_task(remote_to_client()),
                ],
                return_when=asyncio.FIRST_COMPLETED,
            )
    except Exception as exc:  # noqa: BLE001 — surface upstream errors to the client
        log.warning("ws proxy failed %s -> %s (%s)", request.path, url, exc)
        if not client.closed:
            await client.close(code=1011, message=str(exc).encode()[:120])
    return client


@web.middleware
async def http_or_ws(request: web.Request, handler):  # noqa: ANN001, ARG001
    if request.headers.get("upgrade", "").lower() == "websocket":
        return await proxy_ws(request)
    return await proxy_http(request)


async def on_startup(app: web.Application) -> None:
    app["session"] = ClientSession()


async def on_cleanup(app: web.Application) -> None:
    await app["session"].close()


def main() -> None:
    # Default aiohttp client_max_size is 1 MiB — video uploads hit 413.
    # Match the product UI cap (500 MB).
    app = web.Application(
        middlewares=[http_or_ws],
        client_max_size=500 * 1024 * 1024,
    )
    app.router.add_route("*", "/{path:.*}", proxy_http)
    app.on_startup.append(on_startup)
    app.on_cleanup.append(on_cleanup)
    log.info("proxy listening on http://%s:%s", LISTEN_HOST, LISTEN_PORT)
    log.info("  /api/* -> %s", BACKEND)
    log.info("  /*     -> %s", FRONTEND)
    web.run_app(app, host=LISTEN_HOST, port=LISTEN_PORT, print=None)


if __name__ == "__main__":
    main()
