.PHONY: eval-workbench-check eval-workbench setup dev start run serve backend frontend check speed eval-mail eval-skills test-start test-backend test-serve test-company test-reset test-messages test-say

setup:
	cd backend && uv sync
	cd frontend && npm ci

backend:
	cd backend && uv run nexusai-backend

frontend:
	cd frontend && npm run dev

dev:
	@echo "Development mode compiles pages as they open, which feels slow. To use the app, run: make start"
	$(MAKE) -j2 backend frontend

# The fast build, for using the app. Pages compile as they're opened in dev, which feels slow.
start:
	@if node scripts/needs-build.mjs; then cd frontend && npm run build; \
	else echo "The frontend hasn't changed since its last build, so it starts as built."; fi
	$(MAKE) -j2 backend serve

# Starts the last build at once, without checking for changes.
run:
	$(MAKE) -j2 backend serve

serve:
	cd frontend && npm start

check:
	cd backend && uv run ruff format --check . && uv run ruff check . && uv run mypy && uv run lint-imports && uv run pytest -q -n auto
	cd frontend && npm run check

# Builds a 100,000-message mailbox, so it stays out of everyday checks.
speed:
	cd backend && uv run pytest -q -m speed -s

# Judges made-up emails with the connected model, to check the Mail agent's prompts. Uses its tokens.
eval-mail:
	cd backend && uv run python evals/mail_eval.py

# Checks agents load skills when the work calls for it, and only then. Uses the model's tokens, so
# run it only once the spend is agreed. Add --budget to cap it.
eval-skills:
	cd backend && uv run python evals/skill_eval.py

# A second NexusAI for trying things, apart from yours: its own Home, data, sign-ins and secrets,
# all in .test-instance, on http://127.0.0.1:4001. It never touches your Home or your Keychain.
# make test-reset wipes it, so the next make test-start begins at setup again.
TEST_DIR := $(CURDIR)/.test-instance
TEST_DATA := NEXUSAI_APP_DATA=$(TEST_DIR)/app-data
# The backend and the frontend both check the address, so both get both names.
TEST_ORIGINS := NEXUSAI_ALLOWED_ORIGINS=http://127.0.0.1:4001,http://localhost:4001

# make test-start COMPANY=1 also runs a made-up company's mail server (POP3 and SMTP, on this
# computer only) holding the Korvia mockup mailbox, and makes it the test instance's company
# server. Onboarding then asks for a username and password: sign in as admin / admin. A Gmail
# address still goes to Gmail, so both can be tried. Without COMPANY it's the normal setup.
COMPANY_MAIL := NEXUSAI_MAIL_PROTOCOL=pop3 NEXUSAI_MAIL_HOST=127.0.0.1 NEXUSAI_MAIL_PORT=8110 \
	NEXUSAI_MAIL_SECURE=false NEXUSAI_SMTP_HOST=127.0.0.1 NEXUSAI_SMTP_PORT=8026 \
	NEXUSAI_MAIL_DOMAIN=korvia.example NEXUSAI_MAIL_LABEL="Korvia mail (mockup)"

test-start:
	cd frontend && NEXUSAI_NEXT_DIR=.next-test npm run build
	$(MAKE) -j3 test-backend test-serve $(if $(COMPANY),test-company)

test-backend:
	cd backend && $(TEST_DATA) $(if $(COMPANY),$(COMPANY_MAIL)) NEXUSAI_HOME=$(TEST_DIR)/home NEXUSAI_SECRETS_TEST_FILE=$(TEST_DIR)/secrets.json NEXUSAI_PORT=4101 $(TEST_ORIGINS) uv run nexusai-backend

test-company:
	cd backend && uv run python tests/company_server.py

test-serve:
	cd frontend && $(TEST_DATA) NEXUSAI_DESKTOP_BACKEND_URL=http://127.0.0.1:4101 $(TEST_ORIGINS) NEXUSAI_NEXT_DIR=.next-test npx next start -H 127.0.0.1 -p 4001

# Made-up messenger worlds for trying Posty on the running test instance: personal, developer or
# manager. Loading one forgets the one before. The answer sheet is written to output/message-worlds/.
#   make test-messages WORLD=developer
#   make test-say ROOM="release-4.2" TEXT="@posty what's blocking the release?"
test-messages:
	cd backend && uv run python tests/message_worlds.py load $(WORLD)

test-say:
	cd backend && uv run python tests/message_worlds.py say "$(ROOM)" "$(TEXT)"

test-reset:
	rm -rf $(TEST_DIR)
	@echo "The test instance is wiped. Stop it first if it was running, then make test-start."

# Free stateful eval checks: strict catalogues, oracle mutation tests and real-app fake-model controls.
eval-workbench-check:
	cd backend && uv run python evals/workbench_cli.py validate && uv run pytest -q tests/test_workbench.py

# Full offline diagnostic suite; each run gets a new immutable output directory.
eval-workbench:
	cd backend && uv run python evals/workbench_cli.py run --mode reference --split all --jobs 4
