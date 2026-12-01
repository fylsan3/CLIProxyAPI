package main

import (
	"context"
	"flag"
	"fmt"
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/codexbridge"
	"os"
	"os/signal"
	"syscall"
)

func main() {
	state := flag.String("state-dir", "", "Private persistent proxy store")
	sockets := flag.String("socket-dir", "", "Private Unix socket directory")
	flag.Parse()
	ctx, cancel := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer cancel()
	s, err := codexbridge.NewServer(*state)
	if err == nil {
		err = s.Run(ctx, *sockets)
	}
	if err != nil {
		fmt.Fprintln(os.Stderr, "codex bridge:", err)
		os.Exit(1)
	}
}
