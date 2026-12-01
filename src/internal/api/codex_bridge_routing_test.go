package api

import (
	"github.com/gin-gonic/gin"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/util"
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
)

func TestCodexBridgeRoutingPreservesInput(t *testing.T) {
	t.Setenv("CPA_CONTAINER_ROUTING", "1")
	t.Setenv("CPA_CODEX_EGRESS_DIR", t.TempDir())
	if util.NativeCodexModel("claude-opus-test") || !util.NativeCodexModel("gpt-fixture") {
		t.Fatal("provider selection")
	}
	s := &Server{}
	seen := false
	h := s.containerProtocol("responses", func(c *gin.Context) {
		seen = true
		b := make([]byte, 100)
		n, _ := c.Request.Body.Read(b)
		if string(b[:n]) != `{"model":"gpt-fixture","input":"unchanged"}` {
			t.Fatal("body changed")
		}
		c.Status(204)
	})
	w := httptest.NewRecorder()
	c, _ := gin.CreateTestContext(w)
	c.Request = httptest.NewRequest(http.MethodPost, "/v1/responses", strings.NewReader(`{"model":"gpt-fixture","input":"unchanged"}`))
	h(c)
	c.Writer.WriteHeaderNow()
	if !seen || w.Code != 204 {
		t.Fatal("Codex routed to container")
	}
	t.Setenv("CPA_CODEX_EGRESS_DIR", "")
	if util.NativeCodexModel("gpt-fixture") {
		t.Fatal("feature is not opt-in")
	}
}
