package api

import (
	"bytes"
	"errors"
	"github.com/MoeForge/moego/ojson"
	"github.com/gin-gonic/gin"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/util"
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/api/handlers"
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/codexbridge"
	"io"
	"net/http"
	"strings"
)

// Restrict unvalidated Codex-only advanced transports in opt-in strict mode.
// Existing Claude model routes, generic model listings, and plugins are untouched.
func codexBridgeAdvancedGate(c *gin.Context) {
	if !codexbridge.Enabled() {
		return
	}
	path := c.Request.URL.Path
	for _, prefix := range []string{"/v1/live", "/v1/realtime", "/v1/alpha/search", "/backend-api/codex/alpha/search"} {
		if path == prefix || strings.HasPrefix(path, prefix+"/") {
			c.AbortWithStatusJSON(http.StatusNotImplemented, gin.H{"error": "codex_transport_not_enabled_in_strict_mode"})
			return
		}
	}
}

func codexBridgeAdmission(c *gin.Context) {
	if !codexbridge.Enabled() {
		return
	}
	if c.Request.Method == http.MethodGet && strings.HasSuffix(c.Request.URL.Path, "/models") {
		return
	}
	// Acquire before decoding, so queued large bodies cannot bypass the budget.
	if !codexbridge.AcquireTask() {
		c.Header("Retry-After", "1")
		c.AbortWithStatusJSON(429, gin.H{"error": "codex_capacity_reached"})
		return
	}
	defer codexbridge.ReleaseTask()
	if c.Request.Method == http.MethodPost {
		limit := int64(32 << 20)
		if configured := c.GetInt64(handlers.MaxRequestBodyBytesContextKey); configured > 0 && configured < limit {
			limit = configured
		}
		c.Set(handlers.MaxRequestBodyBytesContextKey, limit)
		c.Request.Body = http.MaxBytesReader(c.Writer, c.Request.Body, limit)
		body, err := handlers.ReadRequestBody(c)
		if err != nil {
			var tooBig *http.MaxBytesError
			status := 400
			if errors.As(err, &tooBig) {
				status = 413
			}
			c.AbortWithStatusJSON(status, gin.H{"error": "invalid_or_oversized_codex_body"})
			return
		}
		if !util.NativeCodexModel(ojson.GetBytesNoCopy(body, "model").String()) {
			c.AbortWithStatusJSON(400, gin.H{"error": "codex_model_required"})
			return
		}
		c.Request.Body = io.NopCloser(bytes.NewReader(body))
		c.Request.ContentLength = int64(len(body))
		c.Request.Header.Del("Content-Encoding")
		c.Request.Header.Del("Content-Length")
	}
	c.Next()
}
