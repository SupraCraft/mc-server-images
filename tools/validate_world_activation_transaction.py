#!/usr/bin/env python3
"""Check the published v1 world activation transaction contract."""

from pathlib import Path
import sys

from validate_minecraft_hosting_stack import parse_strict_json


CONTRACT = Path("spec/minecraft-world-activation-transaction-v1.json")
PRECONDITIONS = ["candidate_staged", "candidate_hash_verified"]
STEPS = ["quiesce", "snapshot_current", "activate_candidate", "resume", "health_check"]
FAILURE_ACTIONS = {
    "before_activate_candidate": "leave_current_active",
    "after_activate_candidate_before_health": "restore_snapshot_then_resume",
    "health_check_failed": "quiesce_restore_snapshot_resume_recheck",
}
RECEIPT_FIELDS = (
    "transaction_id", "prior_release", "candidate_release", "prior_hash", "candidate_hash", "steps", "outcome",
)


def validate(contract):
    if not isinstance(contract, dict):
        return ["transaction contract must be an object"]

    errors = []
    if contract.get("schema") != "minecraft-world-activation-transaction/1":
        errors.append("expected world activation schema v1")
    if contract.get("authority") != "SupraCraft/mc-server-images#53":
        errors.append("unexpected world activation authority")
    if contract.get("preconditions") != PRECONDITIONS:
        errors.append("candidate must be staged and its hash verified in order before activation")
    if contract.get("ordered_steps") != STEPS:
        errors.append("unsafe transaction ordering")

    boundary = contract.get("transport_boundary")
    if not isinstance(boundary, dict) or any(
        boundary.get(field) is not False for field in ("docker_socket", "foundry_credentials", "game_semantics")
    ):
        errors.append("authority leak")

    if isinstance(boundary, dict) and boundary.get("quiesce_resume_adapter") != "external":
        errors.append("quiesce_resume_adapter must be external")

    policy = contract.get("failure_policy")
    if not isinstance(policy, dict):
        errors.append("failure policy must be an object")
    else:
        for phase, action in FAILURE_ACTIONS.items():
            if phase not in policy:
                errors.append(f"missing failure policy {phase}")
            elif policy[phase] != action:
                errors.append(f"invalid failure policy {phase}: expected {action}")

    fields = contract.get("receipt_required")
    if not isinstance(fields, list):
        errors.append("receipt_required must be a list")
    else:
        for field in RECEIPT_FIELDS:
            if field not in fields:
                errors.append(f"missing receipt field {field}")
    return errors


def main():
    try:
        contract = parse_strict_json(CONTRACT)
    except (OSError, ValueError) as error:
        print(f"FAIL unable to read transaction contract: {error}")
        return 1
    errors = validate(contract)
    if errors:
        print("\n".join(f"FAIL {error}" for error in errors))
        return 1
    print("PASS world activation transaction contract")
    return 0


if __name__ == "__main__":
    sys.exit(main())
