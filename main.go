package main

import (
	"context"
	"embed"
	"flag"
	"io/fs"
	"log"
	"net"
	"net/http"
	"os"
	"os/signal"
	"syscall"
	"time"

	"bloodhound/internal/site"
)

//go:embed web
var assets embed.FS

func main() {
	addr := flag.String("listen", "127.0.0.1:8765", "loopback host:port for local use or a trusted reverse proxy")
	config := flag.String("site", "", "private JSON site configuration")
	demo := flag.Bool("demo", false, "use only synthetic fixtures")
	dir := flag.String("data", "", "private report directory (required)")
	flag.Parse()
	host, _, err := net.SplitHostPort(*addr)
	if err != nil || !net.ParseIP(host).IsLoopback() {
		log.Fatal("請綁定本機迴路 IP，正式環境由站點反向代理轉接")
	}
	source := ""
	if *demo {
		source = "fixtures/go-demo/catalog.json"
	}
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	files, _ := fs.Sub(assets, "web")
	handler, err := site.New(ctx, *config, source, *dir, files)
	if err != nil {
		log.Fatal(err)
	}
	server := http.Server{Addr: *addr, Handler: handler, ReadHeaderTimeout: 5 * time.Second, ReadTimeout: 15 * time.Second, IdleTimeout: 60 * time.Second}
	listener, err := net.Listen("tcp", *addr)
	if err != nil {
		log.Fatal(err)
	}
	log.Printf("Bloodhound http://%s", listener.Addr())
	go func() {
		<-ctx.Done()
		deadline, stop := context.WithTimeout(context.Background(), 10*time.Second)
		defer stop()
		server.Shutdown(deadline)
	}()
	if err := server.Serve(listener); err != nil && err != http.ErrServerClosed {
		log.Fatal(err)
	}
}
