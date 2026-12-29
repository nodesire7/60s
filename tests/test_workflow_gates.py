"""Evaluate actual workflow if expressions for the daily release matrix."""
import re
import json
import unittest
from pathlib import Path

WORKFLOW = (Path(__file__).resolve().parents[1] / ".github/workflows/60s.yml").read_text()

def gate(job, mode, publishable, exit_code, deploy_result="skipped", build_result="success", ref="refs/heads/main", repository="nodesire7/60s"):
    job_text = WORKFLOW.split("\n  "+job+":\n",1)[1]
    expression = re.search(r"^    if: (.+)$",job_text,re.M).group(1)
    values = {
        "needs.build.result":build_result,
        "needs.deploy.result":deploy_result,
        "needs.build.outputs.mode":mode,
        "needs.build.outputs.publishable":publishable,
        "needs.build.outputs.build_exit_code":exit_code,
        "github.repository":repository,
        "github.ref":ref,
    }
    # Translate only the small, known Actions expression grammar used here.
    expression = re.sub(r"fromJSON\('([^']+)'\)",lambda m:repr(json.loads(m[1])),expression)
    for k,v in sorted(values.items(),key=lambda kv:-len(kv[0])):
        expression=expression.replace(k,repr(v))
    expression=expression.replace("&&"," and ").replace("||"," or ").replace("always()","True")
    return bool(eval(expression, {"__builtins__":{}},{"contains":lambda a,b:b in a}))

class WorkflowTests(unittest.TestCase):
    def test_fresh_autobuild_deploys_and_verifies(self):
        self.assertTrue(gate("deploy","auto","false","0"))
        self.assertTrue(gate("verify","auto","false","0","success"))
    def test_fresh_forced_build_verifies(self):
        self.assertTrue(gate("verify","force","false","0","success"))
    def test_missing_daily_data_does_not_publish_or_verify_auto(self):
        self.assertFalse(gate("deploy","auto","false","3"))
        self.assertFalse(gate("verify","auto","false","3"))
    def test_current_release_verifies(self):
        self.assertTrue(gate("verify","auto","true","","success"))
    def test_manual_verification_and_purge(self):
        for mode in ("verify","purge","watchdog"):
            self.assertTrue(gate("verify",mode,"false",""))
    def test_failed_build_or_deploy_never_verifies(self):
        self.assertFalse(gate("verify","auto","false","0","failure"))
        self.assertFalse(gate("verify","auto","true","","success","failure"))
    def test_skip_maintenance_and_nonmain(self):
        for mode in ("skip","maintenance"):
            self.assertFalse(gate("verify",mode,"true","0","success"))
        self.assertFalse(gate("verify","auto","true","0","success",ref="refs/heads/review"))
        self.assertFalse(gate("deploy","auto","true","0",repository="other/repo"))

if __name__=="__main__":
    unittest.main()
