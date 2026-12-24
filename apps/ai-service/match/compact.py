"""Quantized inference for the same multilingual MiniLM on small CPU hosts."""

from pathlib import Path

import numpy as np


class CompactEncoder:
    def __init__(self, directory):
        import onnxruntime as ort
        from sentencepiece import SentencePieceProcessor

        path = Path(directory)
        self.tokenizer = SentencePieceProcessor(model_file=str(path / "tokenizer.model"))
        options = ort.SessionOptions()
        options.intra_op_num_threads = 1
        options.inter_op_num_threads = 1
        options.enable_cpu_mem_arena = False
        options.enable_mem_pattern = False
        options.add_session_config_entry("session.disable_prepacking", "1")
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        self.session = ort.InferenceSession(
            str(path / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def encode(self, texts):
        vectors = []
        # Single-item inputs have no padding. Mean pool the attended tokens.
        for text in texts:
            ids = np.asarray([[0, *self.tokenizer.encode(text)[:126], 2]], dtype=np.int64)
            inputs = {
                "input_ids": ids,
                "attention_mask": np.ones_like(ids),
                "token_type_ids": np.zeros_like(ids),
            }
            hidden = self.session.run(["last_hidden_state"], inputs)[0][0]
            vector = hidden.mean(axis=0)
            vectors.append(vector / max(np.linalg.norm(vector), 1e-12))
        return vectors
