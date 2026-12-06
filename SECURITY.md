# Security

Every pull request to this repository is treated as untrusted. The checks are designed so a pull request cannot:

- make `desk-check` pass for a bundle that breaks schema, size, AST, or material manifest rules;
- execute contributor `build.py` inside the trusted Tier-1 workflow (`desk-check.yml` runs inside an isolated `--network=none --read-only` container without invoking Blender);
- mutate protected tooling, material manifests, workflows, or tests;
- spoof geometry between `build.py` and `part.gltf` (verified by the isolated Blender 5.3.0 rebuild-and-compare worker).

## Reporting a problem

If you discover a check bypass or vulnerability, please report it privately via GitHub Security Advisories on this repository or contact `@msanchezgrice`.

## Scope

In scope: `.github/workflows/`, `tools/`, `kit/`, `desk/project.json`, `desk/items/`.
