#!/usr/bin/env python3
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import unittest

SCRIPT = Path(__file__).resolve().parent.parent / "bin" / "ai-profile"


class AiProfileTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.home = self.root / "home"
        self.profiles = self.root / "profiles"
        self.mock_bin = self.root / "mock-bin"
        self.home.mkdir()
        self.mock_bin.mkdir()

        # Populate mock ~/.codex with shared and isolated entries
        self.codex_home = self.home / ".codex"
        self.codex_home.mkdir()
        (self.codex_home / "config.toml").write_text("model = 'test'\n")
        (self.codex_home / "skills").mkdir()
        (self.codex_home / "skills" / "demo.md").write_text("skill\n")
        (self.codex_home / "auth.json").write_text('{"token": "root-secret"}\n')

        # Create mock codex executable
        self.mock_codex = self.mock_bin / "codex"
        self.mock_codex.write_text(
            "#!/usr/bin/env python3\n"
            "import json, os, sys\n"
            "print(json.dumps({\n"
            "    'CODEX_HOME': os.environ.get('CODEX_HOME'),\n"
            "    'AI_PROFILE': os.environ.get('AI_PROFILE'),\n"
            "    'args': sys.argv[1:],\n"
            "}))\n"
        )
        self.mock_codex.chmod(0o755)

        self.env = os.environ.copy()
        self.env["HOME"] = str(self.home)
        self.env["AI_PROFILES_DIR"] = str(self.profiles)
        self.env["PATH"] = f"{self.mock_bin}:{self.env.get('PATH', '')}"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def run_cli(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            env=self.env,
            text=True,
            capture_output=True,
        )

    def test_init_and_sync_share_config_but_isolate_auth(self) -> None:
        (self.codex_home / ".tmp" / "marketplaces").mkdir(parents=True)
        res = self.run_cli("init", "codex", "work")
        self.assertEqual(res.returncode, 0, res.stderr)

        pdir = self.profiles / "codex" / "work"
        self.assertTrue(pdir.is_dir())
        self.assertEqual(stat.S_IMODE(pdir.stat().st_mode), 0o700)
        self.assertTrue((pdir / "config.toml").is_symlink())
        self.assertEqual((pdir / "config.toml").resolve(), (self.codex_home / "config.toml").resolve())
        self.assertTrue((pdir / "skills").is_dir())
        self.assertFalse((pdir / "skills").is_symlink())
        self.assertTrue((pdir / "skills" / "demo.md").is_symlink())
        self.assertEqual(
            (pdir / "skills" / "demo.md").resolve(),
            (self.codex_home / "skills" / "demo.md").resolve(),
        )
        self.assertTrue((pdir / ".tmp" / "marketplaces").is_symlink())
        self.assertFalse((pdir / "auth.json").exists())

        # Add a new shared entry later and verify sync picks it up without overwriting existing
        (self.codex_home / "plugins").mkdir()
        (self.codex_home / "skills" / "extra.md").write_text("extra\n")
        res_sync = self.run_cli("sync", "codex", "work")
        self.assertEqual(res_sync.returncode, 0, res_sync.stderr)
        self.assertTrue((pdir / "plugins").is_symlink())
        self.assertTrue((pdir / "skills" / "extra.md").is_symlink())

        # Migrate legacy top-level skills symlink to real directory with per-entry symlinks
        legacy = self.profiles / "codex" / "legacy"
        legacy.mkdir(parents=True)
        (legacy / "skills").symlink_to(self.codex_home / "skills")
        res_mig = self.run_cli("sync", "codex", "legacy")
        self.assertEqual(res_mig.returncode, 0, res_mig.stderr)
        self.assertTrue((legacy / "skills").is_dir())
        self.assertFalse((legacy / "skills").is_symlink())
        self.assertTrue((legacy / "skills" / "demo.md").is_symlink())

    def test_invalid_profile_name_rejected(self) -> None:
        for bad in ("../escape", "a/b", ".hidden", "has space"):
            res = self.run_cli("init", "codex", bad)
            self.assertEqual(res.returncode, 2, f"expected exit 2 for {bad!r}")

    def test_list_and_json_status(self) -> None:
        self.run_cli("init", "codex", "alpha")
        self.run_cli("init", "codex", "beta")
        (self.profiles / "codex" / "beta" / "auth.json").write_text('{"ok": true}')

        res_text = self.run_cli("list", "codex")
        self.assertEqual(res_text.returncode, 0, res_text.stderr)
        self.assertIn("alpha", res_text.stdout)
        self.assertIn("not logged in", res_text.stdout)
        self.assertIn("beta", res_text.stdout)
        self.assertIn("authenticated", res_text.stdout)

        res_json = self.run_cli("list", "codex", "--json")
        self.assertEqual(res_json.returncode, 0, res_json.stderr)
        data = json.loads(res_json.stdout)
        by_name = {row["profile"]: row for row in data}
        self.assertEqual(by_name["alpha"]["status"], "not logged in")
        self.assertEqual(by_name["beta"]["status"], "authenticated")

    def test_env_output(self) -> None:
        res = self.run_cli("env", "codex", "work")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("export CODEX_HOME=", res.stdout)
        self.assertIn("export AI_PROFILE=codex:work", res.stdout)

    def test_run_sets_codex_home_and_ai_profile(self) -> None:
        self.run_cli("init", "codex", "work")
        res = self.run_cli("run", "codex", "work", "--", "--model", "o3")
        self.assertEqual(res.returncode, 0, res.stderr)
        payload = json.loads(res.stdout)
        self.assertEqual(payload["CODEX_HOME"], str(self.profiles / "codex" / "work"))
        self.assertEqual(payload["AI_PROFILE"], "codex:work")
        self.assertEqual(payload["args"], ["--model", "o3"])

    def test_build_tmux_command(self) -> None:
        from importlib.machinery import SourceFileLoader
        from importlib.util import module_from_spec, spec_from_loader

        loader = SourceFileLoader("ai_profile_mod", str(SCRIPT))
        spec = spec_from_loader(loader.name, loader)
        assert spec is not None
        mod = module_from_spec(spec)
        sys.modules[loader.name] = mod
        loader.exec_module(mod)

        providers = mod.build_providers(self.home)
        pdir = self.profiles / "codex" / "work"
        cmd = mod.build_tmux_command(
            providers["codex"], "work", pdir, ["--model", "o3"], "codex-work-1-1234", "/tmp"
        )
        self.assertEqual(cmd[:7], ["tmux", "new-session", "-s", "codex-work-1-1234", "-c", "/tmp", "--"])
        self.assertIn(f"CODEX_HOME={pdir}", cmd)
        self.assertIn("AI_PROFILE=codex:work", cmd)
        self.assertIn("destroy-unattached", cmd)
        self.assertIn("remain-on-exit", cmd)

    def test_home_profile_behavior(self) -> None:
        self.assertEqual(self.run_cli("init", "codex", "home").returncode, 2)
        self.assertEqual(self.run_cli("rm", "codex", "home", "--yes").returncode, 2)

        res_env = self.run_cli("env", "codex", "home")
        self.assertEqual(res_env.returncode, 0, res_env.stderr)
        self.assertIn("unset CODEX_HOME", res_env.stdout)
        self.assertIn("export AI_PROFILE=codex:home", res_env.stdout)

        res_run = self.run_cli("run", "codex", "home", "--", "--model", "o3")
        self.assertEqual(res_run.returncode, 0, res_run.stderr)
        payload = json.loads(res_run.stdout)
        self.assertIsNone(payload["CODEX_HOME"])
        self.assertEqual(payload["AI_PROFILE"], "codex:home")
        self.assertEqual(payload["args"], ["--model", "o3"])

    def test_rm_preserves_symlink_targets(self) -> None:
        self.run_cli("init", "codex", "temp")
        res = self.run_cli("rm", "codex", "temp", "--yes")
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertFalse((self.profiles / "codex" / "temp").exists())
        self.assertTrue((self.codex_home / "config.toml").is_file())
        self.assertTrue((self.codex_home / "skills" / "demo.md").is_file())


if __name__ == "__main__":
    unittest.main()
