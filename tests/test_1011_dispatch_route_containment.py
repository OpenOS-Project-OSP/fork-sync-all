"""Regression checks for #1136 dispatch-route fail-closed containment.

These are source-order tests: they do not execute provider requests or prove
that every repository writer has been inventoried. They ensure the known FSA
API dispatch facades retain their early denial/plan-only exits before legacy
provider-write code.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def source(path: str) -> str:
    return (ROOT / path).read_text(encoding="utf-8")


def test_chain_flush_uses_the_shared_gate_before_any_writer_setup():
    text = source("fsa-api/core/adapters/chain/flush.sh")
    gate = 'uaa_1011_writer_gate "fsa.chain.flush.dispatch" "$DRY_RUN"'
    assert gate in text
    assert text.index(gate) < text.index("exit 0", text.index(gate))
    assert "fsa_api_post" not in text
    assert "urllib.request" not in text
    assert 'source "$REPO_ROOT/lib/fsa-adapter.sh"' not in text


def test_codebase_sync_denies_force_and_live_before_legacy_dispatch_body():
    text = source("fsa-api/core/adapters/codebase/sync.sh")
    force_denial = 'force codebase sync is disabled pending #1011 authorization'
    live_denial = 'live codebase sync denied: verified #1011 authorization is not integrated'
    assert force_denial in text
    assert live_denial in text
    assert text.index('if [[ "$FORCE" == "true" ]]') < text.index("python3 - << PYEOF")
    assert text.index('if [[ "$DRY_RUN" != "true" ]]') < text.index("python3 - << PYEOF")
    assert text.index('exit 0', text.index(live_denial)) < text.index("python3 - << PYEOF")
    # The legacy provider POST is intentionally retained but unreachable behind
    # the early fail-closed guard; accept either Python quote style.
    assert "method='POST'" in text or 'method="POST"' in text


def test_general_workflow_dispatch_returns_plan_only_before_provider_writers():
    text = source("fsa-api/core/adapters/workflows/run.sh")
    denial = "live workflow dispatch denied: verified #1011 authorization is not integrated"
    assert denial in text
    plan_exit = text.index("exit 0", text.index('"dispatch_performed": False'))
    assert plan_exit < text.index("# ── GitLab: trigger pipeline")
    assert plan_exit < text.index("# ── Gitea / Forgejo: dispatch workflow")
    assert plan_exit < text.index("# ── GitHub (default): existing implementation")
    assert "method='POST'" in text


def test_deployment_dispatch_returns_plan_only_before_provider_writers():
    text = source("fsa-api/core/adapters/deployments/dispatch.sh")
    denial = "live deployment dispatch denied: verified #1011 authorization is not integrated"
    assert denial in text
    plan_exit = text.index("exit 0", text.index('"dispatch_performed": False'))
    assert plan_exit < text.index("DEPLOYMENTS_FILE=")
    assert plan_exit < text.index("def do_request")
    assert 'method=' in text


def test_docs_dispatch_denies_before_any_provider_write():
    text = source("fsa-api/core/adapters/docs/dispatch.sh")
    denial = 'workflow dispatch is disabled until operation-bound #1011 authorization is enforced'
    assert denial in text
    denial_at = text.index(denial)
    assert text.index("exit 1", denial_at) < len(text)
    assert "fsa_api_post" not in text
    assert "urllib.request" not in text
