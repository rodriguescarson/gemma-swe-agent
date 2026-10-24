"""v12_e4b = v12 with ONE change, the declared model gemma-4-31b-it-qat-w4a16-ct -> gemma-4-e4b-it-qat-w4a16-ct: the E4B change
that 'sub24 result' (GAPS) makes worth a slot. Against the small-model base v12b_e4b (hidden 0.06) it differs only in
configs/sampling.yaml, which is v12's block: the model card's sampling for every Gemma 4 size (temperature 1.0, top_p 0.95,
top_k 64) plus v12's seed 42. v12 and v12b differ in exactly that file, and the pair has been read hidden on the 31B (v12 0.15
and 0.13, v12b 0.17), so v12_e4b completes a 2x2 of model x sampling block. Pinned before any v12_e4b row exists."""
import filecmp, os, subprocess, sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import swe_compat  # noqa: E402

V12 = ROOT / "submissions" / "v12"
V12B_E4B = ROOT / "submissions" / "v12b_e4b"
E4B = ROOT / "submissions" / "v12_e4b"
OLD, NEW = "gemma-4-31b-it-qat-w4a16-ct", "gemma-4-e4b-it-qat-w4a16-ct"


def all_files(d):
    return sorted(str(p.relative_to(d)) for p in d.rglob("*") if p.is_file())


def test_only_the_model_line_differs_from_v12():
    assert all_files(E4B) == all_files(V12)
    for rel in all_files(V12):
        assert filecmp.cmp(V12 / rel, E4B / rel, shallow=False) == (rel != "agent.yaml"), rel
        assert os.stat(V12 / rel).st_mode == os.stat(E4B / rel).st_mode, rel
    old = (V12 / "agent.yaml").read_text()
    assert old.count(OLD) == 1 and f"model: {OLD}\n" in old
    assert (E4B / "agent.yaml").read_text() == old.replace(f"model: {OLD}\n", f"model: {NEW}\n")


def test_only_the_sampling_block_differs_from_the_small_model_base():
    assert all_files(E4B) == all_files(V12B_E4B)
    for rel in all_files(V12B_E4B):
        assert filecmp.cmp(V12B_E4B / rel, E4B / rel, shallow=False) == (rel != "configs/sampling.yaml"), rel
    assert (E4B / "configs" / "sampling.yaml").read_bytes() == (V12 / "configs" / "sampling.yaml").read_bytes()


def test_the_declared_model_is_e4b_on_both_paths():
    assert swe_compat.declared_model(E4B) == NEW
    assert swe_compat.declared_model(E4B, force_new=True) == NEW


def test_the_sampling_is_the_cards_plus_v12s_seed_and_the_budgets_are_v12s():
    s = yaml.safe_load((E4B / "configs" / "sampling.yaml").read_text())
    assert s == {"temperature": 1.0, "top_p": 0.95, "top_k": 64, "max_output_tokens": 8192, "seed": 42,
                 "thinking_config": {"include_thoughts": True, "thinking_budget": 4096}}
    ev = yaml.safe_load((E4B / "eval_config.yaml").read_text())["evaluation"]
    assert ev == {"timeout_seconds": 180, "max_tool_calls": 40, "max_time_minutes": 5, "max_turns": 150}


def test_validator_passes_for_v12_e4b():
    r = subprocess.run([sys.executable, str(ROOT / "scripts" / "validate.py"), str(E4B)], capture_output=True, text=True,
                       timeout=180)
    assert r.returncode == 0 and f"OK model={NEW}" in r.stdout, r.stdout[-500:] + r.stderr[-1500:]
    for want in ("'temperature': 1.0", "'top_k': 64", "'seed': 42", "'thinking_budget': 4096"):
        assert want in r.stdout, (want, r.stdout[-800:])


def test_the_sub25_chain_refuses_without_the_owners_approval():
    """eval/arm_sub25_e4b.sh is prepared, not run: every Kaggle submission is Carson's call, so the chain exits before it
    touches the checkout, ships or submits unless CARSON_APPROVED_SUB25=yes (sub24's approval does not carry over)."""
    chain = ROOT / "eval" / "arm_sub25_e4b.sh"
    assert subprocess.run(["bash", "-n", str(chain)]).returncode == 0
    env = {k: v for k, v in os.environ.items() if not k.startswith("CARSON_APPROVED_")}
    for extra in ({}, {"CARSON_APPROVED_SUB24": "yes"}, {"CARSON_APPROVED_SUB25": "1"}, {"CARSON_APPROVED_SUB25": "YES"}):
        r = subprocess.run(["bash", str(chain)], capture_output=True, text=True, env={**env, **extra}, cwd=ROOT, timeout=30)
        assert r.returncode == 2 and "not approved" in r.stderr, (extra, r.stdout, r.stderr)
    src = chain.read_text()
    first = next(l for l in src.splitlines() if l.strip() and not l.startswith("#"))
    assert first.startswith('[ "${CARSON_APPROVED_SUB25:-}" = yes ]')   # the guard is the first command
    assert 'B=v12_e4b; SLUG=g4agent-v12-e4b; TAG="sub25:"' in src and "scripts/ship.sh" in src and "scripts/submit_at.sh" in src
    assert "^### v12_e4b pre-registration" in src
