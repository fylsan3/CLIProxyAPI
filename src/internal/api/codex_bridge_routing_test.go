package api

import (
	"github.com/gin-gonic/gin"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/util"
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/api/handlers"
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/codexbridge"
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

func TestCodexBridgeAdmissionBeforeBodyAndIndependentModels(t *testing.T) {
	t.Setenv("CPA_CODEX_EGRESS_DIR", t.TempDir())
	r := gin.New()
	r.Use(codexBridgeAdmission)
	r.POST("/responses", func(c *gin.Context) { c.Status(204) })
	r.GET("/models", func(c *gin.Context) { c.Status(200) })
	for i := 0; i < 8; i++ {
		if !codexbridge.AcquireTask() {
			t.Fatal("acquire")
		}
		defer codexbridge.ReleaseTask()
	}
	w := httptest.NewRecorder()
	req := httptest.NewRequest("POST", "/responses", strings.NewReader("not valid JSON"))
	r.ServeHTTP(w, req)
	if w.Code != 429 {
		t.Fatalf("must reject before reading body: %d", w.Code)
	}
	w = httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest("GET", "/models", nil))
	if w.Code != 200 {
		t.Fatal("model list must not consume task permits")
	}
}

func TestCodexBridgeAdmissionRestoresBodyAndHonorsSmallerLimit(t *testing.T) {
	t.Setenv("CPA_CODEX_EGRESS_DIR", t.TempDir())
	r := gin.New()
	r.Use(func(c *gin.Context) { c.Set(handlers.MaxRequestBodyBytesContextKey, int64(64)) }, codexBridgeAdmission)
	r.POST("/responses", func(c *gin.Context) {
		body, err := handlers.ReadRequestBody(c)
		if err != nil {
			t.Fatal(err)
		}
		c.Data(200, "application/json", body)
	})
	body := `{"model":"gpt-fixture","input":"original"}`
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest("POST", "/responses", strings.NewReader(body)))
	if w.Code != 200 || w.Body.String() != body {
		t.Fatal("body changed", w.Body.String())
	}
	w = httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest("POST", "/responses", strings.NewReader(strings.Repeat("x", 65))))
	if w.Code != 413 {
		t.Fatal("configured smaller limit not honored", w.Code)
	}
}

func TestCodexBridgeAdvancedGatePreservesSharedTunnel(t *testing.T) {
	t.Setenv("CPA_CODEX_EGRESS_DIR", t.TempDir())
	r := gin.New()
	r.Use(codexBridgeAdvancedGate)
	for _, path := range []string{"/v1/tunnel", "/v1/messages", "/v1/realtime", "/v1/live"} {
		r.GET(path, func(c *gin.Context) { c.Status(204) })
	}
	for path, want := range map[string]int{"/v1/tunnel": 204, "/v1/messages": 204, "/v1/realtime": 501, "/v1/live": 501} {
		w := httptest.NewRecorder()
		r.ServeHTTP(w, httptest.NewRequest("GET", path, nil))
		if w.Code != want {
			t.Fatalf("%s: %d", path, w.Code)
		}
	}
	t.Setenv("CPA_CODEX_EGRESS_DIR", "")
	w := httptest.NewRecorder()
	r.ServeHTTP(w, httptest.NewRequest("GET", "/v1/realtime", nil))
	if w.Code != 204 {
		t.Fatal("gate applied when bridge disabled")
	}
}
