package management

import (
	"bytes"
	"github.com/MoeForge/moego/json"
	"github.com/gin-gonic/gin"
	"github.com/router-for-me/CLIProxyAPI/v8/internal/registry"
	"github.com/router-for-me/CLIProxyAPI/v8/sdk/codexbridge"
	"io"
	"net/http"
	"strings"
)

func (h *Handler) CodexProxyAdmin(c *gin.Context) {
	if !codexbridge.Enabled() {
		c.JSON(503, gin.H{"error": "codex_bridge_not_enabled"})
		return
	}
	if c.Request.Body == nil {
		c.Request.Body = http.NoBody
	}
	body, err := io.ReadAll(io.LimitReader(c.Request.Body, 4097))
	if err != nil || len(body) > 4096 {
		c.Status(400)
		return
	}
	req, err := http.NewRequestWithContext(c.Request.Context(), c.Request.Method, "http://local/proxies", bytes.NewReader(body))
	if err != nil {
		c.Status(400)
		return
	}
	res, err := codexbridge.AdminClient().Do(req)
	if err != nil {
		c.JSON(503, gin.H{"error": "codex_bridge_unavailable"})
		return
	}
	defer res.Body.Close()
	data, err := io.ReadAll(io.LimitReader(res.Body, 131073))
	if err != nil || len(data) > 131072 {
		c.Status(502)
		return
	}
	c.Header("Cache-Control", "no-store")
	c.Data(res.StatusCode, "application/json", data)
}

func (h *Handler) CodexAccounts(c *gin.Context) {
	rows := []gin.H{}
	if codexbridge.Enabled() && h.authManager != nil {
		for _, a := range h.authManager.List() {
			if a.Provider != "codex" {
				continue
			}
			id, _ := codexbridge.ReferenceID(a.ProxyURL)
			row := gin.H{"name": a.ID, "auth_index": a.Index, "email": a.Label, "proxy_id": id, "disabled": a.Disabled, "status": a.Status, "success": a.Success, "failed": a.Failed, "models": registry.GetGlobalRegistry().GetModelsForClient(a.ID)}
			for _, key := range []string{"email", "plan_type"} {
				if value, ok := a.Metadata[key].(string); ok {
					row[key] = value
				}
			}
			rows = append(rows, row)
		}
	}
	c.Header("Cache-Control", "no-store")
	c.JSON(200, gin.H{"enabled": codexbridge.Enabled(), "accounts": rows, "api_base": "/codex/v1", "browser_proxy_managed": false})
}

// CodexAccountChange uses CPA's persisted credential update path, after
// constraining the target and fields to this provider.
func (h *Handler) CodexAccountChange(c *gin.Context) {
	if !codexbridge.Enabled() || h.authManager == nil {
		c.Status(503)
		return
	}
	b, err := io.ReadAll(io.LimitReader(c.Request.Body, 4097))
	if err != nil || len(b) > 4096 {
		c.Status(400)
		return
	}
	var body map[string]json.RawMessage
	if json.Unmarshal(b, &body) != nil {
		c.Status(400)
		return
	}
	var name string
	if json.Unmarshal(body["name"], &name) != nil {
		c.Status(400)
		return
	}
	a, ok := h.authManager.GetByID(name)
	if !ok || a.Provider != "codex" {
		c.Status(404)
		return
	}
	status := strings.HasSuffix(c.Request.URL.Path, "/status")
	for key := range body {
		if key != "name" && (status && key != "disabled" || !status && key != "proxy_url") {
			c.Status(400)
			return
		}
	}
	if !status {
		var reference string
		if json.Unmarshal(body["proxy_url"], &reference) != nil {
			c.Status(400)
			return
		}
		if _, err = codexbridge.ReferenceID(reference); err != nil {
			c.JSON(400, gin.H{"error": "managed_socks_binding_required"})
			return
		}
		// Changing a live binding is explicit maintenance, never an implicit switch.
		if !a.Disabled {
			c.JSON(409, gin.H{"error": "disable_codex_account_before_rebinding"})
			return
		}
	}
	c.Request.Body = io.NopCloser(bytes.NewReader(b))
	if status {
		h.PatchAuthFileStatus(c)
	} else {
		h.PatchAuthFileFields(c)
	}
}

func (h *Handler) CodexOAuthStart(c *gin.Context) {
	if !codexbridge.Enabled() {
		c.Status(503)
		return
	}
	var body map[string]any
	d := json.NewDecoder(io.LimitReader(c.Request.Body, 8193))
	if d.Decode(&body) != nil || body == nil {
		c.Status(400)
		return
	}
	if provider, ok := body["provider"]; ok && provider != "codex" {
		c.Status(400)
		return
	}
	ref, _ := body["proxy_url"].(string)
	if _, err := codexbridge.ReferenceID(ref); err != nil {
		c.JSON(400, gin.H{"error": "managed_socks_binding_required"})
		return
	}
	body["provider"] = "codex"
	b, err := json.Marshal(body)
	if err != nil {
		c.Status(400)
		return
	}
	c.Request.Body = io.NopCloser(bytes.NewReader(b))
	h.StartOAuthV8(c)
}
