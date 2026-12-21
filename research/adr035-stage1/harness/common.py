"""Shared helpers: canonical JSON, hashing, file IO (explicit UTF-8), child process
environment, and the batch interface to the generic validator (validation interpreter)."""
import hashlib
import json
import os
import subprocess
from pathlib import Path

HERE = Path(__file__).resolve().parent

# Environment variables passed to child processes (allowlist; nothing else is read).
_ENV_ALLOW = ("PATH", "SYSTEMROOT", "SystemDrive", "WINDIR", "COMSPEC", "PATHEXT",
              "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "LANG", "LC_ALL")


def child_env():
    env = {k: os.environ[k] for k in _ENV_ALLOW if k in os.environ}
    env["PYTHONUTF8"] = "1"
    env["PYTHONIOENCODING"] = "utf-8"
    return env


def sha256_bytes(b):
    return hashlib.sha256(b).hexdigest()


def canon(obj):
    """Canonical JSON text: sorted keys, separators ',' ':' , UTF-8 text (no ASCII escaping)."""
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def canon_bytes(obj):
    return canon(obj).encode("utf-8")


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write_text(path, text):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)


def write_bytes(path, data):
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(data)


def write_json(path, obj):
    write_text(path, json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False) + "\n")


def write_jsonl(path, items):
    write_text(path, "".join(canon(i) + "\n" for i in items))


class Validator:
    """Calls the generic validator only through the validation interpreter, as a
    separate process. `validator_dir` holds validate_generic.py; `schema_root`
    holds manifest-case.schema.json and interfaces/."""

    def __init__(self, python, validator_dir, schema_root, scratch=None, timeout=300):
        self.python = str(python)
        self.dir = str(validator_dir)
        self.root = str(schema_root)
        self.scratch = str(scratch) if scratch else None
        self.timeout = timeout
        self._path_cache = {}
        self._proc = None

    def _run(self, op, body):
        if self._proc is None:
            self._proc = subprocess.Popen([self.python, str(HERE / "validator_shim.py"), self.dir, self.root],
                                          stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          env=child_env())
        self._proc.stdin.write(json.dumps({"op": op, "body": body}).encode("utf-8") + b"\n")
        self._proc.stdin.flush()
        line = self._proc.stdout.readline()
        if not line:
            err = self._proc.stderr.read().decode("utf-8", "replace")[-500:]
            self._proc = None
            raise RuntimeError("validator shim failed: " + err)
        return json.loads(line.decode("ascii"))

    def close(self):
        if self._proc is not None:
            try:
                self._proc.stdin.close()
                self._proc.wait(timeout=30)
            except Exception:
                self._proc.kill()
            self._proc = None

    def schema_errors(self, name, instances):
        return self._run("schema", {"name": name, "instances": list(instances)})

    def attribute(self, items):
        """items: [{"finding":..., "key":...}] -> [(attribution, reason)]"""
        if not items:
            return []
        return [tuple(x) for x in self._run("attribute", items)]

    def path_problems(self, rel, policy):
        k = (rel, tuple(policy))
        if k not in self._path_cache:
            self._path_cache[k] = self._run("path_problems", [{"rel": rel, "policy": list(policy)}])[0]
        return self._path_cache[k]

    def validate_archive(self, archive, mapping, allocation, memories_root, mode):
        """Runs `validate_generic.py validate` itself. Returns (ok, output text)."""
        args = [self.python, str(Path(self.dir) / "validate_generic.py"), "validate", "--root", self.root,
                "--archive", str(archive), "--mapping", str(mapping), "--allocation", str(allocation),
                "--memories-root", str(memories_root), "--mode", mode]
        if self.scratch:
            args += ["--scratch", self.scratch]
        p = subprocess.run(args, capture_output=True, timeout=self.timeout, env=child_env())
        return p.returncode == 0, p.stdout.decode("utf-8", "replace")
