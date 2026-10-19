# =============================================================================
# devpods Makefile
#
# A convenience wrapper over the two things you can do to this tool locally.
# It is NOT the bootstrap entry point: make is not installed on a bare Debian,
# and ./bootstrap and package.meta both name install.sh.
#
# There used to be install/uninstall targets here honouring DESTDIR and PREFIX,
# from when devpods was installed onto $PATH. It is a tools/ package now: the
# whole of installing it is "copy payload/ to ~/Programs/devpods", which
# install.sh does and which has no prefix to set. A target that wrapped that
# would only be a slower way to type it.
# =============================================================================
.PHONY: all test lint

all:
	@echo "Run 'make test' to execute the automated test suite"
	@echo "Run './install.sh --help' to see how it is installed"

test:
	@bash tests/test_devpods.sh

lint:
	@if command -v shellcheck >/dev/null 2>&1; then \
		shellcheck -x payload/devpods install.sh tests/test_devpods.sh && echo "ShellCheck passed!"; \
	else \
		bash -n payload/devpods && bash -n install.sh && bash -n tests/test_devpods.sh && echo "Bash syntax check passed!"; \
	fi
