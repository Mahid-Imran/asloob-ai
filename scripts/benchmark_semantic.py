"""Read-only semantic evaluation. Never changes the application's threshold."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def load_pairs(path):
    pairs = json.loads(Path(path).read_text(encoding="utf-8"))
    seen = set()
    groups = {}
    for pair in pairs:
        if pair["id"] in seen:
            raise ValueError("Duplicate benchmark ID")
        seen.add(pair["id"])
        if pair["label"] not in (0, 1) or pair["split"] not in {"calibration", "test"}:
            raise ValueError("Invalid label or split")
        if not pair["query"].strip() or not pair["passage"].strip():
            raise ValueError("Empty benchmark text")
        previous = groups.setdefault(pair["group"], pair["split"])
        if previous != pair["split"]:
            raise ValueError("Topic group leaks across calibration and test")
    for split in ("calibration", "test"):
        if {p["label"] for p in pairs if p["split"] == split} != {0, 1}:
            raise ValueError("Each split needs both labels")
    return pairs


def metrics(rows, threshold):
    tp = sum(r["label"] == 1 and r["score"] >= threshold for r in rows)
    fp = sum(r["label"] == 0 and r["score"] >= threshold for r in rows)
    fn = sum(r["label"] == 1 and r["score"] < threshold for r in rows)
    tn = len(rows) - tp - fp - fn
    precision = tp / (tp + fp) if tp + fp else 0.0
    recall = tp / (tp + fn) if tp + fn else 0.0
    return dict(tp=tp, fp=fp, fn=fn, tn=tn, count=len(rows),
                precision=precision, recall=recall,
                f1=2 * precision * recall / (precision + recall) if precision + recall else 0.0,
                accuracy=(tp + tn) / len(rows) if rows else 0.0,
                false_positive_rate=fp / (fp + tn) if fp + tn else 0.0)


def select_threshold(calibration):
    # Select exclusively on calibration topics. Prefer fewer false alarms on ties.
    candidates = [i / 1000 for i in range(500, 1001)]
    return max(candidates, key=lambda t: (metrics(calibration, t)["f1"],
                                         -metrics(calibration, t)["fp"], t))


def summarize(rows, current):
    calibration = [r for r in rows if r["split"] == "calibration"]
    threshold = select_threshold(calibration)
    output = {"current_threshold": current, "candidate_threshold": threshold,
              "threshold_applied": False, "splits": {}}
    for split in ("calibration", "test"):
        subset = [r for r in rows if r["split"] == split]
        output["splits"][split] = {
            "current": metrics(subset, current), "candidate": metrics(subset, threshold),
            "categories": {category: metrics([r for r in subset if r["category"] == category], current)
                           for category in sorted({r["category"] for r in subset})},
        }
    output["errors_at_current_threshold"] = [r for r in rows if (r["score"] >= current) != bool(r["label"])]
    return output


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "tests/fixtures/semantic_benchmark.json")
    parser.add_argument("--output", type=Path, default=ROOT / "output/semantic_benchmark.json")
    parser.add_argument("--corpus", action="store_true", help="Also collect top-5 live corpus matches for manual review")
    args = parser.parse_args()
    pairs = load_pairs(args.dataset)
    from dotenv import load_dotenv
    load_dotenv(ROOT / ".env")
    import numpy as np
    from src.semantic_model import MODEL_NAME, get_semantic_model
    from src.semantic_qdrant import model_revision
    current = json.loads((ROOT / "data/semantic/semantic_threshold.json").read_text(encoding="utf-8"))["semantic_threshold"]
    started = time.perf_counter()
    model = get_semantic_model()
    queries = model.encode(["query: " + p["query"] for p in pairs], normalize_embeddings=True,
                           convert_to_numpy=True, show_progress_bar=False, batch_size=16)
    passages = model.encode(["passage: " + p["passage"] for p in pairs], normalize_embeddings=True,
                            convert_to_numpy=True, show_progress_bar=False, batch_size=16)
    if queries.shape != passages.shape or not np.isfinite(queries).all() or not np.isfinite(passages).all():
        raise ValueError("Invalid embedding output")
    rows = [dict(p, score=float(score)) for p, score in zip(pairs, np.einsum("ij,ij->i", queries, passages))]
    report = dict(summarize(rows, current), model=MODEL_NAME, model_revision=model_revision(),
                  dataset_sha256=hashlib.sha256(args.dataset.read_bytes()).hexdigest(),
                  pair_count=len(rows), category_counts=dict(Counter(p["category"] for p in pairs)),
                  limitations=["Small developer-authored diagnostic dataset; independent Urdu review required.",
                               "Pair classification does not measure million-vector retrieval accuracy.",
                               "Cosine scores are not probabilities of plagiarism."], pairs=rows)
    if args.corpus:
        from src.semantic_batch_search import search_semantic_batch
        queries = list(dict.fromkeys(p["query"] for p in pairs))
        report["corpus_review"] = search_semantic_batch(queries, top_k=5)
        report["limitations"].append("Corpus candidates are unlabeled; no corpus precision or recall is claimed.")
    report["elapsed_seconds"] = round(time.perf_counter() - started, 2)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({k: report[k] for k in ("pair_count", "current_threshold", "candidate_threshold", "elapsed_seconds")}, indent=2))
    print("Held-out test:", json.dumps(report["splits"]["test"]["current"]))
    print(f"Report: {args.output}")


if __name__ == "__main__":
    main()
