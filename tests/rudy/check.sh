#!/usr/bin/env bash
# RU-21 靜態驗收：舊通訊程式已移除、go.mod 沒有 replace、正式程式不連結 rudytest。
# 在 Bloodhound 工作樹根目錄執行，Go 環境由呼叫端提供（scripts/isolated.sh）。
set -euo pipefail
cd "$(dirname "$0")/../.."
failed=0
bad() { echo "不通過：$*" >&2; failed=1; }

if grep -nE '^[[:space:]]*replace([[:space:]]|\()' go.mod; then bad "go.mod 有 replace"; fi
[[ ! -e go.work ]] || bad "有 go.work"
grep -qE '^go 1\.26(\.[0-9]+)?$' go.mod || bad "go.mod 的 Go 下限不是 1.26"
rudy=$(awk '$1=="github.com/kywk/rudy"{print $2} $1=="require"&&$2=="github.com/kywk/rudy"{print $3}' go.mod)
echo "Rudy 版本：${rudy:-無}"
[[ $rudy =~ ^v0\.(0\.0-[0-9]{14}-[0-9a-f]{12}|[1-9][0-9]*\.[0-9]+)$ ]] || bad "沒有以精確版本引用 Rudy"
[[ $rudy != *-1231d7792e61 && $rudy != *-5549240ab71a ]] || bad "仍使用缺少回應上限或 JSON 物件模式的舊候選版"

# 自行實作的 HTTP、A2A、Corgi 探索與簽章程式須移除。只看正式程式。
sources=()
while IFS= read -r file; do sources+=("$file"); done < <(find . -name '*.go' ! -name '*_test.go' ! -path './tests/*' ! -path './.local/*' ! -path './local/*')
for pattern in 'http\.NewRequest' 'http\.Client\{' '/message:send' '/v1/chat/completions' 'jwks\.json' 'crypto/ed25519' 'corgi\.internal/ext'; do
    if grep -nE "$pattern" "${sources[@]}"; then bad "正式程式仍含 $pattern"; fi
done
for file in internal/ai/a2a.go internal/ai/http.go internal/ai/corgi.go; do
    if [[ -e $file ]] && grep -qE '"net/http|"net"|crypto/' "$file"; then bad "$file 仍自行連線或驗簽"; fi
done

deps=$(GOFLAGS=-mod=readonly go list -deps .)
grep -q '^github.com/kywk/rudy' <<<"$deps" || bad "正式程式沒有使用 Rudy"
if grep -nE '^(github\.com/kywk/rudy/rudytest|testing|net/http/httptest)$' <<<"$deps"; then bad "正式程式連結了測試套件"; fi
GOFLAGS=-mod=readonly go mod verify >/dev/null || bad "模組校驗失敗"

[[ $failed == 0 ]] && echo "通過"
exit $failed
