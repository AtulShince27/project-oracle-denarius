# Branches, pull requests and releases

This is rule 10 of `docs/ENGINEERING_STANDARDS.md`, spelled out step by step.

## Branches

| Branch | Purpose | How it changes |
| --- | --- | --- |
| `main` | Production. Every commit on it is a released version. | Only a release PR from `dev`, then release-please's version PR |
| `dev` | Integration. Everything that has passed review. | Only PRs from work branches |
| `feat/<topic>`, `fix/<topic>`, `chore/<topic>`, `docs/<topic>`, `test/<topic>` | One milestone or one concern | Cut from `dev`, deleted after merge |

Nobody pushes to `main` or `dev` directly, and nobody force-pushes them. Branch protection enforces this.

## Everyday flow

1. `git switch dev && git pull`, then `git switch -c feat/<topic>`.
2. Commit with Conventional Commit messages: `feat:`, `fix:`, `chore:`, `docs:`, `test:`, `refactor:`, `perf:`, `ci:`, `build:`, `revert:`. Add `!` (`feat!:`) or a `BREAKING CHANGE:` footer for breaking changes.
3. Before pushing, run `pnpm check` (and `pnpm test:e2e` for UI changes).
4. Open a PR into `dev` using the template. Its title must be a Conventional Commit, because the squash merge uses it as the commit message.
5. CI (Node, Python and browser tests), the PR-title check and CodeRabbit run. The owner reviews and squash-merges.

## Releasing

1. When the owner asks for a release, open a PR from `dev` into `main` titled `chore: release`. Merge it with a merge commit (not squash), so release-please can read every commit.
2. The Release workflow runs on `main`. release-please opens a PR named like `chore(main): release 0.2.0` with the version bump and `CHANGELOG.md`.
3. Merging that PR tags `v0.2.0` and publishes the GitHub Release.
4. Bring the version bump back to `dev` with a PR from `main` into `dev`.

Versions follow Semantic Versioning and stay `0.x` while the project is personal: `feat` raises the minor version, `fix` the patch. `1.0.0` is reserved for a public launch.

## Secrets

CI reads secrets from the GitHub environment "Dev Environment". Local secrets live in `.env` files, which git ignores. Nothing secret is ever committed.
