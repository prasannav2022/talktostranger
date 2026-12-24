"""Build-time download of the publisher's pinned quantized model and tokenizer."""

import json
from base64 import b64decode
from hashlib import sha256
from pathlib import Path
from urllib.request import urlopen

REPO = "https://huggingface.co/sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2"
REV = "e8f8c211226b894fcb81acc59f3b34ba3efd5f42"
FILES = {
    "tokenizer.json": (
        "tokenizer.json",
        "2c3387be76557bd40970cec13153b3bbf80407865484b209e655e5e4729076b8",
    ),
    "model.onnx": (
        "onnx/model_quint8_avx2.onnx",
        "98a01d88b7de996cdea58c32ca71208c09968d143798814b2ea09d3439dc334f",
    ),
}


def convert_tokenizer(directory):
    # Preserve the published Unigram vocabulary, IDs and normalization table.
    # Building the protobuf once avoids parsing the large JSON at cold start.
    from sentencepiece import sentencepiece_model_pb2 as sp

    original = json.loads((directory / "tokenizer.json").read_text(encoding="utf-8"))
    source = original["model"]
    model = sp.ModelProto()
    spec = model.trainer_spec
    spec.model_type = sp.TrainerSpec.UNIGRAM
    spec.vocab_size = len(source["vocab"])
    spec.bos_id, spec.pad_id, spec.eos_id, spec.unk_id = 0, 1, 2, source["unk_id"]
    model.normalizer_spec.precompiled_charsmap = b64decode(
        original["normalizer"]["precompiled_charsmap"]
    )
    for idx, (piece, score) in enumerate(source["vocab"]):
        item = model.pieces.add(piece=piece, score=score)
        if idx == spec.unk_id:
            item.type = sp.ModelProto.SentencePiece.UNKNOWN
        elif idx in {spec.bos_id, spec.pad_id, spec.eos_id}:
            item.type = sp.ModelProto.SentencePiece.CONTROL
    (directory / "tokenizer.model").write_bytes(model.SerializeToString())


def fetch(directory):
    directory.mkdir(exist_ok=True)
    for name, (remote, digest) in FILES.items():
        target = directory / name
        hasher = sha256()
        with (
            urlopen(f"{REPO}/resolve/{REV}/{remote}", timeout=120) as response,
            target.open("wb") as out,
        ):
            while chunk := response.read(1024 * 1024):
                hasher.update(chunk)
                out.write(chunk)
        if hasher.hexdigest() != digest:
            raise ValueError(f"Unexpected {name} checksum")
    convert_tokenizer(directory)


if __name__ == "__main__":
    fetch(Path("/opt/encoder"))
