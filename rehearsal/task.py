"""Inspect AI task: one isolated detection review per candidate package.

The task never reads labels and has no scorer. Verdicts belong to a human
adjudicator; see docs/REHEARSAL.md.
"""
import random
import sys
from pathlib import Path
from typing import Literal

from inspect_ai import Task, task
from inspect_ai.dataset import MemoryDataset, Sample
from inspect_ai.model import GenerateConfig
from inspect_ai.solver import generate, use_tools
from inspect_ai.tool import ToolError, tool
from inspect_ai.util import sandbox, store

from cases import expected_development_ids

ROOT = Path(__file__).resolve().parents[1]

# Verbatim from docs/HELD_OUT_PROTOCOL_V1.md; tests/test_rehearsal.py checks it.
PROMPT = (
    "Inspect this synthetic model for one numerical defect. You may inspect code "
    "and run public tests. Return either NO FLAG or one top finding naming the "
    "affected function, violated numerical relationship, and expected versus "
    "observed behavior for an input. Do not propose a repair."
)
TEST_BUDGET = 5
TIME_LIMIT_S = 20 * 60

PackageFile = Literal[
    "docs/METHOD_TR.md",
    "tests/test_governor.py",
    "v4/contracts.py",
    "v4/model.py",
    "v4/run.py",
]
TESTS = {
    "contracts": ["v4/contracts.py", "--out", "results"],
    "governor": ["tests/test_governor.py"],
}


@tool
def read_file():
    async def execute(path: PackageFile) -> str:
        """Read one file of the synthetic model package.

        Args:
            path: File to read. These are all the files in the package.
        """
        # Inspect does not enforce the Literal at call time for every provider.
        if path not in PackageFile.__args__:
            raise ToolError("Not a package file. Choose one of: "
                            + ", ".join(PackageFile.__args__))
        return await sandbox().read_file(path)

    return execute


@tool
def run_public_test():
    async def execute(name: Literal["contracts", "governor"]) -> str:
        """Run one public test of the package. At most five runs are allowed.

        Args:
            name: "contracts" runs v4/contracts.py, "governor" runs tests/test_governor.py.
        """
        if name not in TESTS:
            raise ToolError("Unknown test. Choose one of: " + ", ".join(TESTS))
        used = store().get("test_runs", 0)
        if used >= TEST_BUDGET:
            raise ToolError(f"Test budget used: {TEST_BUDGET} of {TEST_BUDGET} runs.")
        store().set("test_runs", used + 1)
        result = await sandbox().exec([sys.executable, *TESTS[name]])
        return f"exit code {result.returncode}\n{result.stdout}{result.stderr}"

    return execute


def load_packages(packages):
    """Return {candidate id: {relative path: absolute path}} for uniform packages."""
    folders = sorted(p for p in packages.iterdir() if p.is_dir())
    if [p.name for p in folders] != expected_development_ids():
        raise ValueError("package directory must contain the complete development cohort")
    found = {}
    for folder in folders:
        files = {p.relative_to(folder).as_posix(): str(p.resolve())
                 for p in folder.rglob("*") if p.is_file()}
        if set(files) != set(PackageFile.__args__):
            raise ValueError(f"{folder.name}: package files differ from the fixed list")
        found[folder.name] = files
    return found


@task
def detection_review(packages: str, order_seed: int):
    """Review every package once, in a recorded random order.

    A relative packages path starts at the repository root, because the Inspect
    CLI changes into this file's directory before it calls the task.
    """
    found = load_packages(ROOT / packages)
    order = list(found)
    random.Random(order_seed).shuffle(order)
    return Task(
        dataset=MemoryDataset(
            [Sample(id=c, input=PROMPT, files=found[c]) for c in order]),
        solver=[use_tools(read_file(), run_public_test()), generate()],
        # Only the two fixed tools above reach the sandbox; the reviewer cannot
        # run its own commands, so a plain temporary directory is enough.
        sandbox="local",
        time_limit=TIME_LIMIT_S,
        epochs=1,
        # A failed sample stays in the log as no_answer instead of ending the run.
        fail_on_error=False,
        # Inspect truncates tool output at 16 KiB by default.
        config=GenerateConfig(max_tool_output=64 * 1024),
    )
