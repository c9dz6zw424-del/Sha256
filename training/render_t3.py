"""Render Arabic speech using the local Chatterbox model and an optional tuned head."""

import argparse
from pathlib import Path

from finetune_t3 import load_model


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--reference", type=Path, required=True)
    parser.add_argument("--text", type=Path, required=True)
    parser.add_argument("--head", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    args = parser.parse_args()

    text = args.text.read_text(encoding="utf-8").strip()
    if not text or args.output.exists():
        parser.error("provide nonempty text and a new output WAV")
    model, _ = load_model(args.model, args.device)
    import torch
    import torchaudio
    from safetensors.torch import load_file

    if args.head:
        model.t3.speech_head.load_state_dict(load_file(args.head), strict=True)
    torch.manual_seed(3622)
    waveform = model.generate(text, language_id="ar", audio_prompt_path=str(args.reference),
                              exaggeration=0.35, temperature=0.65)
    if waveform.numel() == 0 or not torch.isfinite(waveform).all():
        parser.error("the model did not generate usable audio")
    with args.output.open("xb") as stream:
        torchaudio.save(stream, waveform.cpu(), model.sr, format="wav")


if __name__ == "__main__":
    main()
