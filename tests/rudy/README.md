# RU-21 independent acceptance

English | [繁體中文](README.zh-TW.md)

The black-box cases are in `internal/site/rudy_*_test.go` (`package site_test`). They use only `site.New` and the HTTP entry points, with Rudy's `rudytest` standing in for the three channels. Expected values come from the RU-21 switch agreement in Rudy's `docs/tracking/p6.md`, the project manager's decisions and the acceptance matrix. All data is synthetic. `check.sh` also checks that communication goes only through Rudy and that Rudy is pinned to a released version.

```sh
# Set the isolated caches as in the development guide. Rudy downloads from the public Go proxy.
go test -count=1 -run '^TestRudy' ./internal/site
bash tests/rudy/check.sh
```

Each failure and restart subcase opens its own set of local services, so do not run them alongside other tests that open many connections. Rudy `v0.2.0` or later is required.
