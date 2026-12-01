package cliproxy

import (
	"context"
	"testing"

	coreauth "github.com/router-for-me/CLIProxyAPI/v8/sdk/cliproxy/auth"
)

func TestCodexBridgeRegistrationAfterRefreshGeneration(t *testing.T) {
	t.Setenv("CPA_CODEX_EGRESS_DIR", t.TempDir())
	manager := coreauth.NewManager(nil, nil, nil)
	service := &Service{coreManager: manager}
	for _, provider := range []string{"codex", "claude"} {
		a, err := manager.Register(context.Background(), &coreauth.Auth{ID: provider, Provider: provider, Status: coreauth.StatusActive})
		if err != nil {
			t.Fatal(err)
		}
		generation := a.Generation
		_, _, err = manager.Modify(context.Background(), a.ID, 0, func(current *coreauth.Auth) error { current.LastRefreshedAt = current.CreatedAt; return nil })
		if err != nil {
			t.Fatal(err)
		}
		// Force a semantic change like a refresh that rotates the access token.
		_, _, err = manager.Modify(context.Background(), a.ID, 0, func(current *coreauth.Auth) error {
			current.Metadata = map[string]any{"access_token": "fictional-new"}
			return nil
		})
		if err != nil {
			t.Fatal(err)
		}
		if got := service.shouldSkipModelRegistration(a.ID, generation, false); got != (provider != "codex") {
			t.Fatalf("provider=%s skip=%v", provider, got)
		}
		_, _, err = manager.Modify(context.Background(), a.ID, 0, func(current *coreauth.Auth) error { current.Disabled = true; return nil })
		if err != nil {
			t.Fatal(err)
		}
		if !service.shouldSkipModelRegistration(a.ID, generation, false) {
			t.Fatal("disabled account must not publish")
		}
	}
	if !service.shouldSkipModelRegistration("missing", 1, false) {
		t.Fatal("removed account must not publish")
	}
}
