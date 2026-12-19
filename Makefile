# hook-editor - everything runs inside Docker so the only host requirement is Docker.
COMPOSE := docker compose
RUN     := $(COMPOSE) run --rm editor
SEED    ?=
FORCE   ?=
CONFIG  ?=
VARIANTS ?=
BASE    := $(if $(SEED),--seed $(SEED)) $(if $(FORCE),--force $(FORCE))
ARGS    := $(BASE) $(if $(CONFIG),--config $(CONFIG))

.PHONY: help build run watch review render studio render-sample fixture example test test-local clean

help:            ## list targets
	@grep -E '^[a-z-]+:.*##' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-12s %s\n", $$1, $$2}'

build:           ## build the Docker image
	$(COMPOSE) build

run:             ## edit one video:  make run FILE=input/x.mp4 [SEED=7] [VARIANTS=3] [FORCE=transcribe]
	@test -n "$(FILE)" || (echo "usage: make run FILE=input/your_video.mp4" && exit 1)
	$(RUN) hook-editor run "$(FILE)" $(ARGS) $(if $(VARIANTS),--variants $(VARIANTS))

tutorial:        ## edit a long tutorial (subtitles, calm cuts):  make tutorial FILE=input/tutorials/x.mp4
	@test -n "$(FILE)" || (echo "usage: make tutorial FILE=input/tutorials/your_video.mp4" && exit 1)
	$(RUN) hook-editor run "$(FILE)" --config $(or $(CONFIG),config.tutorial.yaml) $(BASE) $(if $(VARIANTS),--variants $(VARIANTS))

watch:           ## drop-folder mode: process anything new in input/
	$(COMPOSE) up --renew-anon-volumes watcher

review:          ## transcribe + print transcript for hand edits:  make review FILE=input/x.mp4
	@test -n "$(FILE)" || (echo "usage: make review FILE=input/your_video.mp4" && exit 1)
	$(RUN) hook-editor review "$(FILE)" $(ARGS)

render:          ## re-render a job after editing its artifacts:  make render JOB=x
	@test -n "$(JOB)" || (echo "usage: make render JOB=<job name from work/>" && exit 1)
	$(RUN) hook-editor render "$(JOB)" $(ARGS)

studio:          ## Remotion Studio (component previews) at http://localhost:3000
	$(RUN) scripts/prepare_studio.sh
	$(COMPOSE) --profile studio up --renew-anon-volumes studio

render-sample:   ## render the hand-written sample timeline -> render/out/sample.mp4
	$(RUN) bash -c "scripts/prepare_studio.sh && cd render && npx remotion render src/index.ts Main out/sample.mp4 --log=warn"

fixture:         ## generate the synthetic test video + b-roll (FORCE=1 to regenerate)
	$(RUN) bash scripts/make_fixture.sh $(if $(FORCE),--force)

example:         ## render the synthetic fixture end to end -> output/founder_story/ (all formats)
	$(RUN) bash -c "scripts/make_fixture.sh && hook-editor run tests/fixtures/founder_story.mp4 --config tests/fixture_config.yaml"

test:            ## run all tests in the container (generates the fixture first if needed)
	$(RUN) bash -c "scripts/make_fixture.sh && make test-local"

test-local:      ## run all tests on this machine (used inside the container / CI)
	pytest
	cd render && npm test

clean:           ## delete work/ and output/ contents (keeps your input/ and assets/)
	find work output -mindepth 1 ! -name .gitkeep -exec rm -rf {} +
