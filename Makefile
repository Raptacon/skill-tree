SHELL := /bin/bash
PYTHON := pipenv run python

TREE ?= manufacturing

.PHONY: install techmap checklist overview slide validate lint site ci clean

# Install the locked Python dependencies; rerun after Pipfile.lock changes.
install:
	pipenv sync

techmap:
	$(PYTHON) generators/techmap.py

# One printable checklist per role, e.g. make checklist TREE=onboarding
# ROLES=parent,mentor renders a single combined page for someone holding several roles.
checklist:
	$(PYTHON) generators/checklist.py $(TREE) $(ROLES)

# A 16:9 slide for meetings, e.g. make slide TREE=core-knowledge
slide:
	$(PYTHON) generators/slide.py $(TREE)

# A tree's main page: tiers/sections as rows, skills as expandable cards, QR per row
overview:
	$(PYTHON) generators/overview.py $(TREE)

validate:
	$(PYTHON) generators/validator.py

lint:
	$(PYTHON) generators/lint.py

# Everything the published site needs, into site/
site:
	rm -rf site
	$(PYTHON) generators/site.py

# What CI runs on every PR
ci: validate lint site

clean:
	rm -f tmp/*.html tmp/*.png tmp/*.pdf
