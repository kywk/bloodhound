# RU-21 獨立驗收

[English](README.md) | 繁體中文

黑箱案例在 `internal/site/rudy_*_test.go`（`package site_test`），只使用 `site.New` 與 HTTP 入口，三管道由 Rudy 的 `rudytest` 提供。預期值取自 Rudy `docs/tracking/p6.md` 的 RU-21 切換約定、PM 裁定與驗收矩陣。只用合成資料。`check.sh` 另核對通訊只經 Rudy，且以正式版號引用。

```sh
# 隔離快取依開發指南設定，Rudy 由公開 Go 代理下載。
go test -count=1 -run '^TestRudy' ./internal/site
bash tests/rudy/check.sh
```

故障與重啟案例每個子案各開一組本機服務，勿與其他大量連線測試同時執行。需要 Rudy `v0.2.0` 以上。
