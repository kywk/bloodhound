#!/usr/bin/env bash
# RU-21 靜態驗收：通訊只經 Rudy、go.mod 沒有 replace、正式程式不連結 rudytest。
# Go 快取依根目錄 README 設定。
set -euo pipefail
cd "$(dirname "$0")/../.."
failed=0
bad() { echo "不通過：$*" >&2; failed=1; }

if grep -nE '^[[:space:]]*replace([[:space:]]|\()' go.mod; then bad "go.mod 有 replace"; fi
[[ ! -e go.work ]] || bad "有 go.work"
grep -qE '^go 1\.26(\.[0-9]+)?$' go.mod || bad "go.mod 的 Go 下限不是 1.26"
rudy=$(awk '$1=="github.com/kywk/rudy"{print $2} $1=="require"&&$2=="github.com/kywk/rudy"{print $3}' go.mod)
echo "Rudy 版本：${rudy:-無}"
[[ $rudy =~ ^v[0-9]+\.[0-9]+\.[0-9]+$ ]] || bad "沒有以正式版號引用 Rudy"

# 不得自行實作 HTTP、A2A、Corgi 探索與簽章。只看正式程式。
sources=()
while IFS= read -r file; do sources+=("$file"); done < <(find . -name '*.go' ! -name '*_test.go' ! -path './tests/*' ! -path './.local/*' ! -path './local/*')
for pattern in 'http\.NewRequest' 'http\.Client\{' '/message:send' '/v1/chat/completions' 'jwks\.json' 'crypto/ed25519' 'corgi\.internal/ext'; do
    if grep -nE "$pattern" "${sources[@]}"; then bad "正式程式含 $pattern"; fi
done

deps=$(GOFLAGS=-mod=readonly go list -deps .)
grep -q '^github.com/kywk/rudy' <<<"$deps" || bad "正式程式沒有使用 Rudy"
if grep -nE '^(github\.com/kywk/rudy/rudytest|testing|net/http/httptest)$' <<<"$deps"; then bad "正式程式連結了測試套件"; fi
GOFLAGS=-mod=readonly go mod verify >/dev/null || bad "模組校驗失敗"

[[ $failed == 0 ]] && echo "通過"
exit $failed
