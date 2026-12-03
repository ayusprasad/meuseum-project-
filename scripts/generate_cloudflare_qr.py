"""Create a separate set of exhibit QR PNGs for the stable Cloudflare Worker."""

from __future__ import annotations

import argparse
import json
import re
from datetime import datetime, timezone
from pathlib import Path

import qrcode


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_BASE_URL = "https://meuseum-project.ayush210prasad.workers.dev"
EXHIBIT_ID = re.compile(r"^(?:CMA|WAM)-\d{1,12}$")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, help="Path to exhibits.json")
    parser.add_argument("--output", type=Path, default=ROOT / "qr_deployment" / "cloudflare_worker")
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    args = parser.parse_args()

    dataset = args.dataset or ROOT / "datasets" / "museum_qr_guide_dataset" / "exhibits.json"
    if not dataset.is_file():
        candidate = ROOT / "streamlit_data" / "exhibits.json"
        if candidate.is_file():
            dataset = candidate
        else:
            raise SystemExit("Could not find exhibits.json; pass --dataset explicitly.")
    base_url = args.base_url.rstrip("/")
    if not base_url.startswith("https://") or ".workers.dev" not in base_url:
        raise SystemExit("Use the HTTPS Cloudflare Workers hostname for the QR destination.")

    records = json.loads(dataset.read_text(encoding="utf-8"))
    if not isinstance(records, list) or not records:
        raise SystemExit("The exhibit catalogue must be a non-empty JSON list.")
    identifiers = [record.get("exhibit_id") for record in records]
    if any(not isinstance(value, str) or not EXHIBIT_ID.fullmatch(value) for value in identifiers):
        raise SystemExit("The catalogue contains an invalid exhibit ID.")
    if len(set(identifiers)) != len(identifiers):
        raise SystemExit("The catalogue contains duplicate exhibit IDs.")
    if args.output.exists() and any(args.output.iterdir()):
        raise SystemExit(f"Output folder already contains files; choose a new folder: {args.output}")
    args.output.mkdir(parents=True, exist_ok=True)

    entries = []
    for record in records:
        exhibit_id = record["exhibit_id"]
        url = f"{base_url}/e/{exhibit_id}"
        qr = qrcode.QRCode(version=None, error_correction=qrcode.constants.ERROR_CORRECT_H, box_size=10, border=4)
        qr.add_data(url)
        qr.make(fit=True)
        filename = f"{exhibit_id}.png"
        qr.make_image(fill_color="black", back_color="white").save(args.output / filename)
        entries.append({
            "exhibit_id": exhibit_id,
            "title": str(record.get("title") or "")[:300],
            "url": url,
            "png": filename,
        })

    manifest = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "base_url": base_url,
        "count": len(entries),
        "entries": entries,
    }
    (args.output / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output / "README.txt").write_text(
        "Cloudflare Worker QR PNGs\n\n"
        f"Generated {len(entries)} exhibit-specific PNGs for {base_url}/e/<EXHIBIT_ID>.\n"
        "The existing QR folders and PDF label sheets were left unchanged.\n"
        "Scan a sample with a phone before printing. The PC must be running the local RAG API and Quick Tunnel for chat.\n",
        encoding="utf-8",
    )
    print(f"Generated {len(entries)} QR PNGs and a manifest in {args.output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
