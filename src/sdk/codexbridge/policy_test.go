package codexbridge

import (
	"bytes"
	"context"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"testing"
	"time"
)

func TestBridgeInstallationPolicy(t *testing.T) {
	s, err := NewServer(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	path := filepath.Join(t.TempDir(), "endpoints.json")
	if err = os.WriteFile(path, []byte(`["127.0.0.1:1080","[::1]:1081"]`), 0600); err != nil {
		t.Fatal(err)
	}
	if err = s.LoadEndpointPolicy(path); err != nil {
		t.Fatal(err)
	}
	for _, item := range []struct {
		url    string
		status int
	}{
		{"socks5h://user:password@127.0.0.1:1080", 200},
		{"socks5h://[::1]:1081", 200},
		{"socks5h://127.0.0.1:1081", 403},
		{"socks5h://192.0.2.1:1080", 403},
	} {
		w := httptest.NewRecorder()
		r := httptest.NewRequest(http.MethodPut, "/proxies", bytes.NewBufferString(`{"id":"a","url":"`+item.url+`","enabled":true}`))
		s.ServeHTTP(w, r)
		if w.Code != item.status {
			t.Fatalf("%s: %d %s", item.url, w.Code, w.Body.String())
		}
	}
	// Fail closed on malformed policy, and permit zero endpoints at installation.
	w := httptest.NewRecorder()
	s.ServeHTTP(w, httptest.NewRequest(http.MethodPut, "/proxies", bytes.NewBufferString(`{"id":"a","url":"socks5h://192.0.2.1:1080","enabled":false}`)))
	if w.Code != 200 {
		t.Fatal("operators must still be able to disable an out-of-policy proxy", w.Code)
	}
	for _, raw := range []string{`["example.com:1080"]`, `["127.0.0.1:0"]`, `["127.0.0.1:65536"]`, `nullx`} {
		os.WriteFile(path, []byte(raw), 0600)
		if s.LoadEndpointPolicy(path) == nil {
			t.Fatal("accepted invalid policy", raw)
		}
	}
	os.WriteFile(path, []byte(`[]`), 0600)
	if err = s.LoadEndpointPolicy(path); err != nil {
		t.Fatal(err)
	}
	if s.endpointAllowed(Proxy{URL: "socks5h://127.0.0.1:1080"}) {
		t.Fatal("empty policy must deny")
	}
}

func TestBridgeSharedSocketPermissions(t *testing.T) {
	s, err := NewServer(t.TempDir())
	if err != nil {
		t.Fatal(err)
	}
	gid := os.Getgid()
	s.SocketGID = &gid
	dir := filepath.Join(t.TempDir(), "sockets")
	ctx, cancel := context.WithCancel(context.Background())
	defer cancel()
	done := make(chan error, 1)
	go func() { done <- s.Run(ctx, dir) }()
	deadline := time.Now().Add(3 * time.Second)
	for {
		info, err := os.Stat(filepath.Join(dir, "admin.sock"))
		if err == nil && info.Mode().Perm() == 0660 {
			break
		}
		if time.Now().After(deadline) {
			t.Fatal("shared socket missing or wrong mode", err)
		}
		time.Sleep(10 * time.Millisecond)
	}
	info, err := os.Stat(dir)
	if err != nil || info.Mode().Perm() != 0750 {
		t.Fatal("incorrect directory permissions", err)
	}
	cancel()
	if err := <-done; err != nil {
		t.Fatal(err)
	}
}
