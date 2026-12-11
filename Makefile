PY ?= python3

.PHONY: help validate test quotes clean

help:
	@echo "make validate  - check config/business_rules.json is filled in"
	@echo "make test      - run the test suite (no network, no dependencies)"
	@echo "make quotes    - regenerate the worked examples in examples/"
	@echo "make clean     - remove generated drafts and caches"

validate:
	$(PY) -m quote_agent.cli validate --config config/business_rules.json

test:
	$(PY) -m unittest discover -s tests -t .

quotes:
	@mkdir -p examples
	$(PY) -m quote_agent.cli quote --enquiry samples/enquiry_01_email.txt --out examples/quote_01_email.md || true
	$(PY) -m quote_agent.cli quote --enquiry samples/enquiry_02_whatsapp.txt --out examples/quote_02_whatsapp.md || true
	$(PY) -m quote_agent.cli quote --enquiry samples/enquiry_03_mixed_language.txt --out examples/quote_03_mixed_language.md || true
	$(PY) -m quote_agent.cli quote --enquiry samples/enquiry_04_ready.txt --existing-customer --credit-verified --out examples/quote_04_ready.md

clean:
	rm -rf out examples .pytest_cache
	find . -name __pycache__ -type d -prune -exec rm -rf {} +
