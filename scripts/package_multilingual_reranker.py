"""Add a pinned multilingual cross-encoder to the offline model bundle."""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import shutil
import tarfile
from pathlib import Path

REVISION = "1427fd652930e4ba29e8149678df786c240d8825"
REPOSITORY = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
MODEL_FILES = (
    "config.json",
    "model.safetensors",
    "sentencepiece.bpe.model",
    "special_tokens_map.json",
    "tokenizer.json",
    "tokenizer_config.json",
)


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def add_path(archive: tarfile.TarFile, path: Path, name: str) -> None:
    info = archive.gettarinfo(str(path), name)
    with path.open("rb") as stream:
        archive.addfile(info, stream)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--model-dir", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    args = parser.parse_args()

    model_root = (
        Path("hub")
        / f"models--{REPOSITORY.replace('/', '--')}"
        / "snapshots"
        / REVISION
    )
    ref_name = f"hub/models--{REPOSITORY.replace('/', '--')}/refs/main"
    entries: dict[str, Path] = {ref_name: args.model_dir / "refs-main"}
    entries[ref_name].write_text(REVISION, encoding="ascii")
    for filename in MODEL_FILES:
        source = args.model_dir / filename
        if not source.is_file():
            raise FileNotFoundError(source)
        entries[(model_root / filename).as_posix()] = source

    merged = json.loads(args.manifest[0].read_text(encoding="utf-8-sig"))
    merged.update({name: sha256(path) for name, path in entries.items()})

    archive_path = args.archive.resolve()
    if not archive_path.is_file():
        raise FileNotFoundError(archive_path)
    backup_dir = archive_path.parent.parent / "backups" / "multilingual-reranker"
    backup_dir.mkdir(parents=True, exist_ok=True)
    archive_backup = backup_dir / "ml.before.tar"
    if not archive_backup.exists():
        shutil.copy2(archive_path, archive_backup)
    for index, manifest in enumerate(args.manifest):
        backup_name = f"{index:02d}-{manifest.parent.parent.name}-{manifest.name}.before"
        backup_path = backup_dir / backup_name
        if not backup_path.exists():
            shutil.copy2(manifest, backup_path)

    temporary_archive = archive_path.with_suffix(archive_path.suffix + ".new")
    with tarfile.open(archive_path, "r") as existing, tarfile.open(
        temporary_archive, "w"
    ) as updated:
        for member in existing:
            if not member.isfile() or member.name == "manifest.json" or member.name in entries:
                continue
            stream = existing.extractfile(member)
            if stream is None:
                raise ValueError(f"Cannot read archived model file {member.name}")
            updated.addfile(member, stream)
        for name, source in entries.items():
            add_path(updated, source, name)
        manifest_bytes = json.dumps(merged, ensure_ascii=False, indent=2).encode("utf-8")
        manifest_info = tarfile.TarInfo("manifest.json")
        manifest_info.size = len(manifest_bytes)
        updated.addfile(manifest_info, io.BytesIO(manifest_bytes))

    with tarfile.open(temporary_archive, "r") as updated:
        archived = {item.name: item for item in updated if item.isfile()}
        for name, expected in merged.items():
            member = archived.get(name)
            if member is None:
                raise ValueError(f"Model file missing from archive: {name}")
            stream = updated.extractfile(member)
            if stream is None or hashlib.file_digest(stream, "sha256").hexdigest() != expected:
                raise ValueError(f"Model archive hash mismatch: {name}")

    manifest_bytes = json.dumps(merged, ensure_ascii=False, indent=2) + "\n"
    temporary_manifests = []
    for manifest in args.manifest:
        temporary = manifest.with_suffix(manifest.suffix + ".new")
        temporary.write_text(manifest_bytes, encoding="utf-8")
        temporary_manifests.append((temporary, manifest))
    temporary_archive.replace(archive_path)
    for temporary, manifest in temporary_manifests:
        temporary.replace(manifest)

    print(f"Packaged {len(entries) - 1} files from {REPOSITORY}@{REVISION}")
    print(f"Verified {len(merged)} manifest entries in {archive_path}")


if __name__ == "__main__":
    main()
