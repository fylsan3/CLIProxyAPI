package codexbridge

import (
	"errors"
	"github.com/MoeForge/moego/json"
	"net"
	"net/url"
	"os"
	"strconv"
)

// LoadEndpointPolicy is called before listeners start. Reloading requires a
// bridge restart and an operator update of the OS firewall, never a UI bypass.
func (s *Server) LoadEndpointPolicy(path string) error {
	data, err := os.ReadFile(path)
	if err != nil {
		return err
	}
	var endpoints []string
	if json.Unmarshal(data, &endpoints) != nil || len(endpoints) > 128 {
		return errors.New("invalid_endpoint_policy")
	}
	allowed := make(map[string]bool, len(endpoints))
	for _, endpoint := range endpoints {
		host, port, err := net.SplitHostPort(endpoint)
		n, e := strconv.Atoi(port)
		ip := net.ParseIP(host)
		if err != nil || e != nil || ip == nil || n < 1 || n > 65535 {
			return errors.New("invalid_endpoint_policy")
		}
		allowed[net.JoinHostPort(ip.String(), strconv.Itoa(n))] = true
	}
	s.Endpoints = allowed
	return nil
}

func (s *Server) endpointAllowed(p Proxy) bool {
	if s.Endpoints == nil {
		return true
	}
	u, err := url.Parse(p.URL)
	if err != nil {
		return false
	}
	ip := net.ParseIP(u.Hostname())
	port, err := strconv.Atoi(u.Port())
	if ip == nil || err != nil {
		return false
	}
	return s.Endpoints[net.JoinHostPort(ip.String(), strconv.Itoa(port))]
}
