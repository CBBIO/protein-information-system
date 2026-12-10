"""Exercise each backend with distinct residue and special-token values."""

import re
from types import SimpleNamespace

import pytest
import torch

from protein_information_system.operation.embedding.proccess.sequence import ankh3, esm, t5
from protein_information_system.operation.embedding.proccess.sequence.pooling import residue_mask


class Batch(dict):
    __getattr__ = dict.__getitem__

    def to(self, device):
        return Batch({key: value.to(device) for key, value in self.items()})


class Tokenizer:
    def __init__(self, bos=False):
        self.bos = bos

    def encode(self, text, add_special_tokens=False):
        special = {"<AA2fold>": 80, "<fold2AA>": 81, "[NLU]": 82}
        parts = re.findall(r"<AA2fold>|<fold2AA>|\[NLU\]|[A-Za-z]", text)
        return [special[p] if p in special else ord(p.upper()) - 64 for p in parts]

    def batch_encode_plus(self, texts, **kwargs):
        rows = [([90] if self.bos else []) + self.encode(text) + [91] for text in texts]
        width = max(map(len, rows))
        return Batch(input_ids=torch.tensor([r + [0] * (width - len(r)) for r in rows]),
                     attention_mask=torch.tensor([[1] * len(r) + [0] * (width - len(r)) for r in rows]))

    def __call__(self, text, **kwargs):
        return self.batch_encode_plus([text], **kwargs)


class Model:
    def __init__(self, name):
        self.name_or_path = name

    def to(self, device):
        return self

    def __call__(self, input_ids, attention_mask):
        values = input_ids.float().unsqueeze(-1)
        return SimpleNamespace(hidden_states=(values + 10, values))


@pytest.mark.parametrize("module,name,bos", [
    (esm, "esm", True), (t5, "prot_t5", False),
    (t5, "ProstT5", False), (ankh3, "ankh", False),
])
def test_backends_pool_only_residues(module, name, bos):
    sequences = [{"sequence_id": 1, "sequence": "ACD"},
                 {"sequence_id": 2, "sequence": "A"}]
    result = module.embedding_task(sequences, Model(name), Tokenizer(bos), "cpu",
                                   batch_size=2, layer_index_list=[0, 1])
    by_key = {(record["sequence_id"], record["layer_index"]): record["embedding"][0]
              for record in result}
    assert by_key == pytest.approx({(1, 0): 8 / 3, (2, 0): 1,
                                    (1, 1): 38 / 3, (2, 1): 11})


@pytest.mark.parametrize("text,residues,count,message", [
    ("", "", 0, "no residues"),
    ("AC", "AC", 3, "one token per residue"),
    ("AD", "AC", 2, "unique residue span"),
    ("ACAC", "AC", 2, "unique residue span"),
])
def test_mask_rejects_unexpected_tokenization(text, residues, count, message):
    tokenizer = Tokenizer()
    batch = tokenizer.batch_encode_plus([text])
    with pytest.raises(ValueError, match=message):
        residue_mask(tokenizer, batch, [("", residues, count)])


def test_esm_mask_preserves_last_residue_with_padding():
    mask = torch.tensor([[1, 1, 1, 1, 1], [1, 1, 1, 0, 0]])
    assert esm._zero_special_tokens_inplace(mask).tolist() == [[0, 1, 1, 1, 0], [0, 1, 0, 0, 0]]
