"""Exercise the real workflow shell blocks with fake external services."""
import os
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

WORKFLOW=(Path(__file__).resolve().parents[1]/".github/workflows/60s.yml").read_text()

def script(name):
    block=WORKFLOW.split(name,1)[1].split("\n      - ",1)[0]
    return re.search(r"run: \|\n(.*)",block,re.S).group(1)

@unittest.skipUnless(sys.platform.startswith("linux"), "Linux self-hosted workflow")
class MediaWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.d=Path(self.tmp.name)
        self.out=self.d/"outputs"
        # Simulated verifier consumes a list of status codes for each call.
        (self.d/"python3").write_text("""#!/bin/bash
set -eu
if [ "$1" = '-c' ]; then cat >/dev/null; exit 0; fi
echo "$*" >> "$RUNNER_TEMP/calls"
rc=$(head -n1 "$RUNNER_TEMP/returns")
sed -i '1d' "$RUNNER_TEMP/returns"
if [ "$rc" = 2 ]; then
  while [ "$#" -gt 0 ]; do
    if [ "$1" = --media-purge-list ]; then echo '{"files":["https://60s.gbtgame.me/60s.mp3"]}' > "$2"; fi
    shift
  done
fi
exit "$rc"
""")
        (self.d/"curl").write_text("""#!/bin/bash
echo "$*" >> "$RUNNER_TEMP/purges"
echo '{"success":true}'
""")
        for f in ("python3","curl"):(self.d/f).chmod(0o755)
        self.env=dict(os.environ,PATH=str(self.d)+":"+os.environ["PATH"],RUNNER_TEMP=str(self.d),
                      GITHUB_OUTPUT=str(self.out),CF_TOKEN="dummy",CF_ZONE="dummy")
    def tearDown(self):
        self.tmp.cleanup()
    def run_block(self,name,codes):
        (self.d/"returns").write_text("\n".join(map(str,codes))+"\n")
        return subprocess.run(["bash","-c",script(name)],env=self.env,capture_output=True,text=True)
    def test_freshness_skips_redeploy_only_when_media_pending(self):
        for rc,expected in [(0,"current=true"),(2,"current=true\nmedia_pending=true"),(1,"current=false")]:
            self.out.unlink(missing_ok=True)
            self.assertEqual(self.run_block("name: Check whether public files already match",[rc]).returncode,0)
            self.assertEqual(self.out.read_text().strip(),expected)
    def test_purge_not_needed_after_canonical_recovery(self):
        r=self.run_block("name: Recover only confirmed stale media",[2,0,0])
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertFalse((self.d/"purges").exists())
    def test_probe_failure_prevents_purge(self):
        r=self.run_block("name: Recover only confirmed stale media",[2,1])
        self.assertNotEqual(r.returncode,0)
        self.assertFalse((self.d/"purges").exists())
    def test_nonmedia_mismatch_prevents_purge(self):
        r=self.run_block("name: Recover only confirmed stale media",[1])
        self.assertNotEqual(r.returncode,0)
        self.assertFalse((self.d/"purges").exists())
    def test_verified_fresh_probe_then_targeted_media_only(self):
        r=self.run_block("name: Recover only confirmed stale media",[2,0,2])
        self.assertEqual(r.returncode,0,r.stderr)
        self.assertEqual(len((self.d/"purges").read_text().splitlines()),1)
        self.assertIn("--data-binary @"+str(self.d/"60s-media-purge.json"),(self.d/"purges").read_text())
    def test_probe_before_full_purge_and_final_canonical_check(self):
        self.assertLess(WORKFLOW.index("name: Wait for published media"),WORKFLOW.index("name: Purge Cloudflare cache"))
        self.assertIn("verify_release.py --probe-media --attempts 7",WORKFLOW)
        final=script("name: Verify every public artifact")
        self.assertNotIn("--probe-media",final)
        self.assertNotIn("--classify",final)

if __name__=="__main__":
    unittest.main()
