# =============================================================================
# devpods Makefile
#
# install.sh is the one implementation; this file is a thin wrapper over it so
# distro packaging can set DESTDIR and PREFIX. The two used to be separate
# install paths with different behaviour -- only install.sh managed $PATH, only
# this file honoured DESTDIR -- which is how a package ends up with two ways to
# install it that disagree.
#
# This is NOT the bootstrap entry point: make is not installed on a bare
# Debian. ./bootstrap and package.meta both name install.sh.
#
# --no-path is deliberate here. A package build must not write a PATH line into
# whichever home directory the build happens to run as.
# =============================================================================
PREFIX ?= $(HOME)/.local
BINDIR ?= $(PREFIX)/bin

.PHONY: all install uninstall test lint

all:
	@echo "Run 'make install' to install devpods to $(DESTDIR)$(BINDIR)/devpods"
	@echo "Run 'make test' to execute the automated test suite"

install:
	./install.sh --bin-dir "$(DESTDIR)$(BINDIR)" --no-path

uninstall:
	./install.sh --bin-dir "$(DESTDIR)$(BINDIR)" --uninstall --no-path

test:
	@bash tests/test_devpods.sh

lint:
	@if command -v shellcheck >/dev/null 2>&1; then \
		shellcheck -x devpods install.sh tests/test_devpods.sh && echo "ShellCheck passed!"; \
	else \
		bash -n devpods && bash -n install.sh && bash -n tests/test_devpods.sh && echo "Bash syntax check passed!"; \
	fi
