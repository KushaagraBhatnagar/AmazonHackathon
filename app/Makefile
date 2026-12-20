# Build recipe used by `sam build` (BuildMethod: makefile) for every Lambda function.
# Each artefact holds the shared kohra package, the handlers and a bundled copy of the model files
# (the fallback when the data bucket has no model). Only the standard library and boto3 are needed,
# and boto3 is provided by the Lambda runtime, so nothing is pip-installed.

FUNCTIONS := RunForecastFunction ScorecardFunction ApiFunction WorkflowFunction

.PHONY: $(addprefix build-,$(FUNCTIONS)) artefact

$(addprefix build-,$(FUNCTIONS)): artefact

artefact:
	mkdir -p "$(ARTIFACTS_DIR)/kohra/bundled_models" "$(ARTIFACTS_DIR)/handlers"
	cp src/kohra/*.py "$(ARTIFACTS_DIR)/kohra/"
	cp src/handlers/*.py "$(ARTIFACTS_DIR)/handlers/"
	if ls models/*.json >/dev/null 2>&1; then cp models/*.json "$(ARTIFACTS_DIR)/kohra/bundled_models/"; fi
