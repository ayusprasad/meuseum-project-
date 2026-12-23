"""LAN and certificate utilities. The folder catalogue handles label refresh at startup."""

import argparse
import io
import ipaddress
import json
import re
import ssl
import sys
import time
from pathlib import Path

import qrcode

_IGNORED_ADAPTER_RE = re.compile(
    r"(?:vethernet|wsl|hyper-v|docker|virtualbox|vmware|vbox|qemu|kvm|"
    r"tap[-_\s]|tun[-_\s]|wireguard|tailscale|zerotier|anyconnect|cisco|"
    r"openvpn|fortinet|pulse\s*secure|globalprotect|protonvpn|mullvad|"
    r"nordlynx|hamachi|npcap|loopback|pseudo|teredo|6to4|isatap|bluetooth|"
    r"wi-fi\s+direct|vpn|virtual\s+(?:adapter|ethernet|switch))",
    re.IGNORECASE,
)
_WIFI_RE = re.compile(r"\b(?:wi-?fi|wlan|wireless|802\.11)\b", re.IGNORECASE)
_ETHERNET_RE = re.compile(r"\b(?:ethernet|gbe|gigabit)\b", re.IGNORECASE)


def validate_host_ip(value: str) -> str:
    """Validate an explicit IPv4 address for LAN hosting."""
    raw = (value or "").strip()
    try:
        addr = ipaddress.IPv4Address(raw)
    except ipaddress.AddressValueError as exc:
        raise ValueError(f"Invalid IPv4 address: {raw!r}") from exc
    if addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast:
        raise ValueError(f"Host IP must be a reachable LAN IPv4 address, got {raw!r}")
    return str(addr)


def _first_present(mapping: dict, *keys, default=None):
    for key in keys:
        if key in mapping and mapping[key] is not None:
            return mapping[key]
    return default


def select_lan_ip(adapters: list[dict]) -> dict | None:
    """Pick the best active physical LAN IPv4 adapter with a default gateway."""
    candidates = []
    for raw in adapters or []:
        status = str(_first_present(raw, "status", "Status", default="")).strip().lower()
        if status != "up":
            continue
        name = str(
            _first_present(raw, "name", "Name", "interface_alias", "InterfaceAlias", default="")
        ).strip()
        desc = str(_first_present(raw, "description", "InterfaceDescription", "desc", default="")).strip()
        label = f"{name} {desc}".strip()
        if _IGNORED_ADAPTER_RE.search(label):
            continue
        ip_raw = str(_first_present(raw, "ip", "ipv4", "ip_address", "IPAddress", default="")).strip()
        try:
            addr = ipaddress.IPv4Address(ip_raw)
        except ipaddress.AddressValueError:
            continue
        if addr.is_loopback or addr.is_link_local or addr.is_unspecified or addr.is_multicast:
            continue
        prefix_origin = str(_first_present(raw, "prefix_origin", "PrefixOrigin", default="")).strip().lower()
        if prefix_origin == "wellknown":
            continue
        gw_flag = _first_present(raw, "has_default_gateway", "HasDefaultGateway", default=None)
        next_hop = str(_first_present(raw, "default_gateway", "next_hop", "NextHop", default="")).strip()
        if gw_flag is None:
            try:
                gw_addr = ipaddress.IPv4Address(next_hop)
                has_gw = not gw_addr.is_unspecified and not gw_addr.is_loopback
            except ipaddress.AddressValueError:
                has_gw = False
        else:
            has_gw = bool(gw_flag)
        if not has_gw:
            continue
        if _WIFI_RE.search(label):
            kind_rank = 0
        elif _ETHERNET_RE.search(label):
            kind_rank = 1
        else:
            kind_rank = 2
        route_metric = int(_first_present(raw, "route_metric", "RouteMetric", default=0) or 0)
        iface_metric = int(_first_present(raw, "interface_metric", "InterfaceMetric", default=0) or 0)
        candidates.append(
            (
                kind_rank,
                0 if addr.is_private else 1,
                route_metric + iface_metric,
                str(addr),
                {
                    "ip": str(addr),
                    "name": name or desc or str(addr),
                    "description": desc,
                    "metric": route_metric + iface_metric,
                    "kind": "wifi" if kind_rank == 0 else "ethernet" if kind_rank == 1 else "other",
                },
            )
        )
    if not candidates:
        return None
    candidates.sort(key=lambda item: (item[0], item[1], item[2], item[3]))
    return candidates[0][4]


def terminal_qr(url: str) -> str:
    """Render a compact terminal QR code string for the given URL."""
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    return buf.getvalue().rstrip("\n")


def inspect_cert(cert_path: Path, expected_ip: str | None = None) -> dict:
    """Inspect a PEM certificate for validity window and SAN match using Python's stdlib decoder."""
    cert_path = Path(cert_path)
    if not cert_path.is_file():
        return {"valid": False, "reason": "missing", "san_ips": [], "san_dns": [], "not_after": None}
    try:
        info = ssl._ssl._test_decode_cert(str(cert_path))
    except (OSError, ValueError) as exc:
        return {
            "valid": False,
            "reason": f"unreadable:{type(exc).__name__}",
            "san_ips": [],
            "san_dns": [],
            "not_after": None,
        }

    sans = info.get("subjectAltName", ())
    san_ips = [val for kind, val in sans if kind == "IP Address"]
    san_dns = [val for kind, val in sans if kind == "DNS"]
    not_after_raw = info.get("notAfter")
    expired = False
    expiring_soon = False
    if not_after_raw:
        try:
            expires_at = ssl.cert_time_to_seconds(not_after_raw)
            remaining = expires_at - time.time()
            expired = remaining <= 0
            expiring_soon = remaining < 7 * 86400
        except (ValueError, OverflowError, TypeError):
            return {
                "valid": False,
                "reason": "invalid_expiry",
                "san_ips": san_ips,
                "san_dns": san_dns,
                "not_after": not_after_raw,
            }
    ip_match = True if not expected_ip else (expected_ip in san_ips)
    valid = (not expired) and (not expiring_soon) and ip_match
    reason = "ok"
    if expired:
        reason = "expired"
    elif expiring_soon:
        reason = "expiring_soon"
    elif not ip_match:
        reason = "ip_mismatch"
    return {
        "valid": valid,
        "reason": reason,
        "san_ips": san_ips,
        "san_dns": san_dns,
        "not_after": not_after_raw,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description="Museum Artifact Guide LAN utilities")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_sel = sub.add_parser("select-ip")
    p_sel.add_argument("--input", default="-")

    p_qr = sub.add_parser("qr")
    p_qr.add_argument("url")

    p_cert = sub.add_parser("check-cert")
    p_cert.add_argument("--cert", required=True)
    p_cert.add_argument("--ip", default=None)

    args = parser.parse_args(argv)
    if args.cmd == "select-ip":
        raw = sys.stdin.read() if args.input == "-" else Path(args.input).read_text(encoding="utf-8-sig")
        payload = json.loads(raw) if raw.strip() else []
        if isinstance(payload, dict):
            payload = [payload]
        chosen = select_lan_ip(payload)
        print(json.dumps(chosen))
        return 0 if chosen else 1
    if args.cmd == "qr":
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8")
        print(terminal_qr(args.url))
        return 0
    if args.cmd == "check-cert":
        print(json.dumps(inspect_cert(Path(args.cert), expected_ip=args.ip)))
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
