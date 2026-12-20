# Lambda package for every function (used by sam build, BuildMethod: makefile).
# Copies the backend code and the config/scenario data, then installs dependencies.
define package
	mkdir -p $(ARTIFACTS_DIR)/data
	cp -r backend/services backend/handlers $(ARTIFACTS_DIR)/
	cp data/crops.yaml $(ARTIFACTS_DIR)/data/
	cp -r data/scenarios $(ARTIFACTS_DIR)/data/
	find $(ARTIFACTS_DIR) -name __pycache__ -type d -prune -exec rm -rf {} +
	python3.12 -m pip install --quiet -r backend/requirements.txt -t $(ARTIFACTS_DIR)
endef

build-DemoApiFunction:
	$(package)
build-WebhookFunction:
	$(package)
build-D360WebhookFunction:
	$(package)
build-TelegramFunction:
	$(package)
build-NightlyFunction:
	$(package)
build-VoiceFunction:
	$(package)

.PHONY: build-TelegramFunction build-D360WebhookFunction build-DemoApiFunction build-WebhookFunction build-NightlyFunction build-VoiceFunction
