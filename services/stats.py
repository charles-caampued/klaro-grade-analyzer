"""Class statistics from the stored grades."""
import statistics

GRADE_STEPS = (1.00, 1.25, 1.50, 1.75, 2.00, 2.25, 2.50, 2.75, 3.00, 5.00)


def population_stdev(values):
    """sqrt(sum((x - mean) ** 2) / n), written out so the formula is visible."""
    if len(values) < 2:
        return 0.0
    mean = sum(values) / len(values)
    variance = sum((x - mean) ** 2 for x in values) / len(values)
    return variance ** 0.5


def histogram_bins(values, width=10):
    """Counts computed grades per 10-point band using // (e.g. 87 // 10 * 10 = 80)."""
    bins = {}
    for value in values:
        start = min(int(value) // width * width, 100 - width)
        bins[start] = bins.get(start, 0) + 1
    return dict(sorted(bins.items()))


def summarize(grade_rows):
    initials = [float(r["initial"]) for r in grade_rows]
    transmuted = [float(r["transmuted"]) for r in grade_rows]
    count = len(initials)
    distribution = {f"{step:.2f}": 0 for step in GRADE_STEPS}
    for value in transmuted:
        key = f"{value:.2f}"
        if key in distribution:
            distribution[key] += 1
    if count == 0:
        return {"count": 0, "mean": None, "median": None, "stdev": None, "highest": None,
                "lowest": None, "passed": 0, "failed": 0, "pass_rate": None,
                "distribution": distribution}
    passed = sum(1 for r in grade_rows if r["remarks"] == "PASSED")
    return {
        "count": count,
        "mean": round(statistics.mean(initials), 2),
        "median": round(statistics.median(initials), 2),
        "stdev": round(population_stdev(initials), 2),
        "highest": round(max(initials), 2),
        "lowest": round(min(initials), 2),
        "passed": passed,
        "failed": count - passed,
        "pass_rate": round(passed / count * 100, 1),
        "distribution": distribution,
        "bands": {f"{start}-{start + 9 if start < 90 else 100}": n for start, n in histogram_bins(initials).items()},
    }
