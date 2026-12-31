package site

import (
	"bytes"
	"compress/gzip"
	"crypto/sha256"
	"encoding/json"
	"fmt"
	"io/fs"
	"mime"
	"net/http"
	"path"
	"regexp"
	"strconv"
	"strings"
	"sync"
	"time"

	"bloodhound/internal/message"
)

// Compressing less than one network packet saves nothing.
const compressFrom = 1400

var zippers = sync.Pool{New: func() any {
	z, _ := gzip.NewWriterLevel(nil, gzip.BestSpeed)
	return z
}}

func acceptsGzip(r *http.Request) bool {
	for part := range strings.SplitSeq(r.Header.Get("Accept-Encoding"), ",") {
		name, params, _ := strings.Cut(part, ";")
		if strings.TrimSpace(name) != "gzip" {
			continue
		}
		q, weighted := strings.CutPrefix(strings.TrimSpace(params), "q=")
		weight, err := strconv.ParseFloat(q, 64)
		return !weighted || err == nil && weight > 0
	}
	return false
}

// Private answers can repeat request input. Compress them only for our own
// pages, so a foreign page cannot probe the content through response sizes.
func compressible(r *http.Request, size int) bool {
	return size >= compressFrom && r.Header.Get("Sec-Fetch-Site") == "same-origin" && acceptsGzip(r)
}

func respond(w http.ResponseWriter, r *http.Request, status int, v any) {
	var body bytes.Buffer
	if err := json.NewEncoder(&body).Encode(v); err != nil {
		fail(w, 500, responseFailed)
		return
	}
	writeJSON(w, r, status, body.Bytes())
}

func writeJSON(w http.ResponseWriter, r *http.Request, status int, body []byte) {
	h := w.Header()
	h.Set("Content-Type", "application/json; charset=utf-8")
	h.Set("Vary", "Accept-Encoding, Sec-Fetch-Site")
	if !compressible(r, len(body)) {
		w.WriteHeader(status)
		w.Write(body)
		return
	}
	h.Set("Content-Encoding", "gzip")
	w.WriteHeader(status)
	z := zippers.Get().(*gzip.Writer)
	defer zippers.Put(z)
	z.Reset(w)
	z.Write(body)
	z.Close()
}

func fail(w http.ResponseWriter, status int, m message.Message) {
	w.Header().Set("Content-Type", "application/json; charset=utf-8")
	w.WriteHeader(status)
	json.NewEncoder(w).Encode(struct {
		Error string `json:"error"`
		message.Note
	}{m.Error(), m.Note})
}

// Only issue a validator for the public report, after authorization and
// evidence checks. It saves repeat transfers, never an authorization check.
// The tag is weak because both encodings of one report share it.
func respondReport(w http.ResponseWriter, r *http.Request, data report) {
	var body bytes.Buffer
	if err := json.NewEncoder(&body).Encode(data); err != nil {
		fail(w, 500, reportFailed)
		return
	}
	w.Header().Set("ETag", weakTag(body.Bytes()))
	if r.Method == http.MethodPost {
		writeJSON(w, r, http.StatusCreated, body.Bytes())
		return
	}
	if tagMatches(r, w.Header().Get("ETag")) {
		w.WriteHeader(http.StatusNotModified)
		return
	}
	writeJSON(w, r, http.StatusOK, body.Bytes())
}

func weakTag(body []byte) string {
	return fmt.Sprintf(`W/"%x"`, sha256.Sum256(body))
}

func tagMatches(r *http.Request, tag string) bool {
	for given := range strings.SplitSeq(r.Header.Get("If-None-Match"), ",") {
		given = strings.TrimSpace(given)
		if given == "*" || strings.TrimPrefix(given, "W/") == strings.TrimPrefix(tag, "W/") {
			return true
		}
	}
	return false
}

type asset struct {
	kind, tag    string
	body, zipped []byte
}

func newAsset(name string, body []byte) asset {
	a := asset{kind: mime.TypeByExtension(path.Ext(name)), tag: weakTag(body), body: body}
	if a.kind == "" {
		a.kind = http.DetectContentType(body)
	}
	if strings.HasPrefix(a.kind, "text/") || strings.HasPrefix(a.kind, "image/svg") || a.kind == "application/json" {
		var zipped bytes.Buffer
		z, _ := gzip.NewWriterLevel(&zipped, gzip.BestCompression)
		z.Write(body)
		z.Close()
		if zipped.Len() < len(body) {
			a.zipped = zipped.Bytes()
		}
	}
	return a
}

var assetLink = regexp.MustCompile(`((?:href|src)=")(/[^"]+\.(?:css|js|svg)")`)

// Embedded files carry no modification time, so hash and compress them once at
// startup. Pages load their files below /v/<release>/, which browsers keep
// without asking again. Relative imports stay below it, so one page never mixes
// two releases. Pages and plain paths are confirmed on every visit.
func newAssets(files fs.FS) (http.Handler, error) {
	assets, pages := map[string]asset{}, map[string][]byte{}
	release := sha256.New()
	err := fs.WalkDir(files, ".", func(name string, entry fs.DirEntry, err error) error {
		if err != nil || entry.IsDir() {
			return err
		}
		body, err := fs.ReadFile(files, name)
		if err != nil {
			return err
		}
		fmt.Fprintf(release, "%s %x\n", name, sha256.Sum256(body))
		if path.Ext(name) == ".html" {
			pages["/"+name] = body
		} else {
			assets["/"+name] = newAsset(name, body)
		}
		return nil
	})
	current := fmt.Sprintf("/v/%x", release.Sum(nil)[:6])
	for name, body := range pages {
		assets[name] = newAsset(name, assetLink.ReplaceAll(body, []byte("${1}"+current+"${2}")))
	}
	if home, ok := assets["/index.html"]; ok {
		assets["/"] = home
	}
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		name, fixed := strings.CutPrefix(r.URL.Path, current)
		if !fixed && strings.HasPrefix(name, "/v/") {
			// A page from another release still gets a working file, uncached.
			_, name, _ = strings.Cut(name[len("/v/"):], "/")
			name = "/" + name
		}
		a, ok := assets[name]
		if !ok || name != r.URL.Path && pages[name] != nil || name == "/" && r.URL.Path != "/" {
			http.NotFound(w, r)
			return
		}
		h := w.Header()
		h.Set("Cache-Control", "no-cache")
		if fixed {
			h.Set("Cache-Control", "public, max-age=31536000, immutable")
		}
		h.Set("Content-Type", a.kind)
		h.Set("ETag", a.tag)
		body := a.body
		if a.zipped != nil {
			h.Set("Vary", "Accept-Encoding")
			if acceptsGzip(r) {
				h.Set("Content-Encoding", "gzip")
				body = a.zipped
			}
		}
		http.ServeContent(w, r, "", time.Time{}, bytes.NewReader(body))
	}), err
}
