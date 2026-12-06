#!/bin/sh
# Builds the browser client into web/www (static files, ready for GitHub Pages).
set -e
cd "$(dirname "$0")"
# ring needs a clang that can target wasm (Apple's clang can't): brew install llvm
LLVM="$(brew --prefix llvm 2>/dev/null || echo /usr/local/opt/llvm)/bin"
export CC_wasm32_unknown_unknown="$LLVM/clang" AR_wasm32_unknown_unknown="$LLVM/llvm-ar"
wasm-pack build --target web --release --out-dir www/pkg --no-typescript
rm -f www/pkg/.gitignore www/pkg/package.json www/pkg/README.md
echo "Built web/www. Test locally: (cd web/www && python3 -m http.server 8080)"
