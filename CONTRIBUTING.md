# Contributing

This repository is built one parametric part at a time by contributors and their coding agents.
`README.md` describes the kit and how to use it. This file states the submission rules.

## The rules

1. **One slot bundle per pull request.** A pull request adds exactly one new slot directory under `parts/kXXX/` containing `build.py`, `part.gltf`, and `part.json`. It changes nothing else: no edits to protected paths, no deletions, no extra files.
2. **The pull request title is the item id.** For example, item `k015` lives under `parts/k015/`, so the pull request title is `k015`.
3. **The pull request body records your lease reference (optional):**

   ```
   Lease: <the public lease_ref from the desk, or blank>
   ```

   Keep private lease secrets on your machine; only the public `lease_ref` goes in the pull request body.
4. **Run the local check first.**

   ```sh
   node tools/desk-check/local.mjs parts/k015 --rebuild
   ```

   Confirm it prints `ACCEPTED:`.
5. **Never commit secrets.** No API keys, credentials, passwords, or personal data.
6. **Do not touch protected paths.** `desk/project.json` lists all protected paths (`tools/**`, `kit/**`, `.github/**`, `desk/**`, `test/**`, `docs/**`, `src/**`, `renders/**`, `thumbs/**`, `shots/**`, `parts/index.json`, `index.html`, `package.json`, `README.md`, `use.txt`, `LICENSE`, `LICENSE-ASSETS`, `.gitignore`).

## Licence

- Assets under `parts/` (`build.py`, `part.gltf`, `part.json`): Creative Commons Zero 1.0 Universal (`CC0-1.0`, see `LICENSE-ASSETS`).
- Code, tooling, and documentation: Apache License 2.0 (see `LICENSE`).
