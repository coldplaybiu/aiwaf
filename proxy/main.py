# 文件路径: proxy/main.py
import asyncio
import logging
import signal

from aiohttp import web

from config import settings
from proxy_server import ProxyServer


logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s | %(levelname)s | %(message)s",
)

from utils.logger import setup_proxy_logger
logger = setup_proxy_logger()


async def start_server() -> None:
    proxy = ProxyServer()
    await proxy.startup()
    proxy.reload_task = asyncio.create_task(proxy.subscribe_reload())

    app = web.Application(client_max_size=32 * 1024**2)
    app.router.add_route("*", "/{path_info:.*}", proxy.handle_request)

    runner = web.AppRunner(app, access_log=None)
    await runner.setup()

    http_site = web.TCPSite(runner, settings.host, settings.http_port)
    await http_site.start()

    ssl_context = proxy.build_ssl_context()
    https_site = None
    if ssl_context is not None:
        https_site = web.TCPSite(runner, settings.host, settings.https_port, ssl_context=ssl_context)
        await https_site.start()

    logger.info("Proxy server started on %s:%s", settings.host, settings.http_port)
    if https_site:
        logger.info("Proxy TLS enabled on %s:%s", settings.host, settings.https_port)

    stop_event = asyncio.Event()

    def handle_stop(*_: object) -> None:
        stop_event.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, handle_stop)
        except NotImplementedError:
            pass

    await stop_event.wait()

    logger.info("Proxy server shutting down")
    await proxy.shutdown()
    await runner.cleanup()


if __name__ == "__main__":
    asyncio.run(start_server())
