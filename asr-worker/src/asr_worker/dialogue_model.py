"""Prepare the optional, pinned NeMo model for Japanese Operator PTT."""

from __future__ import annotations

import hashlib
from pathlib import Path

ALIAS = "local-ja-dialogue"
REPO = "dena-ai/parakeet-tdt_ctc-0.6b-ja-dialogue"
REVISION = "839ce2508439c6865394a18f0e0899eec925fe3d"
FILENAME = "parakeet-tdt_ctc-0.6b-ja-dialogue.nemo"
SHA256 = "66a2c8fc6781e9a4564097b83056a6516bfb951af7f7f198c4399b6c737fe635"


def get_dialogue_model(*, download: bool = False) -> Path:
    # The call site that handles user audio never opts into a network fetch.
    # Defer this import so the preparation module has no need to import NeMo.
    from huggingface_hub import hf_hub_download

    request = dict(repo_id=REPO, filename=FILENAME, revision=REVISION, token=False)
    try:
        path = Path(hf_hub_download(**request, local_files_only=not download))
        if _sha256(path) == SHA256:
            return path
        # An explicit preparation may repair a corrupted cache once. The
        # request path must never download, even if a corrupt blob is present.
        if download:
            path = Path(hf_hub_download(**request, force_download=True))
            if _sha256(path) == SHA256:
                return path
        raise RuntimeError("Japanese dialogue model checksum mismatch")
    except Exception as exc:
        raise RuntimeError("Could not obtain the verified Japanese dialogue model.") from exc


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


if __name__ == "__main__":
    try:
        get_dialogue_model(download=True)
    except RuntimeError as exc:
        raise SystemExit(str(exc)) from None
    print("Verified Japanese dialogue model is ready.")
