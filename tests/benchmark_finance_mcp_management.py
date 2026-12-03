"""Compare canonical 0.1.45 and candidate reports with the candidate MCP transport."""
import argparse
import json
import platform
from time import perf_counter

from benchmark_open_finance_adjusted import seed
from benchmark_open_finance_stage32_interleaved import compare
from benchmark_open_finance_stage3 import distribution
from test_mcp_management import ManagementTests
from verify_open_finance_stage31_equivalence import baseline_modules


def measure_mcp(months, density, samples):
    case = ManagementTests()
    try:
        case.setUp()
        _, scope, records, _ = seed(case.fixture, months, density)
        period = {key: scope[key] for key in ("start", "end", "currency")}
        wall = []
        preview = None
        for _ in range(samples):
            started = perf_counter()
            response = case.tool("get_adjusted_projection", {**period, "view": "full", "diagnostics": True})
            wall.append(perf_counter() - started)
            if preview is not None and response != preview:
                raise AssertionError("MCP projection changed between identical reads")
            preview = response
        return {"records": records, "wall_s": distribution(wall), "completed": len(wall)}
    finally:
        case.doCleanups()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline")
    parser.add_argument("--months", nargs="+", type=int, default=[1, 3, 12, 36])
    parser.add_argument("--densities", nargs="+", type=int, default=[250, 1000])
    parser.add_argument("--samples", type=int, default=5)
    args = parser.parse_args()
    baseline, _ = baseline_modules(args.baseline)
    for density in args.densities:
        for months in args.months:
            row = {"platform": platform.machine(), "months": months, "density": density}
            try:
                row.update(compare(baseline, months, density, args.samples, 0))
                row["mcp"] = measure_mcp(months, density, args.samples)
                row["status"] = "PASS"
            except Exception as error:
                row.update(status="PARTIAL", error_type=type(error).__name__, detail=str(error))
            print(json.dumps(row), flush=True)


if __name__ == "__main__":
    main()
