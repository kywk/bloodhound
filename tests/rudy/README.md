# RU-21 獨立驗收

黑箱案例在 `internal/site/rudy_*_test.go`（`package site_test`），只使用 `site.New` 與 HTTP 入口，三管道由 Rudy 的 `rudytest` 提供。預期值取自 Rudy `docs/tracking/p6.md` 的 RU-21 切換約定、PM 裁定與驗收矩陣。只用合成資料。

```sh
# 環境依 Rudy scripts/isolated.sh，GOPROXY 指向含候選版的本機來源。
go test -count=1 -run '^TestRudy' ./internal/site
bash tests/rudy/check.sh
```

故障與重啟案例每個子案各開一組本機服務，勿與其他大量連線測試同時執行。需要 Rudy `v0.0.0-20261224060041-50e04434f154` 以上。
