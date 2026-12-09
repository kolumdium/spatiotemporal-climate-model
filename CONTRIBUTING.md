# Contributing to `spatiotemporal-climate-model`

## Types of Contributions

You can contribute in many ways:

### Report Bugs

Report bugs at [github.com/kolumdium/spatiotemporal-climate-model/issues][issues].

If you are reporting a bug, please include:

- Your operating system name and version.
- Any details about your local setup that might be helpful in troubleshooting.
- Detailed steps to reproduce the bug.

### Fix Bugs

Look through the project's issues for bugs. Anything tagged with "bug" and "help wanted" is open to whoever wants to implement a fix for it.

### Implement Features

Look through the project's issues for features. Anything tagged with "enhancement" and "help wanted" is open to whoever wants to implement it.

### Write Documentation

You can contribute to the official docs, in docstrings, or even on the web in blog posts and articles.

### Submit Feedback

The best way to send feedback is to file an issue at [github.com/kolumdium/spatiotemporal-climate-model/issues][issues].

If you are proposing a new feature:

- Explain in detail how it would work.
- Keep the scope as narrow as possible, to make it easier to implement.
- Remember that this is a volunteer-driven project, and that contributions are welcome.

## Get Started

Here's how to set up `spatiotemporal-climate-model` for local development. Please note this documentation assumes you already have `git`, [`uv`](https://docs.astral.sh/uv/getting-started/installation/) and [Task](https://taskfile.dev/installation/) installed and ready to go.

**Note**: You can technically use Task as a tool from `uv` (this is what is done in the `.github/workflows` files). A command like `task --list` can be translated to `uvx --from go-task-bin task --list`. So in all instructions below you can replace `task` with `uvx --from go-task-bin task`. Installing Task directly on your system just makes it simpler to use.

To see all available tasks, run:

```bash
task
```

To see more information about a specific task, run:

```bash
task <task-name> --summary
```

### Step 1. Fork

[Fork][fork] the `spatiotemporal-climate-model` repository.

### Step 2. Clone

Clone your fork locally:

```bash
cd <directory_in_which_repo_should_be_created>
git clone git@github.com:<your-namespace>/spatiotemporal-climate-model.git
```

### Step 3. Install

Now you need to install the environment. Navigate into the directory

```bash
cd spatiotemporal-climate-model
```

Then, sync the environment and install the prek hooks by running:

```bash
task install
```

If this clone previously used `pre-commit`, reinstall the Git hook shims once:

```bash
uv run prek install -f
```

### Step 4. New branch

Create a branch for local development:

```bash
git checkout -b <name-of-your-bugfix-or-feature>
```

Now you can make your changes locally.

### Step 5. Add tests

Don't forget to add test cases for your added functionality to the `tests` directory.

### Step 6. Check formatting

When you're done making changes, check that your changes pass the formatting tests.

```bash
task check
```

### Step 7. Validate tests

Now, validate that all unit tests are passing:

```bash
task test
```

### Step 8. Document your changes

Reflect your changes in the documentation. Update relevant files in the `docs` directory, and potentially the `README`. You can check the updated documentation with:

```bash
task docs-serve
```

### Step 9. Commit and push

Commit your changes and push your branch to the remote:

```bash
git add <your-files>
git commit -m "feat: your detailed description of your changes"
git push origin <name-of-your-bugfix-or-feature>
```

#### Conventional Commits

Releases of `spatiotemporal-climate-model` are created automatically by [python-semantic-release](https://python-semantic-release.readthedocs.io/) every time changes are merged into `main`. The version bump is determined from the commit messages, so they must follow the [Conventional Commits](https://www.conventionalcommits.org/) format (`<type>: <description>`):

- `fix: ...` creates a patch release (e.g. `0.1.0` to `0.1.1`).
- `feat: ...` creates a minor release (e.g. `0.1.0` to `0.2.0`).
- `feat!: ...` (or any type followed by `!`), or a `BREAKING CHANGE:` footer, creates a breaking release. While the version is still `0.x`, this results in a minor bump.
- `docs:`, `chore:`, `ci:`, `test:` and `refactor:` do not create a release.

### Step 10. Merge

Submit a [pull request][merge].

[issues]: https://github.com/kolumdium/spatiotemporal-climate-model/issues
[fork]: https://github.com/kolumdium/spatiotemporal-climate-model/fork
[merge]: https://github.com/kolumdium/spatiotemporal-climate-model/pulls
