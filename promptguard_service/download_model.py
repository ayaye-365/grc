import os

from huggingface_hub import snapshot_download


MODEL_ID = os.getenv(
    "PROMPT_GUARD_MODEL_ID",
    "meta-llama/Prompt-Guard-86M",
)


def main() -> None:
    cache_dir = os.getenv("HF_HUB_CACHE", "/models/hub")
    is_gated_meta_model = MODEL_ID.startswith("meta-llama/")
    token = False
    if is_gated_meta_model and not token:
        token = os.getenv("HF_TOKEN") or None
        if not token:
            raise SystemExit("HF_TOKEN is required to download the gated Meta model.")

    print(f"Downloading local model weights: {MODEL_ID}")
    snapshot_download(
        repo_id=MODEL_ID,
        cache_dir=cache_dir,
        token=token,
    )
    print(f"Model weights cached at: {cache_dir}")


if __name__ == "__main__":
    main()
