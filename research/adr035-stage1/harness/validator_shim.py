"""Runs ONLY under the validation interpreter (jsonschema). Thin batch front-end
over the generic validator `validate_generic.py`; it contains no logic of its own.

argv: <validator_dir> <schema_root>;  stdin: one JSON request per line {"op","body"}; stdout: one JSON reply per line.
ops:
  schema           {"name": str, "instances": [..]}          -> [[error messages]...]
  attribute        [{"finding": {..}, "key": {..}}, ...]       -> [[attribution, reason]...]
  path_problems    [{"rel": str, "policy": [..]}, ...]         -> [[reasons]...]
"""
import json
import sys


def main():
    vdir, root = sys.argv[1], sys.argv[2]
    sys.path.insert(0, vdir)
    import validate_generic as vg
    from jsonschema import Draft202012Validator
    schemas = vg.load_schemas(root)
    for line in sys.stdin.buffer:                       # one JSON request per line, one JSON reply per line
        req = json.loads(line.decode("utf-8"))
        op, body = req["op"], req["body"]
        if op == "schema":
            v = Draft202012Validator(schemas[body["name"]])
            out = [sorted("%s at /%s" % (e.message[:200], "/".join(map(str, e.path))) for e in v.iter_errors(i))
                   for i in body["instances"]]
        elif op == "attribute":
            out = [list(vg.attribute(r["finding"], r["key"])) for r in body]
        elif op == "path_problems":
            out = [vg.path_problems(r["rel"], r["policy"]) for r in body]
        else:
            out = None
        sys.stdout.buffer.write(json.dumps(out, ensure_ascii=True).encode("ascii") + b"\n")
        sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
