# Benchmark Freeze Instructions

Procedure for committing and tagging the reviewed P1 benchmark case files. **Do not run any
step until the freeze is approved** (checklist in section 6). Pushing to a remote needs a
second, separate approval.

The procedure freezes benchmark **data** only (`backend/benchmark/cases/`). See
`data-and-evaluation-code.md` for the evaluation code, which is handled separately.

Commands are written for Git Bash. PowerShell 5.1 differences are noted where they matter.
Run all commands from the repository root unless a step says otherwise.

---

## 1. Safeguards built into this procedure

| Safeguard | Why |
|---|---|
| Work on a branch | The freeze commit does not land on `main` without review |
| Index must be empty before staging | `git commit` includes everything staged; unrelated work must not be included |
| Stage by explicit path only | The working tree contains unrelated changes (deleted reports, a modified `requirements.txt`, uncommitted engine and test files) |
| Commit restricted by pathspec | Even if something else were staged, only the case folder is committed |
| Working tree checked against the commit | The fingerprint is proven to describe the committed content |
| Normalized fingerprint plus Git tree ID | Reproducible on any machine regardless of line-ending settings |
| Local tag only after approval | A tag marks an approved freeze, nothing earlier |
| Separate approval for pushing | Publishing is an outward-facing action |

Never use `git add -A`, `git add .`, `git commit -a`, `git reset --hard`, `git checkout -- <path>`,
`git clean` or a force push in this procedure.

---

## 2. Before you start

1. All conditions in section 6 are met and the freeze is approved.
2. The reviewed case files are final: all revisions in `revisions.csv` are applied.
3. `docs/benchmark-review/decision-register.md` is complete.

---

## 3. Steps

### Step 1. Create a branch
```bash
git switch -c benchmark-freeze-v1.1
```

### Step 2. Check the working tree and the index
```bash
git status --porcelain=v1 --untracked-files=all
git diff --cached --quiet && echo "OK: nothing staged" || echo "STOP: the index is not empty"
```
PowerShell 5.1 (no `&&` or `||`):
```powershell
git diff --cached --quiet; if ($LASTEXITCODE -eq 0) { "OK: nothing staged" } else { "STOP: the index is not empty" }
```
If the index is not empty, **stop**. Find out what is staged (`git diff --cached --name-only`)
and resolve it with the person who staged it before continuing. Do not unstage other
people's work without asking.

### Step 3. Stage only the case folder
```bash
git add -- backend/benchmark/cases
```

### Step 4. Review what is staged
```bash
git diff --cached --name-only
git diff --cached --stat
git diff --cached -- backend/benchmark/cases
```
Every line printed by `--name-only` must start with `backend/benchmark/cases/`. If any other
path appears, **stop** and unstage only that path with `git restore --staged -- <path>`.

The staged set includes `backend/benchmark/cases/heldout/README.md`. It must not include any
held-out case file; held-out cases are kept outside the shared workspace.

### Step 5. Compute the normalized fingerprint of the staged files
After step 3 the working tree and the index hold the same case files. From `backend/`, with
any Python 3 interpreter:
```bash
cd backend
python -I -c "import hashlib,pathlib; r=pathlib.Path('benchmark/cases'); h=hashlib.sha256(); n=0
for f in ('frozen_v1','samples','dev','heldout'):
    for p in sorted((r/f).glob('*.json')): h.update(p.relative_to(r).as_posix().encode()+b'\0'+hashlib.sha256(p.read_bytes().replace(b'\r\n',b'\n')).digest()); n+=1
print(n, h.hexdigest())"
cd ..
```
Record the printed count and value. Reference values for the unreviewed case set (before any
review revision): `76 d8c65884f87d0f71efe3728293d044bf17133d2239b3c969454d259be0e5cb0d`. If the
review changed any case file, the value will differ; record the new one.

### Step 6. Commit, restricted to the case folder
```bash
git commit -m "Benchmark v1.1-dev: team-reviewed P1 benchmark cases" -m "Cases: <count>. Normalized fingerprint (sha256): <value from step 5>. Review ledger: docs/benchmark-review/." -- backend/benchmark/cases
```
The trailing `-- backend/benchmark/cases` limits the commit to that folder.

### Step 7. Prove the commit matches the fingerprint, and record the Git tree ID
```bash
git status --porcelain=v1 -- backend/benchmark/cases
git rev-parse HEAD:backend/benchmark/cases
git show --stat HEAD
```
- The first command must print nothing (the working tree equals the commit).
- Repeat step 5; the value must equal the one in the commit message.
- Record the tree ID printed by `git rev-parse`. It identifies the committed folder content
  independently of line-ending settings.

Record the count, the normalized fingerprint, the tree ID and the commit hash in the freeze
record (section 5).

### Step 8. Create the local tag (only after the freeze is approved)
```bash
git tag -a benchmark-v1.1-dev -m "P1 benchmark frozen after team review. Cases: <count>. Normalized fingerprint: <value>. Tree: <tree ID>. Approved by: <names>, <YYYY-MM-DD>."
git show benchmark-v1.1-dev --stat
```
The tag stays local until step 9 is separately approved.

### Step 9. Push (separate approval required)
```bash
git push origin benchmark-freeze-v1.1
git push origin benchmark-v1.1-dev
```

---

## 4. Checking the freeze later

```bash
# Case files unchanged since the tag?
git diff --exit-code benchmark-v1.1-dev -- backend/benchmark/cases

# Same folder content as frozen?
git rev-parse benchmark-v1.1-dev:backend/benchmark/cases
```
And repeat the step 5 fingerprint on any machine; it must print the recorded value.

### How the fingerprint is computed
1. Visit the folders in this order: `frozen_v1`, `samples`, `dev`, `heldout`.
2. In each folder, take the `.json` files sorted by filename.
3. For each file, feed into one SHA-256: the file's path relative to `backend/benchmark/cases`
   with `/` separators, one zero byte, then the SHA-256 of the file's bytes after replacing
   every CRLF with LF.
4. Print the number of files and the final hexadecimal digest.

The earlier raw-byte fingerprint (`0f4cc60ae6c9f44dbe31cd9fbbbf107aa582ffc2bd8a55c03bcdc8396bd480ae`)
uses the same steps without the CRLF replacement. It only reproduces on a working tree with
CRLF files and is kept as a local reference, not the official value.

---

## 5. Freeze record (fill in at the freeze)

| Item | Value |
|---|---|
| Branch | |
| Commit hash | |
| Case count | |
| Normalized fingerprint | |
| Git tree ID of `backend/benchmark/cases` | |
| Tag | |
| Fingerprint reproduced by (second person, other machine) | |
| Freeze approved by / date | |
| Push approved by / date | |

---

## 6. Freeze approval checklist

| # | Condition | Done |
|---|---|---|
| F1 | Review materials corrected (missing questions added, fingerprint wording corrected) | ☐ |
| F2 | Ledger in the three-table, append-only format, outside the case folder | ☐ |
| F3 | All decisions in `decision-register.md` made and recorded | ☐ |
| F4 | Every case has a current resolution (verified, draft or rejected); no open judgement question | ☐ |
| F5 | Gold revisions applied and logged; affected paraphrases re-reviewed | ☐ |
| F6 | Mechanical checks pass on the final case files (`test_benchmark_harness.py`, `test_engine_benchmark.py`) | ☐ |
| F7 | Normalized fingerprint computed on the final files and reproduced by a second person on another machine | ☐ |
| F8 | Index empty before staging; staged list contains only `backend/benchmark/cases/` | ☐ |
| F9 | Commit restricted by pathspec; working tree equals the commit afterwards | ☐ |
| F10 | Tag created only after approval; push approved separately | ☐ |
| F11 | Held-out set written, frozen and fingerprinted outside the shared workspace (required before engine fixes start, not for the freeze itself) | ☐ |

Freeze approved by: ____________________ Date: ____________
