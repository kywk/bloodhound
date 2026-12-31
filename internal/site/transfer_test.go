package site

import (
	"compress/gzip"
	"io"
	"net/http/httptest"
	"regexp"
	"strings"
	"testing"
	"testing/fstest"

	"bloodhound/internal/ai"
)

func fetch(s *Server, method, path string, headers ...string) *httptest.ResponseRecorder {
	r := httptest.NewRequest(method, "http://127.0.0.1"+path, nil)
	r.Header.Set("Authorization", "Bearer proxy")
	r.Header.Set("X-Bloodhound-User", "analyst")
	r.Header.Set("X-Bloodhound-Project", "demo")
	for i := 0; i < len(headers); i += 2 {
		r.Header.Set(headers[i], headers[i+1])
	}
	w := httptest.NewRecorder()
	s.ServeHTTP(w, r)
	return w
}

func unzip(t *testing.T, w *httptest.ResponseRecorder) string {
	t.Helper()
	if w.Header().Get("Content-Encoding") != "gzip" {
		t.Fatal("not compressed", w.Header())
	}
	z, err := gzip.NewReader(w.Body)
	if err != nil {
		t.Fatal(err)
	}
	body, err := io.ReadAll(z)
	if err != nil {
		t.Fatal(err)
	}
	return string(body)
}

func TestAssets(t *testing.T) {
	script := strings.Repeat("export const demo = 1;\n", 100)
	s, err := New(t.Context(), "", demoPath, t.TempDir(), fstest.MapFS{
		"index.html":            {Data: []byte(`<!doctype html><a href="/">home</a><script src="/app.js"></script>`)},
		"app.js":                {Data: []byte(script)},
		"brand/mark.png":        {Data: []byte("\x89PNG" + strings.Repeat("x", 2000))},
		"locales/en/shell.json": {Data: []byte(`{"title":"` + strings.Repeat("text ", 400) + `"}`)},
	})
	if err != nil {
		t.Fatal(err)
	}
	if w := fetch(s, "GET", "/"); w.Code != 200 || !strings.Contains(w.Body.String(), "home") || !strings.HasPrefix(w.Header().Get("Content-Type"), "text/html") {
		t.Fatal(w)
	}
	plain := fetch(s, "GET", "/app.js")
	tag := plain.Header().Get("ETag")
	if plain.Body.String() != script || tag == "" || plain.Header().Get("Cache-Control") != "no-cache" ||
		plain.Header().Get("Vary") != "Accept-Encoding" || !strings.HasPrefix(plain.Header().Get("Content-Type"), "text/javascript") {
		t.Fatal(plain.Header())
	}
	small := fetch(s, "GET", "/app.js", "Accept-Encoding", "br, gzip")
	if small.Body.Len()*4 > len(script) || unzip(t, small) != script {
		t.Fatal("compressed copy differs")
	}
	if w := fetch(s, "GET", "/app.js", "Accept-Encoding", "gzip;q=0"); w.Header().Get("Content-Encoding") != "" {
		t.Fatal("client refused gzip")
	}
	for _, encoding := range []string{"", "gzip"} {
		w := fetch(s, "GET", "/app.js", "If-None-Match", tag, "Accept-Encoding", encoding)
		if w.Code != 304 || w.Body.Len() != 0 || w.Header().Get("X-Content-Type-Options") != "nosniff" {
			t.Fatal(w)
		}
	}
	if w := fetch(s, "GET", "/brand/mark.png", "Accept-Encoding", "gzip"); w.Code != 200 || w.Header().Get("Content-Encoding") != "" {
		t.Fatal("images are already compressed", w.Header())
	}
	if w := fetch(s, "HEAD", "/app.js"); w.Code != 200 || w.Body.Len() != 0 {
		t.Fatal(w)
	}
	if w := fetch(s, "GET", "/locales/en/shell.json", "Accept-Encoding", "gzip"); w.Code != 200 || w.Header().Get("Content-Encoding") != "gzip" ||
		w.Header().Get("Content-Type") != "application/json" {
		t.Fatal("language packs are compressed", w.Header())
	}
	// Pages point at files that never change below one release path.
	home := fetch(s, "GET", "/")
	link := regexp.MustCompile(`src="(/v/[0-9a-f]{12})/app\.js"`).FindStringSubmatch(home.Body.String())
	if link == nil || home.Header().Get("Cache-Control") != "no-cache" || strings.Contains(home.Body.String(), `href="/v/`) {
		t.Fatal(home.Body.String(), home.Header())
	}
	fixed := fetch(s, "GET", link[1]+"/app.js")
	if fixed.Body.String() != script || !strings.Contains(fixed.Header().Get("Cache-Control"), "immutable") {
		t.Fatal(fixed.Header())
	}
	if w := fetch(s, "GET", "/v/000000000000/app.js"); w.Body.String() != script || w.Header().Get("Cache-Control") != "no-cache" {
		t.Fatal("another release", w.Code, w.Header())
	}
	for _, path := range []string{link[1], link[1] + "/", link[1] + "/index.html", "/v/", "/v/x", "/v/x/index.html"} {
		if w := fetch(s, "GET", path); w.Code != 404 {
			t.Fatal(path, w.Code)
		}
	}
	// Directory names must not list the embedded files.
	for _, path := range []string{"/brand/", "/brand", "/missing.js"} {
		if w := fetch(s, "GET", path); w.Code != 404 || strings.Contains(w.Body.String(), "mark.png") {
			t.Fatal(path, w.Code, w.Body.String())
		}
	}
}

func TestDataCompression(t *testing.T) {
	s, _ := fixture(t, ai.Provider{})
	plain := fetch(s, "GET", "/api/graph?at=2026-12-25T00:00:00Z")
	if plain.Code != 200 || plain.Header().Get("Content-Encoding") != "" || plain.Header().Get("Cache-Control") != "no-store" {
		t.Fatal(plain)
	}
	own := []string{"Accept-Encoding", "gzip", "Sec-Fetch-Site", "same-origin"}
	if w := fetch(s, "GET", "/api/graph?at=2026-12-25T00:00:00Z", own...); unzip(t, w) != plain.Body.String() || w.Header().Get("Cache-Control") != "no-store" {
		t.Fatal("compressed answer differs")
	}
	// A foreign page must not measure how its input compresses beside private data.
	for _, site := range []string{"", "cross-site", "same-site"} {
		if w := fetch(s, "GET", "/api/graph", "Accept-Encoding", "gzip", "Sec-Fetch-Site", site); w.Header().Get("Content-Encoding") != "" {
			t.Fatal(site, w.Header())
		}
	}
	r := submit(t, s, change)
	path := "/api/reports/" + r.ID
	full := fetch(s, "GET", path)
	zipped := fetch(s, "GET", path, own...)
	tag := zipped.Header().Get("ETag")
	if unzip(t, zipped) != full.Body.String() || tag == "" || tag != full.Header().Get("ETag") {
		t.Fatal(tag, full.Header())
	}
	if w := fetch(s, "GET", path, append(own, "If-None-Match", tag)...); w.Code != 304 || w.Body.Len() != 0 {
		t.Fatal(w)
	}
	if w := fetch(s, "GET", "/api/reports/none", own...); w.Code != 404 || w.Header().Get("Content-Encoding") != "" {
		t.Fatal(w)
	}
}
