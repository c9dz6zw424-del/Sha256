"""Offline, head-only Chatterbox T3 adaptation. Python 3.12, chatterbox-tts 0.1.7."""

import argparse
import hashlib
import json
import os
from pathlib import Path
import sys
import wave


def dataset(path, task):
    root = path.resolve().parent
    splits = {"train": [], "validation": []}
    seen = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        row = json.loads(line)
        if row.get("task") != task:
            continue
        split = row.get("split")
        text = row.get("text")
        if split not in splits or not isinstance(text, str) or not text.strip():
            raise ValueError(f"Line {number}: supply a split and matching transcript")
        audio = (root / row["audio"]).resolve()
        if not audio.is_relative_to(root):
            raise ValueError(f"Line {number}: WAV must be within the dataset directory")
        with wave.open(str(audio)) as wav:
            seconds = wav.getnframes() / wav.getframerate()
            if not 1 <= seconds <= 15 or wav.getnchannels() != 1 or wav.getsampwidth() != 2:
                raise ValueError(f"Line {number}: expected mono PCM16 WAV, 1–15 seconds")
            digest = hashlib.sha256(wav.readframes(wav.getnframes())).digest()
        if digest in seen:
            raise ValueError(f"Line {number}: duplicate audio across dataset")
        seen.add(digest)
        splits[split].append((audio, text.strip()))
    if not all(splits.values()):
        raise ValueError(f"{task}: both train and validation require labeled clips")
    return splits


def offline():
    for key in ("HF_HUB_OFFLINE", "TRANSFORMERS_OFFLINE", "HF_HUB_DISABLE_TELEMETRY"):
        os.environ[key] = "1"

    def reject_network(event, args):
        if event in {"socket.connect", "socket.getaddrinfo", "socket.sendto"}:
            raise RuntimeError("Network access blocked during local training")

    sys.addaudithook(reject_network)


def load_model(model_path, device):
    offline()
    import torch
    from tokenizers import Tokenizer
    from chatterbox import mtl_tts

    if device == "cuda" and not torch.cuda.is_available():
        raise ValueError("CUDA is unavailable. Use --device cpu for a local run.")

    def arabic_tokenizer(self, path):
        self.tokenizer = Tokenizer.from_file(str(path))
        self.check_vocabset_sot_eot()

    # Arabic uses the upstream vocabulary without the optional Chinese segmenter.
    mtl_tts.MTLTokenizer.__init__ = arabic_tokenizer
    return mtl_tts.ChatterboxMultilingualTTS.from_local(model_path, device), mtl_tts.punc_norm


def train(args, splits):
    print("Loading the local base checkpoint", flush=True)
    model, normalize = load_model(args.model, args.device)
    import librosa
    import torch
    from safetensors.torch import save

    torch.manual_seed(3622)
    model.t3.requires_grad_(False)
    head = model.t3.speech_head
    head.requires_grad_(True)
    optimizer = torch.optim.AdamW(head.parameters(), lr=args.learning_rate)
    with torch.no_grad():
        model.prepare_conditionals(str(args.reference))

    @torch.no_grad()
    def features(example):
        audio, text = example
        hp = model.t3.hp
        samples, _ = librosa.load(audio, sr=16000, mono=True)
        tokens, lengths = model.s3gen.tokenizer.forward([samples])
        speech = tokens[:, :int(lengths[0])].to(args.device, dtype=torch.long)
        if speech.shape[1] == 0:
            raise ValueError("Speech tokenizer returned no tokens")
        speech = torch.nn.functional.pad(speech, (1, 0), value=hp.start_speech_token)
        labels = torch.nn.functional.pad(speech[:, 1:], (0, 1), value=hp.stop_speech_token)
        text_tokens = model.tokenizer.text_to_tokens(normalize(text), language_id="ar")
        text_tokens = text_tokens.to(args.device, dtype=torch.long)
        text_tokens = torch.nn.functional.pad(text_tokens, (1, 0), value=hp.start_text_token)
        text_tokens = torch.nn.functional.pad(text_tokens, (0, 1), value=hp.stop_text_token)
        inputs = {
            "t3_cond": model.conds.t3,
            "text_tokens": text_tokens,
            "speech_tokens": speech,
            "text_token_lens": text_tokens.new_tensor([text_tokens.shape[1]]),
            "speech_token_lens": speech.new_tensor([speech.shape[1]]),
            "training": True,
        }
        return model.t3(**inputs).speech_latents, labels

    def loss(example):
        latents, labels = example
        prediction = head(latents)
        return torch.nn.functional.cross_entropy(prediction.flatten(0, 1), labels.flatten())

    cached = {}
    for split, examples in splits.items():
        cached[split] = []
        for index, example in enumerate(examples, 1):
            print(f"Encoding {split} clip {index}/{len(examples)}", flush=True)
            cached[split].append(features(example))

    @torch.no_grad()
    def validation():
        return sum(loss(example).item() for example in cached["validation"]) / len(cached["validation"])

    before = validation()
    print(f"Validation before: {before:.6f}", flush=True)
    best_score = before
    best = None
    for epoch in range(args.epochs):
        for example in cached["train"]:
            optimizer.zero_grad(set_to_none=True)
            value = loss(example)
            if not torch.isfinite(value):
                raise ValueError("Training loss is non-finite")
            value.backward()
            torch.nn.utils.clip_grad_norm_(head.parameters(), 1.0)
            optimizer.step()
        score = validation()
        print(f"Epoch {epoch + 1} validation: {score:.6f}", flush=True)
        if score < best_score:
            best_score = score
            best = {name: tensor.detach().cpu().clone().contiguous() for name, tensor in head.state_dict().items()}
    if best is None:
        raise ValueError("Validation did not improve. No adapted checkpoint saved.")
    metadata = {"task": args.task, "base": "chatterbox-ml-v2",
                "validation_before": str(before), "validation_after": str(best_score)}
    with args.output.open("xb") as stream:
        stream.write(save(best, metadata=metadata))
    print(f"Saved checkpoint with validation loss {best_score:.6f}", flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--task", choices=["narration", "singing"], required=True)
    parser.add_argument("--validate-only", action="store_true")
    parser.add_argument("--model", type=Path)
    parser.add_argument("--reference", type=Path)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--device", choices=["cpu", "cuda"], default="cpu")
    parser.add_argument("--epochs", type=int, default=3)
    parser.add_argument("--learning-rate", type=float, default=1e-5)
    args = parser.parse_args()
    try:
        splits = dataset(args.manifest, args.task)
        print(f"{args.task}: {len(splits['train'])} train, {len(splits['validation'])} validation", flush=True)
        if not args.validate_only:
            if not (args.model and args.reference and args.output and args.epochs > 0
                    and 0 < args.learning_rate < 1) or args.output.exists():
                parser.error("supply a model, reference, new output, and valid training settings")
            train(args, splits)
    except (KeyError, OSError, ValueError, wave.Error) as error:
        parser.exit(1, f"{error}\n")


if __name__ == "__main__":
    main()
