#!/usr/bin/env python3
import argparse
import os
import sys


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import lib_llm_ext
from src.vsa_hslr import (
    cosine,
    default_landmarks,
    overlap_ratio,
    project_hslr,
    semantic_landmarks,
)


CONCEPTS = [
    ("biological evolution", "biology"),
    ("natural selection", "biology"),
    ("mutation", "biology"),
    ("thermodynamic entropy", "physics"),
    ("resonance", "physics"),
    ("phase transition", "physics"),
    ("harmonic progression", "music"),
    ("rhythm", "music"),
    ("improvisation", "music"),
    ("market equilibrium", "economics"),
    ("supply demand", "economics"),
    ("speculation", "economics"),
]

CROSS_DOMAIN_PAIRS = [
    ("biological evolution", "thermodynamic entropy"),
    ("natural selection", "market equilibrium"),
    ("mutation", "phase transition"),
    ("harmonic progression", "resonance"),
    ("rhythm", "supply demand"),
    ("improvisation", "speculation"),
]


def _embed(text):
    return lib_llm_ext.useLocalEmbedding(text)


def _build_landmarks(dim, semantic):
    if semantic:
        return semantic_landmarks(
            embed_text_fn=_embed,
            dim=dim,
            prompt_template="concept: {label}; type: {type}",
        )
    return default_landmarks(dim)


def main():
    parser = argparse.ArgumentParser(
        description="Cross-domain H-SLR analogy experiment with real text embeddings."
    )
    parser.add_argument(
        "--semantic-landmarks",
        action="store_true",
        help="Embed landmark prompts in the same semantic space instead of random symbolic landmarks.",
    )
    args = parser.parse_args()

    lib_llm_ext.initLocalEmbedding()
    dim = len(_embed("sanity-check"))
    landmarks = _build_landmarks(dim, args.semantic_landmarks)

    results = {}
    for concept, domain in CONCEPTS:
        entry = project_hslr(_embed(concept), landmarks)
        results[concept] = entry
        print(
            f"{concept} [{domain}] dominant={entry['dominant_landmarks']} entropy={entry['entropy']:.3f}"
        )

    print("CROSS-DOMAIN ANALOGIES:")
    cosines = []
    for left, right in CROSS_DOMAIN_PAIRS:
        overlap = overlap_ratio(
            results[left]["dominant_landmarks"], results[right]["dominant_landmarks"]
        )
        cos = cosine(results[left]["hslr_vector"], results[right]["hslr_vector"])
        cosines.append(cos)
        print(f"{left} vs {right}: overlap={overlap:.3f} cosine={cos:.3f}")

    if cosines:
        print(
            "COSINE RANGE:",
            f"min={min(cosines):.3f}",
            f"max={max(cosines):.3f}",
            f"spread={(max(cosines) - min(cosines)):.3f}",
        )


if __name__ == "__main__":
    main()
