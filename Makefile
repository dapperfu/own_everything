# Makefile : one place to run Own Everything. `make help` lists the targets.
# Reference: plans/20261220_204311_makefile-and-deb-package.md (Makefile TODO)
SHELL      := /bin/bash
PYTHON     ?= python3
PY312      ?= python3.12
CAD_VENV   ?= $(HOME)/.venvs/boardcad
AGENT_VENV ?= v10/work/.venv
AGENT_SDK  ?= claude-agent-sdk==0.2.190
PORT       ?= 8765
ARGS       ?=

PKG         := own-everything
PREFIX      := /opt/own_everything
DEB_FILE     = $(shell packaging/deb_name.sh $(PKG))
DEB_VERSION  = $(shell packaging/deb_name.sh -v $(PKG))
# left out of the package: the agent rules and plans (for working on the repo, not for running it)
DEB_EXCLUDE := ^(\.rules|\.claude/|plans/|CLAUDE\.md$$|\.gitmodules$$)

.PHONY: help run venvs cad-venv agent-venv vendor check ui-checks page service service-print test deb install-deb clean

help:                ## this list
	@grep -E '^[a-z-]+:.*## ' $(MAKEFILE_LIST) | awk -F':.*## ' '{printf "  make %-14s %s\n", $$1, $$2}'

run:                 ## start the dashboard on http://127.0.0.1:$(PORT)/ (ARGS="--no-lan" etc.)
	$(PYTHON) v10/work/serve.py --port $(PORT) $(ARGS)

venvs: cad-venv agent-venv ## both Python 3.12 environments the agent needs

cad-venv:            ## the CAD environment (about 1.7 GB) in $(CAD_VENV)
	test -x $(CAD_VENV)/bin/python || $(PY312) -m venv $(CAD_VENV)
	$(CAD_VENV)/bin/pip install -r requirements.txt

agent-venv:          ## the agent's environment (Claude Agent SDK) in $(AGENT_VENV)
	test -x $(AGENT_VENV)/bin/python || $(PY312) -m venv $(AGENT_VENV)
	$(AGENT_VENV)/bin/pip install $(AGENT_SDK)

vendor:              ## fetch the maker's bracket CAD (checked byte for byte)
	$(PYTHON) v10/parts/fetch_vendor_parts.py

check: vendor        ## the example's check round: CAD, drawings, every geometry and hand check (about an hour)
	bash v10/study/check_all.sh

ui-checks:           ## the browser checks (Node 22, Chrome)
	bash v10/study/ui_checks_all.sh

page:                ## rebuild the example's page without the stress maps
	cd v10/page && BOARD_PAGE_WITHOUT_STRESS=1 $(CAD_VENV)/bin/python build8.py

service:             ## start the dashboard at login (LaunchAgent / systemd user service)
	bash v10/work/install_service.sh --port $(PORT)

service-print:       ## show the service file, change nothing
	bash v10/work/install_service.sh --port $(PORT) --print

test:                ## the packaging tests
	bash packaging/test_deb_name.sh

deb: test            ## build build/deb/<name>.deb, which installs into /opt/own_everything
	rm -rf build/deb
	mkdir -p build/deb/root$(PREFIX)/bin build/deb/root/usr/bin build/deb/root/DEBIAN
	git ls-files -z | grep -zvE '$(DEB_EXCLUDE)' | tar --null -T - --no-recursion -cf - | tar -xf - -C build/deb/root$(PREFIX)
	install -m 0755 packaging/own-everything build/deb/root$(PREFIX)/bin/own-everything
	ln -s $(PREFIX)/bin/own-everything build/deb/root/usr/bin/own-everything
	sed -e 's/@VERSION@/$(DEB_VERSION)/' \
	    -e "s/@SIZE@/$$(du -sk build/deb/root | cut -f1)/" packaging/control.in > build/deb/root/DEBIAN/control
	fakeroot dpkg-deb --build -Zxz build/deb/root build/deb/$(DEB_FILE)
	@echo "built build/deb/$(DEB_FILE)"

install-deb: deb     ## build the .deb and install it with apt (asks for sudo)
	sudo apt install ./build/deb/$(DEB_FILE)

clean:               ## remove build/
	rm -rf build
