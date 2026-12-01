// Package codexbridge carries Codex connections over a local Unix socket.
// TLS, protocol payloads and account credentials remain owned by CPA.
package codexbridge

import (
	"context"
	"errors"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strings"
	"time"

	"github.com/MoeForge/moego/json"
)

const Scheme = "cpa-socks"

func Enabled() bool { return os.Getenv("CPA_CODEX_EGRESS_DIR") != "" }

func ValidID(s string) bool {
	if len(s) < 1 || len(s) > 48 {
		return false
	}
	for _, c := range s {
		if !(c >= 'a' && c <= 'z' || c >= '0' && c <= '9' || c == '-') {
			return false
		}
	}
	return true
}

func ReferenceID(raw string) (string, error) {
	u, err := url.Parse(raw)
	if err != nil || u.Scheme != Scheme || !ValidID(u.Host) || u.Path != "" || u.User != nil || u.RawQuery != "" || u.Fragment != "" || u.Opaque != "" {
		return "", errors.New("codex_requires_managed_socks_binding")
	}
	return u.Host, nil
}

// Require returns an intentionally failing binding for invalid configuration.
// A valid but disabled/missing proxy is rejected by the bridge on every dial.
func Require(raw string) string {
	if _, err := ReferenceID(raw); err != nil {
		return Scheme + "://unbound"
	}
	return raw
}

type Dialer struct {
	Reference string
	Directory string
}
type connectRequest struct {
	Proxy   string `json:"proxy"`
	Address string `json:"address"`
}

func NewDialer(raw string) *Dialer {
	return &Dialer{Reference: raw, Directory: os.Getenv("CPA_CODEX_EGRESS_DIR")}
}
func (d *Dialer) Dial(network, address string) (net.Conn, error) {
	return d.DialContext(context.Background(), network, address)
}

func (d *Dialer) DialContext(ctx context.Context, network, address string) (net.Conn, error) {
	id, err := ReferenceID(d.Reference)
	if err != nil || id == "unbound" || !filepath.IsAbs(d.Directory) || !strings.HasPrefix(network, "tcp") {
		return nil, errors.New("codex_socks_binding_unavailable")
	}
	c, err := (&net.Dialer{Timeout: 10 * time.Second}).DialContext(ctx, "unix", filepath.Join(d.Directory, "egress.sock"))
	if err != nil {
		return nil, errors.New("codex_socks_bridge_unavailable")
	}
	ok := false
	defer func() {
		if !ok {
			_ = c.Close()
		}
	}()
	stop := context.AfterFunc(ctx, func() { _ = c.Close() })
	defer stop()
	_ = c.SetDeadline(time.Now().Add(30 * time.Second))
	b, _ := json.Marshal(connectRequest{id, address})
	b = append(b, '\n')
	if _, err = c.Write(b); err != nil {
		return nil, errors.New("codex_socks_handshake_failed")
	}
	var reply [1]byte
	if _, err = io.ReadFull(c, reply[:]); err != nil || reply[0] != 0 {
		return nil, errors.New("codex_socks_connection_rejected")
	}
	if err = ctx.Err(); err != nil {
		return nil, err
	}
	_ = c.SetDeadline(time.Time{})
	ok = true
	return c, nil
}

func Transport(raw string) *http.Transport {
	return &http.Transport{Proxy: nil, DialContext: NewDialer(raw).DialContext, DisableKeepAlives: true}
}

func AdminClient() *http.Client {
	dir := os.Getenv("CPA_CODEX_EGRESS_DIR")
	return &http.Client{Timeout: 10 * time.Second, Transport: &http.Transport{Proxy: nil, DisableKeepAlives: true, DialContext: func(ctx context.Context, _, _ string) (net.Conn, error) {
		if !filepath.IsAbs(dir) {
			return nil, errors.New("codex_socks_not_enabled")
		}
		return (&net.Dialer{}).DialContext(ctx, "unix", filepath.Join(dir, "admin.sock"))
	}}}
}
