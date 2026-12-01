package management

import (
	"context"
	"net/http"
	"net/http/httptest"
	"testing"

	"github.com/gin-gonic/gin"
	coreauth "github.com/router-for-me/CLIProxyAPI/v8/sdk/cliproxy/auth"
)

func TestContainerAffinityReleaseUsesContainerManager(t *testing.T) {
	manager := coreauth.NewManager(nil, &coreauth.RoundRobinSelector{}, nil)
	_, err := manager.Register(context.Background(), &coreauth.Auth{ID: "fixture-acc-a", Provider: projectProvider, Status: coreauth.StatusActive})
	if err != nil {
		t.Fatal(err)
	}
	pool := &projectPool{manager: manager, executor: &projectExecutor{namespace: "fixture-"}}
	for _, tc := range []struct {
		query  string
		status int
	}{
		{"name=acc-a", http.StatusOK},
		{"name=acc-b", http.StatusNotFound},
		{"name=acc-a&auth_index=wrong", http.StatusNotFound},
		{"session_id=fixture-session", http.StatusOK},
		{"session_id=fixture-session&name=acc-a", http.StatusBadRequest},
	} {
		t.Run(tc.query, func(t *testing.T) {
			w := httptest.NewRecorder()
			c, _ := gin.CreateTestContext(w)
			original := httptest.NewRequest(http.MethodDelete, "/?"+tc.query, nil)
			c.Request = original
			deleteContainerSessionAffinity(c, pool)
			if w.Code != tc.status {
				t.Fatalf("status %d, want %d: %s", w.Code, tc.status, w.Body.String())
			}
			if original.URL.RawQuery != tc.query {
				t.Fatal("mutated caller request")
			}
			if _, ok := manager.GetByID("fixture-acc-a"); !ok {
				t.Fatal("account was removed")
			}
		})
	}
}
