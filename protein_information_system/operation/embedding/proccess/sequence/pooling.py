"""Residue masks for protein models with one token per input residue."""

import torch


def residue_mask(tokenizer, inputs, spans):
    """Locate each tokenized prefix and residue span, excluding all other tokens.

    ``spans`` contains (control prefix, tokenization input, residue count).
    Fail rather than silently use an incorrect mask if tokenization changes.
    """
    mask = torch.zeros_like(inputs["attention_mask"])
    for row, (prefix, residues, count) in enumerate(spans):
        if not count:
            raise ValueError("Cannot pool a sequence with no residues")
        prefix_ids = tokenizer.encode(prefix, add_special_tokens=False) if prefix else []
        residue_ids = tokenizer.encode(residues, add_special_tokens=False)
        if len(residue_ids) != count:
            raise ValueError("Tokenizer must produce exactly one token per residue")
        content = prefix_ids + residue_ids
        positions = inputs["attention_mask"][row].nonzero(as_tuple=True)[0]
        ids = inputs["input_ids"][row, positions].tolist()
        offsets = [i for i in range(len(ids) - len(content) + 1)
                   if ids[i:i + len(content)] == content]
        if len(offsets) != 1:
            raise ValueError("Could not identify a unique residue span")
        start = offsets[0] + len(prefix_ids)
        mask[row, positions[start:start + count]] = 1
    return mask
