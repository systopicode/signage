"""Macht die HTTPS-Namen im direkt angeschlossenen Player-LAN bekannt."""
import signal
import sys
from threading import Event

from zeroconf import IPVersion, ServiceInfo, Zeroconf


def publish(address, names):
    stop = Event()
    signal.signal(signal.SIGTERM, lambda *_: stop.set())
    signal.signal(signal.SIGINT, lambda *_: stop.set())

    service_type = "_https._tcp.local."
    with Zeroconf(interfaces=[address], ip_version=IPVersion.V4Only) as responder:
        for name in names:
            responder.register_service(ServiceInfo(
                service_type, f"{name.removesuffix('.local')}.{service_type}",
                port=443, server=f"{name}.", parsed_addresses=[address],
            ))
        print(f"mDNS auf {address}: {', '.join(names)}", flush=True)
        stop.wait()


if __name__ == "__main__":
    address, *names = sys.argv[1:]
    if not names:
        raise SystemExit("Mindestens einen .local-Namen angeben.")
    publish(address, names)
