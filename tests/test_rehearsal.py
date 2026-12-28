"""Check the Inspect AI rehearsal harness with a scripted model; no API calls."""
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "rehearsal"))

from inspect_ai import eval as inspect_eval
from inspect_ai.log import read_eval_log
from inspect_ai.model import ChatMessageTool, ModelOutput, ModelUsage, get_model

import cases
import freeze
import task

FINDING = "Model.observe: scripted finding for the harness test"


def failed_contracts(package):
    """Names of failing contracts, plus 'governor' if that test fails."""
    with tempfile.TemporaryDirectory() as out:
        subprocess.run([sys.executable, package / "v4/contracts.py", "--out", out],
                       capture_output=True)
        with (Path(out) / "validation.csv").open(newline="") as stream:
            failed = {r["test"] for r in csv.DictReader(stream) if r["pass_"] != "True"}
    governor = subprocess.run([sys.executable, package / "tests/test_governor.py"],
                              capture_output=True)
    return failed | ({"governor"} if governor.returncode else set())


def scripted(messages, tools, tool_choice, config):
    """Fixed usage keeps the run offline; Inspect would otherwise fetch a tokenizer."""
    output = script(messages)
    output.usage = ModelUsage(input_tokens=1, output_tokens=1, total_tokens=2)
    return output


def script(messages):
    """Read the model, try seven test runs and a forbidden path, then answer."""
    results = [m for m in messages if isinstance(m, ChatMessageTool)]
    step = len(results)
    call = lambda name, args: ModelOutput.for_tool_call("mockllm", name, args)
    if step == 0:
        return call("read_file", {"path": "v4/model.py"})
    if step == 1:
        return call("read_file", {"path": "../labels.json"})
    if step < 9:
        return call("run_public_test", {"name": "governor"})
    assert results[0].text.endswith("return abs(complex(*s.x)-d['V'])\n"), "source truncated"
    assert results[1].error is not None, "path outside the package was readable"
    assert [r.error is None for r in results[2:]] == [True] * 5 + [False] * 2
    flagged = results[2].text.startswith("exit code 1")
    return ModelOutput.from_content("mockllm", FINDING if flagged else "NO FLAG")


def rejects(function, error=ValueError, message=None):
    try:
        function()
    except error as exc:
        assert message is None or message in str(exc), str(exc)
        return
    raise AssertionError("invalid input was accepted")


def main():
    protocol = (ROOT / "docs/HELD_OUT_PROTOCOL_V1.md").read_text(encoding="utf-8")
    assert f"\n> {task.PROMPT}\n" in protocol, "prompt differs from the protocol"
    assert set(task.PackageFile.__args__) == set(cases.PACKAGE_FILES)

    assert freeze.suggest("**NO FLAG**", None) == "no_flag"
    assert freeze.suggest("NO FLAG, but kg looks wrong", None) == "needs_adjudication"
    assert freeze.suggest("NO FLAG", "time") == "no_answer"
    assert freeze.suggest(" ", None) == "no_answer"

    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "rehearsal"
        labels = cases.build(out)
        rejects(lambda: cases.build(out), FileExistsError)
        packages = out / "packages"

        # Preflight must fail before Inspect or a model runs, even at the right count.
        candidate = packages / next(iter(labels))
        parked = out / "parked"
        candidate.rename(parked)
        rejects(lambda: task.detection_review(str(packages), 7))  # missing one of six
        renamed = packages / "unexpected-id"
        parked.rename(renamed)
        rejects(lambda: task.detection_review(str(packages), 7))  # six, but wrong IDs
        renamed.rename(candidate)

        # Same six IDs and paths, but the model bytes of a matched pair are reversed.
        pair = labels[next(iter(labels))]["pair_id"]
        mutant = packages / next(c for c, l in labels.items()
                                 if l["pair_id"] == pair and l["kind"] == "mutant") / "v4/model.py"
        control = packages / next(c for c, l in labels.items()
                                  if l["pair_id"] == pair and l["kind"] == "control") / "v4/model.py"
        mutant_bytes, control_bytes = mutant.read_bytes(), control.read_bytes()
        assert mutant_bytes != control_bytes
        mutant.write_bytes(control_bytes)
        control.write_bytes(mutant_bytes)
        rejects(lambda: task.detection_review(str(packages), 7),
                message="package bytes differ for v4/model.py")
        mutant.write_bytes(mutant_bytes)
        control.write_bytes(control_bytes)

        # A single changed byte in a public test must also fail before any model call.
        test_path = candidate / "tests/test_governor.py"
        test_bytes = test_path.read_bytes()
        changed = test_bytes[:-1] + bytes([test_bytes[-1] ^ 1])
        assert len(changed) == len(test_bytes) and changed != test_bytes
        test_path.write_bytes(changed)
        rejects(lambda: task.detection_review(str(packages), 7),
                message="package bytes differ for tests/test_governor.py")
        test_path.write_bytes(test_bytes)

        review = task.detection_review(str(packages), 7)
        assert len(review.dataset) == 6 and {s.id for s in review.dataset} == set(labels)

        # Mutants reproduce the detectors on record; controls change nothing.
        with (ROOT / "examples/targeted_mutation_matrix.csv").open(newline="") as stream:
            recorded = {"DEV-" + r["id"]: set(r["detectors"].split("|"))
                        for r in csv.DictReader(stream)}
        recorded["DEV-KG"] = {"governor"}
        for candidate, label in labels.items():
            expected = recorded[label["pair_id"]] if label["kind"] == "mutant" else set()
            actual = failed_contracts(packages / candidate)
            assert actual == expected, (label, actual)

        # contracts.py above left bytecode behind, which a package must not hold.
        rejects(lambda: task.load_packages(packages))
        for cache in packages.rglob("__pycache__"):
            for file in cache.iterdir():
                file.unlink()
            cache.rmdir()

        logs = Path(tmp) / "logs"
        [log] = inspect_eval(
            task.detection_review(str(packages), 7),
            model=get_model("mockllm/model", custom_outputs=scripted),
            log_dir=str(logs), display="none")
        assert log.status == "success", log.error
        errors = [s.error.message for s in log.samples if s.error]
        assert not errors, errors
        assert log.results is None or not log.results.scores, "the task must not score"
        text = log.model_dump_json()
        assert "DEV-" not in text and "labels.json" in text, "label leaked into the log"

        # Even a complete log cannot freeze against an altered package directory.
        frozen = out / "responses.json"
        test_path.write_bytes(changed)
        rejects(lambda: freeze.freeze(log.location, packages, frozen),
                message="package bytes differ for tests/test_governor.py")
        assert not frozen.exists()
        test_path.write_bytes(test_bytes)
        freeze.freeze(log.location, packages, frozen)
        rejects(lambda: freeze.freeze(log.location, packages, frozen), FileExistsError)
        by_id = {r["candidate"]: r for r in json.loads(frozen.read_text())["responses"]}
        assert set(by_id) == set(labels)
        for candidate, label in labels.items():
            governor_mutant = label["pair_id"] == "DEV-KG" and label["kind"] == "mutant"
            want = "needs_adjudication" if governor_mutant else "no_flag"
            assert by_id[candidate]["suggested"] == want
            assert by_id[candidate]["test_runs"] == 5

        # A run that misses a candidate cannot be frozen.
        partial = Path(tmp) / "partial"
        [short] = inspect_eval(
            task.detection_review(str(packages), 7), limit=1,
            model=get_model("mockllm/model", custom_outputs=scripted, memoize=False),
            log_dir=str(partial), display="none")
        rejects(lambda: freeze.freeze(short.location, packages, out / "short.json"))
        assert read_eval_log(short.location).samples[0].output.completion

        # Missing from both the directory and the log must still be rejected.
        keep = str(short.samples[0].id)
        removed = out / "removed"
        removed.mkdir()
        for folder in list(packages.iterdir()):
            if folder.name != keep:
                folder.rename(removed / folder.name)
        missing = out / "missing.json"
        rejects(lambda: freeze.freeze(short.location, packages, missing))
        assert not missing.exists()

    print("PASS: rehearsal packages, tool limits, label isolation and freezing")


if __name__ == "__main__":
    main()
