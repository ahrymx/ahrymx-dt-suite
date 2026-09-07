# =============================================================================
# devpods Makefile
# =============================================================================
PREFIX ?= $(HOME)/.local
BINDIR ?= $(PREFIX)/bin

.PHONY: all install uninstall test lint

all:
	@echo "Run 'make install' to install devpods to $(BINDIR)/devpods"
	@echo "Run 'make test' to execute automated test suite"

install:
	@mkdir -p "$(DESTDIR)$(BINDIR)"
	install -m 0755 devpods "$(DESTDIR)$(BINDIR)/devpods"
	@echo "devpods successfully installed to $(DESTDIR)$(BINDIR)/devpods"
	@if ! echo "$$PATH" | grep -q "$(BINDIR)"; then \
		echo "Note: Ensure $(BINDIR) is added to your PATH."; \
	fi

uninstall:
	rm -f "$(DESTDIR)$(BINDIR)/devpods"
	@echo "devpods removed from $(DESTDIR)$(BINDIR)/devpods"

test:
	@bash tests/test_devpods.sh

lint:
	@if command -v shellcheck >/dev/null 2>&1; then \
		shellcheck devpods install.sh tests/test_devpods.sh && echo "ShellCheck passed!"; \
	else \
		bash -n devpods && bash -n install.sh && bash -n tests/test_devpods.sh && echo "Bash syntax check passed!"; \
	fi
