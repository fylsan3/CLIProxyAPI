package main

import (
	"context"
	"flag"
	"fmt"
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/codexbridge"
	"os"
	"os/signal"
	"os/user"
	"strconv"
	"syscall"
)

func main() {
	state := flag.String("state-dir", "", "Private persistent proxy store")
	sockets := flag.String("socket-dir", "", "Private Unix socket directory")
	policy := flag.String("egress-policy", "", "Installation SOCKS endpoint allowlist")
	group := flag.String("socket-group", "", "Optional central/bridge Unix socket group")
	flag.Parse()
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	s, err := codexbridge.NewServer(*state)
	if err == nil && *policy != "" {
		err = s.LoadEndpointPolicy(*policy)
	}
	if err == nil && *group != "" {
		var g *user.Group
		g, err = user.LookupGroup(*group)
		if err == nil {
			var gid int
			gid, err = strconv.Atoi(g.Gid)
			if err == nil {
				s.SocketGID = &gid
			}
		}
	}
	if err == nil {
		err = s.Run(ctx, *sockets)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "codex bridge:", err)
		os.Exit(1)
	}
}
