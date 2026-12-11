.PHONY: deploy-check

# Mandatory gate before every SnapDeploy deployment.
deploy-check:
	@bash scripts/predeploy-check.sh
