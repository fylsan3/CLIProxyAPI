package executor

import (
	"bufio"
	"context"
	"github.com/MoeForge/moego/json"
	"github.com/gorilla/websocket"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/config"
	authpkg "github.com/router-for-me/CLIProxyAPI/v8/sdk/cliproxy/auth"
	"io"
	"net"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"
	"time"
)

func TestCodexBridgeWebSocketUpgradeAndPayload(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("CPA_CODEX_EGRESS_DIR", dir)
	server := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.Header.Get("X-Fixture") != "unchanged" {
			t.Error("header changed")
		}
		upgrader := websocket.Upgrader{}
		c, err := upgrader.Upgrade(w, r, nil)
		if err != nil {
			t.Error(err)
			return
		}
		defer c.Close()
		kind, b, err := c.ReadMessage()
		if err == nil {
			_ = c.WriteMessage(kind, b)
		}
	}))
	defer server.Close()
	listener, err := net.Listen("unix", filepath.Join(dir, "egress.sock"))
	if err != nil {
		t.Fatal(err)
	}
	defer listener.Close()
	observed := make(chan map[string]string, 1)
	go func() {
		c, err := listener.Accept()
		if err != nil {
			return
		}
		defer c.Close()
		reader := bufio.NewReader(c)
		line, err := reader.ReadBytes('\n')
		if err != nil {
			return
		}
		var request map[string]string
		if json.Unmarshal(line, &request) != nil {
			return
		}
		observed <- request
		upstream, err := net.Dial("tcp", strings.TrimPrefix(server.URL, "http://"))
		if err != nil {
			return
		}
		defer upstream.Close()
		_, _ = c.Write([]byte{0})
		go func() { _, _ = io.Copy(upstream, reader); _ = upstream.Close() }()
		_, _ = io.Copy(c, upstream)
	}()
	d := newProxyAwareWebsocketDialer(context.Background(), &config.Config{}, &authpkg.Auth{Provider: "codex", ProxyURL: "cpa-socks://a"})
	ctx, cancel := context.WithTimeout(context.Background(), 5*time.Second)
	defer cancel()
	c, _, err := d.DialContext(ctx, "ws://chatgpt.com:443/fixture", http.Header{"X-Fixture": []string{"unchanged"}})
	if err != nil {
		t.Fatal(err)
	}
	defer c.Close()
	_ = c.SetReadDeadline(time.Now().Add(5 * time.Second))
	payload := `{"type":"response.create","input":"fictional"}`
	if err = c.WriteMessage(websocket.TextMessage, []byte(payload)); err != nil {
		t.Fatal(err)
	}
	_, b, err := c.ReadMessage()
	if err != nil || string(b) != payload {
		t.Fatalf("echo=%q err=%v", b, err)
	}
	select {
	case req := <-observed:
		if req["proxy"] != "a" || req["address"] != "chatgpt.com:443" {
			t.Fatal(req)
		}
	case <-ctx.Done():
		t.Fatal(ctx.Err())
	}
}

func TestCodexBridgeWebSocketCannotFallback(t *testing.T) {
	t.Setenv("CPA_CODEX_EGRESS_DIR", t.TempDir())
	for _, reference := range []string{"", "direct", "http://127.0.0.1:1", "cpa-socks://a"} {
		a := &authpkg.Auth{Provider: "codex", ProxyURL: reference}
		cfg := &config.Config{}
		cfg.ProxyURL = "http://127.0.0.1:2"
		d := newProxyAwareWebsocketDialer(context.Background(), cfg, a)
		if d.Proxy != nil {
			t.Fatal("environment proxy enabled")
		}
		c, e := d.NetDialContext(context.Background(), "tcp", "chatgpt.com:443")
		if c != nil {
			c.Close()
		}
		if e == nil {
			t.Fatal("missing bridge fell back")
		}
	}
}
