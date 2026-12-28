import json
from pathlib import Path
import sys
import tempfile
import unittest
from subprocess import run


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/validate_world_activation_transaction.py"
CONTRACT = Path("spec/minecraft-world-activation-transaction-v1.json")


class WorldActivationTransactionTests(unittest.TestCase):
    def setUp(self):
        self.contract = json.loads((ROOT / CONTRACT).read_text(encoding="utf-8"))
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        (self.root / CONTRACT.parent).mkdir()

    def check_contract(self, exit_code, message):
        self.check_raw_contract(json.dumps(self.contract), exit_code, message)

    def check_raw_contract(self, body, exit_code, message):
        (self.root / CONTRACT).write_text(body, encoding="utf-8")
        result = run([sys.executable, "-B", str(SCRIPT)], cwd=self.root, capture_output=True, text=True)
        self.assertEqual(result.returncode, exit_code, result.stdout + result.stderr)
        self.assertIn(message, result.stdout)

    def test_contract_identity_and_adapter(self):
        for section, key, message in (
            (self.contract, "schema", "world activation schema"),
            (self.contract, "authority", "world activation authority"),
            (self.contract["transport_boundary"], "quiesce_resume_adapter", "must be external"),
        ):
            original = section.pop(key)
            with self.subTest(key=key, missing=True):
                self.check_contract(1, message)
            for value in ("other", None, True):
                with self.subTest(key=key, value=value):
                    section[key] = value
                    self.check_contract(1, message)
            section[key] = original

    def test_published_contract(self):
        self.check_contract(0, "PASS world activation transaction contract")

    def test_activation_requires_staging_then_hash_verification(self):
        for preconditions in (None, [], ["candidate_staged"], ["candidate_hash_verified", "candidate_staged"]):
            with self.subTest(preconditions=preconditions):
                self.contract["preconditions"] = preconditions
                self.check_contract(1, "staged and its hash verified in order")

    def test_each_policy_requires_its_defined_action(self):
        policy = self.contract["failure_policy"]
        for phase, expected in list(policy.items()):
            for action in (None, "", "leave_world_in_unknown_state"):
                with self.subTest(phase=phase, action=action):
                    policy[phase] = action
                    self.check_contract(1, f"invalid failure policy {phase}")
            del policy[phase]
            self.check_contract(1, f"missing failure policy {phase}")
            policy[phase] = expected

    def test_strict_json_rejects_ambiguous_values(self):
        self.check_raw_contract('{"preconditions":[],"preconditions":[]}', 1, "duplicate JSON key detected")
        self.check_raw_contract('{"failure_policy": NaN}', 1, "non-standard JSON constant rejected")

    def test_existing_boundary_checks(self):
        boundary = self.contract["transport_boundary"]
        boundary["docker_socket"] = True
        self.check_contract(1, "authority leak")
        boundary["docker_socket"] = False
        self.contract["ordered_steps"][1:3] = reversed(self.contract["ordered_steps"][1:3])
        self.check_contract(1, "unsafe transaction ordering")
        self.contract["ordered_steps"][1:3] = reversed(self.contract["ordered_steps"][1:3])
        self.contract["receipt_required"].remove("candidate_hash")
        self.check_contract(1, "missing receipt field candidate_hash")


if __name__ == "__main__":
    unittest.main()
