package site

import (
	"os"
	"sync"
	"time"

	"bloodhound/internal/impact"
)

// Contracts are configured files that change with a release, while every report
// view checks them again. Decode each version of a file once.
type decodedSource struct {
	info    os.FileInfo
	catalog impact.Catalog
}

// A write within the clock resolution can keep the same size and time. Trust
// only files that had settled before they were read.
const sourceSettled = 2 * time.Second

var sources sync.Map // path -> decodedSource

// readSource shares its result between requests. Callers must not modify it.
func readSource(path string) (impact.Catalog, error) {
	info, err := os.Stat(path)
	if err != nil {
		sources.Delete(path)
		return impact.Catalog{}, err
	}
	if v, ok := sources.Load(path); ok {
		known := v.(decodedSource)
		if os.SameFile(known.info, info) && known.info.Size() == info.Size() && known.info.ModTime().Equal(info.ModTime()) {
			return known.catalog, nil
		}
	}
	var c impact.Catalog
	settled := time.Since(info.ModTime()) > sourceSettled
	if err := readFile(path, &c); err != nil {
		sources.Delete(path)
		return impact.Catalog{}, err
	}
	if settled {
		sources.Store(path, decodedSource{info, c})
	} else {
		sources.Delete(path)
	}
	return c, nil
}
