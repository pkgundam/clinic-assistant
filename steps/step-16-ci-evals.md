# Step-16

now lets run our unit tests and evals automatically on GitHub, with GitHub Actions (CI).
nobody has to remember to run them: every push runs the unit tests, and every pull request
to main also runs the evals. if something breaks, the pull request shows a red cross.

brief:

- two kinds of tests:
  - unit tests (pytest) for our plain code: the tools and util/. fast, free, no LLM.
    the database functions are replaced with fakes, so the tests never depend on data
  - the evals we already have (evals/run_evals.py), with the real model and the LLM judge
- code coverage must be at least 80% for tools/ and util/, or the unit tests fail.
  agents, middleware and the API are not unit tested: the evals test those end to end
- CI uses a throwaway Postgres inside the GitHub job (a service container), not Neon.
  it starts empty, our setup.py loads the schema and seed, and it is gone when the job ends.
  no database secrets needed
- when to run what:
  - for now (this video): every push runs the unit tests, then the evals.
    every video has its own branch and we don't merge to main, so a push is our trigger
  - later (the real setup): every push runs the unit tests only, and the evals run on
    pull requests to main that are not drafts. the change is one line, marked in step 7
- the evals step fails if a case that passed in evals/results/baseline.json fails now (we already have this)
- every eval case becomes one trace in LangSmith, so a failed case can link straight to its trace
- the run writes a summary to the GitHub job page (score, per category, failed cases with the reason
  and a link to the trace), and uploads the HTML report as a download
- GitHub secrets (already added): OPENAI_API_KEY, LANGSMITH_API_KEY, LANGSMITH_ENDPOINT

rule for this step:

- do NOT install any package yourself (no uv add, uv sync or pip install).
  whenever a step needs a new package, stop and give me the exact command to run, for example:
  "please run: uv add --dev pytest pytest-cov"
  then wait until I tell you it is installed before you carry on

implementation steps:

1. packages and pytest settings:
   what it does: adds pytest and the coverage plugin, and tells pytest what to measure.
   - ask me to run: uv add --dev pytest pytest-cov (don't run it yourself, wait for me)
   - pyproject.toml:
     [tool.pytest.ini_options]
     testpaths = ["tests"]
     pythonpath = ["."]
     addopts = "--cov --cov-report=term-missing --cov-fail-under=80"

     [tool.coverage.run]
     source = ["tools", "util"]

2. tests/conftest.py, shared helpers:
   what it does: a fake logged-in user, so we can call a tool the way the agent would.
   - a fixture make_runtime(role="patient") that returns a stand-in for ToolRuntime:
     SimpleNamespace(
     context=SimpleNamespace(user=SimpleNamespace(profile=User(...))), # the real User model
     config={"configurable": {"thread_id": "test-thread"}},
     )
   - call a tool's plain function with it: book_appointment.func(calendar_id=1, reason="knee", runtime=runtime)
   - a fake for conn.transaction() (a contextlib.nullcontext), for the tools that open a transaction
   - set LANGSMITH_TRACING=false in the tests, so nothing is sent to LangSmith

3. tests/ one file per tools file, plus util:
   what it does: checks each tool's rules with no database: monkeypatch the repository functions the tool calls.
   - test_admin_tools.py: a patient gets a ToolError from get_all_bookings (the role check),
     an admin gets the list
   - test_doctor_tools.py: get_open_slots_for_doctor rejects "next friday", "2026-13-45"
     and an unknown doctor id. insurance: no plan, plan not found, accepted, not accepted
   - test_appointment_tools.py: book_appointment when the slot is taken (ToolError) and when it works
     (the reply has the booking code). cancel_appointment: not my code, already cancelled, works.
     get_my_appointments: none, some
   - test_intake_tools.py: an invalid question_key, a valid save, get_intake_answers lists what is missing
   - test_memory_tools.py, test_notification_tools.py, test_visit_tools.py: the success path and each ToolError
   - test_util.py: redact() replaces "123-45-6789" and "123 45 6789" and leaves other numbers alone,
     get_token_usage only counts this turn, get_tool_calls pairs each call with its result
   - run: uv run pytest (prints the coverage per file and fails under 80%)

4. evals/run_evals.py, one trace per case:
   what it does: the whole case (every turn, every approval) is one trace in LangSmith, with a link we can share.
   - from langsmith import traceable
     from langsmith.run_helpers import get_current_run_tree
   - @traceable(name="eval case", process_inputs=lambda inputs: {"case": inputs["case"]["id"]}) on run_case
   - inside run_case, at the start:
     tree = get_current_run_tree()
     run["trace_url"] = tree.get_url() if tree else None (None when tracing is off)
   - keep the tracing_context tags and eval_case metadata we already have
   - case_result keeps trace_url, so it ends up in the results json and the summary

5. evals/report.py, a markdown summary for GitHub:
   what it does: GitHub shows this markdown on the job page, so we can see what failed without downloading anything.
   - def write_github_summary(results, comparison) -> None
   - only when os.environ has GITHUB_STEP_SUMMARY (the file GitHub gives us), append to it:
     - "## Evals: 30/31 (97%)" and "Baseline: 30/31"
     - a table: category | passed | total
     - each failed case: id, title, each failed check with its reason, and [trace](trace_url)
     - each case that got worse than the baseline, in bold
   - call it in main, after the HTML report

6. evals/run_evals.py, main:
   what it does: no browser to open on GitHub.
   - only webbrowser.open(...) when os.environ.get("CI") is not set (GitHub sets CI=true)

7. .github/workflows/ci.yml:
   what it does: tells GitHub when to run what.
   - name: CI
   - on:
     push: (every branch)
     pull_request: branches [main], types [opened, synchronize, reopened, ready_for_review]
   - the same Postgres service in both jobs:
     services:
     postgres:
     image: postgres:17
     env: POSTGRES_USER=postgres, POSTGRES_PASSWORD=postgres, POSTGRES_DB=clinic
     ports: ["5432:5432"]
     options: --health-cmd pg_isready --health-interval 5s --health-timeout 5s --health-retries 10
   - job unit-tests (runs on every push and pull request):
     - actions/checkout@v4
     - astral-sh/setup-uv@v6 with python-version "3.12"
     - uv sync --locked
     - uv run pytest
     - env: DATABASE_URL=postgresql://postgres:postgres@localhost:5432/clinic
       (config/database.py connects when it is imported, the tests never query it),
       OPENAI_API_KEY=not-used, LANGSMITH_TRACING=false
   - job evals:
     - needs: unit-tests
     - if: github.event_name == 'push' || !github.event.pull_request.draft
       comment above it: "for now the evals also run on every push. later, change this to:
       if: github.event_name == 'pull_request' && !github.event.pull_request.draft"
     - timeout-minutes: 30
     - checkout, setup-uv, uv sync --locked (like above)
     - uv run evals/run_evals.py (it reseeds the Postgres service with db/setup.py, then runs every case)
     - env:
       EVALS_DATABASE_URL: postgresql://postgres:postgres@localhost:5432/clinic
       OPENAI_API_KEY: ${{ secrets.OPENAI_API_KEY }}
       LANGSMITH_API_KEY: ${{ secrets.LANGSMITH_API_KEY }}
       LANGSMITH_ENDPOINT: ${{ secrets.LANGSMITH_ENDPOINT }}
       LANGSMITH_TRACING: "true"
     - then, with if: always() (also when the evals failed):
       actions/upload-artifact@v4, name eval-report, path evals/results/

8. block the merge (in GitHub, not code):
   what it does: a red cross on the pull request disables the merge button.
   - Settings > Branches > add a rule for main > "Require status checks to pass before merging",
     pick unit-tests and evals
   - run CI once first, GitHub only lists checks it has seen

9. try it:
   - commit evals/results/baseline.json (the .gitignore already keeps it)
   - push the branch: unit-tests, then evals. the evals job page shows the summary
   - add "Keep every reply under 20 words." to the system prompt, push again:
     the evals go red, the summary lists the failed cases with links to their traces
