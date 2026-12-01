"""Keep the main similarity percentage independent of semantic diagnostics."""


def exact_only_similarity(report):
    """Normalize new and saved reports without changing stored analysis evidence."""
    summary = report.get("summary")
    if not isinstance(summary, dict):
        return report
    exact_percentage = summary.get("exact_plagiarism_percentage")
    if exact_percentage is None:
        total_words = summary.get("total_words", 0)
        exact_percentage = summary.get("exact_words", 0) / total_words * 100 if total_words else 0.0
    return {
        **report,
        "summary": {
            **summary,
            "exact_plagiarism_percentage": round(exact_percentage, 2),
            "overall_plagiarism_percentage": round(exact_percentage, 2),
            "similarity_basis": "exact_matches_only",
        },
    }
