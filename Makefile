PYTHON ?= python
RESULTS_DIR ?= fixtures
OUTPUT_DIR ?= results/analysis

.PHONY: all analysis clean-analysis

all: analysis

analysis:
	PYTHONPATH=src $(PYTHON) -m analysis --results-dir $(RESULTS_DIR) --output-dir $(OUTPUT_DIR)

clean-analysis:
	rm -rf $(OUTPUT_DIR)/tables $(OUTPUT_DIR)/figures
