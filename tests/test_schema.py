import json
import os
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

SCHEMA = os.path.join(ROOT, "schemas", "quote_draft.schema.json")
OUT = os.path.join(ROOT, "examples")


def validate(instance, schema, path="root"):
    """Minimal recursive validator for the keywords used in this schema."""
    errors = []
    t = schema.get("type")
    if t:
        types = t if isinstance(t, list) else [t]
        pymap = {"object": dict, "array": list, "string": str, "number": (int, float),
                 "integer": int, "boolean": bool, "null": type(None)}
        ok = False
        for ty in types:
            if ty == "number" and isinstance(instance, bool):
                continue
            if ty == "integer" and isinstance(instance, bool):
                continue
            if isinstance(instance, pymap[ty]):
                ok = True
        if not ok:
            errors.append(f"{path}: expected {types}, got {type(instance).__name__}")
            return errors

    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: {instance!r} not in enum")

    if isinstance(instance, dict):
        for req in schema.get("required", []):
            if req not in instance:
                errors.append(f"{path}: missing required {req}")
        props = schema.get("properties", {})
        if schema.get("additionalProperties") is False:
            extra = set(instance) - set(props)
            if extra:
                errors.append(f"{path}: unexpected keys {sorted(extra)}")
        for key, sub in props.items():
            if key in instance:
                errors += validate(instance[key], sub, f"{path}.{key}")

    if isinstance(instance, list) and "items" in schema:
        for i, v in enumerate(instance):
            errors += validate(v, schema["items"], f"{path}[{i}]")

    if isinstance(instance, (int, float)) and "exclusiveMinimum" in schema:
        if instance <= schema["exclusiveMinimum"]:
            errors.append(f"{path}: must be > {schema['exclusiveMinimum']}")

    return errors


@unittest.skipUnless(os.path.isdir(OUT), "run `make quotes` to produce examples/*.json first")
class TestGeneratedDraftsMatchSchema(unittest.TestCase):
    def test_all_outputs(self):
        with open(SCHEMA, encoding="utf-8") as fh:
            schema = json.load(fh)
        files = [f for f in sorted(os.listdir(OUT)) if f.endswith(".json")]
        self.assertTrue(files, "no drafts generated")
        for f in files:
            with self.subTest(file=f):
                with open(os.path.join(OUT, f), encoding="utf-8") as fh:
                    # strip the private helpers the CLI does not emit
                    data = json.load(fh)
                self.assertEqual(validate(data, schema), [])


if __name__ == "__main__":
    unittest.main()
