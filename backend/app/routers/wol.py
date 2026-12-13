import os
import socket

from fastapi import APIRouter, Depends

from app.routers.auth import require_admin

router = APIRouter()

WOL_MAC = os.environ.get("WOL_MAC", "D8:43:AE:8F:19:3C")
# Broadcast-Adresse des LANs, in dem der Zielrechner steht.
# 255.255.255.255 funktioniert nur, wenn der Container im Host-Netz läuft;
# sonst die Subnet-Broadcast-Adresse setzen, z. B. 192.168.178.255.
WOL_BROADCAST = os.environ.get("WOL_BROADCAST", "255.255.255.255")
WOL_PORT = int(os.environ.get("WOL_PORT", "9"))


def magic_packet(mac: str) -> bytes:
    mac_bytes = bytes.fromhex(mac.replace(":", "").replace("-", ""))
    if len(mac_bytes) != 6:
        raise ValueError(f"Ungültige MAC-Adresse: {mac}")
    return b"\xff" * 6 + mac_bytes * 16


def send_magic_packet(mac: str, broadcast: str, port: int) -> None:
    packet = magic_packet(mac)
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
        sock.sendto(packet, (broadcast, port))


@router.post("", dependencies=[Depends(require_admin)])
def wol():
    send_magic_packet(WOL_MAC, WOL_BROADCAST, WOL_PORT)
    return {"status": "sent", "mac": WOL_MAC}
