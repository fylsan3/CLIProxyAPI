package codexbridge

import (
	"bufio"
	"context"
	"errors"
	"io"
	"net"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"sync"
	"time"

	"github.com/MoeForge/moego/json"
	"golang.org/x/net/proxy"
)

type Proxy struct {
	ID             string `json:"id"`
	URL            string `json:"url,omitempty"`
	Enabled        bool   `json:"enabled"`
	MaxConnections int    `json:"max_connections"`
}

type Server struct {
	mu      sync.Mutex
	file    string
	proxies map[string]Proxy
	active  map[string]map[net.Conn]struct{}
	// Only exact upstream host:port pairs may cross the bridge.
	Allowed map[string]bool
	// Optional immutable installation policy, keyed by SOCKS IP:port.
	Endpoints map[string]bool
	// A shared socket group permits a distinct central service user.
	SocketGID *int
	limit     chan struct{}
}

func NewServer(stateDir string) (*Server, error) {
	if !filepath.IsAbs(stateDir) {
		return nil, errors.New("absolute_state_directory_required")
	}
	if err := os.MkdirAll(stateDir, 0700); err != nil {
		return nil, err
	}
	s := &Server{file: filepath.Join(stateDir, "proxies.json"), proxies: map[string]Proxy{}, active: map[string]map[net.Conn]struct{}{}, Allowed: map[string]bool{"auth.openai.com:443": true, "chatgpt.com:443": true, "api.openai.com:443": true}, limit: make(chan struct{}, 64)}
	b, err := os.ReadFile(s.file)
	if err == nil {
		if err = json.Unmarshal(b, &s.proxies); err != nil {
			return nil, errors.New("invalid_proxy_store")
		}
	} else if !os.IsNotExist(err) {
		return nil, err
	}
	for id, p := range s.proxies {
		if id != p.ID || validateProxy(p) != nil {
			return nil, errors.New("invalid_proxy_store")
		}
	}
	return s, nil
}

func validateProxy(p Proxy) error {
	u, err := url.Parse(p.URL)
	if !ValidID(p.ID) || p.ID == "unbound" || err != nil || (u.Scheme != "socks5" && u.Scheme != "socks5h") || net.ParseIP(u.Hostname()) == nil || u.Path != "" || u.RawQuery != "" || u.Fragment != "" || p.MaxConnections < 1 || p.MaxConnections > 64 {
		return errors.New("invalid_socks_proxy")
	}
	port, err := strconv.Atoi(u.Port())
	if err != nil || port < 1 || port > 65535 {
		return errors.New("socks_ip_and_port_required")
	}
	if u.User != nil {
		password, _ := u.User.Password()
		if len(u.User.Username()) > 255 || len(password) > 255 {
			return errors.New("socks_credentials_too_long")
		}
	}
	return nil
}

func (s *Server) saveLocked(next map[string]Proxy) error {
	b, err := json.Marshal(next)
	if err != nil {
		return err
	}
	f, err := os.CreateTemp(filepath.Dir(s.file), ".proxies-")
	if err != nil {
		return err
	}
	name := f.Name()
	defer os.Remove(name)
	if _, err = f.Write(b); err == nil {
		err = f.Sync()
	}
	closeErr := f.Close()
	if err == nil {
		err = closeErr
	}
	if err != nil {
		return err
	}
	if err = os.Rename(name, s.file); err != nil {
		return err
	}
	s.proxies = next
	return nil
}

func (s *Server) ServeHTTP(w http.ResponseWriter, r *http.Request) {
	w.Header().Set("Content-Type", "application/json")
	w.Header().Set("Cache-Control", "no-store")
	if r.URL.Path != "/proxies" {
		http.NotFound(w, r)
		return
	}
	s.mu.Lock()
	defer s.mu.Unlock()
	if r.Method == http.MethodGet {
		rows := []map[string]any{}
		for id, p := range s.proxies {
			u, _ := url.Parse(p.URL)
			rows = append(rows, map[string]any{"id": id, "endpoint": u.Scheme + "://" + u.Host, "enabled": p.Enabled, "allowed_by_installation": s.endpointAllowed(p), "max_connections": p.MaxConnections, "active_connections": len(s.active[id]), "has_credentials": u.User != nil, "reference": Scheme + "://" + id})
		}
		_ = json.NewEncoder(w).Encode(map[string]any{"proxies": rows, "connection_limit": cap(s.limit)})
		return
	}
	if r.Method != http.MethodPut && r.Method != http.MethodDelete {
		w.WriteHeader(405)
		return
	}
	var p Proxy
	d := json.NewDecoder(http.MaxBytesReader(w, r.Body, 4096))
	d.DisallowUnknownFields()
	if d.Decode(&p) != nil || !ValidID(p.ID) {
		http.Error(w, `{"error":"invalid_proxy"}`, 400)
		return
	}
	var extra any
	if d.Decode(&extra) != io.EOF {
		http.Error(w, `{"error":"invalid_proxy"}`, 400)
		return
	}
	next := make(map[string]Proxy, len(s.proxies))
	for id, v := range s.proxies {
		next[id] = v
	}
	if r.Method == http.MethodDelete {
		delete(next, p.ID)
	} else {
		if p.URL == "" {
			p.URL = next[p.ID].URL
		}
		if p.MaxConnections == 0 {
			p.MaxConnections = 8
		}
		if validateProxy(p) != nil {
			http.Error(w, `{"error":"socks_requires_literal_ip_port_and_valid_limit"}`, 400)
			return
		}
		if p.Enabled && !s.endpointAllowed(p) {
			http.Error(w, `{"error":"socks_endpoint_not_in_installation_policy"}`, 403)
			return
		}
		if _, exists := next[p.ID]; !exists && len(next) >= 128 {
			http.Error(w, `{"error":"proxy_limit_reached"}`, 409)
			return
		}
		next[p.ID] = p
	}
	if err := s.saveLocked(next); err != nil {
		http.Error(w, `{"error":"proxy_store_write_failed"}`, 500)
		return
	}
	// Revoke existing Codex connections when their proxy changes or is disabled.
	for c := range s.active[p.ID] {
		_ = c.Close()
	}
	_ = json.NewEncoder(w).Encode(map[string]any{"status": "ok", "active_codex_connections_closed": true})
}

func (s *Server) Handle(ctx context.Context, c net.Conn) {
	select {
	case s.limit <- struct{}{}:
		defer func() { <-s.limit }()
	default:
		_ = c.Close()
		return
	}
	defer c.Close()
	_ = c.SetDeadline(time.Now().Add(30 * time.Second))
	reader := bufio.NewReaderSize(c, 1024)
	line, err := reader.ReadSlice('\n')
	if err != nil {
		return
	}
	var req connectRequest
	if json.Unmarshal(line, &req) != nil || !s.Allowed[req.Address] {
		_, _ = c.Write([]byte{1})
		return
	}
	s.mu.Lock()
	p, ok := s.proxies[req.Proxy]
	if !ok || !p.Enabled || !s.endpointAllowed(p) || len(s.active[req.Proxy]) >= p.MaxConnections {
		s.mu.Unlock()
		_, _ = c.Write([]byte{1})
		return
	}
	if s.active[req.Proxy] == nil {
		s.active[req.Proxy] = map[net.Conn]struct{}{}
	}
	s.active[req.Proxy][c] = struct{}{}
	s.mu.Unlock()
	defer func() { s.mu.Lock(); delete(s.active[req.Proxy], c); s.mu.Unlock() }()
	u, _ := url.Parse(p.URL)
	var credentials *proxy.Auth
	if u.User != nil {
		password, _ := u.User.Password()
		credentials = &proxy.Auth{User: u.User.Username(), Password: password}
	}
	dialer, err := proxy.SOCKS5("tcp", u.Host, credentials, &net.Dialer{Timeout: 20 * time.Second, KeepAlive: 30 * time.Second})
	if err != nil {
		_, _ = c.Write([]byte{1})
		return
	}
	connectCtx, cancel := context.WithTimeout(ctx, 25*time.Second)
	upstream, err := dialer.(proxy.ContextDialer).DialContext(connectCtx, "tcp", req.Address)
	cancel()
	if err != nil {
		_, _ = c.Write([]byte{1})
		return
	}
	defer upstream.Close()
	stop := context.AfterFunc(ctx, func() { _ = c.Close(); _ = upstream.Close() })
	defer stop()
	if _, err = c.Write([]byte{0}); err != nil {
		return
	}
	_ = c.SetDeadline(time.Time{})
	done := make(chan struct{}, 2)
	go func() {
		_, _ = io.CopyBuffer(struct{ io.Writer }{upstream}, struct{ io.Reader }{reader}, make([]byte, 32768))
		done <- struct{}{}
	}()
	go func() {
		_, _ = io.CopyBuffer(struct{ io.Writer }{c}, struct{ io.Reader }{upstream}, make([]byte, 32768))
		done <- struct{}{}
	}()
	<-done
	_ = c.Close()
	_ = upstream.Close()
	<-done
}

func (s *Server) Run(ctx context.Context, dir string) error {
	if !filepath.IsAbs(dir) {
		return errors.New("absolute_socket_directory_required")
	}
	if err := os.MkdirAll(dir, 0700); err != nil {
		return err
	}
	if s.SocketGID != nil {
		if err := os.Chown(dir, -1, *s.SocketGID); err != nil {
			return err
		}
		if err := os.Chmod(dir, 0750); err != nil {
			return err
		}
	}
	listen := func(name string) (net.Listener, error) {
		path := filepath.Join(dir, name)
		if info, err := os.Lstat(path); err == nil {
			if info.Mode()&os.ModeSocket == 0 {
				return nil, errors.New("socket_path_in_use")
			}
			if c, e := net.DialTimeout("unix", path, time.Second); e == nil {
				_ = c.Close()
				return nil, errors.New("bridge_already_running")
			}
			if err = os.Remove(path); err != nil {
				return nil, err
			}
		}
		l, err := net.Listen("unix", path)
		if err == nil {
			err = os.Chmod(path, 0600)
			if err == nil && s.SocketGID != nil {
				err = os.Chown(path, -1, *s.SocketGID)
				if err == nil {
					err = os.Chmod(path, 0660)
				}
			}
			if err != nil {
				_ = l.Close()
			}
		}
		return l, err
	}
	l, err := listen("egress.sock")
	if err != nil {
		return err
	}
	defer l.Close()
	a, err := listen("admin.sock")
	if err != nil {
		return err
	}
	defer a.Close()
	admin := &http.Server{Handler: s, ReadHeaderTimeout: 5 * time.Second, IdleTimeout: 15 * time.Second}
	defer admin.Close()
	go func() { _ = admin.Serve(a) }()
	stop := context.AfterFunc(ctx, func() { _ = l.Close(); _ = admin.Close() })
	defer stop()
	for {
		c, err := l.Accept()
		if err != nil {
			if ctx.Err() != nil {
				return nil
			}
			return err
		}
		go s.Handle(ctx, c)
	}
}
