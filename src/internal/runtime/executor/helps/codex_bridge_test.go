package helps

import (
	"bufio"
	"context"
	"github.com/MoeForge/moego/json"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/config"
	authpkg "github.com/router-for-me/CLIProxyAPI/v8/sdk/cliproxy/auth"
	"io"
	"net"
	"net/http"
	"path/filepath"
	"strings"
	"testing"
)

func TestCodexBridgeHTTPFactoriesEnforceSavedBinding(t *testing.T) {
	dir := t.TempDir()
	t.Setenv("CPA_CODEX_EGRESS_DIR", dir)
	t.Setenv("HTTP_PROXY", "http://127.0.0.1:1")
	l, err := net.Listen("unix", filepath.Join(dir, "egress.sock"))
	if err != nil {
		t.Fatal(err)
	}
	defer l.Close()
	seen := make(chan string, 4)
	go func() {
		for {
			c, e := l.Accept()
			if e != nil {
				return
			}
			go func() {
				defer c.Close()
				r := bufio.NewReader(c)
				line, e := r.ReadBytes('\n')
				if e != nil {
					return
				}
				var envelope map[string]string
				if json.Unmarshal(line, &envelope) != nil {
					return
				}
				seen <- envelope["proxy"]
				_, _ = c.Write([]byte{0})
				request, e := http.ReadRequest(r)
				if e != nil {
					return
				}
				body, _ := io.ReadAll(request.Body)
				_ = request.Body.Close()
				response := &http.Response{StatusCode: 200, ProtoMajor: 1, ProtoMinor: 1, Header: http.Header{"X-Fixture": []string{request.Header.Get("X-Fixture")}}, Body: io.NopCloser(strings.NewReader(string(body))), ContentLength: int64(len(body)), Close: true}
				_ = response.Write(c)
			}()
		}
	}()
	a := &authpkg.Auth{ID: "fixture-a", Provider: "codex", ProxyURL: "cpa-socks://a"}
	cfg := &config.Config{}
	cfg.ProxyURL = "direct"
	for _, kind := range []string{"standard", "native"} {
		t.Run(kind, func(t *testing.T) {
			var c *http.Client
			if kind == "standard" {
				c = NewProxyAwareHTTPClient(context.Background(), cfg, a, 0)
			} else {
				c = NewUtlsHTTPClient(context.Background(), cfg, a, 0)
			}
			req, _ := http.NewRequest("POST", "http://fixture.invalid/payload", strings.NewReader("original body"))
			req.Header.Set("X-Fixture", "original")
			res, e := c.Do(req)
			if e != nil {
				t.Fatal(e)
			}
			body, _ := io.ReadAll(res.Body)
			res.Body.Close()
			if <-seen != "a" || string(body) != "original body" || res.Header.Get("X-Fixture") != "original" {
				t.Fatal("binding or payload changed")
			}
			if c.Timeout != 0 {
				t.Fatal("task timeout introduced")
			}
		})
	}
	a.ProxyURL = "direct"
	req, _ := http.NewRequest("GET", "http://fixture.invalid/", nil)
	if _, err = NewProxyAwareHTTPClient(context.Background(), cfg, a, 0).Do(req); err == nil {
		t.Fatal("invalid binding fell back")
	}
	if _, err = NewUtlsHTTPClient(context.Background(), cfg, a, 0).Do(req); err == nil {
		t.Fatal("native invalid binding fell back")
	}
}

func TestCodexBridgeDoesNotChangeClaudeProxySelection(t *testing.T) {
	t.Setenv("CPA_CODEX_EGRESS_DIR", t.TempDir())
	a := &authpkg.Auth{ID: "fixture-claude", Provider: "claude", ProxyURL: "socks5h://fixture:secret@127.0.0.1:1234"}
	if effectiveProxyURL(context.Background(), &config.Config{}, a) != a.ProxyURL {
		t.Fatal("Claude binding changed")
	}
}
