package codexbridge

import (
	"bytes"
	"context"
	"encoding/binary"
	"github.com/MoeForge/moego/json"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"os"
	"path/filepath"
	"strings"
	"sync"
	"testing"
	"time"
)

// The fake SOCKS listener never resolves the requested host. It records the
// domain and maps it to a local echo target, independently for each proxy.
func fakeSOCKS(t *testing.T, target, user string) (string, chan string, func()) {
	t.Helper()
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	seen := make(chan string, 32)
	var mu sync.Mutex
	active := map[net.Conn]bool{}
	stop := func() {
		_ = l.Close()
		mu.Lock()
		for c := range active {
			_ = c.Close()
		}
		mu.Unlock()
	}
	t.Cleanup(stop)
	go func() {
		for {
			c, err := l.Accept()
			if err != nil {
				return
			}
			mu.Lock()
			active[c] = true
			mu.Unlock()
			go func() {
				defer c.Close()
				defer func() { mu.Lock(); delete(active, c); mu.Unlock() }()
				_ = c.SetDeadline(time.Now().Add(5 * time.Second))
				read := func(n int) []byte {
					b := make([]byte, n)
					if _, err := io.ReadFull(c, b); err != nil {
						return nil
					}
					return b
				}
				h := read(2)
				if len(h) != 2 || h[0] != 5 {
					return
				}
				if read(int(h[1])) == nil {
					return
				}
				_, _ = c.Write([]byte{5, 2})
				h = read(2)
				if len(h) != 2 {
					return
				}
				u := read(int(h[1]))
				h = read(1)
				if len(h) != 1 {
					return
				}
				pw := read(int(h[0]))
				if string(u) != user || string(pw) != "fixture" {
					_, _ = c.Write([]byte{1, 1})
					return
				}
				_, _ = c.Write([]byte{1, 0})
				h = read(4)
				if len(h) != 4 || h[1] != 1 || h[3] != 3 {
					return
				}
				h = read(1)
				if len(h) != 1 {
					return
				}
				host := read(int(h[0]))
				port := read(2)
				if len(port) != 2 {
					return
				}
				seen <- string(host)
				dst, err := net.Dial("tcp", target)
				if err != nil {
					return
				}
				defer dst.Close()
				_, _ = c.Write([]byte{5, 0, 0, 1, 127, 0, 0, 1, byte(binary.BigEndian.Uint16(port) >> 8), port[1]})
				_ = c.SetDeadline(time.Time{})
				done := make(chan struct{}, 2)
				go func() { _, _ = io.Copy(dst, c); done <- struct{}{} }()
				go func() { _, _ = io.Copy(c, dst); done <- struct{}{} }()
				<-done
				_ = c.Close()
				_ = dst.Close()
				<-done
			}()
		}
	}()
	return "socks5h://" + user + ":fixture@" + l.Addr().String(), seen, stop
}

func setProxy(t *testing.T, s *Server, p Proxy) {
	t.Helper()
	b, _ := json.Marshal(p)
	w := httptest.NewRecorder()
	s.ServeHTTP(w, httptest.NewRequest("PUT", "/proxies", bytes.NewReader(b)))
	if w.Code != 200 {
		t.Fatalf("save: %d %s", w.Code, w.Body.String())
	}
}

func startBridge(t *testing.T) (*Server, string) {
	t.Helper()
	dir := t.TempDir()
	s, err := NewServer(filepath.Join(dir, "state"))
	if err != nil {
		t.Fatal(err)
	}
	s.Allowed = map[string]bool{"fixture.invalid:443": true}
	l, err := net.Listen("unix", filepath.Join(dir, "egress.sock"))
	if err != nil {
		t.Fatal(err)
	}
	ctx, cancel := context.WithCancel(context.Background())
	t.Cleanup(func() { cancel(); _ = l.Close() })
	go func() {
		for {
			c, e := l.Accept()
			if e != nil {
				return
			}
			go s.Handle(ctx, c)
		}
	}()
	return s, dir
}

func TestBridgeIsolationFailureAndPersistence(t *testing.T) {
	target := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		w.Header().Set("X-Fixture", r.Header.Get("X-Fixture"))
		_, _ = io.Copy(w, r.Body)
	}))
	defer target.Close()
	a, seenA, stopA := fakeSOCKS(t, target.Listener.Addr().String(), "a")
	b, seenB, _ := fakeSOCKS(t, target.Listener.Addr().String(), "b")
	s, dir := startBridge(t)
	setProxy(t, s, Proxy{"a", a, true, 2})
	setProxy(t, s, Proxy{"b", b, true, 2})
	t.Setenv("CPA_CODEX_EGRESS_DIR", dir)
	call := func(id string) error {
		req, _ := http.NewRequest("POST", "http://fixture.invalid:443/test", strings.NewReader("unchanged payload"))
		req.Header.Set("X-Fixture", "unchanged")
		c := &http.Client{Transport: Transport("cpa-socks://" + id)}
		res, e := c.Do(req)
		if e != nil {
			return e
		}
		defer res.Body.Close()
		data, e := io.ReadAll(res.Body)
		if string(data) != "unchanged payload" || res.Header.Get("X-Fixture") != "unchanged" {
			t.Error("payload/header changed")
		}
		return e
	}
	if err := call("a"); err != nil {
		t.Fatal(err)
	}
	if err := call("b"); err != nil {
		t.Fatal(err)
	}
	if <-seenA != "fixture.invalid" || <-seenB != "fixture.invalid" {
		t.Fatal("target was locally resolved")
	}
	stopA()
	if call("a") == nil {
		t.Fatal("failed proxy fell back")
	}
	if err := call("b"); err != nil {
		t.Fatal("A affected B", err)
	}
	setProxy(t, s, Proxy{"b", "", false, 2})
	if call("b") == nil {
		t.Fatal("disabled proxy dialed")
	}
	reloaded, err := NewServer(filepath.Dir(s.file))
	if err != nil || reloaded.proxies["b"].Enabled || reloaded.proxies["a"].URL != a {
		t.Fatal("persisted bindings lost", err)
	}
	w := httptest.NewRecorder()
	s.ServeHTTP(w, httptest.NewRequest("GET", "/proxies", nil))
	if strings.Contains(w.Body.String(), "fixture@") || strings.Contains(w.Body.String(), "socks5h://a:") {
		t.Fatal("proxy secret exposed")
	}
	if info, _ := os.Stat(s.file); info.Mode().Perm() != 0600 {
		t.Fatal("proxy store permissions")
	}
}

func TestBridgeRejectsTargetsMissingBindingsAndDirect(t *testing.T) {
	s, dir := startBridge(t)
	t.Setenv("CPA_CODEX_EGRESS_DIR", dir)
	for _, raw := range []string{"", "direct", "http://127.0.0.1:1", "cpa-socks://missing", "cpa-socks://a/../b", "cpa-socks://a?secret=x"} {
		d := NewDialer(Require(raw))
		c, err := d.DialContext(context.Background(), "tcp", "fixture.invalid:443")
		if c != nil {
			c.Close()
		}
		if err == nil {
			t.Fatal("accepted invalid binding", raw)
		}
	}
	setProxy(t, s, Proxy{"a", "socks5h://a:fixture@127.0.0.1:1", true, 1})
	for _, target := range []string{"127.0.0.1:443", "localhost:80", "auth.openai.com:80", "fixture.invalid:444"} {
		c, err := NewDialer("cpa-socks://a").Dial("tcp", target)
		if c != nil {
			c.Close()
		}
		if err == nil {
			t.Fatal("target not restricted")
		}
	}
	for _, url := range []string{"direct", "http://127.0.0.1:80", "socks5h://proxy.invalid:1234", "socks5://127.0.0.1:0"} {
		w := httptest.NewRecorder()
		body, _ := json.Marshal(Proxy{"a", url, true, 1})
		s.ServeHTTP(w, httptest.NewRequest("PUT", "/proxies", bytes.NewReader(body)))
		if w.Code != 400 {
			t.Fatal("accepted unsafe proxy", url)
		}
	}
}

func TestBridgeCancellationLimitsAndRevocation(t *testing.T) {
	l, err := net.Listen("tcp", "127.0.0.1:0")
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	accepted := make(chan net.Conn, 4)
	go func() {
		for {
			c, e := l.Accept()
			if e != nil {
				return
			}
			accepted <- c
		}
	}()
	p, _, _ := fakeSOCKS(t, l.Addr().String(), "a")
	s, dir := startBridge(t)
	setProxy(t, s, Proxy{"a", p, true, 1})
	t.Setenv("CPA_CODEX_EGRESS_DIR", dir)
	ctx, cancel := context.WithCancel(context.Background())
	d := NewDialer("cpa-socks://a")
	c, err := d.DialContext(ctx, "tcp", "fixture.invalid:443")
	if err != nil {
		t.Fatal(err)
	}
	defer c.Close()
	up := <-accepted
	defer up.Close()
	second, e := d.Dial("tcp", "fixture.invalid:443")
	if second != nil {
		second.Close()
	}
	if e == nil {
		t.Fatal("connection limit bypassed")
	}
	setProxy(t, s, Proxy{"a", "", false, 1})
	_ = c.SetReadDeadline(time.Now().Add(time.Second))
	if _, e = c.Read(make([]byte, 1)); e == nil {
		t.Fatal("revocation left connection alive")
	}
	cancel()
	ctx, cancel = context.WithCancel(context.Background())
	cancel()
	if _, err = d.DialContext(ctx, "tcp", "fixture.invalid:443"); err == nil {
		t.Fatal("cancel ignored")
	}
}
