"""Write config/schemas/*.schema.json from the configuration models (``make schemas``)."""

from __future__ import annotations

from insuredocs.config import REPO_ROOT, config_json_schemas


def main() -> None:
    target = REPO_ROOT / "config" / "schemas"
    target.mkdir(parents=True, exist_ok=True)
    for name, schema in config_json_schemas().items():
        (target / f"{name}.schema.json").write_text(schema, encoding="utf-8")
        print(f"wrote config/schemas/{name}.schema.json")


if __name__ == "__main__":
    main()
