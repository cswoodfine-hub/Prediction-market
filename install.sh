#!/usr/bin/env sh
# Prediction Market - Install Script
# Usage: curl -fsSL https://raw.githubusercontent.com/cswoodfine-hub/Prediction-market/main/install.sh | sh

set -e

# ─── Colors ───────────────────────────────────────────────────────────────────
if [ -t 1 ]; then
  BOLD='\033[1m'
  RED='\033[0;31m'
  GREEN='\033[0;32m'
  YELLOW='\033[0;33m'
  CYAN='\033[0;36m'
  RESET='\033[0m'
else
  BOLD=''
  RED=''
  GREEN=''
  YELLOW=''
  CYAN=''
  RESET=''
fi

# ─── Helpers ──────────────────────────────────────────────────────────────────
info()    { printf "${CYAN}  info${RESET}  %s\n" "$*"; }
success() { printf "${GREEN}    ok${RESET}  %s\n" "$*"; }
warn()    { printf "${YELLOW}  warn${RESET}  %s\n" "$*"; }
error()   { printf "${RED} error${RESET}  %s\n" "$*" >&2; exit 1; }
step()    { printf "\n${BOLD}==> %s${RESET}\n" "$*"; }

# ─── OS / Arch detection ──────────────────────────────────────────────────────
detect_os() {
  OS="$(uname -s)"
  ARCH="$(uname -m)"
  case "$OS" in
    Linux*)  OS_TYPE="linux" ;;
    Darwin*) OS_TYPE="macos" ;;
    *)       error "Unsupported operating system: $OS" ;;
  esac
  case "$ARCH" in
    x86_64|amd64) ARCH_TYPE="x86_64" ;;
    arm64|aarch64) ARCH_TYPE="arm64" ;;
    *) error "Unsupported architecture: $ARCH" ;;
  esac
  info "Detected: $OS_TYPE / $ARCH_TYPE"
}

# ─── Dependency checks ────────────────────────────────────────────────────────
check_command() {
  if command -v "$1" >/dev/null 2>&1; then
    success "$1 is available ($(command -v "$1"))"
    return 0
  else
    return 1
  fi
}

check_node() {
  if ! check_command node; then
    error "Node.js is required but not installed.\n  Install it from https://nodejs.org or via your package manager:\n  - macOS:  brew install node\n  - Ubuntu: sudo apt install nodejs npm\n  - Fedora: sudo dnf install nodejs"
  fi
  NODE_VERSION="$(node --version | sed 's/v//')"
  NODE_MAJOR="$(echo "$NODE_VERSION" | cut -d. -f1)"
  if [ "$NODE_MAJOR" -lt 18 ]; then
    error "Node.js >= 18 is required (found v$NODE_VERSION). Please upgrade: https://nodejs.org"
  fi
  success "Node.js v$NODE_VERSION"
}

check_npm_or_pnpm() {
  if check_command pnpm; then
    PKG_MANAGER="pnpm"
  elif check_command npm; then
    PKG_MANAGER="npm"
  else
    error "npm or pnpm is required but not installed."
  fi
  info "Using package manager: $PKG_MANAGER"
}

check_git() {
  if ! check_command git; then
    error "git is required but not installed.\n  - macOS:  xcode-select --install\n  - Ubuntu: sudo apt install git\n  - Fedora: sudo dnf install git"
  fi
}

# ─── Installation directory ───────────────────────────────────────────────────
resolve_install_dir() {
  if [ -n "$PREDICTION_MARKET_DIR" ]; then
    INSTALL_DIR="$PREDICTION_MARKET_DIR"
  else
    INSTALL_DIR="$HOME/.prediction-market"
  fi
  info "Install directory: $INSTALL_DIR"
}

# ─── Clone or update repo ─────────────────────────────────────────────────────
REPO_URL="https://github.com/cswoodfine-hub/Prediction-market.git"

clone_or_update() {
  if [ -d "$INSTALL_DIR/.git" ]; then
    step "Updating existing installation"
    git -C "$INSTALL_DIR" fetch --quiet origin
    git -C "$INSTALL_DIR" reset --quiet --hard origin/main
    success "Updated to latest version"
  else
    step "Cloning repository"
    git clone --quiet "$REPO_URL" "$INSTALL_DIR"
    success "Repository cloned to $INSTALL_DIR"
  fi
}

# ─── Install dependencies ─────────────────────────────────────────────────────
install_deps() {
  step "Installing dependencies"
  cd "$INSTALL_DIR"

  if [ "$PKG_MANAGER" = "pnpm" ]; then
    pnpm install --frozen-lockfile --silent
  else
    npm ci --silent
  fi
  success "Dependencies installed"
}

# ─── Environment setup ────────────────────────────────────────────────────────
setup_env() {
  step "Setting up environment"
  cd "$INSTALL_DIR"

  if [ ! -f ".env" ] && [ -f ".env.example" ]; then
    cp .env.example .env
    warn ".env created from .env.example — please review and update it before running."
  elif [ -f ".env" ]; then
    info ".env already exists, skipping."
  else
    warn "No .env.example found. You may need to create a .env file manually."
  fi
}

# ─── Build ────────────────────────────────────────────────────────────────────
build_project() {
  step "Building project"
  cd "$INSTALL_DIR"

  if [ "$PKG_MANAGER" = "pnpm" ]; then
    pnpm run build --silent 2>/dev/null || warn "No build step found, skipping."
  else
    npm run build --silent 2>/dev/null || warn "No build step found, skipping."
  fi
}

# ─── PATH setup ───────────────────────────────────────────────────────────────
setup_path() {
  BIN_DIR="$INSTALL_DIR/bin"
  if [ ! -d "$BIN_DIR" ]; then
    return
  fi

  SHELL_RC=""
  case "$SHELL" in
    */zsh)  SHELL_RC="$HOME/.zshrc" ;;
    */bash) SHELL_RC="$HOME/.bashrc" ;;
    */fish) SHELL_RC="$HOME/.config/fish/config.fish" ;;
  esac

  if [ -n "$SHELL_RC" ] && [ -f "$SHELL_RC" ]; then
    PATH_LINE="export PATH=\"$BIN_DIR:\$PATH\""
    if ! grep -qF "$BIN_DIR" "$SHELL_RC" 2>/dev/null; then
      printf '\n# Prediction Market\n%s\n' "$PATH_LINE" >> "$SHELL_RC"
      info "Added $BIN_DIR to PATH in $SHELL_RC"
      info "Run: source $SHELL_RC  (or open a new terminal)"
    fi
  fi
}

# ─── Print summary ────────────────────────────────────────────────────────────
print_summary() {
  printf "\n"
  printf "${GREEN}${BOLD}Prediction Market installed successfully!${RESET}\n"
  printf "\n"
  printf "  Location : %s\n" "$INSTALL_DIR"
  printf "\n"
  printf "  Get started:\n"
  printf "    cd %s\n" "$INSTALL_DIR"
  printf "    cp .env.example .env   # configure your settings\n"
  printf "    %s run dev             # start development server\n" "$PKG_MANAGER"
  printf "\n"
  printf "  Documentation:\n"
  printf "    https://github.com/cswoodfine-hub/Prediction-market#readme\n"
  printf "\n"
}

# ─── Main ─────────────────────────────────────────────────────────────────────
main() {
  printf "\n${BOLD}Prediction Market Installer${RESET}\n"
  printf "──────────────────────────────────────\n"

  step "Checking system requirements"
  detect_os
  check_git
  check_node
  check_npm_or_pnpm

  resolve_install_dir
  clone_or_update
  install_deps
  setup_env
  build_project
  setup_path
  print_summary
}

main
